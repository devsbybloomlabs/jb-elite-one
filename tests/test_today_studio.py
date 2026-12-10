"""P21 I: the lead studio (generated dashboard, saved views, first screen) and the intelligent summary. The planner may
only pick sections the person can see, the AI never writes a number, and every summary line cites records."""

import requests

from conftest import BASE
from p1_helpers import h, ok


def _plan(who, prompt):
    return ok(requests.post(f"{BASE}/today/studio/plan", headers=h(who), json={"prompt": prompt}))


def _visible(who):
    return {s["key"] for s in ok(requests.get(f"{BASE}/today/sections", headers=h(who)))["items"]}


def test_studio_is_for_leads_only():
    for who in ("rep.ph",):
        for path in ("/today/studio/suggestions", "/today/studio/views", "/today/summary"):
            assert requests.get(f"{BASE}{path}", headers=h(who)).status_code == 403, (who, path)
    for who in ("salesmgr", "hr", "ceo"):
        assert requests.get(f"{BASE}/today/studio/suggestions", headers=h(who)).status_code == 200, who


def test_planner_picks_only_sections_the_person_may_see():
    plan = _plan("salesmgr", "show me quiet deals and quotes this week and my approvals")
    keys = [s["key"] for s in plan["sections"]]
    assert keys and set(keys) <= _visible("salesmgr") and plan["period"] == "week" and plan["matched"]
    assert "my_open_deals" in keys and "waiting_on_me" in keys
    hr = _plan("hr", "deals and quotations")  # HR has no sales access: nothing sales-side may appear
    assert not {s["key"] for s in hr["sections"]} & {"my_open_deals", "my_open_quotes", "deal_next_steps"}
    assert set(s["key"] for s in hr["sections"]) <= _visible("hr")


def test_planner_falls_back_to_own_figures_when_nothing_matches():
    plan = _plan("salesmgr", "zzz qqq")
    assert not plan["matched"] and plan["sections"] and all(s["kind"] == "figure" for s in plan["sections"])


def test_saved_view_lifecycle_and_first_screen():
    me = h("salesmgr")
    v = ok(requests.post(f"{BASE}/today/studio/views", headers=me, json={
        "name": "P21 test view", "sections": ["waiting_on_me", "my_open_deals", "approvals_waiting"], "period": "week"}))
    try:
        bad = requests.post(f"{BASE}/today/studio/views", headers=me, json={"name": "x", "sections": ["nope"]})
        assert bad.status_code == 400
        r = ok(requests.get(f"{BASE}/today/studio/views/{v['id']}/render", headers=me))
        assert [s["key"] for s in r["rendered"]] == ["waiting_on_me", "my_open_deals", "approvals_waiting"]
        ok(requests.patch(f"{BASE}/today/studio/views/{v['id']}", headers=me, json={"name": "P21 renamed", "pinned": True, "first": True}))
        today = ok(requests.get(f"{BASE}/today", headers=me))
        assert today["view_id"] == v["id"] and today["title"] == "P21 renamed"
        assert [f["key"] for f in today["figures"]] == ["waiting_on_me", "my_open_deals"]
        # someone else cannot read or change it
        assert requests.get(f"{BASE}/today/studio/views/{v['id']}/render", headers=h("ceo")).status_code == 404
        assert requests.patch(f"{BASE}/today/studio/views/{v['id']}", headers=h("ceo"), json={"name": "x"}).status_code == 404
        ok(requests.patch(f"{BASE}/today/studio/views/{v['id']}", headers=me, json={"first": False}))
        assert "view_id" not in ok(requests.get(f"{BASE}/today", headers=me))
    finally:
        ok(requests.delete(f"{BASE}/today/studio/views/{v['id']}", headers=me))
    assert requests.get(f"{BASE}/today/studio/views/{v['id']}/render", headers=me).status_code == 404


def test_summary_compares_periods_and_cites_records():
    for period in ("day", "week", "month"):
        s = ok(requests.get(f"{BASE}/today/summary", headers=h("salesmgr"), params={"period": period}))
        assert s["period"] == period and s["headline"] and not s["ai"]  # tests run on the mock: template wording
        keys = {m["key"] for m in s["moved"]}
        assert "deals_won" in keys and "tickets_resolved" not in keys  # no service access, no service facts
        for m in s["moved"]:
            assert m["delta"] == m["value"] - m["prev"] and m["link"].startswith("/")
        for src in s["sources"]:
            assert src["id"] and src["link"].startswith("/")
    # each record is cited once even when it backs two facts (the CEO sees service facts too)
    for period in ("day", "week"):
        s = ok(requests.get(f"{BASE}/today/summary", headers=h("ceo"), params={"period": period}))
        keys = [(x["type"], x["id"]) for x in s["sources"]]
        assert len(keys) == len(set(keys))
    assert requests.get(f"{BASE}/today/summary?period=year", headers=h("salesmgr")).status_code == 422


def test_summary_template_wording():
    from app.modules.today.studio import template
    fs = [{"key": "deals_won", "label": "Deals won", "good": "up", "value": 5, "prev": 2, "delta": 3, "link": "/sales"},
          {"key": "deals_lost", "label": "Deals lost", "good": "down", "value": 4, "prev": 1, "delta": 3, "link": "/sales"},
          {"key": "tickets_opened", "label": "Service tickets opened", "good": "down", "value": 6, "prev": 6, "delta": 0, "link": "/s"},
          {"key": "tickets_resolved", "label": "Service tickets resolved", "good": "up", "value": 2, "prev": 2, "delta": 0, "link": "/s"}]
    out = template(fs, "week", 5)
    assert out["headline"] == "Deals lost rose to 4 in the last 7 days, from 1 the 7 days before."
    assert "Deals lost rose to 4 from 1." in out["watch"]
    assert any("opened (6) than resolved (2)" in w for w in out["watch"]) and any("5 things wait" in w for w in out["watch"])
    assert next(m for m in out["moved"] if m["key"] == "deals_won")["good"] is True
    quiet = template([{**f, "value": 0, "prev": 0, "delta": 0} for f in fs], "day", 0)
    assert quiet["headline"].startswith("Quiet so far") and quiet["watch"] == []


def test_weekly_digest_is_off_by_default_and_sends_once_per_week(run):
    import os
    from pymongo import MongoClient
    from app.core.dates import local_today
    from app.modules.today import studio
    mongo = MongoClient(os.environ.get("MONGO_URL", "mongodb://localhost:27017"))[os.environ.get("DB_NAME", "jb_elite")]
    rule = mongo.rules.find_one({"_id": "lead_summary_digest"})
    assert rule and rule["value"]["enabled"] is False and rule.get("placeholder")
    assert run(studio.weekly_digest())["status"] == "off"
    year, week, _ = local_today().isocalendar()
    suffix = f":{year}-W{week:02d}"
    mongo.rules.update_one({"_id": "lead_summary_digest"}, {"$set": {"value.enabled": True}})
    try:
        from app.rules import clear_cache
        clear_cache()
        first = run(studio.weekly_digest())
        assert first["status"] == "sent"
        assert mongo.lead_digests.find_one({"_id": "usr_salesmgr" + suffix})
        assert not mongo.lead_digests.find_one({"_id": "usr_rep_ph" + suffix})  # reps are not leads
        assert run(studio.weekly_digest())["notified"] == 0  # once per person per week
    finally:
        mongo.rules.update_one({"_id": "lead_summary_digest"}, {"$set": {"value.enabled": False}})
        mongo.lead_digests.delete_many({"_id": {"$regex": f"{suffix}$"}})
        clear_cache()
