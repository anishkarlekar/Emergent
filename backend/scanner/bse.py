"""BSE announcements listing + PDF text extraction."""
from __future__ import annotations

import asyncio
import io
import logging
from datetime import date, datetime, timedelta
from typing import AsyncIterator, Dict, List, Optional

import fitz  # PyMuPDF
import httpx

from .http_client import BSE_HEADERS, get_bse_client

log = logging.getLogger("scanner.bse")

BSE_ANN_API = "https://api.bseindia.com/BseIndiaAPI/api/AnnGetData/w"
BSE_PDF_BASE = "https://www.bseindia.com/xml-data/corpfiling/AttachLive/"


def _fmt_date(d: date | str) -> str:
    """Convert a YYYY-MM-DD str or date into BSE's YYYYMMDD."""
    if isinstance(d, str):
        d = datetime.fromisoformat(d).date()
    return d.strftime("%Y%m%d")


async def fetch_page(
    client: httpx.AsyncClient,
    pageno: int,
    from_date: date | str,
    to_date: date | str,
    category: str = "-1",
) -> dict:
    params = {
        "pageno": pageno,
        "strCat": category,
        "strPrevDate": _fmt_date(from_date),
        "strScrip": "",
        "strSearch": "P",
        "strToDate": _fmt_date(to_date),
        "strType": "C",
        "subcategory": "-1",
    }
    for attempt in range(3):
        try:
            r = await client.get(BSE_ANN_API, params=params)
            if r.status_code == 200:
                try:
                    data = r.json()
                except Exception:
                    data = None
                if isinstance(data, dict):
                    return data
                # BSE sometimes returns bare string like "No Record Found!"
                return {"Table": [], "Table1": [{"ROWCNT": 0}]}
            log.warning("BSE page %d status %d", pageno, r.status_code)
        except Exception as e:
            log.warning("BSE page %d error: %s", pageno, e)
        await asyncio.sleep(1.0 * (attempt + 1))
    return {"Table": [], "Table1": [{"ROWCNT": 0}]}


async def iter_filings(
    from_date: date | str, to_date: date | str, category: str = "-1"
) -> AsyncIterator[Dict]:
    """Yield each filing dict from BSE across all pages."""
    client = get_bse_client()
    first = await fetch_page(client, 1, from_date, to_date, category)
    rows = first.get("Table") or []
    for row in rows:
        yield row
    total = 0
    if first.get("Table1"):
        total = int(first["Table1"][0].get("ROWCNT", 0) or 0)
    page_size = 50
    if total <= page_size:
        return
    pages = (total + page_size - 1) // page_size
    for page in range(2, pages + 1):
        data = await fetch_page(client, page, from_date, to_date, category)
        for row in data.get("Table") or []:
            yield row


def normalize(row: Dict) -> Dict:
    """Normalize BSE row into scanner shape."""
    attach = (row.get("ATTACHMENTNAME") or "").strip()
    pdf_url = f"{BSE_PDF_BASE}{attach}" if attach else None
    return {
        "company_name": (row.get("SLONGNAME") or row.get("SHORTNAME") or "").strip(),
        "scrip_code": str(row.get("SCRIP_CD") or "").strip(),
        "nse_symbol": None,
        "headline": (
            row.get("HEADLINE")
            or row.get("NEWSSUB")
            or row.get("MORE")
            or ""
        ).strip(),
        "filing_date": (row.get("NEWS_DT") or row.get("DT_TM") or "").strip(),
        "pdf_url": pdf_url,
        "source": "BSE",
        "extra_text": " | ".join(
            filter(
                None,
                [
                    row.get("NEWSSUB", ""),
                    row.get("MORE", ""),
                    row.get("CATEGORYNAME", ""),
                ],
            )
        ),
    }


async def fetch_pdf_text(url: str, client: httpx.AsyncClient, max_bytes: int = 8_000_000) -> str:
    """Stream PDF into memory and extract text. Never saves to disk."""
    try:
        r = await client.get(url, timeout=httpx.Timeout(45.0, connect=15.0))
        if r.status_code != 200:
            return ""
        data = r.content[:max_bytes]
        if not data or not data[:4].startswith(b"%PDF"):
            return ""
        with fitz.open(stream=data, filetype="pdf") as doc:
            texts = []
            # Only first ~20 pages to keep performance strong
            for i, page in enumerate(doc):
                if i >= 20:
                    break
                texts.append(page.get_text("text"))
            return "\n".join(texts)
    except Exception as e:
        log.debug("PDF fetch/parse failed for %s: %s", url, e)
        return ""
