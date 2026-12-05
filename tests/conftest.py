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


# One event loop for every in-process test (race tests, unit tests that touch the DB). Motor binds its client to
# the first loop it is used on, so a test that opens its own loop (asyncio.run, new_event_loop) breaks the rest.
import asyncio  # noqa: E402

LOOP = asyncio.new_event_loop()
asyncio.set_event_loop(LOOP)


async def _wrap(aw):
    return await aw


def run_async(aw):
    return LOOP.run_until_complete(_wrap(aw))


@pytest.fixture(scope="session")
def run():
    return run_async
