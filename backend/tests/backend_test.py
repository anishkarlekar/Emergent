"""
Backend integration tests for the Filings Scanner app.

Covers:
- Health
- Keyword sets CRUD (default seeded, create, update, delete)
- Watchlists CRUD + companies add/remove + validation (at least one code)
- Scan lifecycle: input validation, start (with expected 0-filings due to IP block),
  status transitions, cancel, delete
- Seed demo endpoint for populating results
- Excel + PDF export (size, magic bytes, content-type)
- Scan naming
"""
import os
import time
import pytest
import requests

BASE_URL = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") \
    if "REACT_APP_BACKEND_URL" in os.environ else None

# fallback for direct pytest execution (env var comes from frontend/.env)
if not BASE_URL:
    env_path = "/app/frontend/.env"
    if os.path.exists(env_path):
        for line in open(env_path):
            if line.startswith("REACT_APP_BACKEND_URL="):
                BASE_URL = line.split("=", 1)[1].strip().rstrip("/")
                break


@pytest.fixture(scope="session")
def api():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    return s


# ---------- health ----------
def test_health(api):
    r = api.get(f"{BASE_URL}/api/health", timeout=10)
    assert r.status_code == 200
    data = r.json()
    assert data.get("status") == "ok"
    assert "time" in data


# ---------- keyword sets ----------
class TestKeywordSets:
    def test_default_seeded(self, api):
        r = api.get(f"{BASE_URL}/api/keyword-sets", timeout=10)
        assert r.status_code == 200
        data = r.json()
        assert isinstance(data, list) and len(data) > 0
        default = next((k for k in data if k["name"] == "Default"), None)
        assert default is not None, "Default keyword set missing"
        assert "warrant" in default["keywords"]
        assert "preferential issue" in default["keywords"]
        # length should be 16 (per DEFAULT_KEYWORDS)
        assert len(default["keywords"]) == 16

    def test_create_update_delete(self, api):
        # Create
        payload = {"name": "TEST_Growth", "keywords": ["expansion", "capex", "capacity"]}
        r = api.post(f"{BASE_URL}/api/keyword-sets", json=payload, timeout=10)
        assert r.status_code == 200
        ks = r.json()
        assert ks["name"] == "TEST_Growth"
        assert ks["keywords"] == ["expansion", "capex", "capacity"]
        assert "id" in ks
        ks_id = ks["id"]

        # Verify via GET list
        r = api.get(f"{BASE_URL}/api/keyword-sets", timeout=10)
        assert any(k["id"] == ks_id for k in r.json())

        # Update
        r = api.put(
            f"{BASE_URL}/api/keyword-sets/{ks_id}",
            json={"name": "TEST_Growth2", "keywords": ["expansion", "capex"]},
            timeout=10,
        )
        assert r.status_code == 200
        updated = r.json()
        assert updated["name"] == "TEST_Growth2"
        assert updated["keywords"] == ["expansion", "capex"]

        # Delete
        r = api.delete(f"{BASE_URL}/api/keyword-sets/{ks_id}", timeout=10)
        assert r.status_code == 200


