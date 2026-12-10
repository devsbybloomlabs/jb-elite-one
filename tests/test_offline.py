"""P20 offline first: writes sent later through /sync/batch keep the time they were done (`captured_at`), late or
skewed ones are flagged, conflicts are kept with a reason, and nobody can act on another person's record by batch."""

import uuid
from datetime import datetime, timedelta, timezone

import requests

from conftest import BASE, reauth
from p1_helpers import h, ok
from test_field import PIN_0003, plan
from test_hr import new_person
from test_service_ops import book, make_ticket, new_machine


def ago(**kw) -> str:
    return (datetime.now(timezone.utc) - timedelta(**kw)).isoformat()


def ts(v: str) -> datetime:
    d = datetime.fromisoformat(v.replace("Z", "+00:00"))
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def batch(headers, kind, data, captured_at=None, cid=None):
    item = {"client_uuid": cid or f"t-{uuid.uuid4().hex}", "kind": kind, "data": data}
    if captured_at:
        item["captured_at"] = captured_at
    return ok(requests.post(f"{BASE}/sync/batch", headers=headers, json={"items": [item]}))["items"][0]


def new_task(who="rep.ph") -> dict:
    # written two hours ago (offline), so the offline ticks below come after it, as they would on a phone
    return ok(requests.post(f"{BASE}/comms/tasks", headers=h(who), json={"title": f"Offline task {uuid.uuid4().hex[:6]}",
                                                                       "captured_at": ago(hours=2)}))


def test_p20_task_done_offline_keeps_its_time_and_says_so():
    t = new_task()
    cap = ago(minutes=40)
    r = batch(h("rep.ph"), "task_done", {"task_id": t["id"]}, cap)
    assert r["status"] == "sent" and r["offline"]["age_s"] >= 40 * 60 - 5
    task = next(x for x in ok(requests.get(f"{BASE}/comms/tasks", headers=h("rep.ph"), params={"q": t["title"], "status": "done"}))["items"]
                if x["id"] == t["id"])
    assert abs((ts(task["done_at"]) - ts(cap)).total_seconds()) < 2


def test_p20_earlier_offline_done_wins_and_is_reported_as_conflict():
    t = new_task()
    ok(requests.post(f"{BASE}/comms/tasks/{t['id']}/done", headers=h("rep.ph")))
    r = batch(h("rep.ph"), "task_done", {"task_id": t["id"]}, ago(hours=1))
    assert r["status"] == "sent" and r.get("conflict")


def test_p20_resent_item_is_a_duplicate_with_the_same_answer():
    t = new_task()
    cid = f"t-{uuid.uuid4().hex}"
    first = batch(h("rep.ph"), "task_done", {"task_id": t["id"]}, ago(minutes=10), cid=cid)
    again = batch(h("rep.ph"), "task_done", {"task_id": t["id"]}, ago(minutes=10), cid=cid)
    assert first["status"] == "sent" and again["status"] == "duplicate" and again["server_id"] == first["server_id"]


def test_p20_batch_cannot_touch_someone_elses_task_or_visit():
    t = new_task("rep.ph")
    r = batch(h("rep.th"), "task_done", {"task_id": t["id"]}, ago(minutes=5))
    assert r["status"] == "failed"
    v = plan(purpose="Offline other rep")
    r = batch(h("rep.th"), "visit_check_in", {"visit_id": v["id"], "lat": PIN_0003[0], "lng": PIN_0003[1]}, ago(minutes=5))
    assert r["status"] == "failed"


def test_p20_batch_kind_needs_its_module():
    _, staff = new_person(roles=("staff",))  # no comms, field or service access
    t = new_task("rep.ph")
    for kind, data in (("task_done", {"task_id": t["id"]}), ("visit_check_in", {"visit_id": "x", "lat": 1, "lng": 1}),
                       ("wo_check_in", {"work_order_id": "x", "lat": 1, "lng": 1})):
        r = batch(staff, kind, data, ago(minutes=5))
        assert r["status"] == "failed" and "access" in r["error"].lower(), (kind, r)


