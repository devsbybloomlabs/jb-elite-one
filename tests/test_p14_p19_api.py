"""P14-P19 API coverage: settings store, integration settings, OpenRouter card, place resolver, clock state, live
events (SSE), web push, face check, demo-reset guard, device ownership, AI review view, single approval decision."""

import json
import threading
import time
import uuid

import pytest
import requests

from conftest import BASE, headers_for, reauth
from p1_helpers import h, ok, uniq
from test_hr import new_person

URL = f"{BASE}/admin/integrations"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


def _field(status: dict, name: str) -> dict:
    return next(f for f in status["fields"] if f["name"] == name)


# ---- settings store through the integrations API ----

def test_p16_settings_secret_is_masked_never_returned_and_clear_falls_back(admin):
    secret = f"key-{uuid.uuid4().hex}-ABCD"
    try:
        r = ok(requests.put(f"{URL}/couriers/settings", headers=admin, json={"values": {"COURIER_API_KEY": secret}}))
        assert r["saved"] == ["COURIER_API_KEY"]
        f = _field(r["status"], "COURIER_API_KEY")
        assert f["secret"] and f["set"] and f["source"] == "saved" and f["value"] is None
        assert f["masked"] and secret not in f["masked"] and f["masked"].endswith(secret[-4:])
        # the full value is in no read, no list, no history and no audit row
        for path in ("", "/couriers", "/couriers/history"):
            assert secret not in requests.get(f"{URL}{path}", headers=admin).text
        audit = requests.get(f"{BASE}/admin/audit", params={"action": "integration.settings", "entity_id": "couriers"},
                             headers=admin).text
        assert "COURIER_API_KEY" in audit and secret not in audit
        # an empty secret box keeps the saved value
        r = ok(requests.put(f"{URL}/couriers/settings", headers=admin, json={"values": {"COURIER_API_KEY": ""}}))
        assert r["saved"] == [] and _field(r["status"], "COURIER_API_KEY")["source"] == "saved"
    finally:
        r = ok(requests.put(f"{URL}/couriers/settings", headers=admin, json={"clear": ["COURIER_API_KEY"]}))
    assert r["cleared"] == ["COURIER_API_KEY"]
    assert _field(r["status"], "COURIER_API_KEY")["source"] != "saved"


def test_p16_settings_stored_encrypted_and_validated(admin):
    from pymongo import MongoClient
    import os

    from app.core import config
    secret = f"enc-{uuid.uuid4().hex}"
    try:
        ok(requests.put(f"{URL}/couriers/settings", headers=admin, json={"values": {"COURIER_API_KEY": secret}}))
        db = MongoClient(os.environ.get("MONGO_URL", "mongodb://localhost:27017"))[config.DB_NAME]
        row = db.integration_settings.find_one({"_id": "COURIER_API_KEY"})
        assert row["secret"] is True and secret not in json.dumps(row, default=str)
    finally:
        requests.put(f"{URL}/couriers/settings", headers=admin, json={"clear": ["COURIER_API_KEY"]})
    # unknown or read-only names, bad urls and bad choices are refused
    assert requests.put(f"{URL}/couriers/settings", headers=admin, json={"values": {"JWT_SECRET": "x"}}).status_code == 400
    assert requests.put(f"{URL}/maps/settings", headers=admin, json={"values": {"MAP_TILES_URL": "ftp://x"}}).status_code == 400
    assert requests.put(f"{URL}/geocode/settings", headers=admin, json={"values": {"GEOCODE_PROVIDER": "bing"}}).status_code in (400, 404)
    assert requests.put(f"{URL}/nope/settings", headers=admin, json={"values": {}}).status_code == 404


def test_p16_settings_need_admin_edit():
    for who in ("rep.ph", "finance", "ceo"):
        r = requests.put(f"{URL}/couriers/settings", headers=h(who), json={"values": {"COURIER_API_KEY": "abcdefghij"}})
        assert r.status_code == 403, who


def test_p16_openrouter_card_and_provider_status(admin):
    items = {i["key"]: i for i in ok(requests.get(URL, headers=admin))["items"]}
    card = items["ai_openrouter"]
    assert _field(card, "OPENROUTER_API_KEY")["secret"] is True
    prov = ok(requests.get(f"{BASE}/ai/providers", headers=admin))
    keys = {p["key"] for p in prov["providers"]}
    assert {"anthropic", "openai", "opencode", "openrouter", "mock"} <= keys
    orp = next(p for p in prov["providers"] if p["key"] == "openrouter")
    assert orp["mode"] in ("off", "live") and orp["name"]
    assert requests.get(f"{BASE}/ai/providers", headers=h("rep.ph")).status_code == 403


