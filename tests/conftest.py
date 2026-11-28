import os
import sys
from pathlib import Path

import pyotp
import pytest
import requests

# lets unit tests import pure helpers from backend/app
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

BASE = os.environ.get("BACKEND_URL", "http://localhost:8001") + "/api"
PASSWORD = os.environ.get("SEED_ADMIN_PASSWORD", "JBElite!2026")


def login(email: str, password: str = PASSWORD) -> dict:
    r = requests.post(f"{BASE}/auth/login", json={"email": email, "password": password}, timeout=10)
    assert r.status_code == 200, r.text
    return r.json()


def headers_for(email: str, password: str = PASSWORD) -> dict:
    return {"Authorization": f"Bearer {login(email, password)['access_token']}"}


def totp(secret: str) -> str:
    return pyotp.TOTP(secret).now()


@pytest.fixture(scope="session")
def admin():
    return headers_for("admin@jbelite.demo")
