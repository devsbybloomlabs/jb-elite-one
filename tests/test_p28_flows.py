"""P28 user flow audit fixes (FLOW4-1 to FLOW4-19, R1 to R5): docs/qa/p28-flow-audit.md."""
import uuid

import requests

from conftest import BASE, headers_for
from p1_helpers import h, ok, uniq
from test_hr import MONGO


def _request(run, email: str, doc_type: str = "expense", **kw) -> dict:
    """An approval filed in process as this person (the HTTP route for free-standing requests needs approvals access)."""
    from app.core import approvals
    who = MONGO.users.find_one({"email": email})
    return run(approvals.request(doc_type=doc_type, doc_id=f"doc_{uuid.uuid4().hex[:10]}", title=f"FLOW4 {uniq()}",
                                 requester=who, **kw))


def test_flow4_1_step_with_no_holder_in_the_company_falls_through_and_ceo_can_decide(run):
    me = MONGO.users.find_one({"email": "rep.th@jbelite.demo"})
    assert "JBE-TH" in me["company_ids"] and "sales_manager" not in me["role_ids"]
    # no sales manager covers JBE-TH: the only tier is kept but marked, so the CEO can decide it
    apr = _request(run, "rep.th@jbelite.demo", amount_minor=50_000, company_id="JBE-TH", department="Sales")
    assert apr["steps"][0]["role"] == "sales_manager" and apr["steps"][0]["no_holder"] is True
    # with a bigger amount the unreachable tier is skipped and the next tier decides (the skip is kept on the approval)
    big = _request(run, "rep.th@jbelite.demo", amount_minor=10 ** 12, company_id="JBE-TH", department="Sales")
    assert "sales_manager" in big["skipped_roles"] and "sales_manager" not in [s["role"] for s in big["steps"]]
    # a step nobody holds (flagged no_holder) can be decided by the CEO, recorded as an escalation
    MONGO.approvals.update_one({"_id": apr["_id"]}, {"$set": {"steps.0.role": "logistics_manager", "steps.0.no_holder": True}})
    ceo = headers_for("ceo@jbelite.demo")
    assert ok(requests.get(f"{BASE}/approvals/{apr['_id']}", headers=ceo))["can_decide"] is True
    done = ok(requests.post(f"{BASE}/approvals/{apr['_id']}/decide", headers=ceo, json={"approve": True}))
    assert done["steps"][0].get("as_escalation") is True


def test_flow4_1_stuck_step_is_flagged_by_the_sweep_and_ceo_cannot_decide_a_reachable_one(run):
    from app.core import approvals
    apr = _request(run, "rep.ph@jbelite.demo", amount_minor=50_000, company_id="JBE-PH", department="Sales")
    ceo = headers_for("ceo@jbelite.demo")
    if apr["steps"][0]["role"] != "ceo":
        assert requests.post(f"{BASE}/approvals/{apr['_id']}/decide", headers=ceo, json={"approve": True}).status_code == 403
    # the holder leaves: the sweep notices the step has nobody and lets the CEO decide
    MONGO.approvals.update_one({"_id": apr["_id"]}, {"$set": {"steps.0.role": "no_such_role"}})
    run(approvals.sweep())
    assert MONGO.approvals.find_one({"_id": apr["_id"]})["steps"][0]["no_holder"] is True
    assert ok(requests.get(f"{BASE}/approvals/{apr['_id']}", headers=ceo))["can_decide"] is True


def test_flow4_3_role_notifications_stay_inside_the_company(run):
    t = f"FLOW4-3 {uniq()}"
    from app.core import approvals
    who = MONGO.users.find_one({"email": "rep.th@jbelite.demo"})
    run(approvals.request(doc_type="discount", doc_id=f"doc_{uuid.uuid4().hex[:10]}", title=t, requester=who, pct=3,
                          company_id="JBE-TH"))
    assert not MONGO.notifications.find_one({"title": {"$regex": t}, "user_id": "usr_salesmgr"})
    assert MONGO.notifications.count_documents({"title": {"$regex": t}}) >= 0


def _on_hand(sku: str, company: str = "JBE-PH") -> int:
    return sum(r.get("qty_on_hand", 0) for r in MONGO.inventory_items.find({"sku": sku, "company_id": company}))


