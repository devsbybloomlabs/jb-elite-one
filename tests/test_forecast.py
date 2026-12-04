"""P7 forecasting and supplier intelligence (Agent A): FCT-01..08, SAL-13, PUR-04, PUR-07, PUR-08.

The dev DB is shared and large, so tests work in far-future periods (2031+) that only their own rows touch, search by
unique titles and clean up what they insert."""

import asyncio
import os
import uuid
from datetime import date, timedelta

import pytest
import requests
from pymongo import MongoClient

from conftest import BASE
from p1_helpers import add_stock, approve_all, h, ok, run_job, uniq

MONGO = MongoClient(os.environ.get("MONGO_URL", "mongodb://localhost:27017"))[os.environ.get("DB_NAME", "jb_elite")]
F = "/intel/forecast"


def get(who, path, **params):
    return requests.get(f"{BASE}{path}", headers=h(who), params=params, timeout=60)


def future_week(offset: int = 0) -> str:
    """A Monday in 2031+ unique to this test run (no seed or other test data there)."""
    base = date(2031, 1, 6) + timedelta(weeks=(uuid.uuid4().int % 2000) + offset)
    return base.isoformat()


def _opp(title, items, expected_close, who="rep.ph", customer="CUS-0003", value=0):
    return ok(requests.post(f"{BASE}/opportunities", headers=h(who), json={
        "customer_code": customer, "title": title, "value_minor": value, "currency": "PHP",
        "expected_close": expected_close, "rfq": {"items": [{"sku": s, "qty": q} for s, q in items]}}))


@pytest.fixture
def week_opp():
    wk = future_week()
    title = uniq("FCT Opp")
    opp = _opp(title, [("TH-3200", 1), ("KIT-CHG-QFN33", 2)], (date.fromisoformat(wk) + timedelta(days=2)).isoformat())
    yield wk, opp
    MONGO.opportunities.delete_one({"_id": opp["id"]})


def test_fct01_periods_week_month_quarter_year():
    for period, start, want in [("week", "2026-12-03", ("2026-11-30", "2026-12-07")),
                                ("month", "2026-12-03", ("2026-12-01", "2027-01-01")),
                                ("quarter", "2026-11-15", ("2026-10-01", "2027-01-01")),
                                ("year", "2026-05-05", ("2026-01-01", "2027-01-01"))]:
        d = ok(get("salesmgr", F, period=period, start=start, dimension="customer"))
        assert (d["start"], d["end"]) == want and d["period"] == period
    assert get("salesmgr", F, period="decade").status_code == 400
    assert get("salesmgr", F, dimension="planet").status_code == 400


def test_fct02_sal13_dimensions_and_product_line_split(week_opp):
    wk, opp = week_opp
    for dim in ("customer", "product_line", "supplier", "rep", "country"):
        d = ok(get("salesmgr", F, period="week", start=wk, dimension=dim))
        assert d["dimension"] == dim and isinstance(d["rows"], list)
        assert d["totals"]["pipeline_minor"] == sum(r["pipeline_minor"] for r in d["rows"])
    lines = {r["key"]: r for r in ok(get("salesmgr", F, period="week", start=wk, dimension="product_line"))["rows"]}
    assert lines["handler"]["pipeline_minor"] > lines["kit"]["pipeline_minor"] > 0  # value split by RFQ line
    sup = {r["key"] for r in ok(get("salesmgr", F, period="week", start=wk, dimension="supplier"))["rows"]}
    assert {"SUP-0001", "SUP-0004"} <= sup
    cty = {r["key"] for r in ok(get("salesmgr", F, period="week", start=wk, dimension="country"))["rows"]}
    assert "PH" in cty


def test_fct03_probability_predicted_date_and_drivers(week_opp):
    wk, opp = week_opp
    d = ok(get("salesmgr", f"{F}/opportunities", q=opp["title"]))
    assert d["total"] == 1
    deal = d["items"][0]
    assert deal["id"] == opp["id"] and deal["predicted_po_date"] == opp["expected_close"]
    assert 0 < deal["probability"] < 1 and deal["drivers"][0]["factor"] == "stage"
    assert deal["expected_value_minor"] == int(deal["value_minor"] * deal["probability"])
    assert deal["link"] == f"/intel/deals?opp={opp['id']}"
    if d["method"] == "history":
        assert {x["factor"] for x in deal["drivers"]} >= {"stage", "customer", "rep", "age"}
    else:
        assert deal["probability"] == 0.3  # rfq stage weight
    # undated deal: created + cycle days
    undated = _opp(uniq("FCT Undated"), [("SPR-BELT-TH", 1)], None)
    try:
        u = ok(get("salesmgr", f"{F}/opportunities", opp=undated["id"]))["items"][0]
        assert u["predicted_po_date"] > date.today().isoformat()
        assert any("cycle" in x["label"] for x in u["drivers"])
    finally:
        MONGO.opportunities.delete_one({"_id": undated["id"]})


