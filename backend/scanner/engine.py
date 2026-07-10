"""Core scan engine: fetch listings, match keywords, stream progress."""
from __future__ import annotations

import asyncio
import logging
import re
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional

from . import bse as bse_mod
from . import nse as nse_mod
from .bse import fetch_pdf_text
from .http_client import get_bse_client

log = logging.getLogger("scanner.engine")


@dataclass
class ScanContext:
    scan_id: str
    source: str  # "BSE" or "NSE_INSIDER"
    from_date: str
    to_date: str
    keywords: List[str]
    scan_pdf_content: bool = True
    watchlist_map: Dict[str, List[str]] = field(default_factory=dict)
    # key: uppercased "BSE:<scrip>" or "NSE:<symbol>", value: list of watchlist names
    cancelled: asyncio.Event = field(default_factory=asyncio.Event)
    progress_cb: Optional[Callable] = None
    match_cb: Optional[Callable] = None


def _compile_patterns(keywords: List[str]) -> List[tuple[str, re.Pattern]]:
    pats = []
    for kw in keywords:
        kw = kw.strip()
        if not kw:
            continue
        # word-boundary insensitive; escape special
        pattern = re.compile(r"\b" + re.escape(kw) + r"\b", re.IGNORECASE)
        pats.append((kw, pattern))
    return pats


def _extract_snippet(text: str, pattern: re.Pattern, span: int = 120) -> str:
    m = pattern.search(text)
    if not m:
        return ""
    a = max(0, m.start() - span)
    b = min(len(text), m.end() + span)
    s = text[a:b].replace("\n", " ").strip()
    return ("… " if a > 0 else "") + s + (" …" if b < len(text) else "")


def _match_all(text: str, patterns) -> tuple[list[str], str]:
    hits = []
    best_snippet = ""
    for kw, pat in patterns:
        if pat.search(text):
            hits.append(kw)
            if not best_snippet:
                best_snippet = _extract_snippet(text, pat)
    return hits, best_snippet


def _watchlist_hit(ctx: ScanContext, scrip: Optional[str], symbol: Optional[str]) -> List[str]:
    hits: List[str] = []
    if scrip:
        hits.extend(ctx.watchlist_map.get(f"BSE:{scrip.upper()}", []))
    if symbol:
        hits.extend(ctx.watchlist_map.get(f"NSE:{symbol.upper()}", []))
    # dedupe
    return sorted(set(hits))


async def _process_one(ctx: ScanContext, raw: dict, patterns, pdf_sem: asyncio.Semaphore) -> Optional[dict]:
    if ctx.source == "BSE":
        norm = bse_mod.normalize(raw)
    else:
        norm = nse_mod.normalize(raw)

    # First scan headline + extra text (fast path)
    combined_meta = f"{norm['headline']} {norm.get('extra_text','')}"
    hits, snippet = _match_all(combined_meta, patterns)

    # If no hit in meta and PDF scan enabled, fetch PDF
    if not hits and ctx.scan_pdf_content and norm.get("pdf_url"):
        async with pdf_sem:
            if ctx.cancelled.is_set():
                return None
            text = await fetch_pdf_text(norm["pdf_url"], get_bse_client())
        if text:
            hits, snippet = _match_all(text, patterns)

    if not hits:
        return None

    wl_names = _watchlist_hit(ctx, norm.get("scrip_code"), norm.get("nse_symbol"))
    return {
        "company_name": norm["company_name"],
        "scrip_code": norm.get("scrip_code"),
        "nse_symbol": norm.get("nse_symbol"),
        "headline": norm["headline"],
        "filing_date": norm.get("filing_date"),
        "pdf_url": norm.get("pdf_url"),
        "matched_keywords": hits,
        "snippet": snippet,
        "source": ctx.source,
        "in_watchlist": bool(wl_names),
        "watchlist_names": wl_names,
    }


async def run_scan(ctx: ScanContext) -> List[dict]:
    """Run the scan; call progress_cb/match_cb along the way; return list of matches."""
    patterns = _compile_patterns(ctx.keywords)
    if not patterns:
        return []

    # Collect listings
    filings: list[dict] = []
    if ctx.source == "BSE":
        async for row in bse_mod.iter_filings(ctx.from_date, ctx.to_date):
            filings.append(row)
            if ctx.cancelled.is_set():
                break
    else:
        async for row in nse_mod.iter_filings(ctx.from_date, ctx.to_date):
            filings.append(row)
            if ctx.cancelled.is_set():
                break

    total = len(filings)
    if ctx.progress_cb:
        await ctx.progress_cb(total=total, processed=0, matches=0,
                              activity=f"Fetched {total} filings; scanning…")

    matches: list[dict] = []
    pdf_sem = asyncio.Semaphore(16)  # cap parallel PDF fetches
    processed = 0
    workers = 24

    async def worker(chunk):
        nonlocal processed, matches
        for raw in chunk:
            if ctx.cancelled.is_set():
                return
            try:
                m = await _process_one(ctx, raw, patterns, pdf_sem)
            except Exception as e:
                log.debug("process error: %s", e)
                m = None
            processed += 1
            if m:
                matches.append(m)
                if ctx.match_cb:
                    await ctx.match_cb(m)
            if processed % 5 == 0 or processed == total:
                if ctx.progress_cb:
                    await ctx.progress_cb(
                        total=total,
                        processed=processed,
                        matches=len(matches),
                        activity=f"Processed {processed}/{total} · {len(matches)} matches",
                    )

    # split into worker chunks
    chunks: list[list[dict]] = [[] for _ in range(workers)]
    for i, f in enumerate(filings):
        chunks[i % workers].append(f)

    await asyncio.gather(*[worker(c) for c in chunks])

    if ctx.progress_cb:
        await ctx.progress_cb(
            total=total,
            processed=processed,
            matches=len(matches),
            activity="Done" if not ctx.cancelled.is_set() else "Cancelled",
        )
    return matches