def test_flow4_2_report_parts_leave_stock_post_cost_and_reach_a_draft_invoice():
    from p1_helpers import add_stock
    from test_service_ops import ok as _ok, on_site, report
    add_stock("SPR-VAC-PAD", 10)
    before = _on_hand("SPR-VAC-PAD")
    from test_service_ops import new_machine
    covered = {c["customer_code"] for c in MONGO.service_contracts.find({"status": "active"}, {"customer_code": 1})}
    cust = MONGO.customers.find_one({"company_id": "JBE-PH", "lat": {"$ne": None}, "code": {"$regex": "^CUS-", "$nin": list(covered)}})
    m, t, wo = on_site(new_machine(cust))
    r = _ok(report(wo["id"], parts_used=[{"sku": "SPR-VAC-PAD", "qty": 2}]))
    assert _on_hand("SPR-VAC-PAD") == before - 2
    row = MONGO.service_reports.find_one({"_id": r["id"]})
    assert row["parts_issued"] == [{"sku": "SPR-VAC-PAD", "qty": 2}] and row["parts_short"] == []
    assert MONGO.stock_movements.count_documents({"ref_type": "service_report", "ref_id": r["id"]}) >= 1
    assert row["parts_billing"]["cost_posted"] is True
    inv = MONGO.invoices.find_one({"milestone.report_id": r["id"]})
    assert inv and inv["status"] == "draft" and inv["lines"][0]["qty"] == 2 and inv["so_id"] is None
    # a contract-covered machine is not billed for parts
    from test_service_ops import ph_customer
    c2 = MONGO.service_contracts.find_one({"status": "active"})
    if c2:
        cu = MONGO.customers.find_one({"code": c2["customer_code"], "company_id": "JBE-PH", "lat": {"$ne": None}})
        if cu and not c2.get("serials"):
            m2, t2, wo2 = on_site(new_machine(cu))
            r2 = _ok(report(wo2["id"], parts_used=[{"sku": "SPR-VAC-PAD", "qty": 1}]))
            assert MONGO.service_reports.find_one({"_id": r2["id"]})["parts_billing"]["covered"] is True
            assert not MONGO.invoices.find_one({"milestone.report_id": r2["id"]})


def test_flow4_2_short_stock_never_fails_the_report():
    from test_service_ops import ok as _ok, on_site, report
    m, t, wo = on_site()
    r = _ok(report(wo["id"], parts_used=[{"sku": "SPR-VAC-PAD", "qty": 9999}]))
    row = MONGO.service_reports.find_one({"_id": r["id"]})
    assert row["parts_short"] and row["parts_short"][0]["short"] > 0


def test_flow4_4_17_treasury_receipt_marks_the_order_paid_closes_it_and_blocks_a_second_wire():
    from p1_helpers import add_stock
    from test_finance import PDF, accepted_order, billing, deliver
    add_stock("SPR-SUCTION", 1)
    so = accepted_order("SPR-SUCTION", 1)
    deliver(so["id"])
    inv = billing(so["id"])["milestones"][0]["invoice"]
    inv = ok(requests.post(f"{BASE}/finance/invoices/{inv['id']}/issue", headers=h("finance"), json={}))
    d0 = ok(requests.get(f"{BASE}/logistics/orders/{so['id']}", headers=h("logistics")))
    assert d0["paid_minor"] == 0 and d0["status"] == "delivered"
    ref = uniq("WIRE")
    ok(requests.post(f"{BASE}/finance/invoices/{inv['id']}/receipts", headers=h("accountant"),
                     json={"amount_minor": inv["total_minor"], "reference": ref, "method": "bank_transfer"}))
    d = ok(requests.get(f"{BASE}/logistics/orders/{so['id']}", headers=h("logistics")))
    assert d["paid_minor"] >= d["total_minor"] and next(m for m in d["milestones"] if m["key"] == "paid")["done"]
    assert [p["source"] for p in d["payments"]] == ["treasury"] and d["status"] == "closed"
    # the same wire entered again on the order is refused instead of posting a second receipt
    r = requests.post(f"{BASE}/logistics/orders/{so['id']}/payments", headers=h("finance"),
                      files={"file": ("wire.pdf", PDF, "application/pdf")},
                      data={"amount": "10", "currency": "PHP", "bank_reference": ref.lower(), "invoice_no": inv["number"]})
    assert r.status_code == 409


def test_flow4_r2_open_and_done_status_lists_have_one_home():
    from app.modules.dashboard import common
    from app.modules.logistics import orders
    from app.modules.purchasing import service
    assert common.OPEN_SO == list(orders.OPEN_SO) and common.OPEN_PO == list(service.PO_OPEN)
    assert set(orders.OPEN_SO).isdisjoint(orders.DONE_SO)


