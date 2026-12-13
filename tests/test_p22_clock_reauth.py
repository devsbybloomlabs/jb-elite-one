"""P22: clocking in and out needs a fresh "Confirm it's you" (passkey or password), rule `clock_reauth`.

A step-up is single use, short lived, for one person and one purpose. A clock sent from the offline outbox without one
is kept but flagged `not_verified` for HR; sessions the Expo app signed in are exempt while the rule says so. Passkeys
are tested with a software authenticator (attestation "none", ES256) against the real WebAuthn checks."""

import base64
import hashlib
import json
import os
from datetime import datetime, timedelta, timezone

import cbor2
import requests
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec

from conftest import BASE, _PASSWORDS, reauth
from p1_helpers import ok
from test_hr import MONGO, new_person

ORIGIN = "http://localhost:3011"
RP_ID = "localhost"


def b64u(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def unb64u(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def clock(headers: dict, action: str = "in", **body):
    return requests.post(f"{BASE}/hr/me/clock", headers=headers, json={"action": action, "reason": "P22 test", **body})


def row(emp_id: str) -> dict:
    return MONGO.attendance.find_one({"employee_id": emp_id}, sort=[("_id", -1)]) or {}


def step_up(headers: dict, purpose: str = "clock", password: str | None = None):
    pw = password if password is not None else _PASSWORDS[headers["Authorization"]]
    return requests.post(f"{BASE}/auth/step-up", headers=headers, json={"purpose": purpose, "password": pw})


class SoftAuthenticator:
    """A platform authenticator in software: one ES256 key, user verified, no attestation."""

    def __init__(self):
        self.key = ec.generate_private_key(ec.SECP256R1())
        self.cred_id = os.urandom(32)
        self.count = 0

    def _client_data(self, kind: str, challenge: str) -> bytes:
        return json.dumps({"type": kind, "challenge": challenge, "origin": ORIGIN, "crossOrigin": False}).encode()

    def create(self, options: dict) -> dict:
        nums = self.key.public_key().public_numbers()
        cose = cbor2.dumps({1: 2, 3: -7, -1: 1, -2: nums.x.to_bytes(32, "big"), -3: nums.y.to_bytes(32, "big")})
        auth = (hashlib.sha256(options["rp"]["id"].encode()).digest() + bytes([0x45]) + (0).to_bytes(4, "big")
                + bytes(16) + len(self.cred_id).to_bytes(2, "big") + self.cred_id + cose)
        att = cbor2.dumps({"fmt": "none", "attStmt": {}, "authData": auth})
        cid = b64u(self.cred_id)
        return {"id": cid, "rawId": cid, "type": "public-key", "clientExtensionResults": {},
                "response": {"clientDataJSON": b64u(self._client_data("webauthn.create", options["challenge"])),
                             "attestationObject": b64u(att), "transports": ["internal"]}}

    def get(self, options: dict, *, tamper: bool = False) -> dict:
        self.count += 1
        auth = hashlib.sha256(options["rpId"].encode()).digest() + bytes([0x05]) + self.count.to_bytes(4, "big")
        cdata = self._client_data("webauthn.get", options["challenge"])
        sig = self.key.sign(auth + hashlib.sha256(cdata).digest(), ec.ECDSA(hashes.SHA256()))
        if tamper:
            sig = ec.generate_private_key(ec.SECP256R1()).sign(auth + hashlib.sha256(cdata).digest(), ec.ECDSA(hashes.SHA256()))
        cid = b64u(self.cred_id)
        return {"id": cid, "rawId": cid, "type": "public-key", "clientExtensionResults": {},
                "response": {"clientDataJSON": b64u(cdata), "authenticatorData": b64u(auth), "signature": b64u(sig)}}


def test_clock_needs_a_fresh_single_use_check():
    emp, me = new_person()
    s = ok(requests.get(f"{BASE}/hr/me/clock", headers=me))
    assert s["reauth"]["required"] is True and s["reauth"]["methods"] == ["passkey", "password"] and s["reauth"]["passkeys"] == 0

    r = clock(me)
    assert r.status_code == 428 and r.json()["detail"]["code"] == "reauth_required"
    assert not row(emp["id"]).get("time_in")

    bad = step_up(me, password="not-the-password")
    assert bad.status_code == 403  # never 401: the web app signs people out on a 401

    tok = ok(step_up(me))
    assert tok["method"] == "password" and tok["purpose"] == "clock" and 0 < tok["expires_in"] <= 1800
    hd = {**me, "X-Step-Up": tok["token"]}
    ok(clock(hd))
    assert row(emp["id"])["clock_in_verified"] == "password"

    again = clock(hd, "out")  # the same token twice
    assert again.status_code == 403 and again.json()["detail"]["code"] == "reauth_expired"

    _, other = new_person()
    theirs = clock({**me, "X-Step-Up": ok(step_up(other))["token"]}, "out")
    assert theirs.status_code == 403
    wrong_purpose = clock({**me, "X-Step-Up": ok(step_up(me, "passkey"))["token"]}, "out")
    assert wrong_purpose.status_code == 403
    assert clock({**me, "X-Step-Up": "garbage"}, "out").status_code == 403

    ok(clock(reauth(me), "out"))
    assert row(emp["id"])["clock_out_verified"] == "password"


def test_queued_clock_without_a_check_is_kept_and_goes_to_hr():
    emp, me = new_person()
    # P25 (SEC-B2-2): a slightly old captured_at no longer skips the check; only a truly offline clock does
    assert clock(me, captured_at=(datetime.now(timezone.utc) - timedelta(seconds=60)).isoformat()).status_code == 428
    queued = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()
    ok(clock(me, captured_at=queued))
    att = row(emp["id"])
    assert att["clock_in_verified"] == "not_verified" and "not_verified" in att["clock_in_flags"]
    assert att["clock_in_status"] == "flagged"
    rev = MONGO.ai_reviews.find_one({"action": "offline_review", "context.entity_id": att["_id"]})
    assert rev and "passkey or password could not be checked" in (rev["context"].get("note") or "")

    # a step-up kept with the queued clock (the outbox sends it as `step_up`) still counts while it is fresh
    tok = ok(step_up(me))["token"]
    ok(clock(me, "out", captured_at=(datetime.now(timezone.utc) - timedelta(seconds=45)).isoformat(), step_up=tok))
    att = row(emp["id"])
    assert att["clock_out_verified"] == "password" and "not_verified" not in (att.get("clock_out_flags") or [])

    # a live tap (captured just now) still needs the check
    emp2, me2 = new_person()
    assert clock(me2, captured_at=datetime.now(timezone.utc).isoformat()).status_code == 428


def test_sessions_from_the_app_are_exempt_for_now():
    emp, me = new_person()
    email, pw = emp["email"], _PASSWORDS[me["Authorization"]]
    app = requests.post(f"{BASE}/auth/login", json={"email": email, "password": pw},
                        headers={"User-Agent": "Expo/2.1 CFNetwork/1490 Darwin/23.0"}).json()
    ok(clock({"Authorization": f"Bearer {app['access_token']}"}))
    assert row(emp["id"])["clock_in_verified"] == "app_session"


def test_passkey_add_check_clock_and_remove():
    emp, me = new_person()
    web = {**me, "Origin": ORIGIN}

    r = requests.post(f"{BASE}/auth/passkeys/options", headers=web)
    assert r.status_code == 428 and r.json()["detail"]["code"] == "reauth_required"
    assert requests.post(f"{BASE}/auth/passkeys/options", headers={**web, "X-Step-Up": ok(step_up(me))["token"]}).status_code == 403
    assert requests.post(f"{BASE}/auth/passkeys/options",
                         headers={**reauth(me, "passkey"), "Origin": "https://evil.example"}).status_code == 400
    r = requests.post(f"{BASE}/auth/step-up/passkey/options", headers=web, json={"purpose": "clock"})
    assert r.status_code == 409 and r.json()["detail"]["code"] == "no_passkey"

    ak = SoftAuthenticator()
    reg = ok(requests.post(f"{BASE}/auth/passkeys/options", headers={**reauth(me, "passkey"), "Origin": ORIGIN}))
    assert reg["options"]["rp"]["id"] == RP_ID and reg["options"]["authenticatorSelection"]["userVerification"] == "required"
    pk = ok(requests.post(f"{BASE}/auth/passkeys", headers=web,
                          json={"challenge_id": reg["challenge_id"], "credential": ak.create(reg["options"]), "name": "Test laptop"}))
    assert pk["name"] == "Test laptop" and pk["rp_id"] == RP_ID
    # a challenge is single use
    assert requests.post(f"{BASE}/auth/passkeys", headers=web,
                         json={"challenge_id": reg["challenge_id"], "credential": ak.create(reg["options"])}).status_code == 400
    assert [p["id"] for p in ok(requests.get(f"{BASE}/auth/passkeys", headers=me))["items"]] == [pk["id"]]
    assert ok(requests.get(f"{BASE}/hr/me/clock", headers=me))["reauth"]["passkeys"] == 1

    # a wrong signature is refused (403, not 401)
    opt = ok(requests.post(f"{BASE}/auth/step-up/passkey/options", headers=web, json={"purpose": "clock"}))
    assert unb64u(opt["options"]["allowCredentials"][0]["id"]) == ak.cred_id
    r = requests.post(f"{BASE}/auth/step-up/passkey", headers=web,
                      json={"challenge_id": opt["challenge_id"], "credential": ak.get(opt["options"], tamper=True)})
    assert r.status_code == 403

    opt = ok(requests.post(f"{BASE}/auth/step-up/passkey/options", headers=web, json={"purpose": "clock"}))
    tok = ok(requests.post(f"{BASE}/auth/step-up/passkey", headers=web,
                           json={"challenge_id": opt["challenge_id"], "credential": ak.get(opt["options"])}))
    assert tok["method"] == "passkey" and tok["purpose"] == "clock"
    ok(clock({**me, "X-Step-Up": tok["token"]}))
    assert row(emp["id"])["clock_in_verified"] == "passkey"
    assert MONGO.passkeys.find_one({"_id": pk["id"]})["sign_count"] == ak.count

    _, other = new_person()
    assert requests.delete(f"{BASE}/auth/passkeys/{pk['id']}", headers=other).status_code == 404
    ok(requests.delete(f"{BASE}/auth/passkeys/{pk['id']}", headers=me))
    assert ok(requests.get(f"{BASE}/auth/passkeys", headers=me))["items"] == []


def test_a_clock_replayed_through_sync_batch_is_kept_unverified():
    emp, me = new_person()
    item = {"client_uuid": f"p22-{os.urandom(6).hex()}", "kind": "clock", "data": {"action": "in"},
            "captured_at": (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()}
    r = ok(requests.post(f"{BASE}/sync/batch", headers=me, json={"items": [item]}))["items"][0]
    assert r["status"] == "sent", r
    assert row(emp["id"])["clock_in_verified"] == "not_verified"