def test_p20_visit_check_in_and_out_offline_keep_times_and_repeat_is_kept_as_conflict():
    v = plan(purpose="Offline visit")
    lat, lng = PIN_0003[0] + 0.0005, PIN_0003[1]
    cin, cout = ago(minutes=50), ago(minutes=20)
    r = batch(h("rep.ph"), "visit_check_in", {"visit_id": v["id"], "lat": lat, "lng": lng, "accuracy_m": 12}, cin)
    assert r["status"] == "sent" and r["offline"]
    r = batch(h("rep.ph"), "visit_check_out", {"visit_id": v["id"]}, cout)
    assert r["status"] == "sent"
    got = ok(requests.get(f"{BASE}/field/visits/{v['id']}", headers=h("rep.ph")))
    assert abs((ts(got["checkin"]["at"]) - ts(cin)).total_seconds()) < 2
    r = batch(h("rep.ph"), "visit_check_in", {"visit_id": v["id"], "lat": lat, "lng": lng}, ago(minutes=10))
    assert r["status"] == "sent" and r.get("conflict")


def test_p20_work_order_check_in_offline_only_by_its_engineer():
    t = make_ticket(new_machine())
    wo = book(t["id"])
    cust = new_machine()["customer"]
    data = {"work_order_id": wo["id"], "lat": cust["lat"], "lng": cust["lng"], "accuracy_m": 10}
    assert batch(h("fse.th"), "wo_check_in", data, ago(minutes=15))["status"] == "failed"
    r = batch(h("fse.ph"), "wo_check_in", data, ago(minutes=15))
    assert r["status"] == "sent" and r["offline"]


def test_p20_old_write_is_kept_but_flagged_late_and_queued_for_review():
    word = f"Late{uuid.uuid4().hex[:6]}"
    r = batch(h("rep.ph"), "story", {"body": f"Old offline note {word}"}, ago(hours=80))
    assert r["status"] == "sent" and "offline_late" in r["offline"]["flags"]
    reviews = ok(requests.get(f"{BASE}/ai/reviews", headers=h("salesmgr"), params={"limit": 200}))
    assert r["server_id"] in str(reviews)


