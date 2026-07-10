"""NSE insider trading (corporates-pit) listing."""
from __future__ import annotations

import asyncio
import logging
from datetime import date, datetime
from typing import AsyncIterator, Dict

import httpx

from .http_client import get_nse_session

log = logging.getLogger("scanner.nse")

NSE_INSIDER_API = "https://www.nseindia.com/api/corporates-pit"


def _fmt(d: date | str) -> str:
    if isinstance(d, str):
        d = datetime.fromisoformat(d).date()
    return d.strftime("%d-%m-%Y")


async def iter_filings(from_date: date | str, to_date: date | str) -> AsyncIterator[Dict]:
    session = get_nse_session()
    params = {
        "index": "equities",
        "from_date": _fmt(from_date),
        "to_date": _fmt(to_date),
    }
    for attempt in range(3):
        try:
            r = await session.get(NSE_INSIDER_API, params=params)
            if r.status_code != 200:
                log.warning("NSE insider status %d (attempt %d)", r.status_code, attempt + 1)
                await asyncio.sleep(1.0 * (attempt + 1))
                continue
            try:
                data = r.json()
            except Exception:
                log.warning("NSE returned non-json (attempt %d)", attempt + 1)
                await asyncio.sleep(1.0 * (attempt + 1))
                continue
            rows = data.get("data") or []
            for row in rows:
                yield row
            return
        except Exception as e:
            log.warning("NSE fetch failed (attempt %d): %s", attempt + 1, e)
            await asyncio.sleep(1.5 * (attempt + 1))
    return


def normalize(row: Dict) -> Dict:
    """Normalize NSE insider row."""
    attach = row.get("attchmntFile") or ""
    if attach and not attach.startswith("http"):
        attach = f"https://www.nseindia.com{attach}" if attach.startswith("/") else attach
    return {
        "company_name": (row.get("company") or row.get("acqName") or "").strip(),
        "scrip_code": None,
        "nse_symbol": (row.get("symbol") or "").strip(),
        "headline": (
            f"{row.get('acqName','')} — {row.get('acqMode','')} "
            f"{row.get('secType','')} qty {row.get('secAcq','')}"
        ).strip(" —"),
        "filing_date": (row.get("date") or row.get("timestamp") or "").strip(),
        "pdf_url": attach or None,
        "source": "NSE_INSIDER",
        "extra_text": " | ".join(
            str(v) for v in [
                row.get("acqName", ""),
                row.get("acqMode", ""),
                row.get("secType", ""),
                row.get("tdpTransactionType", ""),
                row.get("remarks", ""),
                row.get("personCategory", ""),
            ] if v
        ),
    }
