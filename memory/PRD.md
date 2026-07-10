# FinancoLead — Corporate Filings Intelligence

## Problem Statement (verbatim summary)
Locally-hosted app that scans BSE company filings (bseindia.com/corporates/ann) and NSE
insider trading filings (nseindia.com/companies-listing/corporate-filings-insider-trading)
for user-defined keywords (e.g. "warrant", "preferential issue"). App exports flagged
companies to Excel + PDF, highlights watchlist companies, shows live scan progress,
supports daily scheduled scans with Run-Now, and — post 2026-07-10 redesign — is protected
by Google Sign-In and automatically runs a **3-month per-company deep-dive** for every
watchlist-flagged company after each scan.

## Design (2026-07-10 overhaul)
- **Palette**: white background, light green cards & buttons (black text), olive input
  fields with white text, dark lavender Schedules panel with magenta schedule cards
  (black text), magenta star + left-border for watchlist-flagged rows, pastel green
  "Run Now" and "Sign In" buttons, soft pink for danger accents. Two people shaking
  hands (crop) as a faint hero background on the landing page.
- **Title**: **FinancoLead** (Cormorant Garamond, bold, UPPERCASE, olive) + tagline
  "We Value Your Time and Money".

## Architecture
- **Backend**: FastAPI (Python 3.11) + Motor/MongoDB + PyMuPDF (in-memory PDF) +
  Playwright (NSE cookie warm-up) + openpyxl + reportlab. Emergent-managed Google auth
  (`/api/auth/session`, `/api/auth/me`, `/api/auth/logout`) with httpOnly session cookie
  + Bearer fallback.
- **Frontend**: React 18 + React Router + Tailwind + Radix + sonner + lucide.
- **All data is per-user**: keyword_sets / watchlists / scans / schedules carry
  `user_id`. Cross-user access → 404.
- **Scheduler**: asyncio loop, ticks every 30s, guarded against double-fire.
- **Deep-dive**: after any completed scan, for each watchlist-hit company we spawn a
  90-day per-company follow-up scan using the SAME keyword set, then attach the result
  as `deep_dives[]` on the parent scan. Downloadable via
  `GET /api/scans/{id}/deep-dive/{idx}/pdf`.

## User personas
Single-user retail investor / research analyst — private local install, secure via
Google account.

## Implemented (all as of 2026-07-10)
- Landing page (`/`) → Sign in with Google → `/auth-callback` (fragment) → `/dashboard`.
- Protected 3-tab dashboard (Scans, Watchlist, Results) with FinancoLead branding.
- Full CRUD for keyword sets (Default seeded on first-login OR lazy on first read).
- Full CRUD for watchlists + companies (with "at least one code" validation).
- Scan lifecycle: start / progress / cancel / rename / delete.
- Excel + PDF export (validated).
- Watchlist highlighting on match rows (magenta ★ + left-border + tags).
- Scheduled scans (daily IST time) + Run-Now button.
- **3-month per-company watchlist deep-dive** with dedicated PDF export per company.
- Full auth stack via Emergent Google OAuth.
- 27/27 backend tests + all UI flows pass (iteration_3).

## Environment note
BSE (`api.bseindia.com`) and NSE (`nseindia.com/api/*`) hard-block this Emergent cloud
container's IP. On any regular Indian ISP both APIs work normally. Code path is
verified end-to-end with the live-fire self-test (`backend/tests/live_fire_selftest.py`).

## Backlog
- P1: TTL index on user_sessions (already prune-on-insert). Add `db.user_sessions.create_index("expires_at", expireAfterSeconds=0)` migration.
- P2: Split server.py (1099 lines) into `routes/{auth,scans,watchlists,schedules}.py`.
- P2: Email delivery of scheduled scan output (deferred by user).
- P2: "Only new hits since last run" filter for schedules.
- P3: CSV import of watchlists.