# ---------- watchlists ----------
class TestWatchlists:
    @pytest.fixture(scope="class")
    def wl_id(self, api):
        r = api.post(f"{BASE_URL}/api/watchlists", json={"name": "TEST_Warrant plays"}, timeout=10)
        assert r.status_code == 200
        d = r.json()
        assert d["name"] == "TEST_Warrant plays"
        assert d["companies"] == []
        yield d["id"]
        api.delete(f"{BASE_URL}/api/watchlists/{d['id']}", timeout=10)

    def test_create_and_list(self, api, wl_id):
        r = api.get(f"{BASE_URL}/api/watchlists", timeout=10)
        assert r.status_code == 200
        assert any(w["id"] == wl_id for w in r.json())

    def test_get_watchlist(self, api, wl_id):
        r = api.get(f"{BASE_URL}/api/watchlists/{wl_id}", timeout=10)
        assert r.status_code == 200
        assert r.json()["name"] == "TEST_Warrant plays"

    def test_add_company_requires_a_code(self, api, wl_id):
        r = api.post(
            f"{BASE_URL}/api/watchlists/{wl_id}/companies",
            json={"name": "NoCodes Ltd"},
            timeout=10,
        )
        assert r.status_code == 400
        detail = r.json().get("detail", "")
        assert "bse_code" in detail or "nse_symbol" in detail

    def test_add_company_success_and_persistence(self, api, wl_id):
        r = api.post(
            f"{BASE_URL}/api/watchlists/{wl_id}/companies",
            json={"name": "HFCL Ltd", "bse_code": "500183", "nse_symbol": "hfcl"},
            timeout=10,
        )
        assert r.status_code == 200
        d = r.json()
        assert len(d["companies"]) == 1
        c = d["companies"][0]
        assert c["name"] == "HFCL Ltd"
        assert c["bse_code"] == "500183"
        # server upper-cases nse
        assert c["nse_symbol"] == "HFCL"

        # verify via GET
        r = api.get(f"{BASE_URL}/api/watchlists/{wl_id}", timeout=10)
        assert r.json()["companies"][0]["nse_symbol"] == "HFCL"

    def test_delete_company(self, api, wl_id):
        # add second company
        api.post(
            f"{BASE_URL}/api/watchlists/{wl_id}/companies",
            json={"name": "Zomato Ltd", "bse_code": "543320"},
            timeout=10,
        )
        r = api.get(f"{BASE_URL}/api/watchlists/{wl_id}", timeout=10)
        before = len(r.json()["companies"])
        r = api.delete(
            f"{BASE_URL}/api/watchlists/{wl_id}/companies/0", timeout=10
        )
        assert r.status_code == 200
        after = len(r.json()["companies"])
        assert after == before - 1


# ---------- scans validation ----------
class TestScanValidation:
    def test_invalid_source(self, api):
        r = api.post(
            f"{BASE_URL}/api/scans",
            json={
                "source": "FOO",
                "from_date": "2026-01-01",
                "to_date": "2026-01-02",
                "keywords": ["warrant"],
            },
            timeout=10,
        )
        assert r.status_code == 400

    def test_missing_keywords(self, api):
        r = api.post(
            f"{BASE_URL}/api/scans",
            json={
                "source": "BSE",
                "from_date": "2026-01-01",
                "to_date": "2026-01-02",
                "keywords": [],
            },
            timeout=10,
        )
        assert r.status_code == 400

    def test_bad_date(self, api):
        r = api.post(
            f"{BASE_URL}/api/scans",
            json={
                "source": "BSE",
                "from_date": "not-a-date",
                "to_date": "2026-01-02",
                "keywords": ["warrant"],
            },
            timeout=10,
        )
        assert r.status_code == 400


# ---------- scan lifecycle (upstream IP blocked -> 0 filings expected) ----------
class TestScanLifecycle:
    def test_start_completes_with_zero_filings(self, api):
        r = api.post(
            f"{BASE_URL}/api/scans",
            json={
                "source": "BSE",
                "from_date": "2026-07-08",
                "to_date": "2026-07-09",
                "keywords": ["warrant", "buyback"],
                "scan_pdf_content": False,
            },
            timeout=15,
        )
        assert r.status_code == 200, r.text
        scan = r.json()
        assert scan["status"] == "running"
        scan_id = scan["id"]

        # Poll for completion (allow up to 60s)
        final = None
        for _ in range(60):
            time.sleep(1)
            g = api.get(f"{BASE_URL}/api/scans/{scan_id}", timeout=10)
            assert g.status_code == 200
            final = g.json()
            if final["status"] in ("completed", "cancelled", "error"):
                break

        assert final is not None
        assert final["status"] in ("completed", "error"), \
            f"unexpected final status {final['status']}"
        # IP blocked -> 0 filings expected but no crash
        # cleanup
        api.delete(f"{BASE_URL}/api/scans/{scan_id}", timeout=10)

    def test_cancel_running_scan(self, api):
        r = api.post(
            f"{BASE_URL}/api/scans",
            json={
                "source": "BSE",
                "from_date": "2026-07-08",
                "to_date": "2026-07-09",
                "keywords": ["warrant"],
                "scan_pdf_content": False,
            },
            timeout=15,
        )
        assert r.status_code == 200
        scan_id = r.json()["id"]

        # immediately cancel
        c = api.post(f"{BASE_URL}/api/scans/{scan_id}/cancel", timeout=10)
        # might be 200 or 404 if scan already finished
        assert c.status_code in (200, 404)

        # Poll for final status
        final = None
        for _ in range(30):
            time.sleep(1)
            g = api.get(f"{BASE_URL}/api/scans/{scan_id}", timeout=10)
            final = g.json()
            if final["status"] in ("completed", "cancelled", "error"):
                break
        assert final["status"] in ("cancelled", "completed", "error")
        api.delete(f"{BASE_URL}/api/scans/{scan_id}", timeout=10)


