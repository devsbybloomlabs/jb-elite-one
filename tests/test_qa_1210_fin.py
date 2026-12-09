"""QA 2026-12-10 regressions: Treasury, Expenses, People Hub, Scoreboard, Account and Sign-off Desk (FIN-*)."""

import uuid
from datetime import date, timedelta

import requests

from conftest import BASE
from p1_helpers import h, ok


def _weekday(after_days: int) -> date:
    d = date.today() + timedelta(days=after_days)
    while d.weekday() >= 5:
        d += timedelta(days=1)
    return d


def _new_staff(dept="Sales"):
    email = f"fin-{uuid.uuid4().hex[:8]}@jbelite.demo"
    r = ok(requests.post(f"{BASE}/admin/users", headers=h("admin"), json={
        "email": email, "name": f"Test {email[4:10].upper()}", "role_ids": ["staff"], "company_ids": ["JBE-PH"],
        "department": dept}))
    ok(requests.post(f"{BASE}/hr/employees", headers=h("finance"), json={
        "name": r["user"]["name"], "email": email, "company_id": "JBE-PH", "department": dept, "position": "Tester",
        "hire_date": "2024-01-15", "user_id": r["user"]["id"],
        "pay": {"basis": "monthly", "base_minor": 30_000_00, "allowances": []}}))
    from conftest import headers_for
    return r["user"], headers_for(email, r["temporary_password"])


def _approval_for(doc_id: str, who: str) -> dict:
    items = ok(requests.get(f"{BASE}/approvals/inbox", headers=h(who)))["items"]
    return next(a for a in items if a["doc_id"] == doc_id)


# ---------- FIN-6 / FIN-22 / FIN-25 ----------

def test_fin6_leave_approval_card_has_dates_balance_and_a_link_the_viewer_can_open():
    user, me = _new_staff()
    d = _weekday(40)
    lv = ok(requests.post(f"{BASE}/hr/me/leave", headers=me, json={"type": "vacation", "start": d.isoformat(),
                                                                    "end": d.isoformat(), "reason": "Family"}))
    apr = _approval_for(lv["id"], "salesmgr")
    assert d.isoformat() not in apr["title"] and "1 day," in apr["title"]  # FIN-25: no ISO date in the title
    card = ok(requests.get(f"{BASE}/approvals/{apr['id']}", headers=h("salesmgr")))
    assert d.isoformat() not in card["title"] and card["title"].startswith("Vacation leave: ")
    facts = {f["label"]: f for f in card["document"]["facts"]}
    assert facts["Dates"]["start"] == d.isoformat() and facts["Type"]["value"] == "Vacation leave"
    assert "Balance after this" in facts and facts["Reason"]["value"] == "Family"
    assert card["link"] is None  # the department head cannot open People Hub: no dead link
    assert ok(requests.get(f"{BASE}/approvals/{apr['id']}", headers=h("hr")))["link"].startswith("/hr/leave")
    assert ok(requests.get(f"{BASE}/approvals/{apr['id']}", headers=me))["link"] == "/account/work/leave"
    ok(requests.post(f"{BASE}/hr/me/leave/{lv['id']}/cancel", headers=me))


def test_fin6_overtime_approval_card_has_the_day_and_hours():
    user, me = _new_staff()
    d = _weekday(3)
    ot = ok(requests.post(f"{BASE}/hr/me/overtime", headers=me, json={"date": d.isoformat(), "hours": 2.5}))
    apr = _approval_for(ot["id"], "salesmgr")
    card = ok(requests.get(f"{BASE}/approvals/{apr['id']}", headers=h("salesmgr")))
    facts = {f["label"]: f for f in card["document"]["facts"]}
    assert facts["Date"]["value"] == d.isoformat() and facts["Hours"]["value"] == "2.5 h"
    assert facts["Day"]["value"] == "Regular day" and card["link"] is None
    ok(requests.post(f"{BASE}/hr/me/overtime/{ot['id']}/cancel", headers=me))


# ---------- FIN-18 ----------

def test_fin18_admin_requests_go_to_hr_and_leave_goes_to_the_department_head_then_hr():
    user, me = _new_staff()
    r = ok(requests.post(f"{BASE}/hr/me/requests", headers=me, json={"type": "coe", "details": "For a visa"}))
    apr = _approval_for(r["id"], "hr")
    assert [s["role"] for s in apr["steps"]] == ["hr_officer"]
    assert not any(a["doc_id"] == r["id"] for a in ok(requests.get(f"{BASE}/approvals/inbox", headers=h("salesmgr")))["items"])
    card = ok(requests.get(f"{BASE}/approvals/{apr['id']}", headers=h("hr")))
    assert card["link"].startswith("/hr/assets") and card["document"]["facts"][0]["value"] == "Certificate of employment"
    d = _weekday(50)
    lv = ok(requests.post(f"{BASE}/hr/me/leave", headers=me, json={"type": "vacation", "start": d.isoformat(), "end": d.isoformat()}))
    # P21: leave is the department head first, then HR
    assert [s["role"] for s in _approval_for(lv["id"], "salesmgr")["steps"]] == ["sales_manager", "hr_officer"]
    ok(requests.post(f"{BASE}/hr/me/leave/{lv['id']}/cancel", headers=me))
    ok(requests.post(f"{BASE}/hr/me/requests/{r['id']}/cancel", headers=me))


