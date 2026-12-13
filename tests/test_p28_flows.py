"""P28 user flow audit fixes (FLOW4-1 to FLOW4-19, R1 to R5): docs/qa/p28-flow-audit.md."""
import uuid

import requests

from conftest import BASE, headers_for
from p1_helpers import h, ok, uniq
from test_hr import MONGO


def test_flow4_1_step_with_no_holder_in_the_company_falls_through_and_ceo_can_decide():
    rep = headers_for("rep.th@jbelite.demo")
    me = MONGO.users.find_one({"email": "rep.th@jbelite.demo"})
    assert "JBE-TH" in me["company_ids"] and "sales_manager" not in me["role_ids"]
    # no sales manager covers JBE-TH, so the sales_manager tier is skipped and the next tier decides
    apr = ok(requests.post(f"{BASE}/approvals", headers=rep, json={
        "doc_type": "expense", "title": f"FLOW4-1 {uniq()}", "amount_minor": 50_000, "company_id": "JBE-TH"}))
    row = MONGO.approvals.find_one({"_id": apr["id"]})
    roles = [s["role"] for s in row["steps"]]
    assert "sales_manager" not in roles or row["steps"][0].get("no_holder")
    # force the stuck shape (step role with no holder) and let the escalation role decide
    MONGO.approvals.update_one({"_id": apr["id"]}, {"$set": {"steps.0.role": "logistics_manager", "steps.0.no_holder": True,
                                                              "company_id": "JBE-TH"}})
    ceo = headers_for("ceo@jbelite.demo")
    assert ok(requests.get(f"{BASE}/approvals/{apr['id']}", headers=ceo))["can_decide"] is True
    done = ok(requests.post(f"{BASE}/approvals/{apr['id']}/decide", headers=ceo, json={"approve": True}))
    assert done["steps"][0].get("as_escalation") is True


def test_flow4_1_ceo_cannot_decide_a_step_that_has_a_holder_and_is_not_overdue():
    rep = headers_for("rep.ph@jbelite.demo")
    apr = ok(requests.post(f"{BASE}/approvals", headers=rep, json={
        "doc_type": "expense", "title": f"FLOW4-1b {uniq()}", "amount_minor": 50_000}))
    row = MONGO.approvals.find_one({"_id": apr["id"]})
    first = row["steps"][0]["role"]
    if first != "ceo":
        r = requests.post(f"{BASE}/approvals/{apr['id']}/decide", headers=headers_for("ceo@jbelite.demo"), json={"approve": True})
        assert r.status_code == 403


def test_flow4_3_role_notifications_stay_inside_the_company():
    sm = headers_for("salesmgr@jbelite.demo")
    before = ok(requests.get(f"{BASE}/notifications", headers=sm))
    rep = headers_for("rep.th@jbelite.demo")
    t = f"FLOW4-3 {uniq()}"
    ok(requests.post(f"{BASE}/approvals", headers=rep, json={
        "doc_type": "discount", "pct": 3, "title": t, "company_id": "JBE-TH"}))
    after = requests.get(f"{BASE}/notifications", headers=sm).json()
    items = after.get("items", after) if isinstance(after, dict) else after
    assert not any(t in (n.get("title") or "") for n in items)
    assert before is not None