def test_fct04_scenarios_and_weighting(week_opp):
    wk, opp = week_opp
    d = ok(get("salesmgr", F, period="week", start=wk, dimension="customer"))
    row = next(r for r in d["rows"] if r["key"] == "CUS-0003")
    deal = ok(get("salesmgr", f"{F}/opportunities", opp=opp["id"]))["items"][0]
    assert row["actual_minor"] == 0 and row["opportunities"] == 1
    assert abs(row["weighted_minor"] - deal["value_minor"] * deal["probability"]) <= 2
    assert row["best_minor"] >= row["most_likely_minor"] >= row["worst_minor"] >= 0
    t = d["totals"]
    assert t["best_minor"] >= t["most_likely_minor"] >= t["worst_minor"]


def test_fct07_visit_signal_moves_forecast_and_snapshots_accuracy():
    wk = future_week(1)
    before = ok(get("salesmgr", F, period="week", start=wk, dimension="customer"))["totals"]
    sid = f"fsg_{uuid.uuid4().hex[:16]}"
    MONGO.forecast_signals.insert_one({
        "_id": sid, "visit_id": "test", "visit_number": "VIS-TEST", "customer_code": "CUS-0004",
        "customer_name": "Visayas Circuit Works", "company_id": "JBE-PH", "rep": {"id": "usr_rep_ph", "name": "Rep"},
        "items": [{"sku": "PIN-POGO-38", "qty": 10}], "period": "next_quarter", "period_start": wk,
        "value_minor": 1_000_000, "currency": "PHP", "source": "visit", "status": "open"})
    try:
        after = ok(get("salesmgr", F, period="week", start=wk, dimension="customer"))["totals"]
        assert after["signals"] == before["signals"] + 1
        assert after["weighted_minor"] - before["weighted_minor"] == 400_000  # x signal_probability 0.4
    finally:
        MONGO.forecast_signals.delete_one({"_id": sid})
    res = run_job("forecast_snapshot")
    assert res["status"] == "ok" and res["result"]["snapshots"] >= 2
    acc = ok(get("ceo", f"{F}/accuracy"))
    assert acc["items"] and {"forecast_minor", "actual_minor", "accuracy_pct", "within_range"} <= set(acc["items"][0])
    assert MONGO.forecast_snapshots.find_one({"period": "month", "dimension": "total",
                                              "start": date.today().replace(day=1).isoformat()})


def test_fct08_method_switches_on_closed_deal_count():
    m = ok(get("salesmgr", f"{F}/method"))
    assert m["threshold"] == 60 and m["closed_deals"] == m["won"] + m["lost"]
    assert m["method"] == ("history" if m["closed_deals"] >= m["threshold"] else "weighted_pipeline")
    assert isinstance(m["accuracy_last_periods"], list)


def test_sal13_rep_sees_own_rows_only_and_rbac(week_opp):
    wk, _ = week_opp
    rep = ok(get("rep.ph", F, period="week", start=wk, dimension="rep"))
    assert rep["rep_only"] and {r["key"] for r in rep["rows"]} <= {"usr_rep_ph"}
    th = ok(get("rep.th", F, period="week", start=wk, dimension="customer"))
    assert not any(r["key"] == "CUS-0003" for r in th["rows"])
    assert get("logistics", F).status_code == 403
    assert get("service", F).status_code == 200  # service manager has intel view
    r = requests.post(f"{BASE}{F}/shortfalls/actions", headers=h("service"),
                      json={"rep_id": "usr_rep_ph", "actions": [{"kind": "push_deal", "text": "Push it"}]})
    assert r.status_code == 403