# ---------- FIN-9 / FIN-15 ----------

def test_fin9_receivables_and_payables_by_age_tie_to_the_books():
    for co in ("JBE-PH", "JBE-TH", "JBE-SG"):
        s = ok(requests.get(f"{BASE}/accounting/summary", headers=h("finance"), params={"company_id": co}))
        assets = {r["account"]: r["amount_minor"] for r in s["balance_sheet"]["assets"]["rows"]}
        liabs = {r["account"]: r["amount_minor"] for r in s["balance_sheet"]["liabilities"]["rows"]}
        ar = ok(requests.get(f"{BASE}/finance/aging", headers=h("finance"), params={"kind": "ar", "company_id": co}))
        ap = ok(requests.get(f"{BASE}/finance/aging", headers=h("finance"), params={"kind": "ap", "company_id": co}))
        assert ar["currency"] == s["currency"] and ar["basis"] == "booked"
        # a centavo per document of rounding at most (balance x booked rate)
        assert abs(ar["totals"]["total_php_minor"] - assets.get("1100", 0)) <= 5, co
        assert abs(ap["totals"]["total_php_minor"] - liabs.get("2000", 0)) <= 5, co


def test_fin15_summary_equity_earnings_split_so_the_period_row_equals_net_profit():
    s = ok(requests.get(f"{BASE}/accounting/summary", headers=h("finance"), params={"company_id": "JBE-PH"}))
    rows = {r.get("key"): r for r in s["balance_sheet"]["equity"]["rows"]}
    net = s["profit_and_loss"]["net_profit_minor"]
    if net:
        assert rows["period_earnings"]["amount_minor"] == net
    assert s["balance_sheet"]["balanced"]
    assert not any(r["name"] == "Earnings to date" for r in s["balance_sheet"]["equity"]["rows"])


# ---------- FIN-13 / FIN-14 ----------

def test_fin13_insights_follow_the_business_picker():
    all_ = ok(requests.get(f"{BASE}/finance/overview", headers=h("finance")))
    ph = ok(requests.get(f"{BASE}/finance/overview", headers=h("finance"), params={"company_id": "JBE-PH"}))
    assert ph["receivables_php_minor"] <= all_["receivables_php_minor"]
    assert set(ph["cash_by_company"]) == {"JBE-PH"}
    ins = ok(requests.get(f"{BASE}/finance/insights", headers=h("finance"), params={"company_id": "JBE-PH"}))
    assert ins["scope_key"] == "JBE-PH" and all(o["company_id"] == "JBE-PH" for o in ins["flags"]["overdue"])
    assert "variance_threshold_pct" in ins["flags"]
    # an accountant cannot widen their view through the picker
    assert requests.get(f"{BASE}/finance/overview", headers=h("accountant"), params={"company_id": "JBE-TH"}).status_code == 403


# ---------- FIN-17 ----------

def test_fin17_my_leave_gives_the_balance_of_the_year_asked_for():
    user, me = _new_staff()
    this_year = date.today().year
    now_ = ok(requests.get(f"{BASE}/hr/me/leave", headers=me))
    assert now_["year"] == this_year
    d = _weekday(5)
    lv = ok(requests.post(f"{BASE}/hr/me/leave", headers=me, json={"type": "vacation", "start": d.isoformat(), "end": d.isoformat()}))
    nxt = ok(requests.get(f"{BASE}/hr/me/leave", headers=me, params={"year": d.year + 1}))
    vac = lambda r: next(b for b in r["balances"] if b["type"] == "vacation")  # noqa: E731
    assert nxt["year"] == d.year + 1 and vac(nxt)["pending"] == 0 and vac(nxt)["balance"] == vac(nxt)["entitled"]
    assert vac(ok(requests.get(f"{BASE}/hr/me/leave", headers=me, params={"year": d.year})))["pending"] == 1
    assert requests.get(f"{BASE}/hr/me/leave", headers=me, params={"year": 1}).status_code == 422
    ok(requests.post(f"{BASE}/hr/me/leave/{lv['id']}/cancel", headers=me))


# ---------- FIN-19 ----------

def test_fin19_hr_sees_the_whole_company_in_whos_in_today():
    hr = ok(requests.get(f"{BASE}/activity/presence", headers=h("hr")))
    assert hr["scope"] == "company" and hr["counts"]["people"] > 1
    assert len({p["department"] for p in hr["items"]}) > 1
    sales = ok(requests.get(f"{BASE}/activity/presence", headers=h("qa")))
    assert sales["scope"] == "department" and {p["department"] for p in sales["items"] if p["id"] != "usr_qa"} <= {"Sales"}
