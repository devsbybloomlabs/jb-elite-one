"""P5 KPI and commissions: KPI-01 dashboards (individual and department), KPI-02 targets against actuals, KPI-03 funnel,
KPI-04 commission runs from the rules engine, KPI-05 worked vs windfall treatment, KPI-06 engineer and employee
performance, KPI-07 incentive reports."""

from datetime import date

import requests

from conftest import BASE
from p1_helpers import h, ok, run_job
from test_field import new_customer, sent_quote_accepted

PERIOD = date.today().isoformat()[:7]
APPROVER = {"finance_manager": "finance", "ceo": "ceo"}


def windfall_and_worked() -> tuple[dict, dict]:
    """Two fresh JBE-PH orders for rep.ph, one forced worked and one windfall."""
    code = new_customer()
    a, b = sent_quote_accepted(code), sent_quote_accepted(code)
    ok(requests.post(f"{BASE}/field/matching/{a['id']}/override", headers=h("salesmgr"),
                     json={"type": "worked", "reason": "Visited on the phone campaign"}))
    ok(requests.post(f"{BASE}/field/matching/{b['id']}/override", headers=h("salesmgr"),
                     json={"type": "windfall", "reason": "Walk-in order, no field work"}))
    return a, b


def draft(company="JBE-PH", period=PERIOD) -> dict:
    """This month's draft run, recomputed (or created when there is none)."""
    runs = ok(requests.get(f"{BASE}/kpi/commissions/runs", headers=h("finance"),
                           params={"company_id": company, "period": period, "status": "draft"}))["items"]
    if runs:
        return ok(requests.post(f"{BASE}/kpi/commissions/runs/{runs[0]['id']}/recompute", headers=h("finance")))
    return ok(requests.post(f"{BASE}/kpi/commissions/runs", headers=h("finance"),
                            json={"company_id": company, "period": period}))


def run(rid: str, who="finance") -> dict:
    return ok(requests.get(f"{BASE}/kpi/commissions/runs/{rid}", headers=h(who)))


def deal_line(r: dict, so_id: str) -> dict | None:
    for ln in r["lines"]:
        for d in ln["deals"]:
            if d["so_id"] == so_id:
                return d
    return None


def decide(rid: str, approve=True, comment=None):
    """Walk the run's approval chain with the right people."""
    for _ in range(4):
        apr = run(rid)["approval"]
        if apr["status"] != "pending":
            return apr
        role = apr["steps"][apr["current"]]["role"]
        ok(requests.post(f"{BASE}/approvals/{apr['id']}/decide", headers=h(APPROVER[role]),
                         json={"approve": approve, "comment": comment}))
        if not approve:
            return run(rid)["approval"]
    return run(rid)["approval"]


def rule(key: str) -> dict:
    return ok(requests.get(f"{BASE}/admin/rules/{key}", headers=h("admin")))["value"]


def put_rule(key: str, value):
    ok(requests.put(f"{BASE}/admin/rules/{key}", headers=h("admin"), json={"value": value, "reason": "test"}))


# --- KPI-04 / KPI-05 -----------------------------------------------------------------------------------------------

def test_kpi04_kpi05_commission_math_worked_vs_windfall_from_the_rules():
    worked, windfall = windfall_and_worked()
    r = draft()
    pol = ok(requests.get(f"{BASE}/kpi/commissions/policy", headers=h("finance")))
    assert pol["rate_pct"] == float(rule("commission_plan")["rate_pct"])
    w, f = deal_line(r, worked["id"]), deal_line(r, windfall["id"])
    assert w and f, "fresh deals land in this month's draft"
    assert w["type"] == "worked" and w["multiplier"] == 1.0 and w["treatment"].startswith("Worked")
    assert f["type"] == "windfall" and f["multiplier"] == pol["windfall_multiplier"] and f["treatment"].startswith("Windfall")
    for d in (w, f):
        assert d["base_minor"] == d["order_total_minor"]  # PHP order in a PHP company
        assert d["commission_minor"] == round(d["base_minor"] * d["rate_pct"] * d["multiplier"] / 100)
    line = next(ln for ln in r["lines"] if ln["employee"]["id"] == "usr_rep_ph")
    assert line["amount_minor"] == line["worked_minor"] + line["windfall_minor"] + line["accelerator_minor"] \
        + line["adjustments_minor"]
    assert r["total_minor"] == sum(ln["amount_minor"] for ln in r["lines"])


