"""Shared HTTP client helpers with retries and NSE cookie warm-up."""
from __future__ import annotations

import asyncio
import logging
from typing import Optional

import httpx

log = logging.getLogger("scanner.http")


BSE_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
    "Origin": "https://www.bseindia.com",
    "Referer": "https://www.bseindia.com/",
    "Sec-Fetch-Site": "same-site",
    "Sec-Fetch-Mode": "cors",
    "Sec-Fetch-Dest": "empty",
}

NSE_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36"
    ),
    "Accept": "*/*",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": "https://www.nseindia.com/companies-listing/corporate-filings-insider-trading",
    "X-Requested-With": "XMLHttpRequest",
    "Sec-Fetch-Site": "same-origin",
    "Sec-Fetch-Mode": "cors",
    "Sec-Fetch-Dest": "empty",
}


class NseSession:
    """Maintains warm NSE cookies. Uses Playwright as fallback if httpx fails."""

    def __init__(self) -> None:
        self._client: Optional[httpx.AsyncClient] = None
        self._warm = False
        self._lock = asyncio.Lock()

    async def client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(
                headers=NSE_HEADERS,
                timeout=httpx.Timeout(30.0, connect=15.0),
                follow_redirects=True,
                http2=False,
            )
        return self._client

    async def warm_up(self, force: bool = False) -> None:
        async with self._lock:
            if self._warm and not force:
                return
            client = await self.client()
            # Try httpx-only warm-up first
            try:
                await client.get("https://www.nseindia.com/", timeout=20)
                await asyncio.sleep(0.4)
                await client.get(
                    "https://www.nseindia.com/companies-listing/corporate-filings-insider-trading",
                    timeout=20,
                )
                await asyncio.sleep(0.4)
                # Prime the api cookie
                await client.get(
                    "https://www.nseindia.com/api/marketStatus", timeout=20
                )
                self._warm = True
                log.info("NSE session warmed via httpx")
                return
            except Exception as e:
                log.warning("httpx warm-up failed: %s; falling back to Playwright", e)

            # Playwright fallback to fetch cookies
            try:
                from playwright.async_api import async_playwright

                async with async_playwright() as p:
                    browser = await p.chromium.launch(headless=True)
                    ctx = await browser.new_context(user_agent=NSE_HEADERS["User-Agent"])
                    page = await ctx.new_page()
                    await page.goto("https://www.nseindia.com/", timeout=30000)
                    await page.wait_for_timeout(1500)
                    await page.goto(
                        "https://www.nseindia.com/companies-listing/corporate-filings-insider-trading",
                        timeout=30000,
                    )
                    await page.wait_for_timeout(1500)
                    cookies = await ctx.cookies()
                    await browser.close()

                jar = httpx.Cookies()
                for c in cookies:
                    jar.set(c["name"], c["value"], domain=c.get("domain") or "www.nseindia.com")
                client.cookies = jar
                self._warm = True
                log.info("NSE session warmed via Playwright (%d cookies)", len(cookies))
            except Exception as e:
                log.error("Playwright warm-up also failed: %s", e)
                self._warm = False
                raise

    async def get(self, url: str, **kw) -> httpx.Response:
        client = await self.client()
        if not self._warm:
            await self.warm_up()
        try:
            r = await client.get(url, **kw)
            if r.status_code in (401, 403) or "unusual" in r.text.lower()[:200]:
                await self.warm_up(force=True)
                r = await client.get(url, **kw)
            return r
        except httpx.RequestError:
            await self.warm_up(force=True)
            return await client.get(url, **kw)

    async def close(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None


_nse = NseSession()


def get_nse_session() -> NseSession:
    return _nse


_bse_client: Optional[httpx.AsyncClient] = None


def get_bse_client() -> httpx.AsyncClient:
    global _bse_client
    if _bse_client is None:
        _bse_client = httpx.AsyncClient(
            headers=BSE_HEADERS,
            timeout=httpx.Timeout(30.0, connect=15.0),
            follow_redirects=True,
        )
    return _bse_client


async def close_all() -> None:
    global _bse_client
    if _bse_client is not None:
        await _bse_client.aclose()
        _bse_client = None
    await _nse.close()
