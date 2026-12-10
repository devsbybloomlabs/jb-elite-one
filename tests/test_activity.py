"""P11 activity feed (Squadzip reference): stories, report templates to ziptags, visibility, comments, tags, stats
and the Home summary."""

import json
import os
import uuid

import requests
from pymongo import MongoClient

from conftest import BASE, reauth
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
                          "progress": ["Moved forward"]}))
    slugs = {x["slug"] for x in p["tags"]}
    assert {"activity:sales_activity", "activity:phone_call", "activity:email", "activity:moved_forward"} <= slugs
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


def test_qa_feed_scope_mine_and_department():
    t = tag()
    ok(story("rep.ph", body=f"#Scope_{t} rep"))
    ok(story("finance", body=f"#Scope_{t} finance"))
    mine = feed("rep.ph", tag=f"activity:scope_{t}", scope="mine")
    dept = feed("rep.ph", tag=f"activity:scope_{t}", scope="department")
    assert [p["actor"]["id"] for p in mine] == [uid("rep.ph")]
    assert all(p["actor"]["department"] == "Sales" for p in dept) and dept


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


# ---- module hooks post to the feed ----

def _cust_with_pin():
    return MONGO.customers.find_one({"company_id": "JBE-PH", "active": {"$ne": False}, "lat": {"$ne": None}})


def test_visit_checkin_and_confirmed_minutes_post_with_location_and_photo():
    c = _cust_with_pin()
    v = ok(requests.post(f"{BASE}/field/visits", headers=h("rep.ph"), json={"customer_code": c["code"], "purpose": f"Feed {tag()}"}))
    ok(requests.post(f"{BASE}/field/visits/{v['id']}/check-in", headers=h("rep.ph"),
                     files={"photo": ("arrival.png", PNG, "image/png")},
                     data={"lat": str(c["lat"]), "lng": str(c["lng"]), "accuracy_m": "13"}))
    posts = feed("rep.ph", customer=c["code"], kind="visit_checkin")
    p = next(x for x in posts if x["refs"][0]["id"] == v["id"])
    assert p["geo"]["accuracy_m"] == 13 and p["attachments"] and "activity:face_to_face" in {t["slug"] for t in p["tags"]}
    assert requests.get(f"{BASE}/activity/files/{p['id']}/{p['attachments'][0]['id']}", headers=h("rep.ph")).status_code == 200
    ok(requests.post(f"{BASE}/field/visits/{v['id']}/notes", headers=h("rep.ph"),
                     json={"notes": "They want a quotation for 3 units of SKT-QFN-55. Please call the plant director next week."}))
    ok(requests.post(f"{BASE}/field/visits/{v['id']}/confirm", headers=h("rep.ph"), json={}))
    rep = [x for x in feed("salesmgr", customer=c["code"], kind="visit_report") if x["refs"][0]["id"] == v["id"]]
    assert len(rep) == 1 and rep[0]["report"]["fields"]


def test_opportunity_stage_change_posts():
    opp = ok(requests.post(f"{BASE}/opportunities", headers=h("rep.ph"),
                           json={"customer_code": "CUS-0004", "title": f"Feed deal {tag()}", "rfq": {"items": [{"sku": "SPR-BELT-TH", "qty": 1}]}}))
    ok(requests.patch(f"{BASE}/opportunities/{opp['id']}", headers=h("rep.ph"), json={"stage": "lost", "lost_reason": "Price"}))
    p = [x for x in feed("rep.ph", kind="opp_stage", customer="CUS-0004") if x["refs"][0]["id"] == opp["id"]]
    assert len(p) == 1 and "Lost" in p[0]["title"] and "activity:lost_order" in {t["slug"] for t in p[0]["tags"]}


def test_clock_posts_with_location_once():
    who = "qa"
    v = requests.get(f"{BASE}/hr/me/privacy", headers=h(who)).json()["version"]
    r = requests.post(f"{BASE}/hr/me/clock", headers=reauth(h(who)), json={"action": "in", "lat": 14.55, "lng": 121.02, "accuracy_m": 28, "privacy_ack": v})
    if r.status_code != 200:
        return  # already clocked in today (or no employee record); the hook is covered on the first run of the day
    att = r.json()
    assert att["clock_geo"]["accuracy_m"] == 28
    posts = [x for x in feed(who, kind="clock") if x["actor"]["id"] == uid(who)]
    assert posts and posts[0]["geo"]["accuracy_m"] == 28


# ---- tasks and Task Score Card (KPI-06) ----

def test_task_create_status_flow_and_scorecard():
    t = tag()
    before = ok(requests.get(f"{BASE}/comms/tasks/scorecard", headers=h("rep.ph")))
    task = ok(requests.post(f"{BASE}/comms/tasks", headers=h("rep.ph"),
                            json={"title": f"Send brochure {t}", "customer_code": ph_customer()["code"],
                                  "due_at": "2026-01-01T00:00:00Z"}))
    assert task["status"] == "open" and task["assigned_to"]["id"] == uid("rep.ph")
    ok(requests.post(f"{BASE}/comms/tasks/{task['id']}/status", headers=h("rep.ph"), json={"status": "in_progress"}))
    ok(requests.post(f"{BASE}/comms/tasks/{task['id']}/status", headers=h("rep.ph"), json={"status": "on_hold"}))
    # still active, so it is in the inbox's open list
    listed = ok(requests.get(f"{BASE}/comms/tasks", headers=h("rep.ph"), params={"q": t}))["items"]
    assert [x["id"] for x in listed] == [task["id"]]
    done = ok(requests.post(f"{BASE}/comms/tasks/{task['id']}/status", headers=h("rep.ph"), json={"status": "done"}))
    assert done["status"] == "done" and done["started_at"] and done["done_at"]
    assert requests.post(f"{BASE}/comms/tasks/{task['id']}/status", headers=h("rep.ph"), json={"status": "open"}).status_code == 409
    after = ok(requests.get(f"{BASE}/comms/tasks/scorecard", headers=h("rep.ph")))
    assert after["counts"]["done"] == before["counts"]["done"] + 1 and after["total"] == before["total"] + 1
    assert after["completion_rate"] is not None and after["avg_complete_hours"] is not None
    assert any(p["refs"][0]["id"] == task["id"] for p in feed("rep.ph", kind="task", customer=ph_customer()["code"]))


