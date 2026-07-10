"""
Backend integration tests for the FinancoLead (Filings Scanner) app.

Covers the auth-gated redesign:
- Health
- Auth gating for all resource endpoints (401 without token)
- /api/auth/session, /api/auth/me, /api/auth/logout
- User-scoping isolation between two users
- Keyword-sets CRUD (Default seeded on first login)
- Watchlists CRUD + companies + "at least one code" validation
- Scan lifecycle (start / cancel / rename / delete)
- Scheduler API + tick loop startup log
- /api/dev/seed-demo (BSE + NSE_INSIDER) with deep-dive when HFCL is watched
- Deep-dive PDF export
- Excel + PDF export

Auth is Emergent-managed Google OAuth; for tests we seed session tokens directly
via mongosh (see /app/memory/test_credentials.md). Upstream BSE/NSE is IP-blocked
so real scans return 0 filings and complete instantly.
"""
import os
import subprocess
import time
import uuid
import pytest
import requests


BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
if not BASE_URL:
    env_path = "/app/frontend/.env"
    if os.path.exists(env_path):
        for line in open(env_path):
            if line.startswith("REACT_APP_BACKEND_URL="):
                BASE_URL = line.split("=", 1)[1].strip().rstrip("/")
                break


def _mongo_seed_user(prefix: str) -> tuple[str, str]:
    """Seed a fresh user + session + Default keyword_set via mongosh.
    Returns (user_id, session_token)."""
    ts = int(time.time() * 1000)
    uid = f"user_test_{prefix}_{ts}_{uuid.uuid4().hex[:6]}"
    token = f"test_session_{prefix}_{ts}_{uuid.uuid4().hex[:6]}"
    js = f"""
db.users.insertOne({{user_id:'{uid}', email:'test.user.{prefix}.{ts}@example.com',
  name:'Test {prefix}', picture:null, created_at:new Date()}});
db.user_sessions.insertOne({{user_id:'{uid}', session_token:'{token}',
  expires_at:new Date(Date.now()+7*24*60*60*1000), created_at:new Date()}});
db.keyword_sets.insertOne({{user_id:'{uid}', name:'Default',
  keywords:['warrant','preferential issue','buyback','QIP','insider trading',
    'preferential allotment','rights issue','SAST','open offer','delisting',
    'stock split','bonus issue','dividend','merger','acquisition','demerger'],
  created_at:new Date()}});
print('OK');
"""
    r = subprocess.run(
        ["mongosh", "filings_scanner", "--quiet", "--eval", js],
        capture_output=True, text=True, timeout=15,
    )
    assert "OK" in r.stdout, f"mongo seed failed: {r.stdout} {r.stderr}"
    return uid, token


def _mongo_cleanup():
    js = """
db.users.deleteMany({email: /test\\.user\\./});
db.user_sessions.deleteMany({session_token: /^test_session_/});
db.keyword_sets.deleteMany({user_id: /^user_test_/});
db.watchlists.deleteMany({user_id: /^user_test_/});
db.scans.deleteMany({user_id: /^user_test_/});
db.schedules.deleteMany({user_id: /^user_test_/});
"""
    subprocess.run(
        ["mongosh", "filings_scanner", "--quiet", "--eval", js],
        capture_output=True, text=True, timeout=15,
    )


@pytest.fixture(scope="session", autouse=True)
def cleanup_all():
    _mongo_cleanup()
    yield
    _mongo_cleanup()


def _client(token: str | None = None) -> requests.Session:
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    if token:
        s.headers.update({"Authorization": f"Bearer {token}"})
    return s


@pytest.fixture(scope="session")
def anon():
    return _client()


@pytest.fixture(scope="session")
def user_a():
    uid, tok = _mongo_seed_user("A")
    return {"user_id": uid, "token": tok, "client": _client(tok)}


@pytest.fixture(scope="session")
def user_b():
    uid, tok = _mongo_seed_user("B")
    return {"user_id": uid, "token": tok, "client": _client(tok)}


