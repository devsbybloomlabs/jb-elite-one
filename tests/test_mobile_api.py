"""P9 backend for the mobile app: idempotent writes for the offline queue (MOB-05), device tokens and push fan-out
(MOB-04), visit reminders, and background location with consent and work hours (MOB-06)."""

import hashlib
import os
import time
import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import requests
from pymongo import MongoClient

from conftest import BASE
from p1_helpers import h, ok

MONGO = MongoClient(os.environ.get("MONGO_URL", "mongodb://localhost:27017"), tz_aware=True)[os.environ.get("DB_NAME", "jb_elite")]
TZ = ZoneInfo(os.environ.get("TIMEZONE", "Asia/Manila"))


def tag() -> str:
    return uuid.uuid4().hex[:10]


def uid_of(who: str) -> str:
    return MONGO.users.find_one({"email": f"{who}@jbelite.demo"})["_id"]


# ---- idempotency (MOB-05) ----

def test_mob05_replay_returns_first_answer_without_running_twice():
    key = f"k-{tag()}"
    body = {"customer_code": MONGO.customers.find_one({"active": {"$ne": False}, "company_id": "JBE-PH"})["code"],
            "purpose": f"Idem visit {tag()}"}
    hdr = {**h("rep.ph"), "Idempotency-Key": key}
    a = requests.post(f"{BASE}/field/visits", json=body, headers=hdr)
    b = requests.post(f"{BASE}/field/visits", json=body, headers=hdr)
    assert a.status_code == b.status_code == 200, a.text
    assert a.json()["id"] == b.json()["id"] and b.headers.get("Idempotent-Replay") == "true"
    assert MONGO.visits.count_documents({"purpose": body["purpose"]}) == 1


def test_mob05_same_key_other_route_refused_and_other_user_not_replayed():
    key = f"k-{tag()}"
    body = {"customer_code": MONGO.customers.find_one({"active": {"$ne": False}, "company_id": "JBE-PH"})["code"],
            "purpose": f"Idem visit {tag()}"}
    ok(requests.post(f"{BASE}/field/visits", json=body, headers={**h("rep.ph"), "Idempotency-Key": key}))
    r = requests.post(f"{BASE}/notifications/read-all", headers={**h("rep.ph"), "Idempotency-Key": key})
    assert r.status_code == 422
    # another user with the same key runs their own request
    r2 = requests.post(f"{BASE}/field/visits", json={**body, "purpose": body["purpose"] + " mgr"},
                       headers={**h("salesmgr"), "Idempotency-Key": key})
    assert r2.status_code == 200 and r2.headers.get("Idempotent-Replay") is None


def test_mob05_refusals_are_not_stored_so_retry_with_the_same_key_runs_again():
    key = f"k-{tag()}"
    hdr = {**h("rep.ph"), "Idempotency-Key": key}
    a = requests.post(f"{BASE}/field/visits", json={"customer_code": "NOPE-0000"}, headers=hdr)
    b = requests.post(f"{BASE}/field/visits", json={"customer_code": "NOPE-0000"}, headers=hdr)
    assert a.status_code == b.status_code and a.status_code in (400, 404, 422)
    assert b.headers.get("Idempotent-Replay") is None  # ran again, not replayed
    # once the reason is fixed, the same key succeeds (the phone's Retry keeps its key)
    body = {"customer_code": MONGO.customers.find_one({"active": {"$ne": False}, "company_id": "JBE-PH"})["code"],
            "purpose": f"Idem retry {tag()}"}
    c = requests.post(f"{BASE}/field/visits", json=body, headers=hdr)
    assert c.status_code == 200, c.text
    d = requests.post(f"{BASE}/field/visits", json=body, headers=hdr)
    assert d.headers.get("Idempotent-Replay") == "true" and d.json()["id"] == c.json()["id"]
    assert requests.post(f"{BASE}/field/visits", json={}, headers={**h("rep.ph"), "Idempotency-Key": "short"}).status_code == 400


def _rid(who: str, key: str) -> str:
    return hashlib.sha256(f"access:{uid_of(who)}|{key}".encode()).hexdigest()


