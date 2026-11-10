import os

import requests

BASE = os.environ.get("BACKEND_URL", "http://localhost:8001") + "/api"


def test_health():
    r = requests.get(f"{BASE}/health", timeout=10)
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_dashboard_shape():
    r = requests.get(f"{BASE}/dashboard", timeout=10)
    assert r.status_code == 200
    data = r.json()
    for key in ("kpis", "income_sources", "weekly_revenue", "transactions", "team_activity", "goals"):
        assert key in data
    assert len(data["weekly_revenue"]) == 7
