# FinancoLead — Run Locally

Complete step-by-step. Written for **Windows 10/11**. macOS / Linux notes at each step
where they differ. Estimated first-time setup: **10 minutes**.

---

## What you'll install (one-time, ~2 min)

1. **Python 3.11+** — https://www.python.org/downloads/  
   ⚠️ On Windows, tick **"Add Python to PATH"** on the first install screen.
2. **Node.js 20 LTS + Yarn** — https://nodejs.org/en/download → after installing, open a
   NEW terminal and run: `npm install -g yarn`
3. **MongoDB** — pick ONE of the two below (Docker is fastest):
   - Option A (recommended, fastest): **Docker Desktop** → https://www.docker.com/products/docker-desktop
   - Option B: **MongoDB Community 7** → https://www.mongodb.com/try/download/community (run it as a service after install)

**Verify** (open PowerShell / Terminal):
```
python --version   # 3.11.x
node --version     # v20.x
yarn --version     # 1.22.x or 4.x
```

---

## Step 1 · Get the code onto your machine

You have two ways to get the code — pick whichever you prefer:

### Option A · "Save to GitHub" from Emergent
1. In the Emergent chat, click the **"Save to GitHub"** button (top right of the chat input area).
2. Follow the prompts to push this repo to your GitHub account.
3. On your machine:
   ```
   git clone https://github.com/<your-username>/<repo-name>.git financolead
   cd financolead
   ```

### Option B · Download ZIP
1. In Emergent, use the download option in the chat input.
2. Unzip it to any folder, e.g. `C:\projects\financolead`.
3. `cd` into that folder.

---

## Step 2 · Start MongoDB

### With Docker (recommended):
```
docker run -d --name mongo -p 27017:27017 --restart unless-stopped mongo:7
```
That's it — Mongo now runs at `mongodb://localhost:27017` forever (auto-starts with Docker).

### Without Docker (native install):
- **Windows**: it auto-runs as a service after install. Verify by running `mongosh` — you should see a `test>` prompt.
- **macOS** (Homebrew): `brew services start mongodb-community`
- **Linux** (Ubuntu): `sudo systemctl start mongod`

---

## Step 3 · Backend setup (once)

Open **two terminals**. In the FIRST terminal:

```powershell
cd financolead\backend

python -m venv .venv

# Activate venv:
#   Windows PowerShell:
.venv\Scripts\Activate.ps1
#   Windows Command Prompt:
#   .venv\Scripts\activate.bat
#   macOS / Linux:
#   source .venv/bin/activate

pip install --upgrade pip
pip install -r requirements.txt
playwright install chromium
```

Create `backend\.env` with this content (a plain text file — use Notepad or VS Code):
```
MONGO_URL=mongodb://localhost:27017
DB_NAME=filings_scanner
```

That's the entire backend setup.

---

## Step 4 · Frontend setup (once)

In the **SECOND terminal**:

```powershell
cd financolead\frontend
yarn install
```

Create `frontend\.env` with this content:
```
REACT_APP_BACKEND_URL=http://localhost:8001
```

Done.

---

## Step 5 · Start the app (every time)

### Terminal 1 — backend
```powershell
cd financolead\backend
.venv\Scripts\Activate.ps1       # (macOS/Linux: source .venv/bin/activate)
uvicorn server:app --host 0.0.0.0 --port 8001 --reload
```
Wait until you see: `Application startup complete.`

### Terminal 2 — frontend
```powershell
cd financolead\frontend
yarn start
```
It will auto-open **http://localhost:3000** in your browser after ~15 seconds.

---

## Step 6 · First sign-in

1. On the landing page, click **"Sign in with Google"**.
2. Google page opens → pick your Google account → allow.
3. You're redirected back to the dashboard at `http://localhost:3000/dashboard`.
4. At the top of the Scans tab, you should see a **green banner** saying:
   > **Live BSE + NSE reachable — X filings today. Ready to scan.**
   
   That's the confirmation that real filings will flow.

If the banner is red instead, run the built-in diagnostics — see Troubleshooting below.

---

## Step 7 · Run your first real scan

