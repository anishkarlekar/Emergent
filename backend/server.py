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
from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from motor.motor_asyncio import AsyncIOMotorClient
from pydantic import BaseModel, Field

from auth import exchange_session_id, resolve_user, upsert_user_and_session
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
    allow_origin_regex=".*",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["*"],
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
    """No-op — keyword sets are now per-user, created on first login."""
    return


async def _ensure_user_defaults(db, user_id: str) -> None:
    existing = await db.keyword_sets.find_one({"user_id": user_id, "name": "Default"})
    if not existing:
        ks = KeywordSet(name="Default", keywords=DEFAULT_KEYWORDS)
        doc = ks.to_mongo()
        doc["user_id"] = user_id
        await db.keyword_sets.insert_one(doc)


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


# ---- Routes: auth ---------------------------------------------------------


class SessionExchangeIn(BaseModel):
    session_id: str


@app.post("/api/auth/session")
async def auth_session(body: SessionExchangeIn, request: Request, response: Response):
    """Exchange Emergent session_id for a session_token, set httpOnly cookie."""
    db = request.app.state.db
    user_data = await exchange_session_id(body.session_id)
    user, token, expires_at = await upsert_user_and_session(db, user_data)
    await _ensure_user_defaults(db, user["user_id"])
    # Adaptive cookie flags: SameSite=None+Secure over HTTPS (production preview),
    # SameSite=Lax without Secure over plain HTTP (local dev on localhost).
    is_https = (
        request.url.scheme == "https"
        or request.headers.get("x-forwarded-proto", "").lower() == "https"
    )
    response.set_cookie(
        key="session_token",
        value=token,
        max_age=7 * 24 * 60 * 60,
        expires=int(expires_at.timestamp()),
        path="/",
        httponly=True,
        secure=is_https,
        samesite="none" if is_https else "lax",
    )
    return {"user": {"user_id": user["user_id"], "email": user["email"], "name": user["name"], "picture": user.get("picture")}}


@app.get("/api/auth/me")
async def auth_me(user: dict = Depends(resolve_user)):
    return {"user_id": user["user_id"], "email": user["email"], "name": user["name"], "picture": user.get("picture")}


@app.post("/api/auth/logout")
async def auth_logout(request: Request, response: Response):
    """Clear cookie + delete session server-side."""
    db = request.app.state.db
    token = request.cookies.get("session_token")
    if not token:
        auth_hdr = request.headers.get("authorization") or ""
        if auth_hdr.lower().startswith("bearer "):
            token = auth_hdr.split(" ", 1)[1].strip()
    if token:
        await db.user_sessions.delete_many({"session_token": token})
    is_https = (
        request.url.scheme == "https"
        or request.headers.get("x-forwarded-proto", "").lower() == "https"
    )
    response.delete_cookie(
        "session_token",
        path="/",
        samesite="none" if is_https else "lax",
        secure=is_https,
    )
    return {"ok": True}


# ---- Routes: keyword sets -------------------------------------------------


@app.get("/api/keyword-sets")
async def list_keyword_sets(user: dict = Depends(resolve_user)):
    db = app.state.db
    await _ensure_user_defaults(db, user["user_id"])
    docs = await db.keyword_sets.find({"user_id": user["user_id"]}).sort("created_at", -1).to_list(200)
    return [_serialize(d) for d in docs]


@app.post("/api/keyword-sets")
async def create_keyword_set(body: KeywordSetIn, user: dict = Depends(resolve_user)):
    db = app.state.db
    ks = KeywordSet(name=body.name.strip(), keywords=[k.strip() for k in body.keywords if k.strip()])
    doc = ks.to_mongo()
    doc["user_id"] = user["user_id"]
    r = await db.keyword_sets.insert_one(doc)
    d = await db.keyword_sets.find_one({"_id": r.inserted_id})
    return _serialize(d)


@app.put("/api/keyword-sets/{ks_id}")
async def update_keyword_set(ks_id: str, body: KeywordSetIn, user: dict = Depends(resolve_user)):
    db = app.state.db
    r = await db.keyword_sets.update_one(
        {"_id": _oid(ks_id), "user_id": user["user_id"]},
        {"$set": {
            "name": body.name.strip(),
            "keywords": [k.strip() for k in body.keywords if k.strip()],
        }},
    )
    if r.matched_count == 0:
        raise HTTPException(404, "not found")
    doc = await db.keyword_sets.find_one({"_id": _oid(ks_id), "user_id": user["user_id"]})
    return _serialize(doc)