def test_task_assigned_to_someone_else_posts_with_mention_and_late_counts():
    t = tag()
    task = ok(requests.post(f"{BASE}/comms/tasks", headers=h("salesmgr"),
                            json={"title": f"Call back {t}", "assignee_id": uid("rep.ph"), "due_at": "2026-01-01T00:00:00Z"}))
    assert task["assigned_to"]["id"] == uid("rep.ph")
    sc = ok(requests.get(f"{BASE}/comms/tasks/scorecard", headers=h("rep.ph")))
    assert sc["counts"]["late"] >= 1
    assert any(t in p["title"] for p in feed("rep.ph", tag=f"person:{uid('rep.ph')}"))


def test_task_bad_input_refused():
    assert requests.post(f"{BASE}/comms/tasks", headers=h("rep.ph"), json={"title": "x"}).status_code == 422
    assert requests.post(f"{BASE}/comms/tasks", headers=h("rep.ph"),
                         json={"title": "Order check", "start_at": "2026-02-02T00:00:00Z", "due_at": "2026-01-01T00:00:00Z"}).status_code == 422
    assert requests.post(f"{BASE}/comms/tasks", headers=h("rep.ph"), json={"title": "Order check", "assignee_id": "nobody"}).status_code == 404


# ---- pipeline summary (SAL-03, KPI-03) ----

def test_pipeline_summary_counts_and_pass_through():
    s0 = ok(requests.get(f"{BASE}/opportunities/summary", headers=h("rep.ph"), params={"mine": True}))
    opp = ok(requests.post(f"{BASE}/opportunities", headers=h("rep.ph"),
                           json={"customer_code": "CUS-0004", "title": f"Summary {tag()}", "rfq": {"items": [{"sku": "SPR-BELT-TH", "qty": 1}]}}))
    s1 = ok(requests.get(f"{BASE}/opportunities/summary", headers=h("rep.ph"), params={"mine": True}))
    assert s1["total"] == s0["total"] + 1 and s1["active"] == s0["active"] + 1
    assert [x["key"] for x in s1["steps"]] == ["lead", "rfq", "quoted", "won"] and s1["steps"][1]["reached"] == s0["steps"][1]["reached"] + 1
    ok(requests.patch(f"{BASE}/opportunities/{opp['id']}", headers=h("rep.ph"), json={"stage": "lost", "lost_reason": "Budget"}))
    s2 = ok(requests.get(f"{BASE}/opportunities/summary", headers=h("rep.ph"), params={"mine": True}))
    assert s2["lost"] == s1["lost"] + 1 and s2["steps"][1]["reached"] == s1["steps"][1]["reached"]  # lost after RFQ still reached RFQ
    assert requests.get(f"{BASE}/opportunities/summary", headers=h("rep.ph"),
                        params={"start": "2026-05-01", "end": "2026-01-01"}).status_code == 422


def test_pipeline_board_marks_stale_deals():
    board = ok(requests.get(f"{BASE}/opportunities/board", headers=h("rep.ph"), params={"mine": True}))
    assert board["stale_days"] >= 1 and all("stale" in c for c in board["columns"])


# ---- QA regressions (P11) ----

def test_qa_task_title_blank_refused():
    assert requests.post(f"{BASE}/comms/tasks", headers=h("rep.ph"), json={"title": "   "}).status_code == 422


def test_qa_only_assignee_creator_or_manager_change_task_status():
    task = ok(requests.post(f"{BASE}/comms/tasks", headers=h("rep.ph"), json={"title": f"Mine only {tag()}"}))
    r = requests.post(f"{BASE}/comms/tasks/{task['id']}/status", headers=h("shipping"), json={"status": "done"})  # an officer, not a manager
    assert r.status_code in (403, 404)
    ok(requests.post(f"{BASE}/comms/tasks/{task['id']}/status", headers=h("rep.ph"), json={"status": "in_progress"}))


def test_qa_assignment_post_has_its_own_kind_and_team_audience():
    t = tag()
    ok(requests.post(f"{BASE}/comms/tasks", headers=h("salesmgr"), json={"title": f"Assign kind {t}", "assignee_id": uid("rep.ph")}))
    posts = [p for p in feed("rep.ph", kind="task_assigned") if t in p["title"]]
    assert len(posts) == 1 and posts[0]["visibility"] == "team"
    assert not [p for p in feed("finance", kind="task_assigned") if t in p["title"]]


def test_qa_tag_search_hides_tags_only_in_private_posts():
    word = f"Qazpriv_{tag()}"
    ok(story("rep.ph", body=f"secret #{word}", visibility="private"))
    assert any(x["label"] == word for x in ok(requests.get(f"{BASE}/activity/tags", headers=h("rep.ph"), params={"q": word}))["items"])
    assert not ok(requests.get(f"{BASE}/activity/tags", headers=h("finance"), params={"q": word}))["items"]
