"""P7 CEO view (CEO-02..08) and the management advisor (AI-06)."""

import io
from datetime import date

import requests
from openpyxl import load_workbook

from conftest import BASE
from p1_helpers import h, ok, run_job

KEYS = ["bookings", "revenue", "gross_profit", "cash"]


def test_ceo02_headline_against_target_and_forecast():
    assert requests.get(f"{BASE}/dashboard/ceo").status_code == 401
    d = ok(requests.get(f"{BASE}/dashboard/ceo", headers=h("ceo")))
    assert [x["key"] for x in d["headline"]] == KEYS
    for x in d["headline"]:
        assert isinstance(x["value_minor"], int) and "target_minor" in x and "forecast_minor" in x and "delta_pct" in x
    bk = d["headline"][0]
    assert bk["target_minor"] and bk["target_minor"] > 0  # sales_targets rule x reps
    assert bk["delta_pct"] == round((bk["value_minor"] - bk["target_minor"]) / bk["target_minor"] * 100, 1)
    assert bk["forecast_source"] == "intel_forecast"
    assert d["headline"][3]["target_kind"] == "floor"
    assert d["currency"] == "PHP" and d["filters_applied"]["label"] == f"{date.today():%Y-%m}"
    # the v1 dashboard contract is untouched
    v1 = ok(requests.get(f"{BASE}/dashboard", headers=h("ceo")))
    assert [k["key"] for k in v1["kpis"]] == ["sales_mtd", "open_quotes", "open_pos", "deliveries", "inventory"]


def test_ceo03_operations():
    ops = ok(requests.get(f"{BASE}/dashboard/ceo", headers=h("ceo")))["operations"]
    for k in ("quotations", "purchase_orders", "deliveries", "delayed_orders", "collections", "receivables", "payables"):
        assert k in ops, k
    assert ops["deliveries"]["late"] == ops["delayed_orders"]["count"] or ops["delayed_orders"]["count"] >= ops["deliveries"]["late"]
    for o in ops["delayed_orders"]["items"]:
        assert o["link"] == f"/logistics/orders/{o['id']}" and o["days_late"] >= 0
    assert ops["receivables"]["overdue_minor"] <= ops["receivables"]["open_minor"]


def test_ceo04_performance_sections():
    p = ok(requests.get(f"{BASE}/dashboard/ceo", headers=h("ceo")))["performance"]
    for k in ("visit_conversion", "engineers", "service", "machines", "competitors", "kpis", "commissions", "by_country", "by_company"):
        assert k in p, k
    assert {r["company_id"] for r in p["by_company"]} >= {"JBE-PH", "JBE-SG", "JBE-TH", "JBE-US"}
    ph = next(r for r in p["by_country"] if r["country"] == "PH")
    assert ph["bookings_minor"] == next(r for r in p["by_company"] if r["company_id"] == "JBE-PH")["bookings_minor"]
    assert set(p["competitors"]) >= {"accounts", "units", "top"} and isinstance(p["machines"], list)
    assert p["visit_conversion"] is not None and "visits" in p["visit_conversion"]