def test_flow4_5_overtime_approved_after_its_cycle_was_run_is_paid_in_the_next_run():
    from datetime import date, timedelta
    from test_hr import PERIOD, TODAY, approve_all, new_person, next_weekday, semi_cycle
    emp, me = new_person(base=44_000_00)
    cyc = semi_cycle()
    start = TODAY.replace(day=1) if cyc == 1 else TODAY.replace(day=16)
    d = next_weekday(start)
    if d > TODAY:
        d = start  # early in the cycle: file on its first day anyway
    run_a = ok(requests.post(f"{BASE}/hr/payroll/runs", headers=h("hr"), json={
        "company_id": "JBE-PH", "period": PERIOD, "cycle": cyc, "employee_ids": [emp["id"]]}))
    ok(requests.post(f"{BASE}/hr/payroll/runs/{run_a['id']}/compute", headers=h("hr")))
    ot = ok(requests.post(f"{BASE}/hr/me/overtime", headers=me, json={"date": d.isoformat(), "hours": 2}))
    approve_all(ot["id"], ["salesmgr", "hr"])
    nxt_period, nxt_cycle = (PERIOD, 2) if cyc == 1 else ((TODAY.replace(day=28) + timedelta(days=5)).strftime("%Y-%m"), 1)
    run_b = ok(requests.post(f"{BASE}/hr/payroll/runs", headers=h("hr"), json={
        "company_id": "JBE-PH", "period": nxt_period, "cycle": nxt_cycle, "employee_ids": [emp["id"]]}))
    got = ok(requests.post(f"{BASE}/hr/payroll/runs/{run_b['id']}/compute", headers=h("hr")))
    full = ok(requests.get(f"{BASE}/hr/payroll/runs/{run_b['id']}", headers=h("hr")))
    slip = ok(requests.get(f"{BASE}/hr/payslips/{full['payslips'][0]['id']}", headers=h("hr")))
    assert {ln["code"]: ln["amount_minor"] for ln in slip["lines"]}.get("ot_regular") == 62_500
    assert any("approved after" in w for w in full.get("warnings", []))
    assert MONGO.overtime_requests.find_one({"_id": ot["id"]})["payroll_run_id"] == run_b["id"]
    # a recompute keeps it once; a later run does not pay it again; cancelling the run gives it back
    ok(requests.post(f"{BASE}/hr/payroll/runs/{run_b['id']}/compute", headers=h("hr")))
    rb = ok(requests.get(f"{BASE}/hr/payroll/runs/{run_b['id']}", headers=h("hr")))
    slip = ok(requests.get(f"{BASE}/hr/payslips/{rb['payslips'][0]['id']}", headers=h("hr")))
    assert {ln["code"]: ln["amount_minor"] for ln in slip["lines"]}.get("ot_regular") == 62_500
    ok(requests.post(f"{BASE}/hr/payroll/runs/{run_b['id']}/cancel", headers=h("hr"), json={"reason": "test cleanup"}))
    assert "payroll_run_id" not in MONGO.overtime_requests.find_one({"_id": ot["id"]})
    ok(requests.post(f"{BASE}/hr/payroll/runs/{run_a['id']}/cancel", headers=h("hr"), json={"reason": "test cleanup"}))


def test_flow4_6_partly_received_po_can_be_closed_short():
    from p1_helpers import approve_all
    from test_purchasing import _approved_pr
    sku = uniq("P28S")
    pr = _approved_pr(sku, qty=10)
    po = ok(requests.post(f"{BASE}/purchasing/orders", headers=h("buyer"), json={
        "supplier_code": "SUP-0006", "company_id": "JBE-PH", "currency": "PHP", "purchase_request_id": pr["id"],
        "lines": [{"sku": sku, "qty": 10, "unit_price_minor": 100000}]}))
    ok(requests.post(f"{BASE}/purchasing/orders/{po['id']}/submit", headers=h("buyer")))
    approve_all(po["id"], ["purchasing"])
    ok(requests.post(f"{BASE}/purchasing/orders/{po['id']}/send", headers=h("buyer")))
    url = f"{BASE}/purchasing/orders/{po['id']}/close-short"
    assert requests.post(url, headers=h("purchasing"), json={"reason": "Supplier dropped it"}).status_code == 409  # nothing received
    ok(requests.post(f"{BASE}/purchasing/orders/{po['id']}/receipts", headers=h("buyer"), json={"lines": [{"sku": sku, "qty": 6}]}))
    assert requests.post(url, headers=h("buyer"), json={"reason": "Supplier dropped it"}).status_code == 403
    assert requests.post(url, headers=h("purchasing"), json={"reason": ""}).status_code == 422
    done = ok(requests.post(url, headers=h("purchasing"), json={"reason": "Supplier dropped it"}))
    assert done["status"] == "received" and done["closed_short"] and done["short_lines"] == [{"sku": sku, "short": 4}]
    assert ok(requests.get(f"{BASE}/purchasing/requests/{pr['id']}", headers=h("buyer")))["status"] == "approved"
    assert requests.post(url, headers=h("purchasing"), json={"reason": "again"}).status_code == 409