1. Scans tab → dates default to the last 3 days. Keep or adjust.
2. Pick which keywords you want (click the chips — green = active). Default set has
   `warrant`, `preferential issue`, `preferential allotment`, `QIP`, `buyback`, etc.
3. Keep **"deep PDF scan" ON** for best recall.
4. Click **Start scan**.
5. Progress bar fills in real-time. Expect ~1-2 seconds per PDF on a decent broadband,
   so a full day of BSE filings (~1000+) takes **60-90 seconds** with deep-PDF.
6. When it finishes, name the scan and hit **Results tab** → download Excel/PDF.

---

## Step 8 · Watchlist + auto deep-dive

1. **Watchlist tab** → **new** → name it (e.g. "Warrant candidates").
2. Click into it → **add company** → fill Company name + BSE scrip code + NSE symbol
   (at least one code required). Repeat for each company you follow.
3. Now every future scan will:
   - Highlight matches from your watchlist with a magenta ★ + left-border in Results
   - **AUTOMATICALLY spawn a separate 3-month deep-dive scan for each highlighted
     company** with the same keyword configuration
   - Attach a **downloadable per-company PDF** at the top of the Results view

---

## Step 9 · Automated daily scans (optional)

1. Scans tab → scroll to **Schedules** (dark lavender panel) → **new schedule**.
2. Configure: name, source (BSE / NSE), IST time (e.g. `18:00`), look-back days,
   keywords. Save.
3. It fires daily at that IST time automatically. Click **"run now"** to trigger any
   schedule immediately.

---

## Troubleshooting

### The reachability banner is red (BSE / NSE blocked)

**Very rare from a normal Indian ISP.** If you see this locally:

1. Some corporate networks / VPNs / country VPNs block BSE-NSE. Turn off any VPN.
2. Try a mobile hotspot as a quick check — if it works there, your primary network is
   the issue.
3. Even from home broadband, if you use Cloudflare Warp or NextDNS, disable them
   temporarily.

### `MongoServerSelectionError` in the backend terminal
MongoDB isn't running. If using Docker: `docker start mongo`. Native install: start the
Mongo service.

### `EADDRINUSE :3000` or `:8001`
Something else is on that port. Kill it, or change the port:
- Backend: `uvicorn server:app --port 8002` + update `frontend\.env` to
  `REACT_APP_BACKEND_URL=http://localhost:8002`
- Frontend: `set PORT=3001 && yarn start` (Windows) or `PORT=3001 yarn start` (mac/linux)

### Sign-in gets stuck
Clear your browser cookies for `localhost` and `auth.emergentagent.com`. Try again.

### Scan gets stuck at "Fetching filings…" forever
- If you're on a slow line, BSE's list endpoint can take 30 seconds for the initial
  page. Give it up to 60s.
- If it truly hangs, cancel the scan (red button), open browser DevTools (F12) →
  Network tab → look for a red request. Share what you see.

### `playwright install chromium` fails
Behind a corporate proxy? Set `HTTPS_PROXY` env var, then re-run.

### I don't want to sign in with Google
Auth is required in this build. If you want a "single-user localhost, no auth" mode,
tell me and I'll add a `LOCAL_MODE=1` env var that skips auth entirely for local use.

---

## Fully offline dry-run (no BSE / NSE needed)

To make sure the pipeline is healthy without hitting the internet:
```powershell
cd financolead\backend
.venv\Scripts\Activate.ps1
python tests\live_fire_selftest.py
```
Expected output:
```
✅ ALL CHECKS PASSED — the pipeline works end-to-end.
```

## Uninstall

- Delete the project folder
- (Docker) `docker rm -f mongo` and `docker volume prune`
- (Native Mongo) uninstall via Windows "Add or remove programs" / `brew uninstall` / `apt remove`

---

## Quick command reference

| Task | Command |
|------|---------|
| Start backend | `uvicorn server:app --port 8001 --reload` |
| Start frontend | `yarn start` |
| Reset all data | `mongosh filings_scanner --eval "db.dropDatabase()"` |
| Check upstream | `curl http://localhost:8001/api/diagnostics/reachability` |
| Live-fire test | `python tests/live_fire_selftest.py` |
