# Filings Scanner — Run Locally

Complete guide to run the app on your own machine (Windows / macOS / Linux) where
BSE and NSE are actually reachable. **Estimated setup time: 5 minutes.**

## Prerequisites
1. **Python 3.11+** — https://www.python.org/downloads/
2. **Node.js 18+ and Yarn** — https://nodejs.org/ then `npm i -g yarn`
3. **MongoDB Community** — https://www.mongodb.com/try/download/community
   (or the free Docker one-liner: `docker run -d --name mongo -p 27017:27017 mongo:7`)

## First-time setup

```bash
# 1. Clone / copy the project
cd path/to/filings-scanner

# 2. Backend deps
cd backend
python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate
pip install -r requirements.txt
playwright install chromium

# 3. Backend .env (edit if your Mongo is elsewhere)
cat > .env <<EOF
MONGO_URL=mongodb://localhost:27017
DB_NAME=filings_scanner
CORS_ORIGINS=*
EOF

# 4. Frontend deps
cd ../frontend
yarn install

# 5. Frontend .env — points to your local backend
cat > .env <<EOF
REACT_APP_BACKEND_URL=http://localhost:8001
EOF
```

## Every-time start (two terminals)

```bash
# Terminal 1 — backend
cd backend && source .venv/bin/activate
uvicorn server:app --host 0.0.0.0 --port 8001 --reload

# Terminal 2 — frontend
cd frontend && yarn start
```

Open **http://localhost:3000** in your browser.

## First scan

1. Go to **Scans**. Pick `BSE Company Filings` (default).
2. Set From date = yesterday, To date = today.
3. Un-toggle keywords you don't want; keep e.g. `warrant`, `preferential issue`,
   `preferential allotment`. Leave "deep PDF scan" ON for best recall.
4. Click **Start scan**. You should see filings streaming in the progress bar.
5. When done, name it and hit **Results** to see the flagged companies. Excel +
   PDF export from the top-right of the Results detail card.

## Watchlist

1. **Watchlist** tab → **new** → give it a name (e.g. "Warrant plays").
2. Click into the watchlist → **add company** → fill name + at least one code
   (BSE scrip code or NSE symbol; ideally both).
3. Companies from your watchlists that appear in any future scan will get a
   **★ yellow left-border row** in Results.

## Scheduled scans

1. Scans tab → scroll to **Schedules** → **new schedule**.
2. Pick source, IST time (e.g. `18:00` after Indian market close), look-back
   days, keywords, and any watchlists to highlight.
3. Save. The scheduler fires it daily at that IST time automatically.
4. To run immediately (any time), click **run now** on the card.

## Troubleshooting

| Symptom | Fix |
|---------|-----|
| `MongoDB connection refused` | Start MongoDB or spin up the Docker one-liner above. |
| `EADDRINUSE :3000` or `:8001` | Kill whatever else is on those ports, or change them in `.env` + `--port`. |
| BSE returns 0 filings on a valid date | Try adding a `Referer` and a real Chrome UA if you're behind a corporate proxy. |
| NSE 403 | The Playwright warm-up should handle this. Ensure `playwright install chromium` was run in the backend venv. |
| Slow PDF scan | Un-toggle "deep PDF scan" for headline-only fast mode. |

## Test the pipeline without real data

If your ISP ever has issues reaching BSE/NSE, you can verify the pipeline runs by
either:

```bash
# Seed a demo scan
curl -X POST "http://localhost:8001/api/dev/seed-demo?source=BSE"
```

or by running the live-fire self-test (uses monkey-patched BSE responses):

```bash
cd backend && source .venv/bin/activate
python tests/live_fire_selftest.py
```

You should see:
```
✅ ALL CHECKS PASSED — the pipeline works end-to-end.
```

## Notes

- The app is single-user and local-first. All data is in your local MongoDB.
- No API keys required.
- `EMAIL / SMTP integration` is deliberately not wired yet — will be added later.