def test_fct05_shortfalls_actions_become_tasks():
    year = str(2031 + uuid.uuid4().int % 50)
    title = uniq("FCT Short")
    opp = _opp(title, [("SPR-HEATER", 2)], f"{year}-03-10")
    try:
        d = ok(get("salesmgr", f"{F}/shortfalls", period="year", start=f"{year}-06-01"))
        assert d["start"] == f"{year}-01-01"
        th = next(r for r in d["reps"] if r["rep_id"] == "usr_rep_ph")
        assert th["gap_minor"] > 0 and th["target_minor"] > 0
        assert any(c["gap_minor"] > 0 for c in d["companies"])
        push = [a for a in th["actions"] if a["kind"] == "push_deal"]
        assert push and all(a["ref_type"] in ("opportunity", "quotation", "cross_sell") for a in th["actions"])
        assert {s["id"] for s in th["sources"]} == {a["ref_id"] for a in th["actions"]}
        mine = next((a for a in push if a["ref_id"] == opp["id"]), push[0])
        # rep may not create tasks for another rep
        r = requests.post(f"{BASE}{F}/shortfalls/actions", headers=h("rep.th"),
                          json={"rep_id": "usr_rep_ph", "actions": [mine]})
        assert r.status_code == 403
        res = ok(requests.post(f"{BASE}{F}/shortfalls/actions", headers=h("salesmgr"),
                               json={"rep_id": "usr_rep_ph", "actions": [mine]}))
        if res["outcome"] == "auto":
            assert res["created"] == 1
            task = MONGO.tasks.find_one({"_id": res["task_ids"][0]})
            assert task["assigned_to"]["id"] == "usr_rep_ph" and task["kind"] == "forecast"
            assert task["source"]["ref_id"] == mine["ref_id"]
            again = ok(requests.post(f"{BASE}{F}/shortfalls/actions", headers=h("salesmgr"),
                                     json={"rep_id": "usr_rep_ph", "actions": [mine]}))
            assert again["created"] == 0 and again["skipped"] == 1  # one open task per record
            MONGO.tasks.delete_many({"_id": {"$in": res["task_ids"]}})
        else:
            assert res["review_id"]
    finally:
        MONGO.opportunities.delete_one({"_id": opp["id"]})


def test_fct06_cross_sell_candidate_to_opportunity_is_idempotent():
    serial = f"XS-{uuid.uuid4().hex[:8].upper()}"
    MONGO.installed_equipment.insert_one({
        "_id": f"eqp_{uuid.uuid4().hex[:16]}", "serial_no": serial, "customer_code": "CUS-0003", "company_id": "JBE-PH",
        "model": "Test handler TH-5800", "install_date": "2020-01-01", "warranty_end": "2022-01-01",
        "replacement_date": (date.today() + timedelta(days=30)).isoformat()})
    key = f"replacement:{serial}"
    opp_ids = []
    try:
        d = ok(get("salesmgr", "/intel/cross-sell", type="replacement", key=key))
        assert d["total"] == 1
        c = d["items"][0]
        assert c["type"] == "replacement" and c["est_value_minor"] > 0 and serial in c["reason"]
        assert any(s["type"] == "machine" and s["id"] == serial for s in c["sources"])
        assert set(d["counts"]) == {"replacement", "kit", "spares", "contract"}
        contracts = ok(get("salesmgr", "/intel/cross-sell", type="contract", customer_code="CUS-0003"))
        assert all(x["type"] == "contract" for x in contracts["items"])
        first = ok(requests.post(f"{BASE}/intel/cross-sell/{key}/opportunity", headers=h("salesmgr")))
        opp_ids.append(first["opportunity"]["id"])
        assert first["created"] and first["opportunity"]["cross_sell_key"] == key
        assert first["opportunity"]["stage"] == "lead" and first["opportunity"]["source"] == "cross_sell"
        again = ok(requests.post(f"{BASE}/intel/cross-sell/{key}/opportunity", headers=h("salesmgr")))
        assert not again["created"] and again["opportunity"]["id"] == first["opportunity"]["id"]
        listed = ok(get("salesmgr", "/intel/cross-sell", key=key))["items"][0]
        assert listed["opportunity"]["id"] == first["opportunity"]["id"]
        assert requests.post(f"{BASE}/intel/cross-sell/bogus:1/opportunity", headers=h("salesmgr")).status_code == 400
    finally:
        MONGO.installed_equipment.delete_one({"serial_no": serial})
        MONGO.opportunities.delete_many({"_id": {"$in": opp_ids}})
        MONGO.cross_sell_claims.delete_one({"_id": key})