def test_ceo05_filters():
    allc = ok(requests.get(f"{BASE}/dashboard/ceo", headers=h("ceo"), params={"period": "year"}))
    ph = ok(requests.get(f"{BASE}/dashboard/ceo", headers=h("ceo"), params={"period": "year", "country": "ph"}))
    assert ph["filters_applied"]["companies"] == ["JBE-PH"] and ph["filters_applied"]["label"] == str(date.today().year)
    assert [r["company_id"] for r in ph["performance"]["by_company"]] == ["JBE-PH"]
    assert ph["headline"][0]["value_minor"] <= allc["headline"][0]["value_minor"]
    kit = ok(requests.get(f"{BASE}/dashboard/ceo", headers=h("ceo"), params={"period": "year", "product_line": "kit"}))
    assert kit["headline"][0]["value_minor"] <= allc["headline"][0]["value_minor"]
    assert kit["headline"][0]["target_minor"] is None and kit["filters_applied"]["notes"]
    sup = ok(requests.get(f"{BASE}/dashboard/ceo", headers=h("ceo"),
                          params={"period": "quarter", "start": "2026-07-15", "supplier": "SUP-0001", "department": "Sales"}))
    assert sup["filters_applied"]["label"] == "2026-Q3" and sup["filters_applied"]["start"] == "2026-07-01"
    assert sup["operations"]["purchase_orders"]["open"] <= allc["operations"]["purchase_orders"]["open"]
    co = ok(requests.get(f"{BASE}/dashboard/ceo", headers=h("ceo"), params={"company_id": "JBE-SG"}))
    assert co["filters_applied"]["companies"] == ["JBE-SG"]
    assert requests.get(f"{BASE}/dashboard/ceo", headers=h("ceo"), params={"period": "week"}).status_code == 400
    assert requests.get(f"{BASE}/dashboard/ceo", headers=h("ceo"), params={"start": "not-a-date"}).status_code == 400
    opts = ok(requests.get(f"{BASE}/dashboard/ceo/options", headers=h("ceo")))
    assert "PH" in opts["countries"] and "kit" in opts["product_lines"] and opts["suppliers"]


def test_ceo05_scope_and_rbac():
    # the sales manager is limited to JBE-PH and has no finance access: no revenue, cash or receivables
    qa = ok(requests.get(f"{BASE}/dashboard/ceo", headers=h("salesmgr")))
    assert qa["filters_applied"]["companies"] == ["JBE-PH"]
    assert [x["key"] for x in qa["headline"]] == ["bookings"]
    assert "receivables" not in qa["operations"]
    assert requests.get(f"{BASE}/dashboard/ceo", headers=h("salesmgr"), params={"company_id": "JBE-TH"}).status_code == 403
    assert requests.get(f"{BASE}/dashboard/ceo", headers=h("shipping")).status_code == 403
    assert requests.get(f"{BASE}/dashboard/digest", headers=h("shipping")).status_code == 403


def test_ceo06_digest_and_job_idempotent():
    d = ok(requests.get(f"{BASE}/dashboard/digest", headers=h("ceo")))
    assert set(d) >= {"date", "visits", "service", "highlights", "sources"} and d["highlights"]
    for v in d["visits"]:
        assert v["link"] == f"/field/visits/{v['id']}"
    ids = {s["id"] for s in d["sources"]}
    assert {v["id"] for v in d["visits"]} | {r["id"] for r in d["service"]} == ids
    # a past day with a seeded visit
    past = ok(requests.get(f"{BASE}/dashboard/digest", headers=h("ceo"), params={"date": "2026-11-28"}))
    assert past["date"] == "2026-11-28"
    assert requests.get(f"{BASE}/dashboard/digest", headers=h("ceo"), params={"date": "2026-13-01"}).status_code == 400
    first = run_job("ceo_daily_digest")
    assert first["status"] == "ok" and first["result"]["status"] in ("stored", "refreshed")
    # the notice goes out once per day (an earlier run may have sent it), so look it up rather than paging the bell
    mongo = _mongo()
    link = f"/dashboard?digest={d['date']}"
    assert mongo.notifications.find_one({"user_id": "usr_ceo", "link": link})
    sent = mongo.notifications.count_documents({"user_id": "usr_ceo", "link": link})
    again = run_job("ceo_daily_digest")
    assert again["result"]["status"] == "refreshed" and again["result"]["notified"] == 0
    assert mongo.notifications.count_documents({"user_id": "usr_ceo", "link": link}) == sent
    assert ok(requests.get(f"{BASE}/dashboard/digest", headers=h("ceo"), params={"date": d["date"]}))["stored"]


def _mongo():
    import os
    from pymongo import MongoClient
    return MongoClient(os.environ.get("MONGO_URL", "mongodb://localhost:27017"))[os.environ.get("DB_NAME", "jb_elite")]