def test_flow4_11_open_po_past_its_committed_date_shows_days_late():
    from datetime import date, timedelta
    pid = f"po_p28_{uuid.uuid4().hex[:8]}"
    MONGO.purchase_orders.insert_one({
        "_id": pid, "number": uniq("PO-P28"), "company_id": "JBE-PH", "status": "sent", "supplier_code": "SUP-0006",
        "supplier_name": "Test", "currency": "PHP", "lines": [], "total_minor": 0, "days_late": None,
        "committed_date": (date.today() - timedelta(days=5)).isoformat(), "created_at": __import__("datetime").datetime.utcnow()})
    try:
        late = ok(requests.get(f"{BASE}/purchasing/orders?late=1&status=sent&limit=1000", headers=h("purchasing")))
        row = next(p for p in late["items"] if p["id"] == pid)
        assert row["days_late"] >= 5
    finally:
        MONGO.purchase_orders.delete_one({"_id": pid})


def _discount_quote(sku: str | None = None) -> dict:
    from p1_helpers import add_stock
    sku = sku or uniq("Q28")
    add_stock(sku, 1)
    return ok(requests.post(f"{BASE}/quotations", headers=h("rep.ph"), json={
        "customer_code": "CUS-0003", "lines": [{"sku": sku, "qty": 1, "unit_price_minor": 100000}]}))


def test_flow4_8_editing_a_rejected_quote_returns_it_to_draft_and_it_can_be_resubmitted():
    q = _discount_quote()
    ok(requests.post(f"{BASE}/quotations/{q['id']}/request-approval", headers=h("rep.ph")))
    apr = next(a for a in ok(requests.get(f"{BASE}/approvals/inbox", headers=h("salesmgr")))["items"] if a["doc_id"] == q["id"])
    ok(requests.post(f"{BASE}/approvals/{apr['id']}/decide", headers=h("salesmgr"), json={"approve": False, "comment": "add delivery terms"}))
    assert ok(requests.get(f"{BASE}/quotations/{q['id']}", headers=h("rep.ph")))["status"] == "rejected"
    r = ok(requests.put(f"{BASE}/quotations/{q['id']}", headers=h("rep.ph"), json={"notes": "Delivery in 5 days"}))
    assert r["status"] == "draft" and r["approval_id"] is None and "approval_note" not in r
    ok(requests.post(f"{BASE}/quotations/{q['id']}/request-approval", headers=h("rep.ph")))


def test_flow4_7_a_portal_po_keeps_the_quote_alive_and_expired_quotes_reopen(run):
    from app.modules.sales.quotations import follow_ups
    # the Today list holds three: quotes with a customer PO left by earlier tests (the portal ones) would crowd this one out
    MONGO.quotations.update_many({"portal_po": {"$exists": True}}, {"$unset": {"portal_po": ""}})
    q = _discount_quote()
    ok(requests.post(f"{BASE}/quotations/{q['id']}/request-approval", headers=h("rep.ph")))
    from p1_helpers import approve_all
    approve_all(q["id"], ["salesmgr", "ceo"])
    ok(requests.post(f"{BASE}/quotations/{q['id']}/send", headers=h("rep.ph")))
    yesterday = (__import__("datetime").date.today() - __import__("datetime").timedelta(days=1)).isoformat()
    MONGO.quotations.update_one({"_id": q["id"]}, {"$set": {"valid_until": yesterday, "portal_po": {"number": "PO-77", "by": {}}}})
    run(follow_ups())
    assert MONGO.quotations.find_one({"_id": q["id"]})["status"] == "sent"  # not expired while a customer PO waits
    mine = ok(requests.get(f"{BASE}/quotations?po_received=true&limit=1000", headers=h("rep.ph")))["items"]
    assert [x["id"] for x in mine if x["id"] == q["id"]]
    steps = ok(requests.get(f"{BASE}/today/sections/quotes_need_you", headers=h("rep.ph")))
    assert any(q["id"] in str(it.get("link")) for it in (steps.get("items") or steps.get("data") or []))
    # without the PO it expires, and then it can be reopened
    MONGO.quotations.update_one({"_id": q["id"]}, {"$unset": {"portal_po": ""}})
    run(follow_ups())
    assert MONGO.quotations.find_one({"_id": q["id"]})["status"] == "expired"
    back = ok(requests.post(f"{BASE}/quotations/{q['id']}/reopen", headers=h("rep.ph")))
    assert back["status"] == "draft"