def test_pur04_delay_buffer_and_customer_eta():
    b = ok(get("purchasing", "/purchasing/suppliers/SUP-0005/delay-buffer"))
    assert b["buffer_days"] > 0 and b["samples"] >= 3 and b["placeholder"]
    assert get("purchasing", "/purchasing/suppliers/NOPE/delay-buffer").status_code == 404
    # a short order waiting on SUP-0005: the customer ETA includes the buffer
    sku = uniq("BUF")
    add_stock(sku, 1)
    q = ok(requests.post(f"{BASE}/quotations", headers=h("rep.ph"), json={
        "customer_code": "CUS-0003", "lines": [{"sku": sku, "qty": 3, "unit_price_minor": 100000}]}))
    ok(requests.post(f"{BASE}/quotations/{q['id']}/request-approval", headers=h("rep.ph")))
    approve_all(q["id"], ["salesmgr", "ceo"])
    ok(requests.post(f"{BASE}/quotations/{q['id']}/send", headers=h("rep.ph")))
    so = ok(requests.post(f"{BASE}/quotations/{q['id']}/accept", headers=h("rep.ph"),
                          json={"customer_po": uniq("PO")}))["sales_order"]
    pr = so["purchase_request_ids"][0]
    ok(requests.post(f"{BASE}/purchasing/requests/{pr}/decide", headers=h("purchasing"), json={"approve": True}))
    po = ok(requests.post(f"{BASE}/purchasing/orders", headers=h("buyer"), json={
        "supplier_code": "SUP-0005", "company_id": "JBE-PH", "currency": "USD", "purchase_request_id": pr,
        "lines": [{"sku": sku, "qty": 2, "unit_price_minor": 1000}]}))
    ok(requests.post(f"{BASE}/purchasing/orders/{po['id']}/submit", headers=h("buyer")))
    approve_all(po["id"], ["purchasing"])
    ok(requests.post(f"{BASE}/purchasing/orders/{po['id']}/send", headers=h("buyer")))
    later = "2030-02-01"
    ok(requests.post(f"{BASE}/purchasing/orders/{po['id']}/supplier-update", headers=h("buyer"),
                     json={"committed_date": later, "note": "Factory delay"}))
    detail = ok(requests.get(f"{BASE}/logistics/orders/{so['id']}", headers=h("logistics")))
    want = (date.fromisoformat(later) + timedelta(days=3 + b["buffer_days"])).isoformat()
    assert detail["at_risk"] is True and detail["predicted_date"] == want
    assert detail["eta_buffer"] == {"days": b["buffer_days"], "supplier_code": "SUP-0005"}


def test_pur07_recurring_late_and_defective_deliveries_flagged():
    res = run_job("supplier_performance_check")
    assert res["status"] == "ok"
    flags = ok(get("purchasing", "/purchasing/supplier-flags", supplier_code="SUP-0005"))["items"]
    kinds = {f["kind"] for f in flags}
    assert {"late_deliveries", "defective"} <= kinds
    f = next(x for x in flags if x["kind"] == "late_deliveries")
    assert f["count"] >= 3 and f["status"] == "open" and f["evidence"]
    # running again does not raise a second open flag
    run_job("supplier_performance_check")
    assert MONGO.supplier_flags.count_documents({"supplier_code": "SUP-0005", "kind": "late_deliveries",
                                                 "status": "open"}) == 1
    assert get("salesmgr", "/purchasing/supplier-flags").status_code == 403


def test_pur08_supplier_and_customer_scorecards():
    run_job("supplier_performance_check")
    d = ok(get("purchasing", "/purchasing/scorecards"))
    assert d["placeholder"] and set(d["weights"]) == {"delivery", "pricing", "support"}
    sd = next(r for r in d["items"] if r["supplier_code"] == "SUP-0005")
    assert sd["band"] in ("B", "C") and sd["buffer_days"] > 0 and sd["open_flags"] >= 1
    assert sd["delivery"] < 80 and sd["support"] < 100 and sd["price_index"] > 100
    c = ok(get("salesmgr", "/intel/scorecards/customers", q="CUS-0003"))
    assert c["placeholder"] and c["items"]
    row = c["items"][0]
    assert row["customer_code"] == "CUS-0003" and row["band"] in ("A", "B", "C")
    assert {"payment", "revenue", "growth", "score", "revenue_12m_minor"} <= set(row)
    assert get("logistics", "/intel/scorecards/customers").status_code == 403


def test_forecast_totals_seam_for_ceo_view():
    from app.modules.common import AI_USER
    from app.modules.intel.forecast import forecast_totals, period_bounds

    async def go():
        s, e = period_bounds("month")
        return await forecast_totals(AI_USER, s, e, {"company_id": "JBE-PH"})

    t = asyncio.run(go())
    assert set(t) == {"actual_minor", "most_likely_minor", "best_minor", "worst_minor", "target_minor"}
    assert t["best_minor"] >= t["most_likely_minor"] >= t["worst_minor"] and t["most_likely_minor"] >= t["actual_minor"]
    assert t["target_minor"] is None or t["target_minor"] > 0


def test_forecast_export_csv():
    r = get("salesmgr", f"{F}/export", period="month", dimension="product_line", format="csv")
    assert r.status_code == 200 and "Most likely (PHP)" in r.text
    assert get("rep.ph", f"{F}/export", format="pdf").status_code == 422
