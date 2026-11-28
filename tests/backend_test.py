import os

import requests

BASE = os.environ.get("BACKEND_URL", "http://localhost:8001") + "/api"


def test_health():
    r = requests.get(f"{BASE}/health", timeout=10)
    assert r.status_code == 200
    assert r.json()["status"] == "ok"
