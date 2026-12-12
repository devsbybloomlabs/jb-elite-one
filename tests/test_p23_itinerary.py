"""P23 SOP step 1 and 7: the daily itinerary (plan, review and submit, change after submit) and the end-of-day check.

Each test makes a fresh person, so the day is empty when it starts."""

from datetime import date, datetime, timedelta, timezone

import requests

from conftest import BASE
from p1_helpers import ok
from test_hr import MONGO, new_person


def cust_code(company="JBE-PH") -> str:
    return MONGO.customers.find_one({"company_id": company, "active": {"$ne": False}}, sort=[("code", 1)])["code"]


def add(hd, **body):
    return requests.post(f"{BASE}/itinerary", headers=hd, json=body)


def test_plan_review_submit_and_change_after_submit():
    emp, hd = new_person(roles=("sales_rep",))
    day = ok(requests.get(f"{BASE}/itinerary", headers=hd))
    assert day["items"] == [] and day["submitted_at"] is None and day["editable"] is True
    d = day["today"]
    # submitting an empty day says what to add
    r = requests.post(f"{BASE}/itinerary/days/{d}/submit", headers=hd, json={})
    assert r.status_code == 422 and "at least one" in r.json()["detail"]
    meet = ok(add(hd, date=d, kind="meeting", title="Weekly sales huddle", location="JB Elite Makati", start="08:30",
                  end="09:00", description="Pipeline review"))
    assert meet["status"] == "planned" and meet["kind_label"] == "Meeting" and meet["start"] == "08:30"
    # a visit needs a customer, and for someone who may plan field visits it plans the visit too
    assert add(hd, date=d, kind="visit").status_code == 422
    code = cust_code()
    visit = ok(add(hd, date=d, kind="visit", customer_code=code, start="10:00", description="Demo the new kit"))
    assert visit["visit_id"] and visit["title"].startswith("Visit ")
    v = MONGO.visits.find_one({"_id": visit["visit_id"]})
    assert v["status"] == "planned" and v["source"] == {"type": "itinerary", "id": visit["id"]}
    # times must make sense
    assert add(hd, date=d, kind="activity", title="Bad times", start="11:00", end="10:00").status_code == 422
    sub = ok(requests.post(f"{BASE}/itinerary/days/{d}/submit", headers=hd, json={}))
    assert sub["items"] == 2
    # submitting twice keeps the first time
    again = ok(requests.post(f"{BASE}/itinerary/days/{d}/submit", headers=hd, json={}))
    assert again["submitted_at"] == sub["submitted_at"]
    # after submit: a change is kept on the entry, and deleting is refused (cancel instead)
    moved = ok(requests.patch(f"{BASE}/itinerary/{meet['id']}", headers=hd, json={"start": "09:00", "end": "09:30"}))
    assert moved["history"] and "start" in moved["history"][-1]["what"]
    assert requests.delete(f"{BASE}/itinerary/{meet['id']}", headers=hd).status_code == 409
    # moving the visit moves the planned field visit
    ok(requests.patch(f"{BASE}/itinerary/{visit['id']}", headers=hd, json={"start": "14:30"}))
    planned = MONGO.visits.find_one({"_id": visit["visit_id"]})["planned_at"].replace(tzinfo=timezone.utc)
    assert planned.astimezone(timezone(timedelta(hours=8))).strftime("%H:%M") == "14:30"
    day = ok(requests.get(f"{BASE}/itinerary", headers=hd))
    assert day["submitted_at"] and day["updated_after_submit"] >= 2 and day["total"] == 2
    # ticking, skipping and cancelling
    done = ok(requests.post(f"{BASE}/itinerary/{meet['id']}/status", headers=hd, json={"status": "done"}))
    assert done["done"] and done["done_at"]
    gone = ok(requests.post(f"{BASE}/itinerary/{visit['id']}/status", headers=hd, json={"status": "cancelled", "note": "Customer moved it"}))
    assert gone["status"] == "cancelled"
    assert MONGO.visits.find_one({"_id": visit["visit_id"]})["status"] == "cancelled"