def test_ceo06_early_run_does_not_freeze_the_day():
    """An early run (tests, a manual run at noon) must not freeze a partial digest: the next run refreshes it."""
    mongo = _mongo()
    run_job("ceo_daily_digest")
    day = ok(requests.get(f"{BASE}/dashboard/digest", headers=h("ceo")))["date"]
    # simulate a digest frozen early in the day with nothing in it
    mongo.digests.update_one({"date": day}, {"$set": {"visits": [], "service": [], "sources": [],
                                                      "counts": {"visits": 0, "service": 0, "forecast_signals_minor": 0},
                                                      "highlights": ["stale"]}})
    res = run_job("ceo_daily_digest")["result"]
    assert res["status"] == "refreshed"
    row = mongo.digests.find_one({"date": day})
    assert row["highlights"] != ["stale"] and row["counts"]["visits"] == res["visits"]
    assert row["counts"]["service"] == res["service"] and row.get("refreshed_at")
    assert mongo.digests.count_documents({"date": day}) == 1


def test_ceo07_ai06_why_below_target_cites_records():
    a = ok(requests.post(f"{BASE}/dashboard/ask", headers=h("ceo"), json={"question": "Why are sales below target?"}))
    assert a["confident"] and "target" in a["topics"]
    assert "target of PHP" in a["answer"]
    assert a["sources"], a
    for s in a["sources"]:
        assert set(s) >= {"type", "id", "label", "link"} and s["link"].startswith("/")
    types = {s["type"] for s in a["sources"]}
    assert types & {"rep", "opportunity", "customer"}
    assert a["recommendations"] and all(r["text"] for r in a["recommendations"])
    cited = {(s["type"], s["id"]) for s in a["sources"]}
    for r in a["recommendations"]:
        if r["source"]:
            assert (r["source"]["type"], r["source"]["id"]) in cited
    # every cited opportunity is a real record
    for s in a["sources"]:
        if s["type"] == "opportunity":
            assert s["label"].split(" ")[0].startswith("OPP-")
    # figures are copied from the headline, never invented
    head = ok(requests.get(f"{BASE}/dashboard/ceo", headers=h("ceo")))["headline"][0]
    assert f"PHP {head['target_minor'] / 100:,.0f}" in a["answer"]


def test_ceo07_ask_keeps_v1_contract_and_cites_late_orders():
    a = ok(requests.post(f"{BASE}/dashboard/ask", headers=h("ceo"), json={"question": "Which orders are late?"}))
    assert a["confident"] and "late" in a["topics"] and "orders are past their committed date" in a["answer"]
    assert all(s["type"] == "sales_order" for s in a["sources"])
    for s in a["sources"]:
        assert s["label"].split(" ")[0] in a["answer"]
    b = ok(requests.post(f"{BASE}/dashboard/ask", headers=h("ceo"), json={"question": "How much is in open quotations and stock?"}))
    assert set(b["topics"]) >= {"quotes", "inventory"} and "target" not in b["topics"] and "PHP" in b["answer"]
    c = ok(requests.post(f"{BASE}/dashboard/ask", headers=h("ceo"), json={"question": "what's the weather"}))
    assert not c["confident"] and c["sources"] == []
    f = ok(requests.post(f"{BASE}/dashboard/ask", headers=h("ceo"), json={"question": "How are collections and cash?"}))
    assert "finance" in f["topics"] and any(s["type"] == "invoice" for s in f["sources"])
    assert requests.post(f"{BASE}/dashboard/ask", headers=h("ceo"), json={"question": "x"}).status_code == 422