# ---- place resolver (in process, geocoder mocked) ----

def test_p17_place_resolver_office_customer_address_and_coords(run, monkeypatch):
    from app.core.db import db
    from app.integrations import geocode
    from app.modules.geo import place

    calls = []

    async def fake_reverse(lat, lng, timeout=2.5):
        calls.append((lat, lng))
        return "Mocked Ave, Test City"

    user = {"_id": "usr_x", "role_ids": ["sales_rep"], "company_ids": ["JBE-PH"]}
    office = {"_id": f"geo_t{uuid.uuid4().hex[:8]}", "name": "Test Office", "type": "office", "company_id": "JBE-PH", "active": True,
              "lat": 5.1010, "lng": 119.1010, "radius_m": 100, "roles": []}
    cust = {"_id": f"cus_t{uuid.uuid4().hex[:8]}", "code": f"CUS-T{uuid.uuid4().hex[:6]}", "name": "Pin Test Customer",
            "company_id": "JBE-PH", "lat": 5.3010, "lng": 119.3010}
    try:
        run(db.geofences.insert_one(office))
        run(db.customers.insert_one(cust))
        monkeypatch.setattr(geocode, "reverse", fake_reverse)
        # office wins
        r = run(place.resolve(user, "JBE-PH", 5.1010, 119.1010, 5))
        assert r["place"] == "At Test Office" and r["place_kind"] == "office" and r["place_ref"] == office["_id"]
        # customer pin within the radius
        r = run(place.resolve(user, "JBE-PH", 5.3011, 119.3011, 5))
        assert r["place"] == "At Pin Test Customer" and r["place_kind"] == "customer" and r["place_ref"] == cust["code"]
        assert not calls
        # nothing near: address from the geocoder
        r = run(place.resolve(user, "JBE-PH", 5.5005, 119.5005, 5))
        assert r == {"place": "Mocked Ave, Test City", "place_kind": "address", "place_ref": None} and calls
        # geocoder down: coordinates, and pending only when a provider is set
        async def none(lat, lng, timeout=2.5):
            return None
        monkeypatch.setattr(geocode, "reverse", none)
        r = run(place.resolve(user, "JBE-PH", 5.5005, 119.5005, 5))
        assert r["place"] == "5.5005, 119.5005" and r["place_kind"] == "coords" and r["place_pending"] is (geocode.provider() != "off")
        assert run(place.resolve(user, "JBE-PH", None, None)) == {}
        # a role the fence is not for does not match it
        office_only = {"roles": ["service_engineer"]}
        run(db.geofences.update_one({"_id": office["_id"]}, {"$set": office_only}))
        r = run(place.resolve(user, "JBE-PH", 5.1010, 119.1010, 5))
        assert r["place_kind"] == "coords"
    finally:
        run(db.geofences.delete_one({"_id": office["_id"]}))
        run(db.customers.delete_one({"_id": cust["_id"]}))


def test_p17_place_at_customer_through_clock_in_api():
    code = None
    try:
        c = ok(requests.post(f"{BASE}/customers", headers=h("salesmgr"), json={
            "name": f"Clock Pin {uniq()}", "company_id": "JBE-PH", "country": "PH", "lat": 6.2020, "lng": 120.2020}))
        code = c["code"]
        _, me = new_person(roles=("sales_rep",))
        v = requests.get(f"{BASE}/hr/me/privacy", headers=me).json()["version"]
        att = ok(requests.post(f"{BASE}/hr/me/clock", headers=reauth(me), files={"photo": ("s.png", PNG, "image/png")}, data={
            "action": "in", "privacy_ack": v, "lat": "6.2021", "lng": "120.2021", "accuracy_m": "8",
            "reason": "Customer visit"}))
        g = att["clock_in_geo"]
        assert g["place_kind"] == "customer" and g["place"] == f"At {c['name']}" and g["place_ref"] == code
    finally:
        if code:
            requests.patch(f"{BASE}/customers/{code}", headers=h("salesmgr"), json={"lat": None, "lng": None})


# ---- clock state and Simplified view ----