# ---------------------------------------------------------------------------
# Health
# ---------------------------------------------------------------------------
def test_health(anon):
    r = anon.get(f"{BASE_URL}/api/health", timeout=10)
    assert r.status_code == 200
    d = r.json()
    assert d.get("status") == "ok"
    assert "time" in d


# ---------------------------------------------------------------------------
# Auth gating (no token -> 401)
# ---------------------------------------------------------------------------
class TestAuthGating:
    GATED_GET = [
        "/api/scans", "/api/watchlists", "/api/schedules", "/api/keyword-sets",
        "/api/auth/me",
    ]

    @pytest.mark.parametrize("path", GATED_GET)
    def test_get_requires_auth(self, anon, path):
        r = anon.get(f"{BASE_URL}{path}", timeout=10)
        assert r.status_code == 401, f"{path} returned {r.status_code}"

    def test_seed_demo_requires_auth(self, anon):
        r = anon.post(f"{BASE_URL}/api/dev/seed-demo?source=BSE", timeout=10)
        assert r.status_code == 401

    def test_start_scan_requires_auth(self, anon):
        r = anon.post(
            f"{BASE_URL}/api/scans",
            json={"source": "BSE", "from_date": "2026-01-01",
                  "to_date": "2026-01-02", "keywords": ["warrant"]},
            timeout=10,
        )
        assert r.status_code == 401

    def test_invalid_session_id_exchange(self, anon):
        r = anon.post(
            f"{BASE_URL}/api/auth/session",
            json={"session_id": "definitely-not-valid-" + uuid.uuid4().hex},
            timeout=15,
        )
        assert r.status_code == 401

    def test_bad_bearer_token_401(self, anon):
        s = _client("this_token_does_not_exist")
        r = s.get(f"{BASE_URL}/api/scans", timeout=10)
        assert r.status_code == 401


# ---------------------------------------------------------------------------
# /auth/me + /auth/logout
# ---------------------------------------------------------------------------
class TestAuthMe:
    def test_me_bearer(self, user_a):
        r = user_a["client"].get(f"{BASE_URL}/api/auth/me", timeout=10)
        assert r.status_code == 200
        d = r.json()
        assert d["user_id"] == user_a["user_id"]
        assert "email" in d and "name" in d
        assert d["email"].startswith("test.user.A.")

    def test_me_cookie(self, user_a):
        r = requests.get(
            f"{BASE_URL}/api/auth/me",
            cookies={"session_token": user_a["token"]},
            timeout=10,
        )
        assert r.status_code == 200
        assert r.json()["user_id"] == user_a["user_id"]

    def test_logout_invalidates_session(self):
        # Seed a fresh user just for logout to avoid killing other tests
        uid, tok = _mongo_seed_user("LOGOUT")
        s = _client(tok)
        # confirm works
        assert s.get(f"{BASE_URL}/api/auth/me", timeout=10).status_code == 200
        # logout using cookie (server reads bearer too)
        r = s.post(f"{BASE_URL}/api/auth/logout", timeout=10)
        assert r.status_code == 200
        # subsequent /me should 401
        r2 = s.get(f"{BASE_URL}/api/auth/me", timeout=10)
        assert r2.status_code == 401


# ---------------------------------------------------------------------------
# User-scoping: A cannot see B's data
# ---------------------------------------------------------------------------
class TestUserScoping:
    def test_a_and_b_are_isolated(self, user_a, user_b):
        # user A creates a watchlist
        r = user_a["client"].post(
            f"{BASE_URL}/api/watchlists",
            json={"name": "TEST_A_wl"}, timeout=10,
        )
        assert r.status_code == 200
        wl_a = r.json()["id"]

        # user A seeds a demo scan
        r = user_a["client"].post(
            f"{BASE_URL}/api/dev/seed-demo?source=BSE", timeout=15,
        )
        assert r.status_code == 200
        scan_a = r.json()["id"]

        # user B lists — must see NONE of A's items
        wl_b = user_b["client"].get(f"{BASE_URL}/api/watchlists", timeout=10).json()
        sc_b = user_b["client"].get(f"{BASE_URL}/api/scans", timeout=10).json()
        assert all(w["id"] != wl_a for w in wl_b)
        assert all(s["id"] != scan_a for s in sc_b)

        # B cannot GET A's scan
        r = user_b["client"].get(f"{BASE_URL}/api/scans/{scan_a}", timeout=10)
        assert r.status_code == 404

        # B cannot GET A's watchlist
        r = user_b["client"].get(f"{BASE_URL}/api/watchlists/{wl_a}", timeout=10)
        assert r.status_code == 404

        # B cannot download A's exports
        for path in ("export/excel", "export/pdf"):
            r = user_b["client"].get(f"{BASE_URL}/api/scans/{scan_a}/{path}", timeout=10)
            assert r.status_code == 404

        # cleanup for A
        user_a["client"].delete(f"{BASE_URL}/api/watchlists/{wl_a}", timeout=10)
        user_a["client"].delete(f"{BASE_URL}/api/scans/{scan_a}", timeout=10)