def test_ceo08_management_reports_export():
    lst = ok(requests.get(f"{BASE}/dashboard/reports", headers=h("ceo")))["items"]
    keys = [r["key"] for r in lst]
    assert keys == ["sales_by_period", "pipeline_forecast", "receivables_aging", "service_performance",
                    "supplier_performance", "kpi_commissions"]
    for k in keys:
        j = ok(requests.get(f"{BASE}/dashboard/reports/{k}", headers=h("ceo"), params={"format": "json", "period": "year"}))
        assert j["columns"] and isinstance(j["rows"], list), k
    sbp = ok(requests.get(f"{BASE}/dashboard/reports/sales_by_period", headers=h("ceo"), params={"format": "json", "period": "quarter"}))
    assert len(sbp["rows"]) == 3 * 4  # three months x four companies
    r = requests.get(f"{BASE}/dashboard/reports/receivables_aging", headers=h("ceo"), params={"format": "xlsx"})
    assert r.status_code == 200 and "spreadsheetml" in r.headers["content-type"]
    ws = load_workbook(io.BytesIO(r.content)).active
    assert [c.value for c in ws[1]][:2] == ["Invoice", "Customer"]
    csv = requests.get(f"{BASE}/dashboard/reports/sales_by_period", headers=h("ceo"), params={"format": "csv", "country": "SG"})
    assert csv.status_code == 200 and "Bookings (PHP)" in csv.text and "JBE-PH" not in csv.text
    assert requests.get(f"{BASE}/dashboard/reports/nope", headers=h("ceo")).status_code == 404
    # managers without finance don't get the receivables report; managers who view the dashboard may download (CEO-08)
    sm_keys = [x["key"] for x in ok(requests.get(f"{BASE}/dashboard/reports", headers=h("salesmgr")))["items"]]
    assert "receivables_aging" not in sm_keys and "pipeline_forecast" in sm_keys
    r = requests.get(f"{BASE}/dashboard/reports/pipeline_forecast", headers=h("salesmgr"), params={"format": "csv"})
    assert r.status_code == 200
    assert requests.get(f"{BASE}/dashboard/reports/receivables_aging", headers=h("salesmgr")).status_code in (403, 404)
    # a role without dashboard view can't download at all
    assert requests.get(f"{BASE}/dashboard/reports/pipeline_forecast", headers=h("rep.ph")).status_code == 403


def _bookings(**params) -> dict:
    return ok(requests.get(f"{BASE}/dashboard/ceo", headers=h("ceo"), params=params))["headline"][0]


def test_ceo05_line_filters_never_grow_the_forecast():
    """A product line or supplier narrows the forecast like the actuals; zero is a valid forecast, not a reason to
    fall back to the unfiltered pipeline. Unknown values are rejected."""
    allf = _bookings()
    opts = ok(requests.get(f"{BASE}/dashboard/ceo/options", headers=h("ceo")))
    lines = opts["product_lines"]
    parts = 0
    for pl in lines:
        b = _bookings(product_line=pl)
        assert b["forecast_source"] == "intel_forecast", pl
        assert b["forecast_minor"] <= allf["forecast_minor"], pl
        parts += b["forecast_minor"]
    assert parts <= allf["forecast_minor"]  # the lines split the total (unspecified items are in no line)
    for sup in [s["code"] for s in opts["suppliers"]][:6]:
        b = _bookings(supplier=sup)
        assert b["forecast_source"] == "intel_forecast" and b["forecast_minor"] <= allf["forecast_minor"], sup
        if b["value_minor"] == 0 and b["forecast_minor"] == 0:
            assert b["best_minor"] == 0  # nothing matches: zero, not the unfiltered pipeline
    for bad in ({"product_line": "spare"}, {"supplier": "SUP-NOPE"}):
        assert requests.get(f"{BASE}/dashboard/ceo", headers=h("ceo"), params=bad).status_code == 400
        assert requests.get(f"{BASE}/dashboard/reports/sales_by_period", headers=h("ceo"),
                            params={**bad, "format": "json"}).status_code == 400


def test_ceo04_commissions_leave_out_cancelled_and_rejected_runs():
    comm = ok(requests.get(f"{BASE}/dashboard/ceo", headers=h("ceo"), params={"period": "year"}))["performance"]["commissions"]
    assert not set(comm["by_status"]) & {"cancelled", "rejected"}
    bs = comm["by_status"]
    assert comm["total_minor"] == sum(bs.get(k, 0) for k in ("approved", "in_payroll", "paid"))
    assert comm["pending_minor"] == sum(bs.get(k, 0) for k in ("draft", "submitted"))
    # cross-check the run count against the database
    year = str(date.today().year)
    n = _mongo().commission_runs.count_documents({"period": {"$gte": f"{year}-01", "$lte": f"{year}-12"},
                                                  "status": {"$in": ["approved", "in_payroll", "paid", "draft", "submitted"]}})
    assert comm["runs"] == n


