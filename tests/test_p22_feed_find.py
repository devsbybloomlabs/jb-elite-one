"""P22 Find in feed (Home Base): feed filters by dates, words and several types, and the sentence interpreter
("anything about /Customer from %last week") that fills them. Names come only from posts the person can see."""

import os
import uuid
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import requests

from conftest import BASE
from p1_helpers import h, ok
from test_hr import MONGO

TODAY = datetime.now(ZoneInfo(os.environ.get("TIMEZONE", "Asia/Manila"))).date()


def tag() -> str:
    return uuid.uuid4().hex[:6]


def new_customer(t: str) -> tuple[str, str]:
    code, name = f"P22-{t.upper()}", f"Zephyr{t} Pumps"
    MONGO.customers.insert_one({"_id": f"cus_p22_{t}", "code": code, "name": name, "company_id": "JBE-PH", "country": "PH",
                                "active": True, "test": "p22"})
    return code, name


def story(who: str, **form) -> dict:
    return ok(requests.post(f"{BASE}/activity/stories", headers=h(who), data=form))


def feed_ids(who: str, **params) -> set[str]:
    return {i["id"] for i in ok(requests.get(f"{BASE}/activity/feed", headers=h(who), params={"limit": 100, **params}))["items"]}


def interpret(who: str, text: str) -> dict:
    return ok(requests.post(f"{BASE}/activity/feed/interpret", headers=h(who), json={"text": text}))


def test_feed_filters_by_words_dates_and_several_types():
    t = tag()
    p = story("rep.ph", body=f"Checked the zq{t} valve at the plant")
    word = f"zq{t}"
    assert p["id"] in feed_ids("rep.ph", q=word)
    assert p["id"] in feed_ids("rep.ph", q=f"valve {word}")  # every word must appear
    assert p["id"] not in feed_ids("rep.ph", q=f"{word} nothingelse{t}")
    assert p["id"] in feed_ids("rep.ph", q=word, date_from=TODAY.isoformat(), date_to=TODAY.isoformat())
    assert p["id"] not in feed_ids("rep.ph", q=word, date_from=(TODAY + timedelta(days=1)).isoformat())
    assert p["id"] not in feed_ids("rep.ph", q=word, date_to=(TODAY - timedelta(days=1)).isoformat())
    assert p["id"] in feed_ids("rep.ph", q=word, kind="story,expense")
    assert p["id"] not in feed_ids("rep.ph", q=word, kind="expense,clock")
    kinds = ok(requests.get(f"{BASE}/activity/feed/kinds", headers=h("rep.ph")))["items"]
    assert {"story", "visit_report", "clock", "opp_stage"} <= {k["value"] for k in kinds}


def test_customer_filter_and_markers_fill_the_fields():
    t = tag()
    code, name = new_customer(t)
    p = story("rep.ph", body=f"Pump inspection notes {t}", customer_code=code)
    assert p["id"] in feed_ids("salesmgr", customer=code)
    rep = MONGO.users.find_one({"email": "rep.ph@jbelite.demo"})

    r = interpret("rep.ph", f"find me anything about /Zephyr{t} from %last 7 days")
    f = r["filters"]
    assert f["customer"] == {"code": code, "name": name}
    assert f["date_from"] == (TODAY - timedelta(days=6)).isoformat() and f["date_to"] == TODAY.isoformat()
    assert not f["q"] and r["unmatched"] == [] and "about " + name in r["summary"]
    assert p["id"] in feed_ids("rep.ph", customer=code, date_from=f["date_from"], date_to=f["date_to"])

    # plain words work without markers; a person by name, visits mean check-ins and their reports
    f = interpret("rep.ph", f"visits about Zephyr{t} by @\"{rep['name']}\" this month")["filters"]
    assert f["customer"]["code"] == code and f["actor"]["id"] == rep["_id"]
    assert f["kinds"][:2] == ["visit_checkin", "visit_report"]
    assert f["date_from"] == TODAY.replace(day=1).isoformat()

    f = interpret("rep.ph", "deal updates 2026-12-01..2026-12-05")["filters"]
    assert f["kinds"] == ["opp_stage"] and (f["date_from"], f["date_to"]) == ("2026-12-01", "2026-12-05") and not f["q"]

    f = interpret("rep.ph", f"/Zephyr{t} %Dec 1 to Dec 8")["filters"]
    assert f["date_from"].endswith("-12-01") and f["date_to"].endswith("-12-08")


def test_unknown_names_are_reported_not_searched():
    t = tag()
    r = interpret("rep.ph", f"/nosuch{t} %yesterday")
    assert r["unmatched"] == [f"/nosuch{t}"] and not r["filters"]["customer"] and not r["filters"]["q"]
    y = (TODAY - timedelta(days=1)).isoformat()
    assert (r["filters"]["date_from"], r["filters"]["date_to"]) == (y, y)
    r = interpret("rep.ph", f"#nosuchtag{t} tasks")
    assert r["unmatched"] == [f"#nosuchtag{t}"] and r["filters"]["kinds"][0] == "task"
    # leftover words become the words filter
    assert interpret("rep.ph", f"pump repair zz{t} last month")["filters"]["q"] == f"pump repair zz{t}"


def test_names_come_only_from_posts_the_person_can_see():
    t = tag()
    code, _ = new_customer(t)
    story("rep.ph", body=f"Private plan {t}", customer_code=code, visibility="private")
    seen = ok(requests.get(f"{BASE}/activity/feed/lookup", headers=h("rep.ph"), params={"field": "customer", "q": f"Zephyr{t}"}))["items"]
    assert [c["code"] for c in seen] == [code]
    hidden = ok(requests.get(f"{BASE}/activity/feed/lookup", headers=h("salesmgr"), params={"field": "customer", "q": f"Zephyr{t}"}))["items"]
    assert hidden == []
    r = interpret("salesmgr", f"anything about /Zephyr{t}")
    assert r["filters"]["customer"] is None and r["unmatched"] == [f"/Zephyr{t}"]
    assert requests.get(f"{BASE}/activity/feed/lookup", headers=h("rep.ph"), params={"field": "secrets"}).status_code == 422


def teardown_module():
    MONGO.customers.delete_many({"test": "p22"})
