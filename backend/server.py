"""FastAPI server for the Filings Scanner app."""
from __future__ import annotations

import asyncio
import io
import logging
import os
import re
from contextlib import asynccontextmanager
from datetime import datetime, timezone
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
    try:
        yield
    finally:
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
    db = app.state.db

    if body.source not in ("BSE", "NSE_INSIDER"):
        raise HTTPException(400, "source must be 'BSE' or 'NSE_INSIDER'")
    _iso_ok(body.from_date)
    _iso_ok(body.to_date)
    if not body.keywords:
        raise HTTPException(400, "keywords must not be empty")

    scan = Scan(
        source=body.source,
        from_date=body.from_date,
        to_date=body.to_date,
        keywords=[k.strip() for k in body.keywords if k.strip()],
        scan_pdf_content=body.scan_pdf_content,
        watchlist_ids=body.watchlist_ids,
        status="running",
    )
    doc = scan.to_mongo()
    r = await db.scans.insert_one(doc)
    scan_id = str(r.inserted_id)

    wl_map = await _build_watchlist_map(db, body.watchlist_ids)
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
        source=body.source,
        from_date=body.from_date,
        to_date=body.to_date,
        keywords=body.keywords,
        scan_pdf_content=body.scan_pdf_content,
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