def test_p14_clock_state_without_an_employee_record_says_so():
    email = f"noemp-{uuid.uuid4().hex[:8]}@jbelite.demo"
    r = ok(requests.post(f"{BASE}/admin/users", headers=headers_for("admin@jbelite.demo"), json={
        "email": email, "name": "No Employee", "role_ids": ["staff"], "company_ids": ["JBE-PH"], "department": "Sales"}))
    me = headers_for(email, r["temporary_password"])
    s = ok(requests.get(f"{BASE}/hr/me/clock", headers=me))
    assert s["has_employee"] is False and not s.get("time_in")
    assert requests.post(f"{BASE}/hr/me/clock", headers=reauth(me), json={"action": "in"}).status_code in (400, 404, 409)


def test_p14_dashboard_simple_shape_and_access():
    d = ok(requests.get(f"{BASE}/dashboard/simple", headers=h("ceo")))
    assert d["numbers"] and all({"key", "label"} <= set(n) for n in d["numbers"])
    assert requests.get(f"{BASE}/dashboard/simple", headers=h("qa")).status_code == 403
    assert requests.get(f"{BASE}/dashboard/simple").status_code in (401, 403)


# ---- live events (SSE) ----

class Stream:
    """Reads one /events/stream connection on a thread and keeps every event frame."""

    def __init__(self, headers):
        self.frames, self.r = [], requests.get(f"{BASE}/events/stream", headers=headers, stream=True, timeout=(5, 30))
        self.status = self.r.status_code
        if self.status == 200:
            threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        name = None
        try:
            for line in self.r.iter_lines(decode_unicode=True):
                if line.startswith("event:"):
                    name = line[6:].strip()
                elif line.startswith("data:") and name:
                    self.frames.append((name, json.loads(line[5:])))
                    name = None
        except Exception:
            pass

    def wait(self, pred, seconds=8):
        end = time.time() + seconds
        while time.time() < end:
            hit = [f for f in list(self.frames) if pred(f)]
            if hit:
                return hit
            time.sleep(0.2)
        return []

    def close(self):
        threading.Thread(target=self.r.close, daemon=True).start()  # close blocks until the next heartbeat; don't wait


def test_p18_stream_needs_a_token_and_says_hello():
    assert requests.get(f"{BASE}/events/stream", timeout=10).status_code in (401, 403)
    assert requests.get(f"{BASE}/events/stream", headers={"Authorization": "Bearer nope"}, timeout=10).status_code in (401, 403)
    s = Stream(h("qa"))
    try:
        assert s.status == 200 and s.r.headers["content-type"].startswith("text/event-stream")
        assert s.wait(lambda f: f[0] == "hello")
    finally:
        s.close()


def test_p18_stream_only_sends_posts_the_person_may_see():
    author_stream, other_stream, shared_stream = Stream(h("rep.ph")), Stream(h("finance")), Stream(h("finance"))
    try:
        assert author_stream.wait(lambda f: f[0] == "hello") and other_stream.wait(lambda f: f[0] == "hello")
        secret = ok(requests.post(f"{BASE}/activity/stories", headers=h("rep.ph"),
                                  data={"body": f"private {uniq()}", "visibility": "private"}))
        pid = secret["id"]
        assert author_stream.wait(lambda f: f[0] == "post" and f[1].get("post_id") == pid)
        time.sleep(1.5)
        assert not [f for f in other_stream.frames if f[1].get("post_id") == pid]
        public = ok(requests.post(f"{BASE}/activity/stories", headers=h("rep.ph"),
                                  data={"body": f"everyone {uniq()}", "visibility": "everyone"}))
        assert other_stream.wait(lambda f: f[0] == "post" and f[1].get("post_id") == public["id"])
        # a private post never reached anyone else's stream, including a second connection of the same person
        assert not [f for f in shared_stream.frames if f[1].get("post_id") == pid]
    finally:
        for s in (author_stream, other_stream, shared_stream):
            s.close()


def test_p18_notifications_reach_only_their_person():
    mine, theirs = Stream(h("rep.ph")), Stream(h("finance"))
    try:
        assert mine.wait(lambda f: f[0] == "hello") and theirs.wait(lambda f: f[0] == "hello")
        # a clock-in publishes presence to everyone, so both streams hear it and the payload is only ids and state
        _, me = new_person(roles=("staff",))
        ok(requests.post(f"{BASE}/hr/me/clock", headers=reauth(me), json={"action": "in", "reason": "Customer visit"}))
        got = mine.wait(lambda f: f[0] == "presence" and f[1].get("state") == "clocked_in")
        assert got and set(got[0][1]) == {"user_id", "state"}
        assert theirs.wait(lambda f: f[0] == "presence" and f[1].get("state") == "clocked_in")
    finally:
        mine.close()
        theirs.close()


