"""P21 21.0: /api/today, the role-first screen assembled from the section registry. Checks that every section obeys
RBAC, that lists are the caller's own, that the "open" definitions are shared, and that the CEO's figure matches the
simple dashboard built from the same records."""

from datetime import datetime, timedelta, timezone

import requests

from conftest import BASE
from p1_helpers import h, ok, uniq

ROLES = ["admin", "ceo", "rep.ph", "salesmgr", "hr", "finance", "fse.ph"]


def today(who):
    return ok(requests.get(f"{BASE}/today", headers=h(who)))


def figure(d, key):
    return next((f for f in d["figures"] if f["key"] == key), None)


def section(who, key):
    return ok(requests.get(f"{BASE}/today/sections/{key}", headers=h(who)))


def test_today_shape_for_every_role():
    for who in ROLES:
        d = today(who)
        assert d["date"] and d["title"]
        assert len(d["figures"]) <= 4 and len(d["needs"]) <= 3 and d["needs_total"] >= len(d["needs"])
        for f in d["figures"]:
            assert {"key", "label", "count", "link"} <= set(f), (who, f)
        for it in d["needs"]:
            assert it["link"].startswith("/") and it["source"]["id"], (who, it)
        assert [it["urgency"] for it in d["needs"]] == sorted(it["urgency"] for it in d["needs"])


def test_today_sections_follow_rbac():
    """A section whose module the person cannot view never appears, in /today or in /today/sections."""
    for who in ROLES:
        keys = {s["key"] for s in ok(requests.get(f"{BASE}/today/sections", headers=h(who)))["items"]}
        d = today(who)
        assert {f["key"] for f in d["figures"]} <= keys
        assert {it["section"] for it in d["needs"]} <= keys
    rep = {s["key"] for s in ok(requests.get(f"{BASE}/today/sections", headers=h("rep.ph")))["items"]}
    assert "my_open_deals" in rep
    hr = {s["key"] for s in ok(requests.get(f"{BASE}/today/sections", headers=h("hr")))["items"]}
    assert "my_open_deals" not in hr


def test_one_section_is_built_for_the_caller_and_hides_forbidden_ones():
    assert section("hr", "waiting_on_me")["kind"] == "figure"
    assert requests.get(f"{BASE}/today/sections/my_open_deals", headers=h("hr")).status_code == 404  # no sales access
    assert requests.get(f"{BASE}/today/sections/nope", headers=h("admin")).status_code == 404


def test_today_sections_kind_filter():
    items = ok(requests.get(f"{BASE}/today/sections?kind=needs", headers=h("admin")))["items"]
    assert items and all(s["kind"] == "needs" for s in items)
    assert requests.get(f"{BASE}/today/sections?kind=bogus", headers=h("admin")).status_code == 422


def test_today_tasks_are_the_callers_own():
    rep_before = section("rep.ph", "my_open_tasks")["count"]
    mgr_before = section("salesmgr", "my_open_tasks")["count"]
    rep_id = ok(requests.get(f"{BASE}/auth/me", headers=h("rep.ph")))["user"]["id"]
    due = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
    t = ok(requests.post(f"{BASE}/comms/tasks", headers=h("salesmgr"), json={
        "title": uniq("P21 today task"), "assignee_id": rep_id, "due_at": due}))
    try:
        rep = section("rep.ph", "my_open_tasks")
        assert rep["count"] == rep_before + 1 and rep["tone"] == "red"  # it is overdue
        assert section("salesmgr", "my_open_tasks")["count"] == mgr_before
    finally:
        requests.post(f"{BASE}/comms/tasks/{t['id']}/status", headers=h("salesmgr"), json={"status": "abandoned"})
    assert section("rep.ph", "my_open_tasks")["count"] == rep_before


def test_today_waiting_on_me_matches_the_ceo_simple_view():
    simple = ok(requests.get(f"{BASE}/dashboard/simple", headers=h("ceo")))
    approvals = next(n for n in simple["numbers"] if n["key"] == "approvals")
    assert figure(today("ceo"), "waiting_on_me")["count"] == approvals["count"]


def test_open_definitions_are_shared():
    from app.modules.dashboard.common import OPEN_Q, OPEN_STAGES
    from app.modules.sales.pipeline import OPEN_STAGES as PIPE_OPEN
    from app.modules.sales.quotations import REPORT_OPEN
    assert OPEN_Q == list(REPORT_OPEN) and "rejected" not in OPEN_Q
    assert OPEN_STAGES == list(PIPE_OPEN) and "won" not in OPEN_STAGES and "lost" not in OPEN_STAGES


def test_visit_is_overdue_only_when_planned_and_past():
    from app.modules.field.visits import is_overdue
    past = datetime.now(timezone.utc) - timedelta(hours=2)
    future = datetime.now(timezone.utc) + timedelta(hours=2)
    assert is_overdue({"status": "planned", "planned_at": past})
    assert not is_overdue({"status": "planned", "planned_at": future})
    assert not is_overdue({"status": "checked_in", "planned_at": past})
    assert not is_overdue({"status": "planned", "planned_at": None})
    assert is_overdue({"status": "planned", "planned_at": past.replace(tzinfo=None)})  # naive Mongo datetimes are UTC


def test_pipeline_and_quotes_mine_and_open_filters():
    deals = ok(requests.get(f"{BASE}/opportunities?mine=1&open=1", headers=h("rep.ph")))
    rows = deals.get("items", deals)
    me = ok(requests.get(f"{BASE}/auth/me", headers=h("rep.ph")))["user"]["id"]
    assert all(o["owner"]["id"] == me and o["stage"] not in ("won", "lost") for o in rows)
    quotes = ok(requests.get(f"{BASE}/quotations?mine=1&open=1", headers=h("rep.ph")))
    assert all(q["status"] in ("draft", "pending_approval", "approved", "sent") for q in quotes["items"])