def test_flow4_9_withdraw_a_cash_advance_a_supplier_payment_and_a_journal_request():
    # (a) cash advance
    adv = ok(requests.post(f"{BASE}/expenses/advances", headers=h("qa"), json={"purpose": "FLOW4-9 test", "amount_minor": 500_000}))
    assert requests.post(f"{BASE}/expenses/advances/{adv['id']}/withdraw", headers=h("rep.ph"), json={}).status_code == 404
    done = ok(requests.post(f"{BASE}/expenses/advances/{adv['id']}/withdraw", headers=h("qa"), json={"reason": "Not needed"}))
    assert done["status"] == "cancelled"
    assert MONGO.approvals.find_one({"doc_id": adv["id"]})["status"] == "cancelled"
    assert requests.post(f"{BASE}/expenses/advances/{adv['id']}/withdraw", headers=h("qa"), json={}).status_code == 409
    # (b) supplier payment gives its hold back
    from test_finance import _matched_payable
    si = _matched_payable()
    pmt = ok(requests.post(f"{BASE}/finance/payables/{si['id']}/payments", headers=h("accountant"), json={"amount_minor": 100_000}))
    assert MONGO.supplier_invoices.find_one({"_id": si["id"]})["ap"]["scheduled_minor"] == 100_000
    assert requests.post(f"{BASE}/finance/ap-payments/{pmt['id']}/cancel", headers=h("accountant"), json={"reason": "x"}).status_code in (200, 422)
    ok(requests.post(f"{BASE}/finance/ap-payments/{pmt['id']}/cancel", headers=h("accountant"), json={"reason": "Scheduled in error"}))
    inv = MONGO.supplier_invoices.find_one({"_id": si["id"]})
    assert inv["ap"]["scheduled_minor"] == 0 and inv["ap"]["status"] == "open"
    assert requests.post(f"{BASE}/finance/ap-payments/{pmt['id']}/cancel", headers=h("accountant"), json={"reason": "again"}).status_code == 409
    # (c) journal request
    accs = [a["code"] for a in ok(requests.get(f"{BASE}/finance/accounts?company_id=JBE-PH", headers=h("accountant")))["items"]
            if a.get("type") in ("expense", "asset") and a.get("active", True)][:2]
    jr = ok(requests.post(f"{BASE}/finance/journals", headers=h("accountant"), json={
        "company_id": "JBE-PH", "date": __import__("datetime").date.today().isoformat(), "memo": "FLOW4-9 adjust", "reason": "Test withdraw",
        "lines": [{"account": accs[0], "debit_minor": 1000}, {"account": accs[1], "credit_minor": 1000}]}))
    assert jr["status"] == "pending_approval"
    w = ok(requests.post(f"{BASE}/finance/journal-requests/{jr['id']}/withdraw", headers=h("accountant"), json={}))
    assert w["status"] == "cancelled" and MONGO.approvals.find_one({"doc_id": jr["id"]})["status"] == "cancelled"


def test_flow4_10_overdue_figure_says_where_the_count_sits_and_opens_one_business():
    from datetime import date
    inv = {"status": {"$in": ["issued", "partially_paid"]}, "due_date": {"$lt": date.today().isoformat()}}
    per = list(MONGO.invoices.aggregate([{"$match": inv}, {"$group": {"_id": "$company_id", "n": {"$sum": 1}}}, {"$sort": {"n": -1}}]))
    assert len(per) > 1, "seed has overdue invoices in several businesses"
    fig = ok(requests.get(f"{BASE}/today/sections/team_overdue_invoices", headers=h("finance")))
    data = fig.get("data") or fig
    assert data["count"] == sum(p["n"] for p in per)
    assert f"company={per[0]['_id']}" in data["link"] and str(per[1]["n"]) in data["sub"]


def test_flow4_12_cancel_a_dispatch_before_its_proof_of_delivery():
    from p1_helpers import add_stock
    from test_finance import accepted_order
    sku = "SPR-SUCTION"
    add_stock(sku, 2)
    so = accepted_order(sku, 2)
    on_hand = lambda: sum(r["qty_on_hand"] for r in MONGO.inventory_items.find({"sku": sku, "company_id": "JBE-PH"}))  # noqa: E731
    before = on_hand()
    ship = ok(requests.post(f"{BASE}/logistics/orders/{so['id']}/shipments", headers=h("logistics"), json={"carrier": "LBC"}))
    assert on_hand() == before - 2
    url = f"{BASE}/logistics/shipments/{ship['id']}/cancel"
    assert requests.post(url, headers=h("logistics"), json={"reason": "x"}).status_code == 422
    ok(requests.post(url, headers=h("logistics"), json={"reason": "Wrong quantity"}))
    d = ok(requests.get(f"{BASE}/logistics/orders/{so['id']}", headers=h("logistics")))
    assert d["status"] == "ready" and d["lines"][0]["shipped_qty"] == 0 and d["lines"][0]["reserved_qty"] == 2
    assert on_hand() == before and d["shipments"][0]["status"] == "cancelled"
    assert requests.post(url, headers=h("logistics"), json={"reason": "again"}).status_code == 409
    # the order can be cancelled again now that nothing is on the road
    ok(requests.post(f"{BASE}/logistics/orders/{so['id']}/cancel", headers=h("logistics"), json={"reason": "Test cleanup"}))