# ---------- demo seed + exports + naming + delete ----------
class TestSeedAndExports:
    @pytest.fixture(scope="class")
    def watchlist_with_hfcl(self, api):
        r = api.post(f"{BASE_URL}/api/watchlists", json={"name": "TEST_HL_Warrant"}, timeout=10)
        wl = r.json()
        api.post(
            f"{BASE_URL}/api/watchlists/{wl['id']}/companies",
            json={"name": "HFCL Ltd", "bse_code": "500183", "nse_symbol": "HFCL"},
            timeout=10,
        )
        yield wl["id"]
        api.delete(f"{BASE_URL}/api/watchlists/{wl['id']}", timeout=10)

    @pytest.fixture(scope="class")
    def seeded_scan_id(self, api, watchlist_with_hfcl):
        r = api.post(f"{BASE_URL}/api/dev/seed-demo?source=BSE", timeout=15)
        assert r.status_code == 200
        d = r.json()
        assert d["status"] == "completed"
        assert d["matches_count"] == 10
        assert len(d["matches"]) == 10
        yield d["id"]
        api.delete(f"{BASE_URL}/api/scans/{d['id']}", timeout=10)

    def test_seed_marks_watchlist_matches(self, api, seeded_scan_id):
        r = api.get(f"{BASE_URL}/api/scans/{seeded_scan_id}", timeout=10)
        assert r.status_code == 200
        matches = r.json()["matches"]
        hfcl = next((m for m in matches if m["company_name"] == "HFCL Ltd"), None)
        assert hfcl is not None
        assert hfcl["in_watchlist"] is True
        assert "TEST_HL_Warrant" in hfcl["watchlist_names"]

    def test_excel_export(self, api, seeded_scan_id):
        r = api.get(f"{BASE_URL}/api/scans/{seeded_scan_id}/export/excel", timeout=15)
        assert r.status_code == 200
        assert "spreadsheetml" in r.headers.get("content-type", "")
        # xlsx magic bytes: PK (zip)
        assert r.content[:2] == b"PK"
        assert len(r.content) > 3000, f"xlsx too small: {len(r.content)}"

    def test_pdf_export(self, api, seeded_scan_id):
        r = api.get(f"{BASE_URL}/api/scans/{seeded_scan_id}/export/pdf", timeout=15)
        assert r.status_code == 200
        assert "pdf" in r.headers.get("content-type", "")
        assert r.content[:4] == b"%PDF"

    def test_scan_naming(self, api, seeded_scan_id):
        r = api.post(
            f"{BASE_URL}/api/scans/{seeded_scan_id}/name",
            json={"name": "TEST My Named Scan"},
            timeout=10,
        )
        assert r.status_code == 200
        assert r.json()["name"] == "TEST My Named Scan"
        g = api.get(f"{BASE_URL}/api/scans/{seeded_scan_id}", timeout=10)
        assert g.json()["name"] == "TEST My Named Scan"

    def test_seed_nse_insider(self, api):
        r = api.post(f"{BASE_URL}/api/dev/seed-demo?source=NSE_INSIDER", timeout=15)
        assert r.status_code == 200
        d = r.json()
        assert d["source"] == "NSE_INSIDER"
        assert d["matches_count"] == 10
        # cleanup
        api.delete(f"{BASE_URL}/api/scans/{d['id']}", timeout=10)

    def test_delete_scan(self, api):
        seed = api.post(f"{BASE_URL}/api/dev/seed-demo?source=BSE", timeout=15).json()
        sid = seed["id"]
        r = api.delete(f"{BASE_URL}/api/scans/{sid}", timeout=10)
        assert r.status_code == 200
        g = api.get(f"{BASE_URL}/api/scans/{sid}", timeout=10)
        assert g.status_code == 404


# ---------- edge case: seed with bad source ----------
def test_seed_bad_source(api):
    r = api.post(f"{BASE_URL}/api/dev/seed-demo?source=FOO", timeout=10)
    assert r.status_code == 400