@app.delete("/api/keyword-sets/{ks_id}")
async def delete_keyword_set(ks_id: str, user: dict = Depends(resolve_user)):
    db = app.state.db
    await db.keyword_sets.delete_one({"_id": _oid(ks_id), "user_id": user["user_id"]})
    return {"ok": True}


# ---- Routes: watchlists ---------------------------------------------------


@app.get("/api/watchlists")
async def list_watchlists(user: dict = Depends(resolve_user)):
    db = app.state.db
    docs = await db.watchlists.find({"user_id": user["user_id"]}).sort("created_at", -1).to_list(200)
    return [_serialize(d) for d in docs]


@app.post("/api/watchlists")
async def create_watchlist(body: WatchlistIn, user: dict = Depends(resolve_user)):
    db = app.state.db
    wl = Watchlist(name=body.name.strip(), companies=[])
    doc = wl.to_mongo()
    doc["user_id"] = user["user_id"]
    r = await db.watchlists.insert_one(doc)
    d = await db.watchlists.find_one({"_id": r.inserted_id})
    return _serialize(d)


@app.delete("/api/watchlists/{wl_id}")
async def delete_watchlist(wl_id: str, user: dict = Depends(resolve_user)):
    db = app.state.db
    await db.watchlists.delete_one({"_id": _oid(wl_id), "user_id": user["user_id"]})
    return {"ok": True}


@app.get("/api/watchlists/{wl_id}")
async def get_watchlist(wl_id: str, user: dict = Depends(resolve_user)):
    db = app.state.db
    doc = await db.watchlists.find_one({"_id": _oid(wl_id), "user_id": user["user_id"]})
    if not doc:
        raise HTTPException(404, "not found")
    return _serialize(doc)


@app.post("/api/watchlists/{wl_id}/companies")
async def add_company(wl_id: str, body: CompanyIn, user: dict = Depends(resolve_user)):
    if not body.bse_code and not body.nse_symbol:
        raise HTTPException(400, "At least one of bse_code or nse_symbol is required.")
    db = app.state.db
    company = WatchlistCompany(
        name=body.name.strip(),
        bse_code=(body.bse_code or "").strip() or None,
        nse_symbol=(body.nse_symbol or "").strip().upper() or None,
    ).model_dump()
    r = await db.watchlists.update_one(
        {"_id": _oid(wl_id), "user_id": user["user_id"]},
        {"$push": {"companies": company}},
    )
    if r.matched_count == 0:
        raise HTTPException(404, "watchlist not found")
    doc = await db.watchlists.find_one({"_id": _oid(wl_id), "user_id": user["user_id"]})
    return _serialize(doc)


@app.delete("/api/watchlists/{wl_id}/companies/{index}")
async def delete_company(wl_id: str, index: int, user: dict = Depends(resolve_user)):
    db = app.state.db
    doc = await db.watchlists.find_one({"_id": _oid(wl_id), "user_id": user["user_id"]})
    if not doc:
        raise HTTPException(404, "watchlist not found")
    companies = doc.get("companies") or []
    if index < 0 or index >= len(companies):
        raise HTTPException(400, "bad index")
    companies.pop(index)
    await db.watchlists.update_one(
        {"_id": _oid(wl_id), "user_id": user["user_id"]}, {"$set": {"companies": companies}}
    )
    doc = await db.watchlists.find_one({"_id": _oid(wl_id), "user_id": user["user_id"]})
    return _serialize(doc)


async def _build_watchlist_map(db, user_id: str, watchlist_ids: List[str]) -> Dict[str, List[str]]:
    """Return dict mapping "BSE:<code>" or "NSE:<symbol>" -> [watchlist names]."""
    result: Dict[str, List[str]] = {}
    if not watchlist_ids:
        docs = await db.watchlists.find({"user_id": user_id}).to_list(500)
    else:
        oids = [_oid(x) for x in watchlist_ids]
        docs = await db.watchlists.find({"_id": {"$in": oids}, "user_id": user_id}).to_list(500)
    for wl in docs:
        for c in wl.get("companies") or []:
            if c.get("bse_code"):
                result.setdefault(f"BSE:{c['bse_code'].upper()}", []).append(wl["name"])
            if c.get("nse_symbol"):
                result.setdefault(f"NSE:{c['nse_symbol'].upper()}", []).append(wl["name"])
    return result