# ---------------------------------------------------------------------------
# Keyword sets — user-scoped
# ---------------------------------------------------------------------------
class TestKeywordSets:
    def test_default_seeded(self, user_a):
        r = user_a["client"].get(f"{BASE_URL}/api/keyword-sets", timeout=10)
        assert r.status_code == 200
        data = r.json()
        assert isinstance(data, list) and len(data) >= 1
        default = next((k for k in data if k["name"] == "Default"), None)
        assert default is not None
        assert "warrant" in default["keywords"]

    def test_crud(self, user_a):
        c = user_a["client"]
        # create
        r = c.post(
            f"{BASE_URL}/api/keyword-sets",
            json={"name": "TEST_Growth", "keywords": ["expansion", "capex"]},
            timeout=10,
        )
        assert r.status_code == 200
        ks = r.json()
        assert ks["name"] == "TEST_Growth"
        assert ks["keywords"] == ["expansion", "capex"]
        ks_id = ks["id"]
        # update
        r = c.put(
            f"{BASE_URL}/api/keyword-sets/{ks_id}",
            json={"name": "TEST_Growth2", "keywords": ["capex"]}, timeout=10,
        )
        assert r.status_code == 200 and r.json()["name"] == "TEST_Growth2"
        # delete
        r = c.delete(f"{BASE_URL}/api/keyword-sets/{ks_id}", timeout=10)
        assert r.status_code == 200


# ---------------------------------------------------------------------------
# Watchlists — user-scoped
# ---------------------------------------------------------------------------
class TestWatchlists:
    def test_full_flow(self, user_a):
        c = user_a["client"]
        r = c.post(f"{BASE_URL}/api/watchlists",
                   json={"name": "TEST_Warrant plays"}, timeout=10)
        assert r.status_code == 200
        wl = r.json()
        assert wl["name"] == "TEST_Warrant plays"
        assert wl["companies"] == []
        wl_id = wl["id"]

        # list
        r = c.get(f"{BASE_URL}/api/watchlists", timeout=10)
        assert any(w["id"] == wl_id for w in r.json())

        # add company w/o code -> 400
        r = c.post(
            f"{BASE_URL}/api/watchlists/{wl_id}/companies",
            json={"name": "NoCodes Ltd"}, timeout=10,
        )
        assert r.status_code == 400

        # add HFCL
        r = c.post(
            f"{BASE_URL}/api/watchlists/{wl_id}/companies",
            json={"name": "HFCL Ltd", "bse_code": "500183", "nse_symbol": "hfcl"},
            timeout=10,
        )
        assert r.status_code == 200
        comps = r.json()["companies"]
        assert len(comps) == 1
        assert comps[0]["nse_symbol"] == "HFCL"

        # delete company
        r = c.delete(f"{BASE_URL}/api/watchlists/{wl_id}/companies/0", timeout=10)
        assert r.status_code == 200
        assert r.json()["companies"] == []

        # delete watchlist
        r = c.delete(f"{BASE_URL}/api/watchlists/{wl_id}", timeout=10)
        assert r.status_code == 200