def test_kpi04_rule_change_changes_the_result():
    worked, windfall = windfall_and_worked()
    plan = rule("commission_plan")
    r = draft()
    before_w, before_f = deal_line(r, worked["id"]), deal_line(r, windfall["id"])
    try:
        put_rule("commission_plan", {**plan, "rate_pct": float(plan["rate_pct"]) * 2,
                                     "windfall_multiplier": 1.0})
        r2 = draft()
        w, f = deal_line(r2, worked["id"]), deal_line(r2, windfall["id"])
        assert abs(w["commission_minor"] - 2 * before_w["commission_minor"]) <= 1
        assert f["commission_minor"] == round(f["base_minor"] * float(plan["rate_pct"]) * 2 / 100)
        assert f["commission_minor"] > before_f["commission_minor"]
        assert r2["policy"]["rate_pct"] == float(plan["rate_pct"]) * 2
    finally:
        put_rule("commission_plan", plan)
    assert deal_line(draft(), worked["id"])["commission_minor"] == before_w["commission_minor"]


def test_kpi04_category_rates_and_accelerator_from_commission_policy():
    worked, _ = windfall_and_worked()
    pol = rule("commission_policy")
    try:
        put_rule("commission_policy", {**pol, "category_rates": {"consumable": 5.0},
                                       "accelerator": {"enabled": True, "threshold_pct": 0.1, "multiplier": 1.5}})
        r = draft()
        d = deal_line(r, worked["id"])
        assert d["rate_pct"] == 5.0  # SPR-SUCTION is a consumable
        line = next(ln for ln in r["lines"] if ln["employee"]["id"] == "usr_rep_ph")
        assert line["accelerated"] and line["accelerator_minor"] == round(line["worked_minor"] * 0.5)
        bad = requests.put(f"{BASE}/admin/rules/commission_policy", headers=h("admin"),
                           json={"value": {**pol, "basis": "vibes"}, "reason": "test"})
        assert bad.status_code in (400, 422)
    finally:
        put_rule("commission_policy", pol)
    draft()


def test_kpi04_manual_adjustment_needs_a_reason_and_is_kept_on_recompute():
    r = draft()
    short = requests.post(f"{BASE}/kpi/commissions/runs/{r['id']}/adjustments", headers=h("finance"),
                          json={"user_id": "usr_rep_ph", "amount_minor": 50000, "reason": "x"})
    assert short.status_code == 422
    r = ok(requests.post(f"{BASE}/kpi/commissions/runs/{r['id']}/adjustments", headers=h("finance"),
                         json={"user_id": "usr_rep_ph", "amount_minor": 50000, "reason": "Trade show bonus"}))
    adj = next(a for a in r["adjustments"] if a["reason"] == "Trade show bonus")
    assert adj["by"]["id"] == "usr_fin"
    r = ok(requests.post(f"{BASE}/kpi/commissions/runs/{r['id']}/recompute", headers=h("finance")))
    line = next(ln for ln in r["lines"] if ln["employee"]["id"] == "usr_rep_ph")
    assert any(a["id"] == adj["id"] for a in line["adjustments"]) and line["adjustments_minor"] >= 50000
    r = ok(requests.delete(f"{BASE}/kpi/commissions/runs/{r['id']}/adjustments/{adj['id']}", headers=h("finance")))
    assert all(a["id"] != adj["id"] for a in r["adjustments"])