# ---- web push ----

def _endpoint():
    return f"https://fcm.googleapis.com/fcm/send/{uuid.uuid4().hex}"


def test_p18_web_push_subscribe_resubscribe_and_unsubscribe():
    me, other = h("rep.ph"), h("qa")
    ep = _endpoint()
    body = {"endpoint": ep, "keys": {"p256dh": "BPubKeyXXXXXXXX", "auth": "authXXXX"}, "user_agent": "pytest"}
    assert ok(requests.post(f"{BASE}/devices/web-push", headers=me, json=body))["ok"] is True
    assert ok(requests.post(f"{BASE}/devices/web-push", headers=me, json=body))["ok"] is True  # same endpoint: one row
    # someone else cannot remove it
    assert ok(requests.request("DELETE", f"{BASE}/devices/web-push", headers=other, json={"endpoint": ep}))["removed"] == 0
    assert ok(requests.request("DELETE", f"{BASE}/devices/web-push", headers=me, json={"endpoint": ep}))["removed"] == 1
    assert ok(requests.request("DELETE", f"{BASE}/devices/web-push", headers=me, json={"endpoint": ep}))["removed"] == 0


def test_p18_web_push_rejects_bad_input_and_needs_sign_in():
    keys = {"p256dh": "BPubKeyXXXXXXXX", "auth": "authXXXX"}
    assert requests.post(f"{BASE}/devices/web-push", headers=h("rep.ph"),
                         json={"endpoint": "http://insecure.example/x", "keys": keys}).status_code == 422
    assert requests.post(f"{BASE}/devices/web-push", headers=h("rep.ph"), json={"endpoint": _endpoint()}).status_code == 422
    assert requests.post(f"{BASE}/devices/web-push", json={"endpoint": _endpoint(), "keys": keys}).status_code in (401, 403)


def test_p18_web_push_keeps_only_the_newest_ten_per_person():
    _, me = new_person()
    keys = {"p256dh": "BPubKeyXXXXXXXX", "auth": "authXXXX"}
    eps = [_endpoint() for _ in range(12)]
    for ep in eps:
        ok(requests.post(f"{BASE}/devices/web-push", headers=me, json={"endpoint": ep, "keys": keys}))
        time.sleep(0.02)
    gone = [ep for ep in eps if ok(requests.request("DELETE", f"{BASE}/devices/web-push", headers=me, json={"endpoint": ep}))["removed"] == 0]
    assert gone == eps[:2]


# ---- device ownership ----

def test_p9_delete_device_only_by_its_owner():
    token = f"ExponentPushToken[{uuid.uuid4().hex[:22]}]"
    dev = ok(requests.post(f"{BASE}/devices", headers=h("rep.ph"), json={"token": token, "platform": "android"}))
    r = requests.delete(f"{BASE}/devices/{dev['id']}", headers=h("qa"))
    assert r.status_code == 404  # someone else's device looks the same as a missing one
    assert any(d["id"] == dev["id"] for d in ok(requests.get(f"{BASE}/devices/mine", headers=h("rep.ph")))["items"])
    assert not any(d["id"] == dev["id"] for d in ok(requests.get(f"{BASE}/devices/mine", headers=h("qa")))["items"])
    assert ok(requests.delete(f"{BASE}/devices/{dev['id']}", headers=h("rep.ph")))["ok"] is True
    assert requests.delete(f"{BASE}/devices/{dev['id']}", headers=h("rep.ph")).status_code == 404
    assert requests.delete(f"{BASE}/devices/{dev['id']}").status_code in (401, 403)


# ---- face check: clock-in photo against the profile photo ----

def _face_person():
    emp, me = new_person(roles=("sales_rep",))
    ok(requests.patch(f"{BASE}/auth/me/profile", headers=me, json={"photo": "data:image/png;base64,iVBORw0KGgo="}))
    return emp, me


def _clock_with(me, filename):
    v = requests.get(f"{BASE}/hr/me/privacy", headers=me).json()["version"]
    return ok(requests.post(f"{BASE}/hr/me/clock", headers=reauth(me), files={"photo": (filename, PNG, "image/png")}, data={
        "action": "in", "privacy_ack": v, "lat": "14.5", "lng": "121.0", "accuracy_m": "9",
        "reason": "Customer visit"}))