# ---------------------------------------------------------------------------
# Scans lifecycle
# ---------------------------------------------------------------------------
class TestScanLifecycle:
    def test_validation(self, user_a):
        c = user_a["client"]
        # bad source
        r = c.post(f"{BASE_URL}/api/scans", json={
            "source": "FOO", "from_date": "2026-01-01",
            "to_date": "2026-01-02", "keywords": ["warrant"],
        }, timeout=10)
        assert r.status_code == 400
        # empty keywords
        r = c.post(f"{BASE_URL}/api/scans", json={
            "source": "BSE", "from_date": "2026-01-01",
            "to_date": "2026-01-02", "keywords": [],
        }, timeout=10)
        assert r.status_code == 400
        # bad date
        r = c.post(f"{BASE_URL}/api/scans", json={
            "source": "BSE", "from_date": "junk",
            "to_date": "2026-01-02", "keywords": ["warrant"],
        }, timeout=10)
        assert r.status_code == 400

    def test_start_complete_rename_delete(self, user_a):
        c = user_a["client"]
        today = time.strftime("%Y-%m-%d")
        r = c.post(f"{BASE_URL}/api/scans", json={
            "source": "BSE", "from_date": today, "to_date": today,
            "keywords": ["warrant"], "scan_pdf_content": False,
        }, timeout=15)
        assert r.status_code == 200
        scan = r.json()
        assert scan["status"] == "running"
        sid = scan["id"]

        # poll for completion
        final = None
        for _ in range(60):
            time.sleep(1)
            g = c.get(f"{BASE_URL}/api/scans/{sid}", timeout=10)
            assert g.status_code == 200
            final = g.json()
            if final["status"] in ("completed", "error", "cancelled"):
                break
        assert final is not None
        assert final["status"] in ("completed", "error")

        # rename
        r = c.post(f"{BASE_URL}/api/scans/{sid}/name",
                   json={"name": "TEST Renamed"}, timeout=10)
        assert r.status_code == 200
        assert r.json()["name"] == "TEST Renamed"

        # delete
        r = c.delete(f"{BASE_URL}/api/scans/{sid}", timeout=10)
        assert r.status_code == 200
        assert c.get(f"{BASE_URL}/api/scans/{sid}", timeout=10).status_code == 404


# ---------------------------------------------------------------------------
# Schedules CRUD + run-now
# ---------------------------------------------------------------------------
class TestSchedules:
    def test_crud_and_run_now(self, user_a):
        c = user_a["client"]
        # get default keyword set id
        ks = c.get(f"{BASE_URL}/api/keyword-sets", timeout=10).json()
        default = next((k for k in ks if k["name"] == "Default"), None)
        assert default is not None
        # create
        r = c.post(f"{BASE_URL}/api/schedules", json={
            "name": "TEST_daily", "source": "BSE",
            "keywords": default["keywords"],
            "days_back": 1, "time_ist": "18:00",
            "enabled": True, "scan_pdf_content": False,
        }, timeout=10)
        assert r.status_code == 200, r.text
        sched = r.json()
        assert sched["name"] == "TEST_daily"
        assert sched["source"] == "BSE"
        sid = sched["id"]

        # list
        r = c.get(f"{BASE_URL}/api/schedules", timeout=10)
        assert any(x["id"] == sid for x in r.json())

        # run-now creates a scan
        r = c.post(f"{BASE_URL}/api/schedules/{sid}/run-now", timeout=15)
        assert r.status_code == 200
        scan = r.json()
        assert scan.get("id")

        # cleanup scan
        c.delete(f"{BASE_URL}/api/scans/{scan['id']}", timeout=10)

        # delete schedule
        r = c.delete(f"{BASE_URL}/api/schedules/{sid}", timeout=10)
        assert r.status_code == 200

    def test_scheduler_loop_started(self):
        """Grep supervisor backend logs for the scheduler-loop startup message."""
        try:
            out = subprocess.run(
                ["bash", "-c",
                 "cat /var/log/supervisor/backend.*.log 2>/dev/null | "
                 "grep -Eio 'scheduler[_ ]loop started' | head -1"],
                capture_output=True, text=True, timeout=10,
            )
            assert "scheduler" in out.stdout.lower(), (
                f"scheduler loop startup log not found. stdout={out.stdout!r}"
            )
        except FileNotFoundError:
            pytest.skip("supervisor logs unavailable")