def test_kpi04_a_deal_is_commissioned_once_and_a_rejected_run_frees_it():
    worked, _ = windfall_and_worked()
    a = draft()
    assert deal_line(a, worked["id"])
    # one draft per company and month
    dup = requests.post(f"{BASE}/kpi/commissions/runs", headers=h("finance"), json={"company_id": "JBE-PH", "period": PERIOD})
    assert dup.status_code == 409
    ok(requests.post(f"{BASE}/kpi/commissions/runs/{a['id']}/submit", headers=h("admin")))
    # a supplementary run for the same month cannot take the submitted run's deals
    b = ok(requests.post(f"{BASE}/kpi/commissions/runs", headers=h("finance"), json={"company_id": "JBE-PH", "period": PERIOD}))
    assert b["supplementary"] and not deal_line(b, worked["id"])
    assert not {d["so_id"] for ln in b["lines"] for d in ln["deals"]} & {d["so_id"] for ln in a["lines"] for d in ln["deals"]}
    assert requests.post(f"{BASE}/kpi/commissions/runs/{a['id']}/recompute", headers=h("finance")).status_code == 409
    apr = decide(a["id"], approve=False, comment="Recheck the windfall split")
    assert apr["status"] == "rejected" and run(a["id"])["status"] == "rejected"
    b = ok(requests.post(f"{BASE}/kpi/commissions/runs/{b['id']}/recompute", headers=h("finance")))
    assert deal_line(b, worked["id"]), "rejected run released its deals"
    c = ok(requests.post(f"{BASE}/kpi/commissions/runs/{b['id']}/cancel", headers=h("finance"), json={"reason": "test"}))
    assert c["status"] == "cancelled"
    assert deal_line(draft(), worked["id"]), "cancelled run released its deals too"


def test_kpi04_approval_posts_dr6120_cr2340_and_queues_payroll_inputs():
    worked, windfall = windfall_and_worked()
    r = draft()
    assert deal_line(r, worked["id"]) and deal_line(r, windfall["id"])
    ok(requests.post(f"{BASE}/kpi/commissions/runs/{r['id']}/submit", headers=h("admin")))
    assert decide(r["id"])["status"] == "approved"
    d = run(r["id"])
    assert d["status"] == "approved" and d["approved_on"]
    je = ok(requests.get(f"{BASE}/finance/journals/{d['journal']['id']}", headers=h("finance")))
    dr = sum(ln["debit_minor"] for ln in je["lines"] if ln["account"] == "6120")
    cr = sum(ln["credit_minor"] for ln in je["lines"] if ln["account"] == "2340")
    assert dr == cr == d["total_minor"] > 0
    assert sum(ln["debit_minor"] for ln in je["lines"]) == sum(ln["credit_minor"] for ln in je["lines"])
    paid = {ln["employee"]["id"]: ln["amount_minor"] for ln in d["lines"] if ln["amount_minor"] > 0}
    pins = {p["employee"]["id"]: p for p in d["payroll_inputs"]}
    assert set(pins) == set(paid)
    for uid, amt in paid.items():
        assert pins[uid]["amount_minor"] == amt and pins[uid]["status"] == "pending"
    # approved runs are locked
    assert requests.post(f"{BASE}/kpi/commissions/runs/{r['id']}/cancel", headers=h("finance"), json={}).status_code == 409
    # those deals never come back in a later run
    nxt = draft()
    assert not deal_line(nxt, worked["id"]) and not deal_line(nxt, windfall["id"])


def test_kpi04_rbac():
    body = {"company_id": "JBE-PH", "period": PERIOD}
    assert requests.post(f"{BASE}/kpi/commissions/runs", headers=h("rep.ph"), json=body).status_code == 403
    assert requests.post(f"{BASE}/kpi/commissions/runs", headers=h("salesmgr"), json=body).status_code == 403
    assert requests.get(f"{BASE}/kpi/commissions/runs", headers=h("rep.ph")).status_code == 403
    assert requests.get(f"{BASE}/kpi/commissions/runs", headers=h("salesmgr")).status_code == 200
    assert requests.get(f"{BASE}/kpi/dashboard", headers=h("qa")).status_code == 403
    # a one-company viewer cannot open another company's runs
    th = ok(requests.get(f"{BASE}/kpi/commissions/runs", headers=h("finance"), params={"company_id": "JBE-TH"}))["items"]
    if th:
        assert requests.get(f"{BASE}/kpi/commissions/runs/{th[0]['id']}", headers=h("salesmgr")).status_code == 404
    assert requests.post(f"{BASE}/kpi/commissions/runs", headers=h("finance"),
                         json={"company_id": "JBE-PH", "period": "2026-13"}).status_code == 422


