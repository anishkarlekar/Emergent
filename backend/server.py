"""FastAPI server for the Filings Scanner app."""
from __future__ import annotations

import asyncio
import io
import logging
import os
import re
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from bson import ObjectId
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from motor.motor_asyncio import AsyncIOMotorClient
from pydantic import BaseModel, Field

from exporters import build_excel, build_pdf
from models import (
    FilingMatch,
    KeywordSet,
    Scan,
    Schedule,
    Watchlist,
    WatchlistCompany,
    utcnow,
)
from scanner.engine import ScanContext, run_scan
from scanner.http_client import close_all

load_dotenv()
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
log = logging.getLogger("app")

MONGO_URL = os.environ["MONGO_URL"]
DB_NAME = os.environ["DB_NAME"]


# ---- Lifespan / DB ---------------------------------------------------------


@asynccontextmanager
async def lifespan(app: FastAPI):
    client = AsyncIOMotorClient(MONGO_URL)
    app.state.db = client[DB_NAME]
    app.state.scan_tasks = {}  # scan_id -> asyncio.Task
    app.state.scan_cancels = {}  # scan_id -> asyncio.Event
    await _seed_defaults(app.state.db)
    log.info("DB ready: %s", DB_NAME)
    app.state.scheduler_task = asyncio.create_task(_scheduler_loop(app))
    try:
        yield
    finally:
        app.state.scheduler_task.cancel()
        # cancel any running scans
        for t in list(app.state.scan_tasks.values()):
            t.cancel()
        await close_all()
        client.close()