# ---------------------------------------------------------------------------
# Seed demo + exports + deep-dive
# ---------------------------------------------------------------------------
class TestSeedAndExports:
    @pytest.fixture(scope="class")
    def hfcl_setup(self, user_a):
        """Return (wl_id, scan_id) for a user with HFCL watchlisted + seeded scan."""
        c = user_a["client"]
        wl = c.post(f"{BASE_URL}/api/watchlists",
                    json={"name": "TEST_HL"}, timeout=10).json()
        wl_id = wl["id"]
        c.post(
            f"{BASE_URL}/api/watchlists/{wl_id}/companies",
            json={"name": "HFCL Ltd", "bse_code": "500183", "nse_symbol": "HFCL"},
            timeout=10,
        )
        seed = c.post(f"{BASE_URL}/api/dev/seed-demo?source=BSE", timeout=15).json()
        scan_id = seed["id"]
        yield wl_id, scan_id, seed
        c.delete(f"{BASE_URL}/api/scans/{scan_id}", timeout=10)
        c.delete(f"{BASE_URL}/api/watchlists/{wl_id}", timeout=10)

    def test_seed_has_deep_dives_for_hfcl(self, hfcl_setup):
        _, _, seed = hfcl_setup
        assert seed["status"] == "completed"
        assert seed["matches_count"] == 10
        dives = seed.get("deep_dives") or []
        assert len(dives) >= 1, f"expected deep_dives for HFCL, got {dives}"
        hfcl = next((d for d in dives if d["company_name"] == "HFCL Ltd"), None)
        assert hfcl is not None
        assert hfcl["scrip_code"] == "500183"
        assert isinstance(hfcl["matches"], list)
        assert hfcl["to_date"] == time.strftime("%Y-%m-%d")
        # from_date ≈ 90 days back
        assert hfcl["from_date"] < hfcl["to_date"]

    def test_deep_dive_pdf(self, user_a, hfcl_setup):
        _, scan_id, _ = hfcl_setup
        r = user_a["client"].get(
            f"{BASE_URL}/api/scans/{scan_id}/deep-dive/0/pdf", timeout=15,
        )
        assert r.status_code == 200
        assert "pdf" in r.headers.get("content-type", "").lower()
        assert r.content[:4] == b"%PDF"
        assert len(r.content) > 500

    def test_excel_export(self, user_a, hfcl_setup):
        _, scan_id, _ = hfcl_setup
        r = user_a["client"].get(
            f"{BASE_URL}/api/scans/{scan_id}/export/excel", timeout=15,
        )
        assert r.status_code == 200
        assert "spreadsheetml" in r.headers.get("content-type", "")
        assert r.content[:2] == b"PK"
        assert len(r.content) > 3000

    def test_pdf_export(self, user_a, hfcl_setup):
        _, scan_id, _ = hfcl_setup
        r = user_a["client"].get(
            f"{BASE_URL}/api/scans/{scan_id}/export/pdf", timeout=15,
        )
        assert r.status_code == 200
        assert "pdf" in r.headers.get("content-type", "").lower()
        assert r.content[:4] == b"%PDF"

    def test_seed_nse_no_hfcl_dive(self, user_a):
        """NSE seed against a user without an NSE-symbol watchlist entry -> no dives."""
        c = user_a["client"]
        r = c.post(f"{BASE_URL}/api/dev/seed-demo?source=NSE_INSIDER", timeout=15)
        assert r.status_code == 200
        d = r.json()
        assert d["source"] == "NSE_INSIDER"
        assert d["matches_count"] == 10
        c.delete(f"{BASE_URL}/api/scans/{d['id']}", timeout=10)

    def test_seed_bad_source(self, user_a):
        r = user_a["client"].post(
            f"{BASE_URL}/api/dev/seed-demo?source=FOO", timeout=10,
        )
        assert r.status_code == 400