def test_mob05_running_key_waits_then_409_and_abandoned_rows_are_replaced():
    body = {"customer_code": MONGO.customers.find_one({"active": {"$ne": False}, "company_id": "JBE-PH"})["code"],
            "purpose": f"Idem running {tag()}"}
    # still running (fresh row): the replay waits a few seconds, then 409
    key = f"k-{tag()}"
    MONGO.idempotency_keys.insert_one({"_id": _rid("rep.ph", key), "target": "POST /api/field/visits", "state": "running",
                                       "at": datetime.now(timezone.utc)})
    t0 = time.monotonic()
    r = requests.post(f"{BASE}/field/visits", json=body, headers={**h("rep.ph"), "Idempotency-Key": key})
    assert r.status_code == 409 and time.monotonic() - t0 >= 4
    MONGO.idempotency_keys.delete_one({"_id": _rid("rep.ph", key)})
    # abandoned (process died mid-request): treated as free, the request runs
    key2 = f"k-{tag()}"
    MONGO.idempotency_keys.insert_one({"_id": _rid("rep.ph", key2), "target": "POST /api/field/visits", "state": "running",
                                       "at": datetime.now(timezone.utc) - timedelta(minutes=10)})
    r2 = requests.post(f"{BASE}/field/visits", json=body, headers={**h("rep.ph"), "Idempotency-Key": key2})
    assert r2.status_code == 200, r2.text
    assert MONGO.idempotency_keys.find_one({"_id": _rid("rep.ph", key2)})["state"] == "done"


# ---- devices and push (MOB-04) ----

def test_mob04_register_device_and_push_fans_out_to_it():
    token = f"ExponentPushToken[{tag()}{tag()}]"
    d = ok(requests.post(f"{BASE}/devices", headers=h("rep.ph"), json={"token": token, "platform": "ios", "app_version": "1.0.0"}))
    assert d["platform"] == "ios"
    assert token not in str(ok(requests.get(f"{BASE}/devices/mine", headers=h("rep.ph"))))  # token never echoed back
    assert any(x["id"] == d["id"] for x in ok(requests.get(f"{BASE}/devices/mine", headers=h("rep.ph")))["items"])
    assert requests.post(f"{BASE}/devices", headers=h("rep.ph"), json={"token": "not-a-token", "platform": "ios"}).status_code == 422
    # a visit reminder is a "visit" notification, which the mobile_push rule always pushes
    rep = uid_of("rep.ph")
    cust = MONGO.customers.find_one({"active": {"$ne": False}, "company_id": "JBE-PH"})
    v = ok(requests.post(f"{BASE}/field/visits", headers=h("rep.ph"), json={
        "customer_code": cust["code"], "purpose": f"Reminder {tag()}",
        "planned_at": (datetime.now(timezone.utc) + timedelta(minutes=30)).isoformat()}))
    r = ok(requests.post(f"{BASE}/admin/jobs/visit_reminders/run", headers=h("admin")))
    assert r["status"] == "ok", r
    assert MONGO.visits.find_one({"_id": v["id"]})["reminded_at"]
    push = MONGO.outbox.find_one({"channel": "push", "to": rep, "meta.link": f"/field/visits/{v['id']}"})
    assert push and push["devices"] >= 1
    # a second run does not remind again
    ok(requests.post(f"{BASE}/admin/jobs/visit_reminders/run", headers=h("admin")))
    assert MONGO.outbox.count_documents({"channel": "push", "meta.link": f"/field/visits/{v['id']}"}) == 1
    assert ok(requests.post(f"{BASE}/devices/unregister", headers=h("rep.ph"), json={"token": token}))["removed"] == 1


def test_mob04_a_token_moves_to_the_latest_user():
    token = f"ExponentPushToken[{tag()}{tag()}]"
    ok(requests.post(f"{BASE}/devices", headers=h("rep.ph"), json={"token": token, "platform": "android"}))
    ok(requests.post(f"{BASE}/devices", headers=h("salesmgr"), json={"token": token, "platform": "android"}))
    assert MONGO.devices.find_one({"token": token})["user_id"] == uid_of("salesmgr")
    assert ok(requests.post(f"{BASE}/devices/unregister", headers=h("rep.ph"), json={"token": token}))["removed"] == 0
    MONGO.devices.delete_one({"token": token})