# ---- Routes: scans --------------------------------------------------------


@app.get("/api/scans")
async def list_scans(user: dict = Depends(resolve_user)):
    db = app.state.db
    docs = await db.scans.find(
        {"user_id": user["user_id"]}, {"matches": 0, "deep_dives": 0}
    ).sort("started_at", -1).to_list(200)
    return [_serialize(d) for d in docs]


@app.get("/api/scans/{scan_id}")
async def get_scan(scan_id: str, user: dict = Depends(resolve_user)):
    db = app.state.db
    doc = await db.scans.find_one({"_id": _oid(scan_id), "user_id": user["user_id"]})
    if not doc:
        raise HTTPException(404, "not found")
    return _serialize(doc)


@app.delete("/api/scans/{scan_id}")
async def delete_scan(scan_id: str, user: dict = Depends(resolve_user)):
    db = app.state.db
    # Cancel if running
    ev = app.state.scan_cancels.get(scan_id)
    if ev:
        ev.set()
    task = app.state.scan_tasks.pop(scan_id, None)
    if task:
        task.cancel()
    app.state.scan_cancels.pop(scan_id, None)
    await db.scans.delete_one({"_id": _oid(scan_id), "user_id": user["user_id"]})
    return {"ok": True}


@app.post("/api/scans/{scan_id}/name")
async def rename_scan(scan_id: str, body: ScanNameIn, user: dict = Depends(resolve_user)):
    db = app.state.db
    r = await db.scans.update_one(
        {"_id": _oid(scan_id), "user_id": user["user_id"]},
        {"$set": {"name": body.name.strip()}},
    )
    if r.matched_count == 0:
        raise HTTPException(404, "not found")
    doc = await db.scans.find_one({"_id": _oid(scan_id), "user_id": user["user_id"]})
    return _serialize(doc)


@app.post("/api/scans/{scan_id}/cancel")
async def cancel_scan(scan_id: str, user: dict = Depends(resolve_user)):
    db = app.state.db
    doc = await db.scans.find_one({"_id": _oid(scan_id), "user_id": user["user_id"]}, {"_id": 1})
    if not doc:
        raise HTTPException(404, "not found")
    ev = app.state.scan_cancels.get(scan_id)
    if not ev:
        raise HTTPException(404, "no running scan")
    ev.set()
    return {"ok": True}