app = FastAPI(title="Filings Scanner", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


DEFAULT_KEYWORDS = [
    "warrant",
    "preferential issue",
    "preferential allotment",
    "QIP",
    "rights issue",
    "buyback",
    "bonus issue",
    "stock split",
    "amalgamation",
    "merger",
    "acquisition",
    "open offer",
    "delisting",
    "fund raising",
    "insider trading",
    "SAST",
]


async def _seed_defaults(db) -> None:
    existing = await db.keyword_sets.find_one({"name": "Default"})
    if not existing:
        ks = KeywordSet(name="Default", keywords=DEFAULT_KEYWORDS)
        await db.keyword_sets.insert_one(ks.to_mongo())
        log.info("Seeded Default keyword set")


# ---- Request/response schemas ---------------------------------------------


class KeywordSetIn(BaseModel):
    name: str
    keywords: List[str] = Field(default_factory=list)


class WatchlistIn(BaseModel):
    name: str


class CompanyIn(BaseModel):
    name: str
    bse_code: Optional[str] = None
    nse_symbol: Optional[str] = None


class ScanStartIn(BaseModel):
    source: str  # "BSE" or "NSE_INSIDER"
    from_date: str
    to_date: str
    keywords: List[str]
    scan_pdf_content: bool = True
    watchlist_ids: List[str] = Field(default_factory=list)


class ScanNameIn(BaseModel):
    name: str


class ScheduleIn(BaseModel):
    name: str
    source: str  # "BSE" or "NSE_INSIDER"
    keywords: List[str]
    scan_pdf_content: bool = True
    watchlist_ids: List[str] = Field(default_factory=list)
    days_back: int = 1
    time_ist: str = "18:00"  # HH:MM in IST (24h)
    enabled: bool = True


# ---- Utils ----------------------------------------------------------------


def _oid(id_str: str) -> ObjectId:
    if not ObjectId.is_valid(id_str):
        raise HTTPException(400, "invalid id")
    return ObjectId(id_str)


def _iso_ok(s: str) -> str:
    try:
        datetime.fromisoformat(s)
        return s
    except Exception:
        raise HTTPException(400, f"bad date: {s} (expected YYYY-MM-DD)")


def _serialize(doc: dict) -> dict:
    d = dict(doc)
    if "_id" in d:
        d["id"] = str(d.pop("_id"))
    for k, v in list(d.items()):
        if isinstance(v, datetime):
            d[k] = v.isoformat()
    return d


# ---- Routes: health -------------------------------------------------------


@app.get("/api/health")
async def health():
    return {"status": "ok", "time": utcnow().isoformat()}


# ---- Routes: keyword sets -------------------------------------------------


@app.get("/api/keyword-sets")
async def list_keyword_sets():
    db = app.state.db
    docs = await db.keyword_sets.find().sort("created_at", -1).to_list(200)
    return [_serialize(d) for d in docs]


@app.post("/api/keyword-sets")
async def create_keyword_set(body: KeywordSetIn):
    db = app.state.db
    ks = KeywordSet(name=body.name.strip(), keywords=[k.strip() for k in body.keywords if k.strip()])
    r = await db.keyword_sets.insert_one(ks.to_mongo())
    doc = await db.keyword_sets.find_one({"_id": r.inserted_id})
    return _serialize(doc)


@app.put("/api/keyword-sets/{ks_id}")
async def update_keyword_set(ks_id: str, body: KeywordSetIn):
    db = app.state.db
    r = await db.keyword_sets.update_one(
        {"_id": _oid(ks_id)},
        {"$set": {
            "name": body.name.strip(),
            "keywords": [k.strip() for k in body.keywords if k.strip()],
        }},
    )
    if r.matched_count == 0:
        raise HTTPException(404, "not found")
    doc = await db.keyword_sets.find_one({"_id": _oid(ks_id)})
    return _serialize(doc)


@app.delete("/api/keyword-sets/{ks_id}")
async def delete_keyword_set(ks_id: str):
    db = app.state.db
    await db.keyword_sets.delete_one({"_id": _oid(ks_id)})
    return {"ok": True}


# ---- Routes: watchlists ---------------------------------------------------


@app.get("/api/watchlists")
async def list_watchlists():
    db = app.state.db
    docs = await db.watchlists.find().sort("created_at", -1).to_list(200)
    return [_serialize(d) for d in docs]


@app.post("/api/watchlists")
async def create_watchlist(body: WatchlistIn):
    db = app.state.db
    wl = Watchlist(name=body.name.strip(), companies=[])
    r = await db.watchlists.insert_one(wl.to_mongo())
    doc = await db.watchlists.find_one({"_id": r.inserted_id})
    return _serialize(doc)


@app.delete("/api/watchlists/{wl_id}")
async def delete_watchlist(wl_id: str):
    db = app.state.db
    await db.watchlists.delete_one({"_id": _oid(wl_id)})
    return {"ok": True}


@app.get("/api/watchlists/{wl_id}")
async def get_watchlist(wl_id: str):
    db = app.state.db
    doc = await db.watchlists.find_one({"_id": _oid(wl_id)})
    if not doc:
        raise HTTPException(404, "not found")
    return _serialize(doc)


@app.post("/api/watchlists/{wl_id}/companies")
async def add_company(wl_id: str, body: CompanyIn):
    if not body.bse_code and not body.nse_symbol:
        raise HTTPException(400, "At least one of bse_code or nse_symbol is required.")
    db = app.state.db
    company = WatchlistCompany(
        name=body.name.strip(),
        bse_code=(body.bse_code or "").strip() or None,
        nse_symbol=(body.nse_symbol or "").strip().upper() or None,
    ).model_dump()
    r = await db.watchlists.update_one(
        {"_id": _oid(wl_id)},
        {"$push": {"companies": company}},
    )
    if r.matched_count == 0:
        raise HTTPException(404, "watchlist not found")
    doc = await db.watchlists.find_one({"_id": _oid(wl_id)})
    return _serialize(doc)


@app.delete("/api/watchlists/{wl_id}/companies/{index}")
async def delete_company(wl_id: str, index: int):
    db = app.state.db
    doc = await db.watchlists.find_one({"_id": _oid(wl_id)})
    if not doc:
        raise HTTPException(404, "watchlist not found")
    companies = doc.get("companies") or []
    if index < 0 or index >= len(companies):
        raise HTTPException(400, "bad index")
    companies.pop(index)
    await db.watchlists.update_one(
        {"_id": _oid(wl_id)}, {"$set": {"companies": companies}}
    )
    doc = await db.watchlists.find_one({"_id": _oid(wl_id)})
    return _serialize(doc)


async def _build_watchlist_map(db, watchlist_ids: List[str]) -> Dict[str, List[str]]:
    """Return dict mapping "BSE:<code>" or "NSE:<symbol>" -> [watchlist names]."""
    result: Dict[str, List[str]] = {}
    if not watchlist_ids:
        docs = await db.watchlists.find().to_list(500)
    else:
        oids = [_oid(x) for x in watchlist_ids]
        docs = await db.watchlists.find({"_id": {"$in": oids}}).to_list(500)
    for wl in docs:
        for c in wl.get("companies") or []:
            if c.get("bse_code"):
                result.setdefault(f"BSE:{c['bse_code'].upper()}", []).append(wl["name"])
            if c.get("nse_symbol"):
                result.setdefault(f"NSE:{c['nse_symbol'].upper()}", []).append(wl["name"])
    return result


# ---- Routes: scans --------------------------------------------------------


@app.get("/api/scans")
async def list_scans():
    db = app.state.db
    docs = await db.scans.find(
        {}, {"matches": 0}
    ).sort("started_at", -1).to_list(200)
    return [_serialize(d) for d in docs]


@app.get("/api/scans/{scan_id}")
async def get_scan(scan_id: str):
    db = app.state.db
    doc = await db.scans.find_one({"_id": _oid(scan_id)})
    if not doc:
        raise HTTPException(404, "not found")
    return _serialize(doc)


@app.delete("/api/scans/{scan_id}")
async def delete_scan(scan_id: str):
    db = app.state.db
    # Cancel if running
    ev = app.state.scan_cancels.get(scan_id)
    if ev:
        ev.set()
    task = app.state.scan_tasks.pop(scan_id, None)
    if task:
        task.cancel()
    app.state.scan_cancels.pop(scan_id, None)
    await db.scans.delete_one({"_id": _oid(scan_id)})
    return {"ok": True}


@app.post("/api/scans/{scan_id}/name")
async def rename_scan(scan_id: str, body: ScanNameIn):
    db = app.state.db
    r = await db.scans.update_one(
        {"_id": _oid(scan_id)}, {"$set": {"name": body.name.strip()}}
    )
    if r.matched_count == 0:
        raise HTTPException(404, "not found")
    doc = await db.scans.find_one({"_id": _oid(scan_id)})
    return _serialize(doc)


@app.post("/api/scans/{scan_id}/cancel")
async def cancel_scan(scan_id: str):
    ev = app.state.scan_cancels.get(scan_id)
    if not ev:
        raise HTTPException(404, "no running scan")
    ev.set()
    return {"ok": True}


@app.post("/api/scans")
async def start_scan(body: ScanStartIn):
    if body.source not in ("BSE", "NSE_INSIDER"):
        raise HTTPException(400, "source must be 'BSE' or 'NSE_INSIDER'")
    _iso_ok(body.from_date)
    _iso_ok(body.to_date)
    if not body.keywords:
        raise HTTPException(400, "keywords must not be empty")
    if any(t for t in app.state.scan_tasks.values() if not t.done()):
        raise HTTPException(409, "another scan is already running")
    doc = await _launch_scan(
        source=body.source,
        from_date=body.from_date,
        to_date=body.to_date,
        keywords=body.keywords,
        scan_pdf_content=body.scan_pdf_content,
        watchlist_ids=body.watchlist_ids,
        name=None,
        schedule_id=None,
    )
    return doc


async def _launch_scan(
    *,
    source: str,
    from_date: str,
    to_date: str,
    keywords: List[str],
    scan_pdf_content: bool,
    watchlist_ids: List[str],
    name: Optional[str],
    schedule_id: Optional[str],
) -> dict:
    """Insert a scan doc and start the background runner. Returns the serialized scan doc."""
    db = app.state.db
    scan = Scan(
        name=name,
        source=source,
        from_date=from_date,
        to_date=to_date,
        keywords=[k.strip() for k in keywords if k.strip()],
        scan_pdf_content=scan_pdf_content,
        watchlist_ids=watchlist_ids,
        status="running",
    )
    doc = scan.to_mongo()
    r = await db.scans.insert_one(doc)
    scan_id = str(r.inserted_id)

    wl_map = await _build_watchlist_map(db, watchlist_ids)
    cancel_event = asyncio.Event()
    app.state.scan_cancels[scan_id] = cancel_event

    async def progress_cb(total, processed, matches, activity):
        await db.scans.update_one(
            {"_id": _oid(scan_id)},
            {"$set": {
                "total_filings": total,
                "processed_filings": processed,
                "matches_count": matches,
                "current_activity": activity,
            }},
        )

    async def match_cb(m):
        await db.scans.update_one(
            {"_id": _oid(scan_id)}, {"$push": {"matches": m}}
        )

    ctx = ScanContext(
        scan_id=scan_id,
        source=source,
        from_date=from_date,
        to_date=to_date,
        keywords=keywords,
        scan_pdf_content=scan_pdf_content,
        watchlist_map=wl_map,
        cancelled=cancel_event,
        progress_cb=progress_cb,
        match_cb=match_cb,
    )

    async def runner():
        try:
            await run_scan(ctx)
            status = "cancelled" if cancel_event.is_set() else "completed"
            await db.scans.update_one(
                {"_id": _oid(scan_id)},
                {"$set": {"status": status, "finished_at": utcnow()}},
            )
            if schedule_id:
                await db.schedules.update_one(
                    {"_id": _oid(schedule_id)},
                    {"$set": {
                        "last_run_at": utcnow(),
                        "last_scan_id": scan_id,
                    }},
                )
        except asyncio.CancelledError:
            await db.scans.update_one(
                {"_id": _oid(scan_id)},
                {"$set": {"status": "cancelled", "finished_at": utcnow()}},
            )
            raise
        except Exception as e:
            log.exception("scan failed")
            await db.scans.update_one(
                {"_id": _oid(scan_id)},
                {"$set": {
                    "status": "error", "error": str(e),
                    "finished_at": utcnow(),
                }},
            )
        finally:
            app.state.scan_tasks.pop(scan_id, None)
            app.state.scan_cancels.pop(scan_id, None)

    task = asyncio.create_task(runner())
    app.state.scan_tasks[scan_id] = task
    doc = await db.scans.find_one({"_id": _oid(scan_id)})
    return _serialize(doc)


@app.get("/api/scans/{scan_id}/export/excel")
async def export_excel(scan_id: str):
    db = app.state.db
    doc = await db.scans.find_one({"_id": _oid(scan_id)})
    if not doc:
        raise HTTPException(404, "not found")
    payload = build_excel(_serialize(doc))
    filename = _safe_filename(doc.get("name") or f"scan_{scan_id}") + ".xlsx"
    return StreamingResponse(
        io.BytesIO(payload),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.get("/api/scans/{scan_id}/export/pdf")
async def export_pdf(scan_id: str):
    db = app.state.db
    doc = await db.scans.find_one({"_id": _oid(scan_id)})
    if not doc:
        raise HTTPException(404, "not found")
    payload = build_pdf(_serialize(doc))
    filename = _safe_filename(doc.get("name") or f"scan_{scan_id}") + ".pdf"
    return StreamingResponse(
        io.BytesIO(payload),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


def _safe_filename(name: str) -> str:
    s = re.sub(r"[^A-Za-z0-9._-]+", "_", name).strip("_")
    return s or "scan"


# ---- Dev helpers ---------------------------------------------------------
# NOTE: These endpoints seed synthetic filings so the UI can be exercised even
# when BSE/NSE APIs are unreachable from the current network (typical in cloud
# containers). They have no effect on production/local usage.


DEMO_COMPANIES = [
    ("HFCL Ltd", "500183", "HFCL", "Preferential Issue of Warrants to Promoters"),
    ("Reliance Industries Ltd", "500325", "RELIANCE", "Board Meeting Outcome - Buyback approval"),
    ("Adani Enterprises Ltd", "512599", "ADANIENT", "Insider Trading disclosure under Regulation 7(2)"),
    ("Tata Power Co Ltd", "500400", "TATAPOWER", "Preferential Allotment of Equity Shares"),
    ("Bharti Airtel Ltd", "532454", "BHARTIARTL", "Rights Issue Committee Meeting"),
    ("Infosys Ltd", "500209", "INFY", "Q1 Result - Board Meeting Outcome"),
    ("Suzlon Energy Ltd", "532667", "SUZLON", "Issue of Warrants convertible into equity"),
    ("YES Bank Ltd", "532648", "YESBANK", "QIP Placement Committee approval"),
    ("Vodafone Idea Ltd", "532822", "IDEA", "Preferential issue - allotment of equity"),
    ("Zomato Ltd", "543320", "ZOMATO", "Insider trading disclosure - SAST Regulation 29"),
]


@app.post("/api/dev/seed-demo")
async def seed_demo(source: str = Query("BSE")):
    """Seed a completed scan with synthetic matches for UI/testing."""
    db = app.state.db
    if source not in ("BSE", "NSE_INSIDER"):
        raise HTTPException(400, "source must be BSE or NSE_INSIDER")
    wl_map = await _build_watchlist_map(db, [])
    matches: list[dict] = []
    keywords = ["warrant", "preferential issue", "buyback", "QIP", "insider trading"]
    for name, bse_code, nse_sym, headline in DEMO_COMPANIES:
        matched = [k for k in keywords if k.lower() in headline.lower()]
        if not matched:
            matched = ["warrant"]
        wl_names: list[str] = []
        if source == "BSE" and bse_code:
            wl_names.extend(wl_map.get(f"BSE:{bse_code.upper()}", []))
        if source == "NSE_INSIDER" and nse_sym:
            wl_names.extend(wl_map.get(f"NSE:{nse_sym.upper()}", []))
        wl_names = sorted(set(wl_names))
        matches.append({
            "company_name": name,
            "scrip_code": bse_code if source == "BSE" else None,
            "nse_symbol": nse_sym if source == "NSE_INSIDER" else None,
            "headline": headline,
            "filing_date": utcnow().isoformat(),
            "pdf_url": "https://www.bseindia.com/xml-data/corpfiling/AttachLive/sample.pdf",
            "matched_keywords": matched,
            "snippet": f"… {headline} pursuant to SEBI regulations …",
            "source": source,
            "in_watchlist": bool(wl_names),
            "watchlist_names": wl_names,
        })
    scan = Scan(
        name=f"Demo {source} scan",
        source=source,
        from_date=utcnow().date().isoformat(),
        to_date=utcnow().date().isoformat(),
        keywords=keywords,
        status="completed",
        total_filings=250,
        processed_filings=250,
        matches_count=len(matches),
        current_activity="Done",
        finished_at=utcnow(),
        matches=[FilingMatch(**m) for m in matches],
    )
    r = await db.scans.insert_one(scan.to_mongo())
    doc = await db.scans.find_one({"_id": r.inserted_id})
    return _serialize(doc)


# ---- Schedules ---------------------------------------------------------

import zoneinfo

IST = zoneinfo.ZoneInfo("Asia/Kolkata")


def _validate_time_ist(s: str) -> str:
    if not re.match(r"^([01]\d|2[0-3]):[0-5]\d$", s or ""):
        raise HTTPException(400, "time_ist must be HH:MM (24h)")
    return s


def _serialize_schedule(doc: dict) -> dict:
    d = _serialize(doc)
    # Compute next_run_at (ISO string in UTC) for UI
    if d.get("enabled") and d.get("time_ist"):
        d["next_run_at"] = _next_run(d["time_ist"], d.get("last_run_at")).isoformat()
    else:
        d["next_run_at"] = None
    return d


def _next_run(time_ist: str, last_run_at: Optional[str | datetime]) -> datetime:
    """Return the next datetime (aware, UTC) when the schedule should fire."""
    hh, mm = [int(x) for x in time_ist.split(":")]
    now_ist = datetime.now(IST)
    candidate = now_ist.replace(hour=hh, minute=mm, second=0, microsecond=0)
    # If today's slot already passed, next is tomorrow. Also, if we've already
    # run today at/after this slot, next is tomorrow.
    last_dt = None
    if last_run_at:
        if isinstance(last_run_at, str):
            try:
                last_dt = datetime.fromisoformat(last_run_at.replace("Z", "+00:00"))
            except Exception:
                last_dt = None
        elif isinstance(last_run_at, datetime):
            last_dt = last_run_at
    if last_dt and last_dt.tzinfo is None:
        last_dt = last_dt.replace(tzinfo=timezone.utc)
    if candidate <= now_ist:
        candidate += timedelta(days=1)
    if last_dt and last_dt.astimezone(IST).date() == candidate.date() - timedelta(days=1):
        # last ran yesterday for tomorrow's slot — fine, keep tomorrow
        pass
    return candidate.astimezone(timezone.utc)


@app.get("/api/schedules")
async def list_schedules():
    db = app.state.db
    docs = await db.schedules.find().sort("created_at", -1).to_list(200)
    return [_serialize_schedule(d) for d in docs]


@app.post("/api/schedules")
async def create_schedule(body: ScheduleIn):
    db = app.state.db
    if body.source not in ("BSE", "NSE_INSIDER"):
        raise HTTPException(400, "source must be 'BSE' or 'NSE_INSIDER'")
    if not body.keywords:
        raise HTTPException(400, "keywords must not be empty")
    if body.days_back < 1 or body.days_back > 30:
        raise HTTPException(400, "days_back must be 1..30")
    _validate_time_ist(body.time_ist)
    sched = Schedule(
        name=body.name.strip() or "Daily scan",
        source=body.source,
        keywords=[k.strip() for k in body.keywords if k.strip()],
        scan_pdf_content=body.scan_pdf_content,
        watchlist_ids=body.watchlist_ids,
        days_back=body.days_back,
        time_ist=body.time_ist,
        enabled=body.enabled,
    )
    r = await db.schedules.insert_one(sched.to_mongo())
    doc = await db.schedules.find_one({"_id": r.inserted_id})
    return _serialize_schedule(doc)


@app.put("/api/schedules/{sched_id}")
async def update_schedule(sched_id: str, body: ScheduleIn):
    db = app.state.db
    _validate_time_ist(body.time_ist)
    r = await db.schedules.update_one(
        {"_id": _oid(sched_id)},
        {"$set": {
            "name": body.name.strip(),
            "source": body.source,
            "keywords": [k.strip() for k in body.keywords if k.strip()],
            "scan_pdf_content": body.scan_pdf_content,
            "watchlist_ids": body.watchlist_ids,
            "days_back": body.days_back,
            "time_ist": body.time_ist,
            "enabled": body.enabled,
        }},
    )
    if r.matched_count == 0:
        raise HTTPException(404, "not found")
    doc = await db.schedules.find_one({"_id": _oid(sched_id)})
    return _serialize_schedule(doc)


@app.delete("/api/schedules/{sched_id}")
async def delete_schedule(sched_id: str):
    db = app.state.db
    await db.schedules.delete_one({"_id": _oid(sched_id)})
    return {"ok": True}


@app.post("/api/schedules/{sched_id}/run-now")
async def run_schedule_now(sched_id: str):
    """Run a scheduled scan immediately, using the same pipeline as the daily trigger."""
    db = app.state.db
    doc = await db.schedules.find_one({"_id": _oid(sched_id)})
    if not doc:
        raise HTTPException(404, "not found")
    if any(t for t in app.state.scan_tasks.values() if not t.done()):
        raise HTTPException(409, "another scan is already running")
    today = datetime.now(IST).date()
    from_d = (today - timedelta(days=max(0, int(doc.get("days_back", 1)) - 1))).isoformat()
    to_d = today.isoformat()
    scan_doc = await _launch_scan(
        source=doc["source"],
        from_date=from_d,
        to_date=to_d,
        keywords=doc["keywords"],
        scan_pdf_content=bool(doc.get("scan_pdf_content", True)),
        watchlist_ids=doc.get("watchlist_ids") or [],
        name=f"{doc['name']} · manual · {today.isoformat()}",
        schedule_id=sched_id,
    )
    return scan_doc


async def _scheduler_loop(app: FastAPI) -> None:
    """Background loop: every 30s, run any due schedules that haven't run yet today."""
    db = app.state.db
    log.info("scheduler loop started")
    try:
        while True:
            try:
                await _tick_schedules(db)
            except Exception as e:
                log.exception("scheduler tick failed: %s", e)
            await asyncio.sleep(30)
    except asyncio.CancelledError:
        log.info("scheduler loop stopped")
        raise


async def _tick_schedules(db) -> None:
    now_utc = datetime.now(timezone.utc)
    now_ist = now_utc.astimezone(IST)
    today_ist = now_ist.date()
    async for s in db.schedules.find({"enabled": True}):
        try:
            hh, mm = [int(x) for x in s["time_ist"].split(":")]
        except Exception:
            continue
        slot_ist = now_ist.replace(hour=hh, minute=mm, second=0, microsecond=0)
        # Fire if we've reached today's slot and haven't run today yet.
        last = s.get("last_run_at")
        last_ist_date = None
        if isinstance(last, datetime):
            last_ist_date = last.astimezone(IST).date() if last.tzinfo else last.replace(
                tzinfo=timezone.utc
            ).astimezone(IST).date()
        if now_ist < slot_ist:
            continue
        if last_ist_date == today_ist:
            continue
        # Skip if any scan is running (avoid overlap).
        if any(t for t in app.state.scan_tasks.values() if not t.done()):
            log.info("schedule %s deferred: another scan running", s.get("name"))
            continue
        # Mark last_run_at BEFORE launching to prevent double-fire, then launch.
        await db.schedules.update_one(
            {"_id": s["_id"]}, {"$set": {"last_run_at": now_utc}}
        )
        from_d = (today_ist - timedelta(days=max(0, int(s.get("days_back", 1)) - 1))).isoformat()
        to_d = today_ist.isoformat()
        log.info("firing schedule '%s' — window %s..%s", s.get("name"), from_d, to_d)
        try:
            await _launch_scan(
                source=s["source"],
                from_date=from_d,
                to_date=to_d,
                keywords=s.get("keywords") or [],
                scan_pdf_content=bool(s.get("scan_pdf_content", True)),
                watchlist_ids=s.get("watchlist_ids") or [],
                name=f"{s.get('name')} · auto · {today_ist.isoformat()}",
                schedule_id=str(s["_id"]),
            )
        except Exception as e:
            log.exception("schedule launch failed: %s", e)