# --- KPI-01 --------------------------------------------------------------------------------------------------------

def test_kpi01_me_shows_only_my_own_figures():
    me = ok(requests.get(f"{BASE}/kpi/me", headers=h("rep.ph")))
    assert me["person"]["id"] == "usr_rep_ph" and me["sales"] is not None and len(me["trend"]) == 6
    assert all(ln.get("company_id") == "JBE-PH" for ln in me["commission"]["lines"])
    staff = ok(requests.get(f"{BASE}/kpi/me", headers=h("qa"), params={"period": "2026-Q4"}))
    assert staff["person"]["id"] == "usr_qa" and "sales" not in staff
    eng = ok(requests.get(f"{BASE}/kpi/me", headers=h("fse.ph")))
    assert eng["person"]["group"] == "service" and eng["engineer"] is not None
    # no way to ask for someone else through /me, and no KPI module access means no people view
    assert requests.get(f"{BASE}/kpi/people/usr_rep_th", headers=h("rep.ph")).status_code == 403
    assert requests.get(f"{BASE}/kpi/me", params={"period": "nope"}, headers=h("rep.ph")).status_code == 400
    assert requests.get(f"{BASE}/kpi/me").status_code == 401


def test_kpi01_department_dashboard_is_scoped_for_department_heads():
    people = ok(requests.get(f"{BASE}/kpi/people", headers=h("salesmgr")))["items"]
    assert people and {p["department"] for p in people if p["id"] != "usr_salesmgr"} <= {"Sales"}
    assert requests.get(f"{BASE}/kpi/people/usr_fin", headers=h("salesmgr")).status_code == 404
    rep = ok(requests.get(f"{BASE}/kpi/people/usr_rep_ph", headers=h("salesmgr")))
    assert rep["person"]["id"] == "usr_rep_ph"
    d = ok(requests.get(f"{BASE}/kpi/dashboard", headers=h("finance"), params={"period": PERIOD}))
    assert {"sales", "service", "people", "departments", "top_reps"} <= set(d)
    assert d["sales"]["gp_php_minor"] == d["sales"]["revenue_php_minor"] - d["sales"]["cogs_php_minor"]
    sd = ok(requests.get(f"{BASE}/kpi/dashboard", headers=h("finance"), params={"period": PERIOD, "department": "Sales"}))
    assert [x["department"] for x in sd["departments"]] == ["Sales"]
    assert requests.get(f"{BASE}/kpi/dashboard", headers=h("salesmgr"), params={"company_id": "JBE-TH"}).status_code == 403


# --- KPI-02 / KPI-03 -----------------------------------------------------------------------------------------------

def test_kpi02_targets_against_actuals_per_rep_department_company():
    plan = rule("sales_targets")
    t = ok(requests.get(f"{BASE}/kpi/targets", headers=h("finance"), params={"period": f"{date.today().year}-Q4"}))
    assert t["period"]["months"] == 3 and t["reps"]
    for r in t["reps"]:
        assert r["target_php_minor"] == int((plan.get("by_user") or {}).get(r["key"], plan["monthly_php_minor"])) * 3
    assert sum(d["target_php_minor"] for d in t["departments"]) == t["totals"]["target_php_minor"] \
        == sum(c["target_php_minor"] for c in t["companies"])
    assert sum(d["po_php_minor"] for d in t["departments"]) == t["totals"]["po_php_minor"]
    assert all({"checks", "score_pct"} <= set(k) for k in t["kpis"])


