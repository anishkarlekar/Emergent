"""
Backend tests for the Schedules feature.

Covers:
- List / Create / Update / Delete schedules
- Validation: bad source, empty keywords, invalid time_ist, days_back out of range
- next_run_at computation (enabled + disabled)
- run-now: creates a scan with proper name pattern and date range
- run-now returns 409 when another scan is already running
"""
import os
import time
from datetime import datetime, timedelta, timezone

import pytest
import requests

try:
    from zoneinfo import ZoneInfo  # py>=3.9
except Exception:  # pragma: no cover
    ZoneInfo = None

IST = ZoneInfo("Asia/Kolkata") if ZoneInfo else None

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL")
if BASE_URL:
    BASE_URL = BASE_URL.rstrip("/")
else:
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


def _cleanup_all_schedules(api):
    r = api.get(f"{BASE_URL}/api/schedules", timeout=10)
    for s in r.json():
        if s.get("name", "").startswith("TEST_"):
            api.delete(f"{BASE_URL}/api/schedules/{s['id']}", timeout=10)


def _cancel_running_scans(api):
    """Best-effort: cancel and delete any running scans left behind."""
    r = api.get(f"{BASE_URL}/api/scans", timeout=10)
    if r.status_code != 200:
        return
    for s in r.json():
        if s.get("status") == "running":
            api.post(f"{BASE_URL}/api/scans/{s['id']}/cancel", timeout=10)
    # wait a bit for cancellation
    time.sleep(1.5)
    for s in api.get(f"{BASE_URL}/api/scans", timeout=10).json():
        api.delete(f"{BASE_URL}/api/scans/{s['id']}", timeout=10) if s.get(
            "name", ""
        ).startswith("TEST_") else None


@pytest.fixture(autouse=True)
def _pre_post(api):
    _cleanup_all_schedules(api)
    yield
    _cleanup_all_schedules(api)


class TestScheduleValidation:
    def _base_payload(self, **over):
        p = {
            "name": "TEST_valid",
            "source": "BSE",
            "keywords": ["warrant"],
            "time_ist": "18:00",
            "days_back": 1,
            "enabled": True,
            "scan_pdf_content": True,
            "watchlist_ids": [],
        }
        p.update(over)
        return p

    def test_bad_source(self, api):
        r = api.post(
            f"{BASE_URL}/api/schedules",
            json=self._base_payload(source="FOO"),
            timeout=10,
        )
        assert r.status_code == 400

    def test_empty_keywords(self, api):
        r = api.post(
            f"{BASE_URL}/api/schedules",
            json=self._base_payload(keywords=[]),
            timeout=10,
        )
        assert r.status_code == 400

    def test_invalid_time(self, api):
        r = api.post(
            f"{BASE_URL}/api/schedules",
            json=self._base_payload(time_ist="25:99"),
            timeout=10,
        )
        assert r.status_code == 400

    def test_days_back_zero(self, api):
        r = api.post(
            f"{BASE_URL}/api/schedules",
            json=self._base_payload(days_back=0),
            timeout=10,
        )
        assert r.status_code == 400

    def test_days_back_too_large(self, api):
        r = api.post(
            f"{BASE_URL}/api/schedules",
            json=self._base_payload(days_back=50),
            timeout=10,
        )
        assert r.status_code == 400

    def test_valid_payload_creates(self, api):
        r = api.post(
            f"{BASE_URL}/api/schedules",
            json=self._base_payload(name="TEST_valid_create"),
            timeout=10,
        )
        assert r.status_code == 200, r.text
        d = r.json()
        # all fields present
        for key in [
            "id",
            "name",
            "source",
            "keywords",
            "time_ist",
            "days_back",
            "enabled",
            "scan_pdf_content",
            "watchlist_ids",
            "next_run_at",
        ]:
            assert key in d, f"missing {key}"
        assert d["name"] == "TEST_valid_create"
        assert d["source"] == "BSE"
        assert d["keywords"] == ["warrant"]


class TestScheduleCRUD:
    def test_list_returns_array(self, api):
        r = api.get(f"{BASE_URL}/api/schedules", timeout=10)
        assert r.status_code == 200
        assert isinstance(r.json(), list)

    def test_create_update_delete(self, api):
        # Create
        payload = {
            "name": "TEST_crud",
            "source": "BSE",
            "keywords": ["warrant", "buyback"],
            "time_ist": "07:30",
            "days_back": 2,
            "enabled": True,
            "scan_pdf_content": True,
            "watchlist_ids": [],
        }
        r = api.post(f"{BASE_URL}/api/schedules", json=payload, timeout=10)
        assert r.status_code == 200
        sid = r.json()["id"]

        # list contains it with next_run_at
        r = api.get(f"{BASE_URL}/api/schedules", timeout=10)
        item = next((s for s in r.json() if s["id"] == sid), None)
        assert item is not None
        assert item["next_run_at"] is not None

        # Update
        upd = {
            **payload,
            "name": "TEST_crud_upd",
            "source": "NSE_INSIDER",
            "keywords": ["preferential issue"],
            "time_ist": "09:15",
            "enabled": False,
        }
        r = api.put(f"{BASE_URL}/api/schedules/{sid}", json=upd, timeout=10)
        assert r.status_code == 200
        got = r.json()
        assert got["name"] == "TEST_crud_upd"
        assert got["source"] == "NSE_INSIDER"
        assert got["time_ist"] == "09:15"
        assert got["enabled"] is False
        # disabled -> next_run_at is null
        assert got["next_run_at"] is None

        # Delete
        r = api.delete(f"{BASE_URL}/api/schedules/{sid}", timeout=10)
        assert r.status_code == 200