# ---- background location (MOB-06) ----

def _past_workday(weeks: int = 3):
    d = datetime.now(TZ).date() - timedelta(weeks=weeks)
    while d.weekday() != 2:  # a Wednesday
        d -= timedelta(days=1)
    return d


def _local(d, hh, mm=0):
    return datetime(d.year, d.month, d.day, hh, mm, tzinfo=TZ).isoformat()


def test_mob06_consent_needed_and_only_field_roles():
    MONGO.location_consents.delete_one({"user_id": uid_of("rep.ph")})
    pts = {"points": [{"lat": 14.55, "lng": 121.02, "accuracy_m": 10, "at": datetime.now(timezone.utc).isoformat()}]}
    assert requests.post(f"{BASE}/location/pings", headers=h("rep.ph"), json=pts).status_code == 403
    c = ok(requests.get(f"{BASE}/location/consent", headers=h("rep.ph")))
    assert c["eligible"] is True and c["granted"] is False and "while you are clocked in" in c["text"]
    assert requests.post(f"{BASE}/location/consent", headers=h("finance"), json={"granted": True}).status_code == 403
    assert requests.post(f"{BASE}/location/consent", headers=h("rep.ph"), json={"granted": True, "version": "old"}).status_code == 409
    assert ok(requests.post(f"{BASE}/location/consent", headers=h("rep.ph"), json={"granted": True}))["granted"] is True
    assert ok(requests.post(f"{BASE}/location/consent", headers=h("rep.ph"), json={"granted": False}))["granted"] is False
    assert requests.post(f"{BASE}/location/pings", headers=h("rep.ph"), json=pts).status_code == 403


@contextmanager
def clocked(user_id, day, time_in=(8, 0), time_out=(17, 0)):
    """MOB-06 keeps points only while clocked in: give the user an attendance row for a past day (restored after)."""
    emp = MONGO.employees.find_one({"user_id": user_id}, {"_id": 1})
    assert emp, f"{user_id} has no employee record"
    key = {"employee_id": emp["_id"], "date": day.isoformat()}
    before = MONGO.attendance.find_one(key)
    t_in = datetime(day.year, day.month, day.day, *time_in, tzinfo=TZ).astimezone(timezone.utc)
    t_out = datetime(day.year, day.month, day.day, *time_out, tzinfo=TZ).astimezone(timezone.utc) if time_out else None
    MONGO.attendance.update_one(key, {"$set": {"user_id": user_id, "time_in": t_in, "time_out": t_out, "status": "present"},
                                      "$setOnInsert": {"source": "test_mob06"}}, upsert=True)
    try:
        yield
    finally:
        if before:
            MONGO.attendance.replace_one({"_id": before["_id"]}, before)
        else:
            MONGO.attendance.delete_one(key)


def _clear_day(user_id, day):
    start = datetime(day.year, day.month, day.day, tzinfo=TZ)
    MONGO.location_pings.delete_many({"user_id": user_id, "at": {"$gte": start, "$lt": start + timedelta(days=1)}})