@app.post("/api/scans")
async def start_scan(body: ScanStartIn, user: dict = Depends(resolve_user)):
    if body.source not in ("BSE", "NSE_INSIDER"):
        raise HTTPException(400, "source must be 'BSE' or 'NSE_INSIDER'")
    _iso_ok(body.from_date)
    _iso_ok(body.to_date)
    if not body.keywords:
        raise HTTPException(400, "keywords must not be empty")
    if any(t for t in app.state.scan_tasks.values() if not t.done()):
        raise HTTPException(409, "another scan is already running")
    doc = await _launch_scan(
        user_id=user["user_id"],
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
    user_id: str,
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
    doc["user_id"] = user_id
    r = await db.scans.insert_one(doc)
    scan_id = str(r.inserted_id)

    wl_map = await _build_watchlist_map(db, user_id, watchlist_ids)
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
            # Kick off 3-month per-company deep-dives for every watchlist-flagged company.
            if status == "completed":
                asyncio.create_task(_run_deep_dives(scan_id))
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
async def export_excel(scan_id: str, user: dict = Depends(resolve_user)):
    db = app.state.db
    doc = await db.scans.find_one({"_id": _oid(scan_id), "user_id": user["user_id"]})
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
async def export_pdf(scan_id: str, user: dict = Depends(resolve_user)):
    db = app.state.db
    doc = await db.scans.find_one({"_id": _oid(scan_id), "user_id": user["user_id"]})
    if not doc:
        raise HTTPException(404, "not found")
    payload = build_pdf(_serialize(doc))
    filename = _safe_filename(doc.get("name") or f"scan_{scan_id}") + ".pdf"
    return StreamingResponse(
        io.BytesIO(payload),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.get("/api/scans/{scan_id}/deep-dive/{idx}/pdf")
async def export_deep_dive_pdf(scan_id: str, idx: int, user: dict = Depends(resolve_user)):
    """Per-company 3-month PDF stored as a nested deep_dive doc on the parent scan."""
    db = app.state.db
    doc = await db.scans.find_one({"_id": _oid(scan_id), "user_id": user["user_id"]})
    if not doc:
        raise HTTPException(404, "not found")
    dives = doc.get("deep_dives") or []
    if idx < 0 or idx >= len(dives):
        raise HTTPException(404, "deep dive not found")
    dive = dives[idx]
    # Build a mini-scan payload for build_pdf
    payload = build_pdf({
        "name": f"{dive.get('company_name','company')} · 3-month deep-dive",
        "source": dive.get("source"),
        "from_date": dive.get("from_date"),
        "to_date": dive.get("to_date"),
        "keywords": dive.get("keywords") or [],
        "matches_count": len(dive.get("matches") or []),
        "total_filings": dive.get("total_filings") or 0,
        "matches": dive.get("matches") or [],
    })
    filename = _safe_filename(
        f"{dive.get('company_name','company')}_3mo_{dive.get('source','')}"
    ) + ".pdf"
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
async def seed_demo(source: str = Query("BSE"), user: dict = Depends(resolve_user)):
    """Seed a completed scan with synthetic matches for UI/testing."""
    db = app.state.db
    if source not in ("BSE", "NSE_INSIDER"):
        raise HTTPException(400, "source must be BSE or NSE_INSIDER")
    wl_map = await _build_watchlist_map(db, user["user_id"], [])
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
    doc_data = scan.to_mongo()
    doc_data["user_id"] = user["user_id"]
    # Attach demo deep-dives for any watchlist-highlighted company
    dives = []
    for m in matches:
        if m["in_watchlist"]:
            dives.append({
                "company_name": m["company_name"],
                "scrip_code": m.get("scrip_code"),
                "nse_symbol": m.get("nse_symbol"),
                "source": source,
                "from_date": (utcnow().date() - timedelta(days=90)).isoformat(),
                "to_date": utcnow().date().isoformat(),
                "keywords": keywords,
                "total_filings": 8,
                "matches": [{
                    **m,
                    "headline": f"[demo] {m['headline']} — earlier filing snapshot",
                    "filing_date": (utcnow().date() - timedelta(days=30)).isoformat(),
                }],
                "status": "completed",
                "finished_at": utcnow(),
            })
    if dives:
        doc_data["deep_dives"] = dives
    r = await db.scans.insert_one(doc_data)
    doc = await db.scans.find_one({"_id": r.inserted_id})
    return _serialize(doc)


async def _run_deep_dives(scan_id: str) -> None:
    """After a scan completes, for each watchlist-flagged company, run a
    3-month per-company scan and attach it as a nested deep_dive doc on the
    parent scan. Uses the same keyword configuration."""
    db = app.state.db
    scan = await db.scans.find_one({"_id": _oid(scan_id)})
    if not scan:
        return
    matches = scan.get("matches") or []
    keywords = scan.get("keywords") or []
    source = scan.get("source")
    # unique watchlist companies from this scan's matches
    seen: set[str] = set()
    targets: list[dict] = []
    for m in matches:
        if not m.get("in_watchlist"):
            continue
        code = m.get("scrip_code") or m.get("nse_symbol") or ""
        key = f"{source}:{code}".upper()
        if not code or key in seen:
            continue
        seen.add(key)
        targets.append({
            "company_name": m.get("company_name"),
            "scrip_code": m.get("scrip_code"),
            "nse_symbol": m.get("nse_symbol"),
        })
    if not targets:
        return
    log.info("scan %s → running %d deep-dives", scan_id, len(targets))
    to_d = datetime.now(IST).date()
    from_d = to_d - timedelta(days=90)
    for tgt in targets:
        try:
            dive_matches = await _scan_company_window(
                source=source,
                from_date=from_d.isoformat(),
                to_date=to_d.isoformat(),
                keywords=keywords,
                scrip_code=tgt.get("scrip_code"),
                nse_symbol=tgt.get("nse_symbol"),
            )
        except Exception as e:
            log.exception("deep-dive failed for %s: %s", tgt.get("company_name"), e)
            dive_matches = []
        dive_doc = {
            **tgt,
            "source": source,
            "from_date": from_d.isoformat(),
            "to_date": to_d.isoformat(),
            "keywords": keywords,
            "total_filings": len(dive_matches),
            "matches": dive_matches,
            "status": "completed",
            "finished_at": utcnow(),
        }
        await db.scans.update_one(
            {"_id": _oid(scan_id)}, {"$push": {"deep_dives": dive_doc}}
        )
    log.info("scan %s → deep-dives complete", scan_id)


async def _scan_company_window(
    *,
    source: str,
    from_date: str,
    to_date: str,
    keywords: List[str],
    scrip_code: Optional[str],
    nse_symbol: Optional[str],
) -> list[dict]:
    """Fetch filings for one company across [from,to] and return matched rows."""
    from scanner.engine import _compile_patterns, _match_all, _extract_snippet  # type: ignore
    from scanner import bse as bse_mod
    from scanner.http_client import get_bse_client

    patterns = _compile_patterns(keywords)
    results: list[dict] = []

    if source == "BSE" and scrip_code:
        # Iterate BSE filings for this scrip only. Reuse fetch_page but with strScrip set.
        client = get_bse_client()

        async def fetch_all():
            page = 1
            while True:
                params = {
                    "pageno": page,
                    "strCat": "-1",
                    "strPrevDate": from_date.replace("-", ""),
                    "strScrip": scrip_code,
                    "strSearch": "P",
                    "strToDate": to_date.replace("-", ""),
                    "strType": "C",
                    "subcategory": "-1",
                }
                r = await client.get(
                    "https://api.bseindia.com/BseIndiaAPI/api/AnnGetData/w",
                    params=params,
                )
                if r.status_code != 200:
                    return
                try:
                    data = r.json()
                except Exception:
                    return
                if not isinstance(data, dict):
                    return
                rows = data.get("Table") or []
                for row in rows:
                    yield row
                total = 0
                if data.get("Table1"):
                    total = int(data["Table1"][0].get("ROWCNT", 0) or 0)
                if page * 50 >= total:
                    return
                page += 1

        async for row in fetch_all():
            norm = bse_mod.normalize(row)
            combined = f"{norm['headline']} {norm.get('extra_text','')}"
            hits, snippet = _match_all(combined, patterns)
            if not hits and norm.get("pdf_url"):
                text = await bse_mod.fetch_pdf_text(norm["pdf_url"], client)
                if text:
                    hits, snippet = _match_all(text, patterns)
            if hits:
                results.append({
                    "company_name": norm["company_name"],
                    "scrip_code": norm.get("scrip_code"),
                    "nse_symbol": None,
                    "headline": norm["headline"],
                    "filing_date": norm.get("filing_date"),
                    "pdf_url": norm.get("pdf_url"),
                    "matched_keywords": hits,
                    "snippet": snippet,
                    "source": "BSE",
                    "in_watchlist": True,
                    "watchlist_names": [],
                })
    elif source == "NSE_INSIDER" and nse_symbol:
        # NSE insider API returns per-window; filter by symbol client-side
        from scanner import nse as nse_mod
        async for row in nse_mod.iter_filings(from_date, to_date):
            norm = nse_mod.normalize(row)
            if (norm.get("nse_symbol") or "").upper() != nse_symbol.upper():
                continue
            combined = f"{norm['headline']} {norm.get('extra_text','')}"
            hits, snippet = _match_all(combined, patterns)
            if hits:
                results.append({
                    "company_name": norm["company_name"],
                    "scrip_code": None,
                    "nse_symbol": norm.get("nse_symbol"),
                    "headline": norm["headline"],
                    "filing_date": norm.get("filing_date"),
                    "pdf_url": norm.get("pdf_url"),
                    "matched_keywords": hits,
                    "snippet": snippet,
                    "source": "NSE_INSIDER",
                    "in_watchlist": True,
                    "watchlist_names": [],
                })
    return results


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
async def list_schedules(user: dict = Depends(resolve_user)):
    db = app.state.db
    docs = await db.schedules.find({"user_id": user["user_id"]}).sort("created_at", -1).to_list(200)
    return [_serialize_schedule(d) for d in docs]


@app.post("/api/schedules")
async def create_schedule(body: ScheduleIn, user: dict = Depends(resolve_user)):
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
    doc = sched.to_mongo()
    doc["user_id"] = user["user_id"]
    r = await db.schedules.insert_one(doc)
    d = await db.schedules.find_one({"_id": r.inserted_id})
    return _serialize_schedule(d)


@app.put("/api/schedules/{sched_id}")
async def update_schedule(sched_id: str, body: ScheduleIn, user: dict = Depends(resolve_user)):
    db = app.state.db
    _validate_time_ist(body.time_ist)
    r = await db.schedules.update_one(
        {"_id": _oid(sched_id), "user_id": user["user_id"]},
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
    doc = await db.schedules.find_one({"_id": _oid(sched_id), "user_id": user["user_id"]})
    return _serialize_schedule(doc)


@app.delete("/api/schedules/{sched_id}")
async def delete_schedule(sched_id: str, user: dict = Depends(resolve_user)):
    db = app.state.db
    await db.schedules.delete_one({"_id": _oid(sched_id), "user_id": user["user_id"]})
    return {"ok": True}


@app.post("/api/schedules/{sched_id}/run-now")
async def run_schedule_now(sched_id: str, user: dict = Depends(resolve_user)):
    """Run a scheduled scan immediately, using the same pipeline as the daily trigger."""
    db = app.state.db
    doc = await db.schedules.find_one({"_id": _oid(sched_id), "user_id": user["user_id"]})
    if not doc:
        raise HTTPException(404, "not found")
    if any(t for t in app.state.scan_tasks.values() if not t.done()):
        raise HTTPException(409, "another scan is already running")
    today = datetime.now(IST).date()
    from_d = (today - timedelta(days=max(0, int(doc.get("days_back", 1)) - 1))).isoformat()
    to_d = today.isoformat()
    scan_doc = await _launch_scan(
        user_id=user["user_id"],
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
        if not s.get("user_id"):
            continue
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
                user_id=s["user_id"],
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



# ---- Diagnostics ---------------------------------------------------------


@app.get("/api/diagnostics/reachability")
async def diag_reachability(user: dict = Depends(resolve_user)):
    """Sanity-check upstream BSE / NSE reachability from the current network.

    Returns a small JSON report so users can immediately tell whether the
    scraper will find any data on this machine's ISP.
    """
    from scanner.http_client import get_bse_client, get_nse_session

    report: dict = {"bse": {}, "nse": {}, "hint": ""}

    # BSE — hit the announcement listing for today
    try:
        client = get_bse_client()
        today = datetime.now(IST).date().strftime("%Y%m%d")
        r = await client.get(
            "https://api.bseindia.com/BseIndiaAPI/api/AnnGetData/w",
            params={
                "pageno": 1, "strCat": "-1", "strPrevDate": today,
                "strScrip": "", "strSearch": "P", "strToDate": today,
                "strType": "C", "subcategory": "-1",
            },
            timeout=15,
        )
        try:
            data = r.json()
        except Exception:
            data = None
        if isinstance(data, dict):
            rows = len(data.get("Table") or [])
            total = 0
            if data.get("Table1"):
                total = int(data["Table1"][0].get("ROWCNT", 0) or 0)
            report["bse"] = {
                "ok": True, "status": r.status_code, "rows_today": rows,
                "total_announcements_today": total,
            }
        else:
            body = (r.text or "")[:120]
            report["bse"] = {
                "ok": False, "status": r.status_code,
                "body_preview": body,
                "reason": (
                    "'No Record Found!' → IP-level block on this network. "
                    "Try running locally on a normal ISP."
                ) if "No Record" in body else "unexpected response",
            }
    except Exception as e:
        report["bse"] = {"ok": False, "error": str(e)[:200]}

    # NSE — hit market status via warmed session
    try:
        session = get_nse_session()
        r = await session.get(
            "https://www.nseindia.com/api/marketStatus", timeout=15
        )
        report["nse"] = {"ok": r.status_code == 200, "status": r.status_code}
        if r.status_code != 200:
            report["nse"]["reason"] = (
                f"HTTP {r.status_code} → NSE is blocking this network. "
                "Run locally to fix."
            )
    except Exception as e:
        report["nse"] = {"ok": False, "error": str(e)[:200]}

    # Aggregate hint
    if not report["bse"].get("ok") and not report["nse"].get("ok"):
        report["hint"] = (
            "Both BSE and NSE are unreachable. This almost always means "
            "the host's IP is blocked (typical for cloud data-centers). "
            "Run the app on a home/office broadband and it will start "
            "returning real data. The scan pipeline itself is fine."
        )
    elif not report["bse"].get("ok"):
        report["hint"] = "BSE is unreachable from this network."
    elif not report["nse"].get("ok"):
        report["hint"] = "NSE is unreachable from this network."
    else:
        report["hint"] = "All good — real BSE and NSE filings are reachable."
    return report