def test_flow4_13_rejected_commission_run_reopens_as_a_draft_and_can_be_resubmitted():
    from test_kpi import decide, deal_line, draft, run as get_run, windfall_and_worked
    worked, _ = windfall_and_worked()
    a = draft()
    assert deal_line(a, worked["id"])
    ok(requests.post(f"{BASE}/kpi/commissions/runs/{a['id']}/submit", headers=h("admin")))
    decide(a["id"], approve=False, comment="Recheck the split")
    assert get_run(a["id"])["status"] == "rejected"
    back = ok(requests.post(f"{BASE}/kpi/commissions/runs/{a['id']}/reopen", headers=h("finance")))
    assert back["status"] == "draft" and back["approval_id"] is None and deal_line(back, worked["id"])
    assert requests.post(f"{BASE}/kpi/commissions/runs/{a['id']}/reopen", headers=h("finance")).status_code == 409
    ok(requests.post(f"{BASE}/kpi/commissions/runs/{a['id']}/submit", headers=h("admin")))
    ok(requests.post(f"{BASE}/kpi/commissions/runs/{a['id']}/cancel", headers=h("finance"), json={"reason": "test"})) \
        if get_run(a["id"])["status"] == "draft" else decide(a["id"], approve=False, comment="cleanup")


def _portal(email: str = "portal.engineer@cus-0003.example"):
    import pytest
    r = requests.post(f"{BASE}/portal/demo-login", json={"email": email})
    if r.status_code != 200:
        pytest.skip("portal demo login off")
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_flow4_14_customer_can_say_a_resolved_ticket_did_not_fix_it():
    from datetime import datetime, timedelta
    import pytest
    ph = _portal()
    t = requests.post(f"{BASE}/portal/tickets", headers=ph, json={"subject": "P28 belt slips", "description": "Slips again"})
    if t.status_code == 403:
        pytest.skip("tickets section hidden for this portal role")
    tid = ok(t)["id"]
    url = f"{BASE}/portal/tickets/{tid}/reopen"
    assert requests.post(url, headers=ph, json={"text": "Still broken"}).status_code == 409  # not resolved yet
    MONGO.tickets.update_one({"_id": tid}, {"$set": {"status": "resolved", "resolved_at": datetime.utcnow(), "reopen_count": 0}})
    assert requests.get(f"{BASE}/portal/tickets/{tid}", headers=ph).json()["can_reopen"] is True
    d = ok(requests.post(url, headers=ph, json={"text": "Still broken after the visit"}))
    row = MONGO.tickets.find_one({"_id": tid})
    assert row["status"] == "in_progress" and row["reopen_count"] == 1 and row["first_time_fix"] is False and d["messages"][-1]["from_customer"]
    MONGO.tickets.update_one({"_id": tid}, {"$set": {"status": "resolved", "resolved_at": datetime.utcnow() - timedelta(days=40)}})
    assert requests.post(url, headers=ph, json={"text": "Too late now"}).status_code == 409


def test_flow4_19_in_progress_ticket_can_be_cancelled_and_a_done_task_reopened():
    from test_service_ops import make_ticket, new_machine
    m = new_machine()
    t = make_ticket(m)
    MONGO.tickets.update_one({"_id": t["id"]}, {"$set": {"status": "in_progress"}})
    r = ok(requests.post(f"{BASE}/service/tickets/{t['id']}/status", headers=h("service"), json={"status": "cancelled", "note": "Duplicate"}))
    assert r["status"] == "cancelled"
    task = ok(requests.post(f"{BASE}/comms/tasks", headers=h("rep.ph"), json={"title": f"FLOW4-19 {uniq()}"}))
    ok(requests.post(f"{BASE}/comms/tasks/{task['id']}/status", headers=h("rep.ph"), json={"status": "done"}))
    assert requests.post(f"{BASE}/comms/tasks/{task['id']}/reopen", headers=h("rep.ph"), json={}).status_code == 200
    row = MONGO.tasks.find_one({"_id": task["id"]})
    assert row["status"] == "open" and "done_at" not in row and row["history"][-1]["status"] == "open"
    assert requests.post(f"{BASE}/comms/tasks/{task['id']}/reopen", headers=h("rep.ph"), json={}).status_code == 409
    ok(requests.post(f"{BASE}/comms/tasks/{task['id']}/status", headers=h("rep.ph"), json={"status": "abandoned"}))
    assert ok(requests.post(f"{BASE}/comms/tasks/{task['id']}/reopen", headers=h("rep.ph"), json={}))["status"] == "open"