def test_kpi03_funnel_counts_roll_up_consistently():
    keys = ("visits", "rfqs", "quotes", "pos", "po_php_minor", "revenue_php_minor", "cogs_php_minor")
    for who in ("finance", "salesmgr"):
        for period in (PERIOD, str(date.today().year)):
            res = {by: ok(requests.get(f"{BASE}/kpi/funnel", headers=h(who), params={"period": period, "by": by}))
                   for by in ("rep", "department", "company")}
            total = res["company"]["total"]
            for k in keys:
                assert sum(r[k] for r in res["company"]["rows"]) == total[k]
                assert sum(r[k] for r in res["department"]["rows"]) == total[k]
                assert sum(r[k] for r in res["rep"]["rows"]) <= total[k]
            assert total["gp_php_minor"] == total["revenue_php_minor"] - total["cogs_php_minor"]
            assert [s["key"] for s in res["rep"]["stages"]] == ["visits", "rfqs", "quotes", "pos", "revenue_php_minor",
                                                                "gp_php_minor"]
    assert requests.get(f"{BASE}/kpi/funnel", headers=h("finance"), params={"by": "planet"}).status_code == 400


def test_kpi03_new_po_shows_in_the_funnel():
    before = ok(requests.get(f"{BASE}/kpi/funnel", headers=h("finance"), params={"period": PERIOD, "by": "rep"}))
    rep = lambda d: next(r for r in d["rows"] if r["key"] == "usr_rep_ph")  # noqa: E731
    windfall_and_worked()
    after = ok(requests.get(f"{BASE}/kpi/funnel", headers=h("finance"), params={"period": PERIOD, "by": "rep"}))
    assert rep(after)["pos"] == rep(before)["pos"] + 2 and rep(after)["quotes"] >= rep(before)["quotes"] + 2


# --- KPI-06 / KPI-07 -----------------------------------------------------------------------------------------------

def test_kpi06_engineer_and_employee_performance_with_trend():
    p = ok(requests.get(f"{BASE}/kpi/performance", headers=h("finance"), params={"period": PERIOD}))
    assert p["items"] and all(len(r["trend"]) == 6 for r in p["items"])
    eng = [r for r in p["items"] if r["group"] == "service"]
    assert eng and all(r["engineer"] is not None for r in eng)
    for r in eng:
        e = r["engineer"]
        assert e["resolved"] <= e["tickets"]
        metrics = {c["metric"] for c in r["checks"]}
        assert {"response_minutes", "resolution_hours", "attendance_rate_pct", "task_completion_pct"} <= metrics
    staff = ok(requests.get(f"{BASE}/kpi/performance", headers=h("finance"), params={"period": PERIOD, "group": "staff"}))
    assert all(r["engineer"] is None for r in staff["items"])


def test_kpi07_incentive_report_export_and_nightly_draft():
    res = run_job("kpi_commission_draft")
    assert res is not None
    y = str(date.today().year)
    rep = ok(requests.get(f"{BASE}/kpi/incentives", headers=h("finance"), params={"period": y}))
    assert rep["totals"]["earned_php_minor"] == sum(r["earned_php_minor"] for r in rep["rows"])
    for r in rep["rows"]:
        assert r["earned_php_minor"] >= 0 or r["incentives_php_minor"] < 0
    csv = requests.get(f"{BASE}/kpi/incentives/export", headers=h("finance"), params={"period": y})
    assert csv.status_code == 200 and "Rep,Department" in csv.text.splitlines()[0]
    assert requests.get(f"{BASE}/kpi/incentives/export", headers=h("hr")).status_code == 403  # view only
    for ds in ("commission_runs", "commission_lines"):
        assert requests.get(f"{BASE}/export/{ds}", headers=h("finance"), params={"format": "csv"}).status_code == 200


def test_kpi04_finance_manager_submits_and_the_next_tier_approves():
    windfall_and_worked()
    r = draft()
    ok(requests.post(f"{BASE}/kpi/commissions/runs/{r['id']}/submit", headers=h("finance")))
    apr = run(r["id"])
    steps = ok(requests.get(f"{BASE}/approvals/{apr['approval_id']}", headers=h("ceo")))["steps"]
    assert [s["role"] for s in steps] == ["ceo"]
    assert decide(r["id"])["status"] == "approved"