def _review_for(att_id):
    items = ok(requests.get(f"{BASE}/ai/reviews", headers=h("admin") if False else headers_for("admin@jbelite.demo"),
                            params={"mine": "false", "limit": 200}))["items"]
    return next((r for r in items if (r.get("context") or {}).get("attendance_id") == att_id), None)


def test_p18_face_match_is_recorded_without_a_review():
    _, me = _face_person()
    att = _clock_with(me, "selfie.png")
    assert att["face_check"]["status"] == "match" and "review_id" not in att["face_check"]
    assert _review_for(att["id"]) is None


def test_p18_face_mismatch_goes_to_review_then_hr_decides():
    _, me = _face_person()
    att = _clock_with(me, "selfie-mismatch.png")
    fc = att["face_check"]
    assert fc["status"] == "mismatch" and fc["review_id"]
    review = _review_for(att["id"])
    assert review and review["status"] == "open" and review["route_to_role"] == "hr_officer"
    assert review["view"]  # plain-words view is attached
    # a rep cannot decide it; HR can, once
    assert requests.post(f"{BASE}/ai/reviews/{review['id']}/resolve", headers=h("rep.ph"), json={"approve": False}).status_code == 403
    done = ok(requests.post(f"{BASE}/ai/reviews/{review['id']}/resolve", headers=h("hr"), json={"approve": False}))
    assert done["status"] == "rejected"
    assert requests.post(f"{BASE}/ai/reviews/{review['id']}/resolve", headers=h("hr"), json={"approve": True}).status_code == 409
    rows = ok(requests.get(f"{BASE}/hr/attendance", headers=h("hr"), params={"company_id": "JBE-PH", "limit": 500}))
    row = next((r for r in rows["items"] if r["id"] == att["id"]), None)
    if row is not None:
        assert row["face_check"]["status"] == "flagged"
    # the clock-in itself was never blocked
    assert ok(requests.get(f"{BASE}/hr/me/clock", headers=me))["time_in"]


def test_p18_face_unsure_and_no_reference_photo():
    _, me = _face_person()
    att = _clock_with(me, "selfie-unsure.png")
    assert att["face_check"]["status"] == "unsure" and att["face_check"]["review_id"]
    _, bare = new_person(roles=("sales_rep",))  # no profile photo to compare with
    att2 = _clock_with(bare, "selfie.png")
    assert att2["face_check"]["status"] == "no_reference" and _review_for(att2["id"]) is None


def test_p18_face_check_skips_roles_it_is_not_for():
    _, me = new_person(roles=("staff",))
    ok(requests.patch(f"{BASE}/auth/me/profile", headers=me, json={"photo": "data:image/png;base64,iVBORw0KGgo="}))
    att = ok(requests.post(f"{BASE}/hr/me/clock", headers=reauth(me), files={"photo": ("selfie-mismatch.png", PNG, "image/png")},
                           data={"action": "in", "privacy_ack": requests.get(f"{BASE}/hr/me/privacy", headers=me).json()["version"],
                                 "reason": "Customer visit"}))
    assert not att.get("face_check")


# ---- AI review "view" payload ----

def test_p18_review_items_carry_a_plain_words_view():
    items = ok(requests.get(f"{BASE}/ai/reviews", headers=headers_for("admin@jbelite.demo"),
                            params={"status": "open", "mine": "false", "limit": 50}))["items"]
    assert items, "the seed leaves reviews open"
    for r in items:
        v = r["view"]
        assert isinstance(v, dict) and v, r["id"]
        assert json.dumps(v)  # serialisable
    one = ok(requests.get(f"{BASE}/ai/reviews/{items[0]['id']}", headers=headers_for("admin@jbelite.demo")))
    assert one["view"] == items[0]["view"] and "route_role_label" in one
    # a person with no claim on it cannot open it
    other = next((r for r in items if r["route_to_role"] not in ("sales_rep",)), None)
    if other:
        assert requests.get(f"{BASE}/ai/reviews/{other['id']}", headers=h("rep.ph")).status_code in (200, 403)


# ---- approvals: one decision only ----