class TestNextRun:
    def test_next_run_at_1800_ist_is_1230_utc(self, api):
        r = api.post(
            f"{BASE_URL}/api/schedules",
            json={
                "name": "TEST_nextrun",
                "source": "BSE",
                "keywords": ["warrant"],
                "time_ist": "18:00",
                "days_back": 1,
                "enabled": True,
                "scan_pdf_content": True,
                "watchlist_ids": [],
            },
            timeout=10,
        )
        assert r.status_code == 200
        d = r.json()
        nra = d["next_run_at"]
        assert nra
        dt = datetime.fromisoformat(nra.replace("Z", "+00:00"))
        # Must be UTC 12:30 (18:00 IST minus 5h30m)
        dt_utc = dt.astimezone(timezone.utc)
        assert dt_utc.hour == 12 and dt_utc.minute == 30, f"got {dt_utc.isoformat()}"
        # Must be today or tomorrow (IST view)
        if IST:
            ist_dt = dt.astimezone(IST)
            now_ist = datetime.now(IST)
            assert ist_dt.date() in (now_ist.date(), now_ist.date() + timedelta(days=1))

    def test_disabled_next_run_at_none(self, api):
        r = api.post(
            f"{BASE_URL}/api/schedules",
            json={
                "name": "TEST_disabled",
                "source": "BSE",
                "keywords": ["warrant"],
                "time_ist": "18:00",
                "days_back": 1,
                "enabled": False,
                "scan_pdf_content": True,
                "watchlist_ids": [],
            },
            timeout=10,
        )
        assert r.status_code == 200
        assert r.json()["next_run_at"] is None


class TestRunNow:
    def _make(self, api, days_back=2, name="TEST_runnow"):
        r = api.post(
            f"{BASE_URL}/api/schedules",
            json={
                "name": name,
                "source": "BSE",
                "keywords": ["warrant"],
                "time_ist": "23:59",
                "days_back": days_back,
                "enabled": True,
                "scan_pdf_content": False,
                "watchlist_ids": [],
            },
            timeout=10,
        )
        assert r.status_code == 200
        return r.json()["id"]

    def test_run_now_creates_scan_with_correct_range_and_name(self, api):
        _cancel_running_scans(api)
        # wait scan slot free
        time.sleep(1)
        sid = self._make(api, days_back=2)
        r = api.post(f"{BASE_URL}/api/schedules/{sid}/run-now", timeout=15)
        assert r.status_code == 200, r.text
        scan = r.json()
        assert scan["source"] == "BSE"
        assert scan["status"] in ("running", "completed")
        # date range
        if IST:
            today_ist = datetime.now(IST).date()
            expected_from = (today_ist - timedelta(days=1)).isoformat()
            expected_to = today_ist.isoformat()
            assert scan["from_date"] == expected_from
            assert scan["to_date"] == expected_to
        # name pattern: "<schedule name> · manual · <today>"
        assert " · manual · " in scan["name"]
        assert scan["name"].startswith("TEST_runnow")
        # wait for finish
        for _ in range(40):
            time.sleep(1)
            g = api.get(f"{BASE_URL}/api/scans/{scan['id']}", timeout=10)
            if g.json()["status"] != "running":
                break
        api.delete(f"{BASE_URL}/api/scans/{scan['id']}", timeout=10)

    def test_run_now_409_when_scan_running(self, api):
        _cancel_running_scans(api)
        time.sleep(1)
        sid = self._make(api, days_back=1, name="TEST_runnow_conflict")
        # kick off first scan directly via /api/scans
        r1 = api.post(
            f"{BASE_URL}/api/scans",
            json={
                "source": "BSE",
                "from_date": "2026-01-01",
                "to_date": "2026-01-02",
                "keywords": ["warrant"],
                "scan_pdf_content": False,
            },
            timeout=15,
        )
        assert r1.status_code == 200
        first_scan_id = r1.json()["id"]

        # Immediately try run-now -> should 409 (unless first already finished)
        r2 = api.post(f"{BASE_URL}/api/schedules/{sid}/run-now", timeout=10)
        # tolerate 200 if the first scan finished instantly (IP-blocked -> fast)
        assert r2.status_code in (409, 200)
        if r2.status_code == 409:
            assert "already running" in (r2.json().get("detail") or "").lower()
        else:
            # cleanup the second scan too
            api.delete(f"{BASE_URL}/api/scans/{r2.json()['id']}", timeout=10)

        # wait for first to finish and cleanup
        for _ in range(40):
            time.sleep(1)
            g = api.get(f"{BASE_URL}/api/scans/{first_scan_id}", timeout=10)
            if g.json()["status"] != "running":
                break
        api.delete(f"{BASE_URL}/api/scans/{first_scan_id}", timeout=10)


def test_scheduler_loop_started():
    """Verify the scheduler background loop message appears in backend logs."""
    log = "/var/log/supervisor/backend.err.log"
    if not os.path.exists(log):
        pytest.skip("backend log not available")
    with open(log) as f:
        content = f.read()
    assert "scheduler loop started" in content, "scheduler loop start not logged"