def test_ceo04_conversion_rates_are_bounded():
    vc = ok(requests.get(f"{BASE}/dashboard/ceo", headers=h("ceo"), params={"period": "year"}))["performance"]["visit_conversion"]
    for k in ("visit_to_rfq_pct", "rfq_to_quote_pct", "quote_to_po_pct", "quote_win_rate_pct"):
        assert vc[k] is None or 0 <= vc[k] <= 100, (k, vc[k])
        assert vc["definitions"][k]
    assert vc["visits_with_rfq"] <= vc["visits"] and vc["rfqs_won"] <= vc["rfqs_quoted"] <= vc["rfqs"]


def test_ceo07_advisor_wording_when_ahead_and_deal_links():
    from app.ai import mock_p7_ceo
    ahead = mock_p7_ceo.advice("Topics: target\nHEADLINE bookings: actual PHP 900; target PHP 500\n"
                               "GAP bookings: above target by PHP 400\n"
                               "DEAL [opportunity:opp_1] OPP-1 Acme (owner Ana): quoted, PHP 100")["answer"]
    assert "ahead by PHP 400" in ahead and "Deals that can add to the lead" in ahead and "close the gap" not in ahead
    behind = mock_p7_ceo.advice("Topics: target\nHEADLINE bookings: actual PHP 100; target PHP 500\n"
                                "GAP bookings: PHP 400 short of target (20.0% reached)\n"
                                "DEAL [opportunity:opp_1] OPP-1 Acme (owner Ana): quoted, PHP 100")["answer"]
    assert "PHP 400 short" in behind and "Deals that can close the gap" in behind
    # the sales manager (JBE-PH) is ahead of the PH target in the live data or not; the wording must match the gap
    a = ok(requests.post(f"{BASE}/dashboard/ask", headers=h("salesmgr"), json={"question": "Why are sales below target?"}))
    if "ahead by" in a["answer"]:
        assert "close the gap" not in a["answer"]
    # intel users open the deal itself; users without intel get the customer page, labelled as such
    for s in a["sources"]:
        if s["type"] == "opportunity":
            assert s["link"] == f"/intel/deals?opp={s['id']}"
    fin = ok(requests.post(f"{BASE}/dashboard/ask", headers=h("finance"), json={"question": "Why are sales below target?"}))
    opps = [s for s in fin["sources"] if s["type"] == "opportunity"]
    for s in opps:
        assert s["link"].startswith("/sales/customers/") and s["label"].endswith("(customer page)")


def test_ceo08_pipeline_report_uses_the_live_forecast_probabilities():
    rep = ok(requests.get(f"{BASE}/dashboard/reports/pipeline_forecast", headers=h("ceo"),
                          params={"format": "json", "period": "year"}))
    live = ok(requests.get(f"{BASE}/intel/forecast/opportunities", headers=h("ceo"), params={"limit": 1000}))
    by_number = {d["number"]: d for d in live["items"]}
    assert rep["rows"]
    for r in rep["rows"][:50]:
        d = by_number[r["number"]]
        assert r["probability_pct"] == round(d["probability"] * 100, 1)
        assert r["predicted_po_date"] == d["predicted_po_date"] and r["weighted_minor"] == d["expected_value_minor"]


def test_ceo08_service_report_times_not_rounded_to_zero():
    rep = ok(requests.get(f"{BASE}/dashboard/reports/service_performance", headers=h("ceo"),
                          params={"format": "json", "period": "month"}))
    for r in rep["rows"]:
        if r.get("resolved"):
            assert r["resolution_hours"] is None or r["resolution_hours"] > 0, r
        if r.get("jobs_completed") == 0:
            assert r["repair_hours"] is None, r