def test_mob06_points_kept_only_inside_work_hours_and_latest_position_updated():
    rep = uid_of("rep.ph")
    ok(requests.post(f"{BASE}/location/consent", headers=h("rep.ph"), json={"granted": True}))
    day = _past_workday()
    # consent given "before" that day, so its points may be stored
    MONGO.location_consents.update_one({"user_id": rep}, {"$set": {"at": datetime(day.year, day.month, day.day, tzinfo=TZ) - timedelta(days=1)}})
    _clear_day(rep, day)
    lat = 14.5 + int(tag()[:4], 16) / 1e6
    pts = {"points": [
        {"lat": lat, "lng": 121.0, "accuracy_m": 12, "at": _local(day, 10, 0)},
        {"lat": lat, "lng": 121.001, "accuracy_m": 12, "at": _local(day, 10, 5)},
        {"lat": lat, "lng": 121.002, "accuracy_m": 12, "at": _local(day, 10, 5)},   # same minute: thinned
        {"lat": lat, "lng": 121.003, "accuracy_m": 12, "at": _local(day, 3, 0)},    # night: dropped
        {"lat": lat, "lng": 121.004, "accuracy_m": 12, "at": (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat()},
    ]}
    with clocked(rep, day):
        r = ok(requests.post(f"{BASE}/location/pings", headers=h("rep.ph"), json=pts))
    assert r == {"stored": 2, "dropped": 3}, r
    assert MONGO.location_pings.count_documents({"user_id": rep, "lat": lat}) == 2
    pos = MONGO.engineer_positions.find_one({"user_id": rep, "source": "background", "lat": lat})
    assert pos and pos["lng"] == 121.001
    mine = ok(requests.get(f"{BASE}/location/me", headers=h("rep.ph"), params={"hours": 24 * 31}))
    assert mine["count"] >= 2
    idx = MONGO.location_pings.index_information()["at_1"]
    assert idx["expireAfterSeconds"] == 30 * 86400


def test_mob06_batch_limit():
    ok(requests.post(f"{BASE}/location/consent", headers=h("rep.ph"), json={"granted": True}))
    at = datetime.now(timezone.utc).isoformat()
    r = requests.post(f"{BASE}/location/pings", headers=h("rep.ph"),
                      json={"points": [{"lat": 1, "lng": 1, "at": at}] * 201})
    assert r.status_code == 422


def test_mob06_a_batch_sent_again_or_overlapping_stores_nothing_twice():
    rep = uid_of("rep.ph")
    ok(requests.post(f"{BASE}/location/consent", headers=h("rep.ph"), json={"granted": True}))
    day = _past_workday(2)
    MONGO.location_consents.update_one({"user_id": rep}, {"$set": {"at": datetime(day.year, day.month, day.day, tzinfo=TZ) - timedelta(days=1)}})
    _clear_day(rep, day)
    with clocked(rep, day):
        _batches_stored_once(rep, day)


def _batches_stored_once(rep, day):
    batch = {"points": [{"lat": 14.55, "lng": 121.0, "accuracy_m": 9, "at": _local(day, 11, m)} for m in (0, 1, 2)]}
    assert ok(requests.post(f"{BASE}/location/pings", headers=h("rep.ph"), json=batch)) == {"stored": 3, "dropped": 0}
    # the same batch again without a key (lost answer, older app): nothing new
    assert ok(requests.post(f"{BASE}/location/pings", headers=h("rep.ph"), json=batch)) == {"stored": 0, "dropped": 3}
    # with a key the second send is a replay of the first answer
    key = f"pings-{tag()}"
    nxt = {"points": [{"lat": 14.55, "lng": 121.0, "accuracy_m": 9, "at": _local(day, 11, 3)}]}
    a = requests.post(f"{BASE}/location/pings", headers={**h("rep.ph"), "Idempotency-Key": key}, json=nxt)
    b = requests.post(f"{BASE}/location/pings", headers={**h("rep.ph"), "Idempotency-Key": key}, json=nxt)
    assert a.json() == b.json() == {"stored": 1, "dropped": 0} and b.headers.get("Idempotent-Replay") == "true"
    # a later batch is thinned against what is already stored: 10 s after 11:03 is too close, 11:04 is kept
    later = {"points": [{"lat": 14.56, "lng": 121.0, "accuracy_m": 9, "at": _local(day, 11, 3).replace(":00+", ":10+")},
                        {"lat": 14.56, "lng": 121.0, "accuracy_m": 9, "at": _local(day, 11, 4)}]}
    assert ok(requests.post(f"{BASE}/location/pings", headers=h("rep.ph"), json=later)) == {"stored": 1, "dropped": 1}
    start = datetime(day.year, day.month, day.day, tzinfo=TZ)
    assert MONGO.location_pings.count_documents({"user_id": rep, "at": {"$gte": start, "$lt": start + timedelta(days=1)}}) == 5