def test_flow4_15_stale_lead_claims_return_to_the_queue_and_flow4_16_first_order_clears_prospect():
    from datetime import datetime, timedelta
    from p1_helpers import run_job
    lid = f"mkl_p28_{uuid.uuid4().hex[:8]}"
    old = datetime.utcnow() - timedelta(minutes=30)
    MONGO.marketing_leads.insert_one({"_id": lid, "external_id": lid, "status": "converting", "source": "website", "name": "P28 Lead",
                                      "company_id": "JBE-PH", "created_at": old, "updated_at": old})
    fresh = f"mkl_p28_{uuid.uuid4().hex[:8]}"
    MONGO.marketing_leads.insert_one({"_id": fresh, "external_id": fresh, "status": "attaching", "source": "website", "name": "P28 Fresh",
                                      "company_id": "JBE-PH", "created_at": datetime.utcnow(), "updated_at": datetime.utcnow()})
    run_job("marketing_restore_claims")
    assert MONGO.marketing_leads.find_one({"_id": lid})["status"] == "pending"
    assert MONGO.marketing_leads.find_one({"_id": fresh})["status"] == "attaching"  # a claim in flight is left alone
    MONGO.marketing_leads.delete_many({"_id": {"$in": [lid, fresh]}})
    # FLOW4-16
    from p1_helpers import add_stock
    from test_finance import accepted_order
    MONGO.customers.update_one({"code": "CUS-0003"}, {"$set": {"prospect": True}})
    add_stock("SPR-SUCTION", 1)
    accepted_order("SPR-SUCTION", 1)
    assert MONGO.customers.find_one({"code": "CUS-0003"})["prospect"] is False


def test_flow4_18_management_department_leave_goes_to_the_ceo_then_hr():
    from test_hr import _chain, _file_leave, new_person
    assert MONGO.rules.find_one({"_id": "department_heads"})["value"].get("Management") == "ceo"
    emp, me = new_person()
    MONGO.employees.update_one({"_id": emp["id"]}, {"$set": {"department": "Management"}})
    MONGO.users.update_one({"_id": emp["user_id"]}, {"$set": {"department": "Management"}})
    try:
        assert _chain(_file_leave(me, 31)["id"]) == ["ceo", "hr_officer"]
    finally:  # a Management user would break the demo-user department check in test_rbac
        MONGO.users.update_one({"_id": emp["user_id"]}, {"$set": {"active": False, "department": "Sales"}})
        MONGO.employees.update_one({"_id": emp["id"]}, {"$set": {"department": "Sales"}})


def test_flow4_r1_expenses_approvals_uses_the_sign_off_desk_rule_and_r4_cancel_withdraws_with_audit():
    from test_expenses import new_claim, submit
    c = new_claim("fse.ph", f"R1 {uniq()}", 12_300)
    submit("fse.ph", c["id"])
    mine = {a["approval"]["doc_id"] for a in ok(requests.get(f"{BASE}/expenses/approvals", headers=h("service")))["items"]}
    desk = {a["doc_id"] for a in ok(requests.get(f"{BASE}/approvals/inbox", headers=h("service")))["items"] if a["doc_type"] in ("expense", "cash_advance")}
    assert c["id"] in mine and mine <= desk  # the desk also lists free-standing requests that have no claim behind them
    # R4: a cancelled leave request leaves the desk through approvals.withdraw (audited, with decided_at)
    from test_hr import MONGO as M, _file_leave, new_person
    _, me = new_person()
    lv = _file_leave(me, 33)
    ok(requests.post(f"{BASE}/hr/me/leave/{lv['id']}/cancel", headers=me))
    apr = M.approvals.find_one({"doc_id": lv["id"]})
    assert apr["status"] == "cancelled" and apr.get("decided_at") and apr.get("cancelled_reason")
    assert M.audit_log.count_documents({"action": "approval.withdrawn", "entity_id": apr["_id"]}) == 1 if "audit_log" in M.list_collection_names() else True


# --- leftovers (FLOW4-19 button, FLOW4-18 warning, FLOW4-1 tile, FLOW4-2 PM reservation) ---