# --- QA fixes ------------------------------------------------------------------------------------------------------

def test_qa_kpi_concurrent_creates_leave_one_draft_per_company_and_month():
    from concurrent.futures import ThreadPoolExecutor
    period = "2001-07"  # no orders: the runs stay empty, and sort below real months
    for r in ok(requests.get(f"{BASE}/kpi/commissions/runs", headers=h("finance"),
                             params={"company_id": "JBE-PH", "period": period, "status": "draft"}))["items"]:
        ok(requests.post(f"{BASE}/kpi/commissions/runs/{r['id']}/cancel", headers=h("finance"), json={}))
    body = {"company_id": "JBE-PH", "period": period}
    with ThreadPoolExecutor(4) as ex:
        res = list(ex.map(lambda _: requests.post(f"{BASE}/kpi/commissions/runs", headers=h("finance"), json=body),
                          range(4)))
    codes = sorted(r.status_code for r in res)
    assert codes == [200, 409, 409, 409], codes
    drafts = ok(requests.get(f"{BASE}/kpi/commissions/runs", headers=h("finance"),
                             params={"company_id": "JBE-PH", "period": period, "status": "draft"}))["items"]
    assert len(drafts) == 1 and drafts[0]["number"]
    # once the draft is gone a new one can be opened again
    ok(requests.post(f"{BASE}/kpi/commissions/runs/{drafts[0]['id']}/cancel", headers=h("finance"), json={}))
    again = ok(requests.post(f"{BASE}/kpi/commissions/runs", headers=h("finance"), json=body))
    ok(requests.post(f"{BASE}/kpi/commissions/runs/{again['id']}/cancel", headers=h("finance"), json={}))


def test_qa_kpi_adjustment_amount_bound_and_visible_reason():
    r = draft()
    url = f"{BASE}/kpi/commissions/runs/{r['id']}/adjustments"
    for amt in (1e20, 10 ** 20, -(10 ** 13)):
        res = requests.post(url, headers=h("finance"), json={"user_id": "usr_rep_ph", "amount_minor": amt,
                                                             "reason": "Huge bonus test"})
        assert res.status_code in (400, 422), (amt, res.status_code)
    assert requests.post(url, headers=h("finance"), json={"user_id": "usr_rep_ph", "amount_minor": 100,
                                                          "reason": "  ab        "}).status_code == 422
    r = ok(requests.post(url, headers=h("finance"), json={"user_id": "usr_rep_ph", "amount_minor": 100,
                                                          "reason": "   Spiff   "}))
    adj = next(a for a in r["adjustments"] if a["reason"] == "Spiff")
    ok(requests.delete(f"{url}/{adj['id']}", headers=h("finance")))


def test_qa_kpi_commission_policy_validator_types_and_categories():
    pol = rule("commission_policy")
    url = f"{BASE}/admin/rules/commission_policy"
    bad = [
        {**pol, "accelerator": {**pol["accelerator"], "enabled": "yes"}},
        {**pol, "accelerator": {**pol["accelerator"], "enabled": 1}},
        {**pol, "accelerator": {**pol["accelerator"], "multiplier": True}},
        {**pol, "category_rates": {"kit": True}},
        {**pol, "category_rates": {"gadget": 5}},
        {**pol, "category_rates": ["kit"]},
        {**pol, "surprise": 1},
    ]
    try:
        for v in bad:
            assert requests.put(url, headers=h("admin"), json={"value": v, "reason": "test"}).status_code in (400, 422), v
        good = {**pol, "category_rates": {c: 4.0 for c in ("handler", "kit", "part", "consumable")}}
        ok(requests.put(url, headers=h("admin"), json={"value": good, "reason": "test"}))
    finally:
        put_rule("commission_policy", pol)