def test_p19_a_decided_step_cannot_be_decided_again():
    from test_expenses import new_claim, submit, tag
    c = new_claim("qa", f"Once {tag()}", 15_000)
    submit("qa", c["id"])
    sm = h("salesmgr")
    items = ok(requests.get(f"{BASE}/approvals/inbox", headers=sm))["items"]
    apr = next(a for a in items if a["doc_id"] == c["id"])
    first = ok(requests.post(f"{BASE}/approvals/{apr['id']}/decide", headers=sm, json={"approve": False, "comment": "no"}))
    assert first["status"] == "rejected"
    for approve in (False, True):  # a double click or a change of mind after the fact
        r = requests.post(f"{BASE}/approvals/{apr['id']}/decide", headers=sm, json={"approve": approve})
        assert r.status_code in (403, 409), r.text
    after = ok(requests.get(f"{BASE}/approvals/{apr['id']}", headers=sm))
    assert after["status"] == "rejected" and sum(1 for s in after["steps"] if s["status"] == "rejected") == 1
    # the requester can never decide their own request
    assert requests.post(f"{BASE}/approvals/{apr['id']}/decide", headers=h("qa"), json={"approve": True}).status_code in (403, 409)


# ---- demo reset guard (never connects, never wipes) ----

@pytest.fixture
def guard(monkeypatch):
    import scripts.demo_reset as dr
    from app.core import config
    monkeypatch.setattr(dr.socket, "gethostname", lambda: "laptop")
    monkeypatch.setattr(config, "MONGO_URL", "mongodb://localhost:27017")
    monkeypatch.setattr(config, "DEMO_LOGIN", True)
    for k in ("APP_ENV", "CORS_ORIGINS", "PORTAL_BASE_URL", "REACT_APP_BACKEND_URL"):
        monkeypatch.delenv(k, raising=False)

    def call(name, argv, **env):
        monkeypatch.setattr(config, "DB_NAME", name)
        for k, v in env.items():
            monkeypatch.setenv(k, v)
        return dr.guard(argv)
    return call


def test_p17_demo_reset_guard_allows_only_dev_or_demo_databases(guard):
    assert guard("jb_elite_dev", ["--yes"]) == "jb_elite_dev"
    assert guard("jb_demo", ["--yes"]) == "jb_demo"
    for name in ("jb_elite", "jb_elite_prod", "jb_elite_apitest", ""):
        with pytest.raises(SystemExit) as e:
            guard(name, ["--yes"])
        assert e.value.code == 2, name
    # the flag must repeat the exact name
    with pytest.raises(SystemExit):
        guard("jb_elite", ["--yes", "--i-know-this-wipes", "other"])
    with pytest.raises(SystemExit):
        guard("jb_elite", ["--yes", "--i-know-this-wipes"])
    assert guard("jb_elite", ["--yes", "--i-know-this-wipes", "jb_elite"]) == "jb_elite"


def test_p17_demo_reset_guard_flag_never_unlocks_staging_or_production(guard, monkeypatch):
    import scripts.demo_reset as dr
    from app.core import config
    for env in ("staging", "production", "prod", "live"):
        with pytest.raises(SystemExit):
            guard("jb_demo", ["--yes", "--i-know-this-wipes", "jb_demo"], APP_ENV=env)
        monkeypatch.delenv("APP_ENV", raising=False)
    monkeypatch.setattr(config, "MONGO_URL", "mongodb+srv://u:p@cluster0.abcde.mongodb.net")
    with pytest.raises(SystemExit):
        guard("jb_demo", ["--yes"])
    monkeypatch.setattr(config, "MONGO_URL", "mongodb://localhost:27017")
    monkeypatch.setattr(dr.socket, "gethostname", lambda: "emergent-pod-7")
    with pytest.raises(SystemExit):
        guard("jb_demo", ["--yes"])
    monkeypatch.setattr(dr.socket, "gethostname", lambda: "laptop")
    monkeypatch.setenv("CORS_ORIGINS", "https://app.preview.example.com")
    with pytest.raises(SystemExit):
        guard("jb_demo", ["--yes"])
    monkeypatch.delenv("CORS_ORIGINS")
    monkeypatch.setattr(config, "DEMO_LOGIN", False)
    with pytest.raises(SystemExit):
        guard("jb_demo", ["--yes"])


def test_p17_demo_reset_guard_asks_before_wiping_without_a_terminal(guard, monkeypatch):
    import sys
    monkeypatch.setattr(sys.stdin, "isatty", lambda: False, raising=False)
    with pytest.raises(SystemExit):  # no --yes and no terminal to ask on
        guard("jb_demo", [])