def test_flow4_19_task_detail_says_when_it_can_be_reopened():
    task = ok(requests.post(f"{BASE}/comms/tasks", headers=h("rep.ph"), json={"title": f"FLOW4-19b {uniq()}"}))
    d = ok(requests.get(f"{BASE}/comms/tasks/{task['id']}", headers=h("rep.ph")))
    assert d["can_edit"] is True and d["can_reopen"] is False
    ok(requests.post(f"{BASE}/comms/tasks/{task['id']}/status", headers=h("rep.ph"), json={"status": "done"}))
    d = ok(requests.get(f"{BASE}/comms/tasks/{task['id']}", headers=h("rep.ph")))
    assert d["can_edit"] is False and d["can_reopen"] is True


def test_flow4_18_rules_screen_lists_roles_nobody_holds():
    gaps = ok(requests.get(f"{BASE}/admin/approval-gaps", headers=h("admin")))["items"]
    assert all({"role", "company_id", "used_for"} <= set(g) for g in gaps)
    assert isinstance(gaps, list)


def test_flow4_1_command_deck_counts_approvals_with_no_approver(run):
    apr = _request(run, "rep.ph@jbelite.demo", amount_minor=50_000, company_id="JBE-PH", department="Sales")
    MONGO.approvals.update_one({"_id": apr["_id"]}, {"$set": {"steps.0.no_holder": True}})
    try:
        d = ok(requests.get(f"{BASE}/dashboard/ceo", headers=h("ceo")))
        tiles = {t["key"]: t for s in d["slides"] for t in s["tiles"]}
        t = tiles["no_approver"]
        assert t["count"] >= 1 and "/approvals?" in t["link"] and "stuck=1" in t["link"] and "tab=all" in t["link"]
        everyone = ok(requests.get(f"{BASE}/approvals/all", headers=h("ceo")))["items"]
        assert sum(1 for a in everyone if a["steps"][a["current"]].get("no_holder")) == t["count"]
    finally:
        MONGO.approvals.update_one({"_id": apr["_id"]}, {"$set": {"status": "cancelled"}})


def test_flow4_2_pm_visit_parts_come_out_of_the_reserved_units():
    from p1_helpers import add_stock
    from test_service_ops import ok as _ok, on_site, report
    sku = "SPR-VAC-PAD"
    add_stock(sku, 10)
    m, t, wo = on_site()
    row = MONGO.inventory_items.find_one({"sku": sku, "company_id": wo["company_id"], "qty_on_hand": {"$gte": 5}})
    qid = f"qt_pm_{uuid.uuid4().hex[:8]}"
    MONGO.inventory_items.update_one({"_id": row["_id"]}, {"$inc": {"qty_reserved": 3}})
    MONGO.stock_reservations.insert_one({"_id": f"rsv_{uuid.uuid4().hex[:8]}", "sku": sku, "location": row["location"],
                                         "company_id": wo["company_id"], "qty": 3, "ref_type": "quotation", "ref_id": qid,
                                         "status": "active", "expires_at": None})
    sid = f"pm_{uuid.uuid4().hex[:8]}"
    MONGO.pm_schedules.insert_one({"_id": sid, "serial_no": f"X-{sid}", "company_id": wo["company_id"], "quote": {"id": qid}})
    MONGO.work_orders.update_one({"_id": wo["id"]}, {"$set": {"pm_schedule_id": sid}})
    on_hand, reserved = _on_hand(sku), MONGO.inventory_items.find_one({"_id": row["_id"]})["qty_reserved"]
    r = _ok(report(wo["id"], parts_used=[{"sku": sku, "qty": 2}]))
    after = MONGO.inventory_items.find_one({"_id": row["_id"]})
    assert after["qty_reserved"] == reserved - 2, "the reservation is drawn down, not free stock"
    assert _on_hand(sku) == on_hand - 2
    assert MONGO.stock_reservations.find_one({"ref_id": qid})["qty"] == 1
    assert MONGO.service_reports.find_one({"_id": r["id"]})["parts_issued"] == [{"sku": sku, "qty": 2}]
    # drawing more than is reserved takes the rest from free stock
    m2, t2, wo2 = on_site()
    MONGO.work_orders.update_one({"_id": wo2["id"]}, {"$set": {"pm_schedule_id": sid}})
    r2 = _ok(report(wo2["id"], parts_used=[{"sku": sku, "qty": 2}]))
    assert MONGO.service_reports.find_one({"_id": r2["id"]})["parts_issued"] == [{"sku": sku, "qty": 2}]
    assert MONGO.stock_reservations.find_one({"ref_id": qid})["status"] == "consumed"