def test_p20_phone_clock_ahead_is_clamped_and_flagged():
    r = batch(h("rep.ph"), "story", {"body": f"Skewed {uuid.uuid4().hex[:6]}"},
              (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat())
    assert r["status"] == "sent" and "clock_skew" in r["offline"]["flags"]


def test_p20_unreadable_captured_at_is_refused():
    r = requests.post(f"{BASE}/hr/me/clock", headers=reauth(h("finance")), json={"action": "in", "captured_at": "yesterday-ish"})
    assert r.status_code == 422


# ---- security fixes: an offline time must never change pay without HR ----

def _reviews_mention(ref: str) -> bool:
    return ref in str(ok(requests.get(f"{BASE}/ai/reviews", headers=h("hr"), params={"limit": 300})))


def test_p20_sec_earlier_offline_clock_in_never_overwrites_a_recorded_time_in():
    _, me = new_person()
    first = ok(requests.post(f"{BASE}/hr/me/clock", headers=reauth(me), json={"action": "in", "reason": "t"}))
    r = ok(requests.post(f"{BASE}/hr/me/clock", headers=reauth(me), json={"action": "in", "captured_at": ago(minutes=60)}))
    assert r.get("conflict") and "until HR changes it" in r["conflict"]
    today = ok(requests.get(f"{BASE}/hr/me/attendance", headers=me))["today"]
    assert today["time_in"] == first["time_in"]  # unchanged
    assert _reviews_mention(first["id"])


def test_p20_sec_offline_clock_in_for_an_earlier_day_is_not_written_and_goes_to_hr():
    emp, me = new_person()
    old = ago(days=2)
    r = ok(requests.post(f"{BASE}/hr/me/clock", headers=reauth(me), json={"action": "in", "captured_at": old}))
    assert r.get("conflict") and "earlier day" in r["conflict"]
    day = ts(old).astimezone(timezone(timedelta(hours=8))).date().isoformat()
    rows = ok(requests.get(f"{BASE}/hr/me/attendance", headers=me, params={"month": day[:7]}))["items"]
    assert not any(x["date"] == day and x.get("time_in") for x in rows)
    assert _reviews_mention(emp["id"])


def test_p20_sec_batch_clock_follows_the_same_rules():
    _, me = new_person()
    r = batch(me, "clock", {"action": "in"}, ago(days=3))
    assert r["status"] == "sent" and "earlier day" in (r.get("conflict") or "")


def test_p20_sec_offline_clock_in_that_dodges_lateness_is_kept_but_flagged_for_hr():
    import pytest
    ph = timezone(timedelta(hours=8))
    local = datetime.now(ph)
    if local.hour == 0 and local.minute < 30:
        pytest.skip("too close to midnight for a same-day capture 20 minutes ago")
    pol = ok(requests.get(f"{BASE}/admin/rules/attendance_policy", headers=h("admin")))["value"]
    start = (local - timedelta(minutes=10)).strftime("%H:%M")  # shift began between capture and arrival
    requests.put(f"{BASE}/admin/rules/attendance_policy", headers=h("admin"),
                 json={"value": {**pol, "shift_start": start, "grace_minutes": 0}, "reason": "test"})
    try:
        _, me = new_person()
        r = ok(requests.post(f"{BASE}/hr/me/clock", headers=reauth(me), json={"action": "in", "captured_at": ago(minutes=20)}))
        assert r["status"] == "present" and "offline_on_time" in r["clock_in_flags"] and r["clock_in_status"] == "flagged"
        assert r.get("review") and not r.get("conflict") and _reviews_mention(r["id"])
    finally:
        requests.put(f"{BASE}/admin/rules/attendance_policy", headers=h("admin"), json={"value": pol, "reason": "test restore"})


# ---- UX review fixes ----

def test_p20_offline_review_reads_as_a_persons_check_with_local_times_and_a_link():
    emp, me = new_person()
    ok(requests.post(f"{BASE}/hr/me/clock", headers=reauth(me), json={"action": "in", "captured_at": ago(days=2)}))
    items = ok(requests.get(f"{BASE}/ai/reviews", headers=h("hr"), params={"action": "offline_review", "mine": "false", "limit": 200}))["items"]
    assert items and all(i["action"] == "offline_review" for i in items)
    mine = next(i for i in items if i["context"].get("user_id") == emp["user_id"])
    v = mine["view"]
    assert v["framing"] == "check" and v["sources"][0]["link"] == "/hr/attendance"
    rows = {r["label"]: r["value"] for r in v["proposal"]["rows"]}
    import re
    assert rows["What"] == "Clock-in or clock-out" and not re.search(r"\d{4}-\d{2}-\d{2}", rows["Done at"])
    assert re.search(r"\d{1,2}:\d{2} (AM|PM)$", rows["Done at"])  # Manila time, like "Tue 8 Dec, 2:28 AM"
    assert v["reasons"][0].startswith("A clock-in at") and "Your record" not in " ".join(v["reasons"])  # written for HR


def test_p20_refusals_in_the_outbox_are_plain_words():
    r = batch(h("finance"), "clock", {"action": "in", "privacy_ack": 5}, ago(minutes=5))
    assert r["status"] == "failed" and "pydantic" not in r["error"] and "privacy ack" in r["error"]


def test_p20_system_posts_for_offline_actions_carry_the_offline_note():
    t = new_task()
    batch(h("rep.ph"), "task_done", {"task_id": t["id"]}, ago(minutes=30))
    feed = ok(requests.get(f"{BASE}/activity/feed", headers=h("rep.ph"), params={"scope": "mine", "kind": "task", "limit": 100}))["items"]
    post = next(p for p in feed if any(ref.get("id") == t["id"] for ref in p.get("refs") or []))
    assert post.get("offline") and post["offline"]["age_s"] >= 30 * 60 - 5
