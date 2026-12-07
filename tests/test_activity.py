"""P11 activity feed (Squadzip reference): stories, report templates to ziptags, visibility, comments, tags, stats
and the Home summary."""

import json
import os
import uuid

import requests
from pymongo import MongoClient

from conftest import BASE
from p1_helpers import h, ok

MONGO = MongoClient(os.environ.get("MONGO_URL", "mongodb://localhost:27017"), tz_aware=True)[os.environ.get("DB_NAME", "jb_elite")]
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


def tag() -> str:
    return uuid.uuid4().hex[:8]


def uid(who: str) -> str:
    return MONGO.users.find_one({"email": f"{who}@jbelite.demo"})["_id"]


def ph_customer() -> dict:
    return MONGO.customers.find_one({"active": {"$ne": False}, "company_id": "JBE-PH"})


def story(who: str, **form) -> requests.Response:
    files = form.pop("files", None)
    data = {k: (json.dumps(v) if isinstance(v, (list, dict)) else v) for k, v in form.items()}
    return requests.post(f"{BASE}/activity/stories", headers=h(who), data=data, files=files)


def feed(who: str, **params) -> list[dict]:
    return ok(requests.get(f"{BASE}/activity/feed", headers=h(who), params=params))["items"]


def test_story_with_hashtags_company_and_location_shows_in_feed():
    t, cust = tag(), ph_customer()
    p = ok(story("rep.ph", body=f"Met the plant manager #Meeting #Follow_{t}", customer_code=cust["code"],
                 lat=14.55, lng=121.02, accuracy_m=28, via="android"))
    slugs = {x["slug"] for x in p["tags"]}
    assert {"activity:meeting", f"activity:follow_{t}", f"company:{cust['code']}"} <= slugs
    assert p["geo"]["accuracy_m"] == 28 and p["via"] == "android" and p["actor"]["role"]
    assert any(i["id"] == p["id"] for i in feed("rep.ph", tag=f"activity:follow_{t}"))
    assert any(i["id"] == p["id"] for i in feed("salesmgr", customer=cust["code"]))


def test_report_template_answers_become_tags_and_fields():
    t = tag()
    p = ok(story("rep.ph", template_key="sales_activity", customer_code=ph_customer()["code"],
                 answers={"touchpoint": ["phone_call", "email"], "remarks": f"Asked for a quote {t}",
                          "progress": ["Advance"]}))
    slugs = {x["slug"] for x in p["tags"]}
    assert {"activity:sales_activity", "activity:phone_call", "activity:email", "activity:advance"} <= slugs
    labels = {f["label"]: f["value"] for f in p["report"]["fields"]}
    assert labels["Touchpoint"] == ["Phone call", "Email"] and t in labels["Remarks"]


def test_empty_story_and_unknown_template_refused():
    assert story("rep.ph", body="  ").status_code == 422
    assert story("rep.ph", template_key="nope", body="x").status_code == 422
    assert story("rep.ph", body="x", visibility="world").status_code == 422


def test_private_story_only_for_poster_and_mentioned():
    t = tag()
    p = ok(story("rep.ph", body=f"Private note {t}", visibility="private", mentions=[uid("salesmgr")]))
    assert any(i["id"] == p["id"] for i in feed("salesmgr", tag=f"person:{uid('salesmgr')}"))
    r = requests.get(f"{BASE}/activity/posts/{p['id']}", headers=h("finance"))
    assert r.status_code == 404


def test_team_post_hidden_from_peers_without_approve():
    t = tag()
    p = ok(story("rep.ph", body=f"Team only #T{t}", visibility="team"))
    # a team story reaches the poster's department (Sales), not Finance
    assert not any(i["id"] == p["id"] for i in feed("finance", tag=f"activity:t{t}"))
    assert any(i["id"] == p["id"] for i in feed("rep.ph", tag=f"activity:t{t}"))
    if MONGO.users.find_one({"_id": uid("salesmgr")}).get("department") == "Sales":
        assert any(i["id"] == p["id"] for i in feed("salesmgr", tag=f"activity:t{t}"))


def test_photo_attachment_served_only_to_viewers():
    p = ok(story("rep.ph", body=f"Arrival {tag()}", visibility="private",
                 files=[("photos", ("site.png", PNG, "image/png"))]))
    fid = p["attachments"][0]["id"]
    r = requests.get(f"{BASE}/activity/files/{p['id']}/{fid}", headers=h("rep.ph"))
    assert r.status_code == 200 and r.content.startswith(b"\x89PNG")
    assert requests.get(f"{BASE}/activity/files/{p['id']}/{fid}", headers=h("finance")).status_code == 404


def test_comments_count_and_list():
    p = ok(story("rep.ph", body=f"Comment me {tag()}"))
    ok(requests.post(f"{BASE}/activity/posts/{p['id']}/comments", headers=h("salesmgr"), json={"body": "Nice #Advance"}))
    items = ok(requests.get(f"{BASE}/activity/posts/{p['id']}/comments", headers=h("rep.ph")))["items"]
    assert len(items) == 1 and items[0]["author"]["id"] == uid("salesmgr")
    assert ok(requests.get(f"{BASE}/activity/posts/{p['id']}", headers=h("rep.ph")))["comment_count"] == 1


def test_tag_search_and_tag_page():
    t = tag()
    ok(story("rep.ph", body=f"#Zip_{t} one"))
    ok(story("salesmgr", body=f"#Zip_{t} two"))
    found = ok(requests.get(f"{BASE}/activity/tags", headers=h("rep.ph"), params={"q": f"zip_{t}"}))["items"]
    assert any(x["slug"] == f"activity:zip_{t}" for x in found)
    cust = ph_customer()
    comp = ok(requests.get(f"{BASE}/activity/tags", headers=h("rep.ph"), params={"q": cust["name"][:6], "type": "company"}))["items"]
    assert any(x["type"] == "company" for x in comp)
    page = ok(requests.get(f"{BASE}/activity/tags/activity:zip_{t}", headers=h("salesmgr")))
    assert page["posts"] == 2 and len(page["users"]) == 2 and page["label"] == f"Zip_{t}"


def test_stats_series_and_top_tags():
    ok(story("rep.ph", body=f"#Stats_{tag()}"))
    s = ok(requests.get(f"{BASE}/activity/stats", headers=h("rep.ph"), params={"days": 7}))
    assert len(s["per_day"]) == 7 and s["per_day"][-1]["posts"] >= 1 and s["top_tags"]


def test_home_summary_shape():
    d = ok(requests.get(f"{BASE}/activity/home", headers=h("rep.ph")))
    assert {"open_tasks", "deals", "stale_deals", "approvals", "expense_approvals"} <= set(d["tiles"])
    assert "itinerary" in d and d["clock"]["has_employee"] in (True, False)


def test_templates_listed():
    items = ok(requests.get(f"{BASE}/activity/templates", headers=h("rep.ph")))["items"]
    assert {"sales_activity", "daily_activity", "internal_meeting", "service_activity"} <= {t["key"] for t in items}


def test_portal_token_rejected():
    r = requests.post(f"{BASE}/portal/demo-login", json={"email": "portal.admin@cus-0003.example"})
    if r.status_code != 200:
        return  # demo login off
    tok = r.json().get("access_token")
    assert requests.get(f"{BASE}/activity/feed", headers={"Authorization": f"Bearer {tok}"}).status_code in (401, 403)
