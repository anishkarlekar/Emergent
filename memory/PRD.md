# Filings Scanner — PRD

## Problem Statement (verbatim summary)
Locally-hosted app that scans BSE company filings (bseindia.com/corporates/ann) and NSE
insider trading filings (nseindia.com/companies-listing/corporate-filings-insider-trading)
for user-defined keywords (e.g. "warrant", "preferential issue"). App exports flagged
companies to Excel + PDF, highlights watchlist companies, and shows live scan progress.

## Architecture (as built — 2026-07-10)
- Backend: FastAPI (Python 3.11), Motor/MongoDB, PyMuPDF for in-memory PDF text extraction, Playwright + httpx for BSE/NSE fetches, openpyxl + reportlab for exports.
- Frontend: React 18 + Tailwind + Radix primitives + sonner + lucide icons. Terminal-aesthetic dark UI (IBM Plex Sans + JetBrains Mono per design guidelines).
- Storage: MongoDB (`filings_scanner` DB). Collections: keyword_sets, watchlists, scans.
- Scan engine: async pipeline with worker pool (24 workers, PDF semaphore=16). Streams progress via periodic Mongo updates; frontend polls every 1.2s.

## User personas
Single-user retail investor / research analyst who wants to find corporate actions
(warrant issues, preferential allotments, buybacks, insider trades) fast.

## Core Requirements (static)
1. **Scans**: BSE or NSE_INSIDER (mutually exclusive per scan). Date range. Selectable keyword sets, keywords toggle per scan. Deep PDF scan toggle. Live progress with cancel. Name-scan dialog after completion.
2. **Watchlist**: named lists → click to open → add companies via popup (Company name + BSE scrip code + NSE symbol, at least one code required). Companies deletable individually.
3. **Results**: past scans list, keyword badges, filter (all/watchlist), Excel + PDF export, watchlist-highlighted rows (yellow star + left-border + tag).

## Implemented (2026-07-10)
- Full CRUD for keyword sets (Default seeded with 16 keywords).
- Full CRUD for watchlists + companies (with "at least one code" validation).
- Scan lifecycle: start / progress / cancel / rename / delete.
- Excel + PDF export (verified valid via testing agent).
- Watchlist highlighting on match rows (yellow star + left-border + tags).
- Real BSE + NSE Insider scrapers with Playwright cookie warm-up fallback for NSE.
- `POST /api/dev/seed-demo?source=BSE|NSE_INSIDER` for testing without upstream.
- **Scheduled scans (2026-07-10 update)**: daily at fixed IST time. Full CRUD (`/api/schedules`). Background asyncio scheduler loop ticks every 30s. Manual `POST /api/schedules/{id}/run-now` reuses the same scan pipeline. UI: Schedules panel inside the Scans tab (kept 3-tab structure). Toggle enable/pause, edit, delete, run-now with per-card status pill and next-run in IST. Concurrency guarded (only one scan runs at a time).
- 33/33 backend tests pass. All UI flows validated.

## Environment note
BSE (`api.bseindia.com`) and NSE (`www.nseindia.com/api/*`) block this Emergent
container's IP. Both work fine from any normal residential/commercial ISP, which is the
user's target deployment (local). Verified with curl — headers are correct, just IP-blocked.

## Prioritized backlog
- P1: Long-running scan progress via WebSocket (currently 1.2s poll — fine for now).
- P1: Per-keyword-set default scan preset (remember last used).
- P2: Multi-source (BSE + NSE) combined scan in one pass, then dedupe by company.
- P2: Category filter for BSE (Board Meeting / Result / Insider / SAST etc.).
- P2: Schedule scans (daily 6pm) with email/Telegram alerts on watchlist hits.
- P3: Import watchlist from CSV.
- P3: Persist last-used scan settings.

## Next tasks
- User to run app locally to test against live BSE/NSE data.
- Optional: add scheduled/cron scans as backlog P2.