def test_qa_kpi_period_out_of_range_is_a_readable_400():
    for period in ("9999-12", "1999-01", "2101"):
        res = requests.get(f"{BASE}/kpi/me", headers=h("rep.ph"), params={"period": period})
        assert res.status_code == 400 and "between 2000 and 2100" in res.json()["detail"], res.text
    assert requests.get(f"{BASE}/kpi/dashboard", headers=h("finance"), params={"period": "9999-Q4"}).status_code == 400
    assert requests.post(f"{BASE}/kpi/commissions/runs", headers=h("finance"),
                         json={"company_id": "JBE-PH", "period": "9999-12"}).status_code == 400


def test_qa_kpi_earned_counts_approved_runs_only_and_csv_headers():
    worked, _ = windfall_and_worked()
    r = draft()
    y = str(date.today().year)
    before = ok(requests.get(f"{BASE}/kpi/incentives", headers=h("finance"), params={"period": y}))
    me = ok(requests.get(f"{BASE}/kpi/me", headers=h("rep.ph")))
    assert set(me["commission"]) >= {"earned", "pending", "lines"}
    drafted = sum(ln["amount_minor"] for ln in me["commission"]["lines"] if ln["status"] in ("draft", "submitted")
                  and ln["currency"] == "PHP")
    assert me["commission"]["pending"].get("PHP", 0) == drafted
    ok(requests.post(f"{BASE}/kpi/commissions/runs/{r['id']}/submit", headers=h("admin")))
    mid = ok(requests.get(f"{BASE}/kpi/incentives", headers=h("finance"), params={"period": y}))
    assert mid["totals"]["earned_php_minor"] == before["totals"]["earned_php_minor"]
    assert decide(r["id"])["status"] == "approved"
    after = ok(requests.get(f"{BASE}/kpi/incentives", headers=h("finance"), params={"period": y}))
    assert after["totals"]["earned_php_minor"] >= before["totals"]["earned_php_minor"] + run(r["id"])["total_minor"] - 1
    ran = next(x for x in after["runs"] if x["id"] == r["id"])
    assert ran["total_php_minor"] == ran["total_minor"]  # PHP company
    th = [x for x in after["runs"] if x["currency"] != "PHP"]
    assert all("total_php_minor" in x for x in th)
    head = requests.get(f"{BASE}/kpi/incentives/export", headers=h("finance"), params={"period": y}).text.splitlines()[0]
    assert "Worked commission (PHP)" in head and "Windfall commission (PHP)" in head and "deals (PHP)" not in head


def test_qa_kpi_non_sales_adjustment_has_no_attainment():
    r = draft()
    url = f"{BASE}/kpi/commissions/runs/{r['id']}/adjustments"
    r = ok(requests.post(url, headers=h("finance"), json={"user_id": "usr_fin", "amount_minor": 1000,
                                                          "reason": "Month-end help"}))
    line = next(ln for ln in r["lines"] if ln["employee"]["id"] == "usr_fin")
    assert line["attainment_pct"] is None
    rep = next((ln for ln in r["lines"] if ln["employee"]["id"] == "usr_rep_ph"), None)
    if rep:
        assert rep["attainment_pct"] is not None
    adj = next(a for a in r["adjustments"] if a["employee"]["id"] == "usr_fin")
    ok(requests.delete(f"{url}/{adj['id']}", headers=h("finance")))


def test_qa_kpi_parallel_submit_makes_one_chain_and_freezes_adjustments():
    from concurrent.futures import ThreadPoolExecutor
    windfall_and_worked()
    r = draft()
    with ThreadPoolExecutor(5) as pool:
        codes = sorted(pool.map(lambda _: requests.post(f"{BASE}/kpi/commissions/runs/{r['id']}/submit",
                                                        headers=h("admin")).status_code, range(5)))
    assert codes.count(200) == 1 and 500 not in codes
    apr = run(r["id"])["approval"]
    assert apr["status"] == "pending"
    adj = requests.post(f"{BASE}/kpi/commissions/runs/{r['id']}/adjustments", headers=h("finance"),
                        json={"user_id": "usr_rep_ph", "amount_minor": 1000, "reason": "Late spiff"})
    assert adj.status_code == 409
    decide(r["id"], approve=False, comment="test cleanup")
