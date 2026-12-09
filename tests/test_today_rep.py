"""P21 A: the sales rep's first screen. A fresh rep (so dev-DB piles don't hide anything) plans visits, drafts a
quotation and gets a task; /api/today must show them in time order, flag what is overdue, name the next step and
resolve "check in to my next visit"."""

import os
import uuid
from datetime import datetime, timedelta, timezone

import pytest
import requests
from pymongo import MongoClient

from conftest import BASE, headers_for
from p1_helpers import h, ok

MONGO = MongoClient(os.environ.get("MONGO_URL", "mongodb://localhost:27017"))[os.environ.get("DB_NAME", "jb_elite")]


@pytest.fixture(scope="module")
def rep():
    email = f"rep-{uuid.uuid4().hex[:8]}@jbelite.demo"
    r = ok(requests.post(f"{BASE}/admin/users", headers=h("admin"), json={
        "email": email, "name": f"Rep {email[4:10].upper()}", "role_ids": ["sales_rep"], "company_ids": ["JBE-PH"],
        "department": "Sales"}))
    me = headers_for(email, r["temporary_password"])
    yield {"id": r["user"]["id"], "h": me}
    MONGO.users.update_one({"_id": r["user"]["id"]}, {"$set": {"active": False}})


def _iso(dt):
    return dt.astimezone(timezone.utc).isoformat()


def _section(d, key):
    return next(s for s in d["lists"] if s["key"] == key)


def test_rep_screen_has_visits_in_time_order_with_overdue_flag(rep):
    now = datetime.now(timezone.utc)
    later = ok(requests.post(f"{BASE}/field/visits", headers=rep["h"], json={
        "customer_code": "CUS-0003", "planned_at": _iso(now + timedelta(minutes=50)), "purpose": "Later today"}))
    late = ok(requests.post(f"{BASE}/field/visits", headers=rep["h"], json={
        "customer_code": "CUS-0004", "planned_at": _iso(now - timedelta(minutes=50)), "purpose": "Missed"}))
    d = ok(requests.get(f"{BASE}/today", headers=rep["h"]))
    assert d["role"] == "sales_rep" and d["title"] == "Your day"
    assert [f["key"] for f in d["figures"]] == ["my_visits_today", "my_open_deals", "my_open_quotes", "my_month"]
    rows = [it for it in _section(d, "visits_today")["items"] if it["key"] in (f"visit:{late['id']}", f"visit:{later['id']}")]
    # the late one may fall on yesterday when the test runs just after midnight; only compare when both are today
    if len(rows) == 2:
        assert rows[0]["key"] == f"visit:{late['id']}" and rows[0]["badge"] == "Overdue" and rows[0]["tone"] == "red"
        assert rows[1]["badge"] is None
    assert any(n["key"] == f"visit:{late['id']}" for n in d["needs"])  # an overdue visit is the most urgent need
    # check in to my next visit: the earliest visit still to check in to today
    sc = {s["key"]: s for s in d["shortcuts"]}
    assert sc["check_in"]["link"] in (f"/field/visits/{late['id']}", f"/field/visits/{later['id']}")
    assert {"clock", "new_quote", "find_customer"} <= set(sc)
    for v in (late, later):
        requests.post(f"{BASE}/field/visits/{v['id']}/cancel", headers=rep["h"], json={"reason": "test cleanup"})
    d = ok(requests.get(f"{BASE}/today", headers=rep["h"]))
    assert "check_in" not in {s["key"] for s in d["shortcuts"]}  # nothing left to check in to: the shortcut hides


def test_rep_screen_names_the_next_step_on_a_draft_quotation(rep):
    q = ok(requests.post(f"{BASE}/quotations", headers=rep["h"], json={
        "customer_code": "CUS-0003", "lines": [{"sku": "SPR-BELT-TH", "qty": 1}]}))
    try:
        d = ok(requests.get(f"{BASE}/today", headers=rep["h"]))
        item = next(it for it in _section(d, "deal_next_steps")["items"] if it["key"] == f"quote:{q['id']}")
        assert item["badge"] in ("To send", "Needs approval") and "Next:" in item["detail"]
        assert item["link"] == f"/sales/quotations/{q['id']}"
        mine = next(f for f in d["figures"] if f["key"] == "my_open_quotes")
        assert mine["count"] >= 1 and "not sent" in mine["sub"]
    finally:
        requests.post(f"{BASE}/quotations/{q['id']}/lost", headers=rep["h"], json={"reason": "cleanup"})


def test_rep_screen_lists_tasks_due_with_late_first(rep):
    due = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
    t = ok(requests.post(f"{BASE}/comms/tasks", headers=h("salesmgr"), json={
        "title": f"P21 rep task {uuid.uuid4().hex[:6]}", "assignee_id": rep["id"], "due_at": due}))
    try:
        d = ok(requests.get(f"{BASE}/today", headers=rep["h"]))
        item = next(it for it in _section(d, "tasks_due")["items"] if it["key"] == f"task:{t['id']}")
        assert item["badge"] == "Late" and item["link"] == f"/comms/tasks?task={t['id']}"
    finally:
        requests.post(f"{BASE}/comms/tasks/{t['id']}/status", headers=h("salesmgr"), json={"status": "abandoned"})


def test_rep_month_figure_reads_the_kpi_target(rep):
    d = ok(requests.get(f"{BASE}/today", headers=rep["h"]))
    month = next(f for f in d["figures"] if f["key"] == "my_month")
    assert month["display"] == "0%" and month["link"] == "/account/work/kpis"  # a new rep has no POs yet


def test_other_roles_do_not_get_the_rep_screen():
    for who in ("hr", "finance", "ceo"):
        d = ok(requests.get(f"{BASE}/today", headers=h(who)))
        assert d["role"] != "sales_rep"
        assert "deal_next_steps" not in {s["key"] for s in d["lists"]}