def test_a_checked_in_visit_ticks_its_itinerary_row():
    emp, hd = new_person(roles=("sales_rep",))
    d = ok(requests.get(f"{BASE}/itinerary", headers=hd))["today"]
    visit = ok(add(hd, date=d, kind="visit", customer_code=cust_code(), start="10:00"))
    MONGO.visits.update_one({"_id": visit["visit_id"]}, {"$set": {"status": "checked_in",
                                                                    "checkin": {"at": datetime.now(timezone.utc)}}})
    row = next(i for i in ok(requests.get(f"{BASE}/itinerary", headers=hd))["items"] if i["id"] == visit["id"])
    assert row["done"] and row["status"] == "done"


def test_days_ahead_past_days_and_other_people():
    emp, hd = new_person()
    d = date.fromisoformat(ok(requests.get(f"{BASE}/itinerary", headers=hd))["today"])
    assert add(hd, date=(d - timedelta(days=1)).isoformat(), title="Yesterday").status_code == 422
    assert add(hd, date=(d + timedelta(days=400)).isoformat(), title="Far").status_code == 422
    ahead = ok(add(hd, date=(d + timedelta(days=3)).isoformat(), title="Plant tour"))
    future = ok(requests.get(f"{BASE}/itinerary", headers=hd, params={"date": (d + timedelta(days=3)).isoformat()}))
    assert [i["title"] for i in future["items"]] == ["Plant tour"]
    # an office role with no field access can plan a visit row, it just isn't a field visit
    assert ok(add(hd, date=d.isoformat(), kind="visit", customer_code=cust_code()))["visit_id"] is None
    # nobody else can touch my row
    _, other = new_person()
    assert requests.patch(f"{BASE}/itinerary/{ahead['id']}", headers=other, json={"title": "Mine now"}).status_code == 404
    assert requests.post(f"{BASE}/itinerary/{ahead['id']}/status", headers=other, json={"status": "done"}).status_code == 404


def test_offline_entry_keeps_its_time():
    emp, hd = new_person()
    d = ok(requests.get(f"{BASE}/itinerary", headers=hd))["today"]
    at = (datetime.now(timezone.utc) - timedelta(minutes=30)).isoformat()
    e = ok(add(hd, date=d, title="Written in the basement", captured_at=at))
    row = MONGO.itinerary.find_one({"_id": e["id"]})
    assert row["offline"]["captured_at"] and abs((row["created_at"].replace(tzinfo=timezone.utc) - datetime.fromisoformat(at)).total_seconds()) < 2


def test_end_of_day_check_lists_what_is_left():
    emp, hd = new_person(roles=("sales_rep",))
    d = ok(requests.get(f"{BASE}/itinerary", headers=hd))["today"]
    eod = ok(requests.get(f"{BASE}/itinerary/eod", headers=hd))
    keys = {i["key"]: i for i in eod["items"]}
    assert eod["enabled"] and {"itinerary", "tasks", "stories", "reports"} <= set(keys)
    assert not keys["itinerary"]["ok"] and "No itinerary" in keys["itinerary"]["detail"]
    assert "deals" not in keys  # owns no open deals
    e = ok(add(hd, date=d, title="Call three accounts"))
    keys = {i["key"]: i for i in ok(requests.get(f"{BASE}/itinerary/eod", headers=hd))["items"]}
    assert keys["itinerary"]["count"] == 1 and keys["itinerary"]["items"][0]["title"] == "Call three accounts"
    ok(requests.post(f"{BASE}/itinerary/{e['id']}/status", headers=hd, json={"status": "done"}))
    ok(requests.post(f"{BASE}/activity/stories", headers=hd, data={"body": "Visited two plants today #Field_day"}))
    ok(requests.post(f"{BASE}/activity/stories", headers=hd, data={
        "template_key": "daily_activity", "answers": '{"remarks": "Two visits, one quote"}'}))
    eod = ok(requests.get(f"{BASE}/itinerary/eod", headers=hd))
    keys = {i["key"]: i for i in eod["items"]}
    assert keys["itinerary"]["ok"] and keys["stories"]["ok"] and keys["reports"]["ok"]
    assert keys["stories"]["count"] == 1 and keys["reports"]["count"] == 1
