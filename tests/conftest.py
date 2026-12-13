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


_PASSWORDS: dict[str, str] = {}  # Authorization header -> password, so reauth() can confirm it's them (P22)


_SIGNED_IN: dict[tuple[str, str], dict] = {}


def headers_for(email: str, password: str = PASSWORD) -> dict:
    """Signed-in headers for a person, reusing their earlier sign-in while it still works.
    P25 keeps at most 20 sessions per person (oldest by last_seen go first, and last_seen only moves every 5 minutes),
    so a fast suite that signed in afresh on every call evicted sign-ins other test files had cached. Tests that need a
    session of their own to end (logout, end-all) call login() directly."""
    key = (email, password)
    hd = _SIGNED_IN.get(key)
    if hd and requests.get(f"{BASE}/auth/me", headers=hd, timeout=10).status_code == 200:
        return dict(hd)
    hd = {"Authorization": f"Bearer {login(email, password)['access_token']}"}
    _PASSWORDS[hd["Authorization"]] = password
    _SIGNED_IN[key] = hd
    return dict(hd)


def reauth(headers: dict, purpose: str = "clock") -> dict:
    """P22: the headers plus a fresh "Confirm it's you" step-up (password). Clocking in and out needs one."""
    pw = _PASSWORDS.get(headers.get("Authorization"), PASSWORD)
    r = requests.post(f"{BASE}/auth/step-up", headers=headers, json={"purpose": purpose, "password": pw}, timeout=10)
    assert r.status_code == 200, r.text
    return {**headers, "X-Step-Up": r.json()["token"]}


def totp(secret: str) -> str:
    return pyotp.TOTP(secret).now()


_ADMIN: dict = {}


@pytest.fixture
def admin():
    """The admin's headers, reused across tests and renewed only when the server dropped that sign-in: each person
    keeps their 20 newest sign-ins (auth/router._open_session), and a full run signs the admin in more often than
    that. Signing in again on every test would push out the tokens other test files keep."""
    hd = _ADMIN.get("h")
    if hd is None or requests.get(f"{BASE}/auth/me", headers=hd, timeout=10).status_code == 401:
        hd = _ADMIN["h"] = headers_for("admin@jbelite.demo")
    return hd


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
