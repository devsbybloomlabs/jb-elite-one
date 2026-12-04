"""P7 forecasting and supplier intelligence (Agent A): FCT-01..08, SAL-13, PUR-04, PUR-07, PUR-08.

The dev DB is shared and large, so tests work in far-future periods (2031+) that only their own rows touch, search by
unique titles and clean up what they insert."""

import asyncio
import os
import uuid
from concurrent.futures import ThreadPoolExecutor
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


def _parallel(n, fn):
    with ThreadPoolExecutor(n) as ex:
        return list(ex.map(lambda _: fn(), range(n)))


def test_fct05_parallel_actions_make_one_task_per_record_and_period():
    """QA: parallel calls made duplicate tasks; actions without a record were never de-duplicated."""
    year = 2031 + uuid.uuid4().int % 50
    ps = f"{year}-0{1 + uuid.uuid4().int % 9}-01"
    text = f"Call the buyer about {uniq('FCT')}"
    opp = _opp(uniq("FCT Par"), [("SPR-HEATER", 1)], f"{year}-03-10")
    acts = [{"kind": "push_deal", "text": text},
            {"kind": "push_deal", "text": "Push the deal", "ref_type": "opportunity", "ref_id": opp["id"]}]
    body = {"rep_id": "usr_rep_ph", "period_start": ps, "actions": acts}
    try:
        rs = _parallel(6, lambda: requests.post(f"{BASE}{F}/shortfalls/actions", headers=h("salesmgr"), json=body,
                                                timeout=60))
        res = [ok(r) for r in rs]
        if res[0]["outcome"] != "auto":
            pytest.skip("forecast_shortfall goes to review in this database")
        assert sum(r["created"] for r in res) == 2 and sum(r["skipped"] for r in res) == 10
        tasks = list(MONGO.tasks.find({"kind": "forecast", "assigned_to.id": "usr_rep_ph", "source.period_start": ps,
                                       "$or": [{"title": text}, {"source.ref_id": opp["id"]}]}))
        assert len(tasks) == 2
        # same words with other case and punctuation are the same action; another period is a new one
        again = ok(requests.post(f"{BASE}{F}/shortfalls/actions", headers=h("salesmgr"), json={
            **body, "actions": [{"kind": "push_deal", "text": "  " + text.upper() + "!"}]}))
        assert again["created"] == 0 and again["skipped"] == 1
        other = ok(requests.post(f"{BASE}{F}/shortfalls/actions", headers=h("salesmgr"), json={
            **body, "period_start": f"{year + 60}-01-01", "actions": acts[:1]}))
        assert other["created"] == 1
    finally:
        MONGO.tasks.delete_many({"kind": "forecast", "assigned_to.id": "usr_rep_ph",
                                 "$or": [{"title": text}, {"source.ref_id": opp["id"]}]})
        MONGO.forecast_task_claims.delete_many({"rep_id": "usr_rep_ph", "$or": [{"ref_id": opp["id"]},
                                                                                {"text": " ".join(text.lower().replace("-", " ").split())}]})
        MONGO.opportunities.delete_one({"_id": opp["id"]})


def test_fct05_actions_validate_ref_and_rep():
    post = lambda who, body: requests.post(f"{BASE}{F}/shortfalls/actions", headers=h(who), json=body, timeout=60)
    made_up = {"kind": "push_deal", "text": "Push it", "ref_type": "opportunity", "ref_id": "opp_does_not_exist"}
    assert post("salesmgr", {"rep_id": "usr_rep_ph", "actions": [made_up]}).status_code == 422
    assert post("salesmgr", {"rep_id": "usr_rep_ph", "actions": [{**made_up, "ref_type": "cross_sell",
                                                                    "ref_id": "spares:CUS-NOPE"}]}).status_code == 422
    assert post("salesmgr", {"rep_id": "usr_rep_ph", "actions": [{"kind": "push_deal", "text": "Push it",
                                                                    "ref_id": "x"}]}).status_code == 422
    # a TH opportunity is outside the PH manager's scope
    th = MONGO.opportunities.find_one({"company_id": "JBE-TH"}, {"_id": 1})
    if th:
        assert post("salesmgr", {"rep_id": "usr_rep_ph", "actions": [{**made_up, "ref_id": th["_id"]}]}).status_code == 422
    # tasks go to active sales reps only: not a field engineer, not a rep in another company
    free = [{"kind": "push_deal", "text": "Push it"}]
    assert post("salesmgr", {"rep_id": "usr_fse_ph", "actions": free}).status_code == 404
    assert post("salesmgr", {"rep_id": "usr_rep_th", "actions": free}).status_code == 404
    assert post("salesmgr", {"rep_id": "usr_rep_ph", "period_start": "soon", "actions": free}).status_code == 422


def test_fct03_same_deal_same_probability_for_every_viewer():
    """QA: base rates were computed over the viewer's scope, so the rep, manager and CEO saw different numbers."""
    opp = _opp(uniq("FCT Same"), [("SPR-HEATER", 1)], f"{2031 + uuid.uuid4().int % 50}-04-01")
    try:
        seen = {}
        for who in ("rep.ph", "salesmgr", "ceo"):
            d = ok(get(who, f"{F}/opportunities", opp=opp["id"]))
            assert d["total"] == 1, who
            seen[who] = (d["method"], d["closed_deals"], d["items"][0]["probability"],
                         d["items"][0]["predicted_po_date"])
        assert len(set(seen.values())) == 1, seen
        # rows stay scoped: the TH rep doesn't see it
        assert ok(get("rep.th", f"{F}/opportunities", opp=opp["id"]))["total"] == 0
    finally:
        MONGO.opportunities.delete_one({"_id": opp["id"]})


def test_fct06_cross_sell_candidate_returns_after_its_opportunity_is_lost():
    serial = f"XL-{uuid.uuid4().hex[:8].upper()}"
    MONGO.installed_equipment.insert_one({
        "_id": f"eqp_{uuid.uuid4().hex[:16]}", "serial_no": serial, "customer_code": "CUS-0003", "company_id": "JBE-PH",
        "model": "Test handler TH-5800", "install_date": "2020-01-01", "warranty_end": "2022-01-01",
        "replacement_date": (date.today() + timedelta(days=30)).isoformat()})
    key = f"replacement:{serial}"
    opp_ids = []
    try:
        rs = _parallel(4, lambda: requests.post(f"{BASE}/intel/cross-sell/{key}/opportunity", headers=h("salesmgr"),
                                                timeout=60))
        made = {r.json()["opportunity"]["id"] for r in rs if r.status_code == 200}
        opp_ids += list(made)
        assert len(made) == 1 and sum(r.status_code == 200 and r.json()["created"] for r in rs) == 1
        first = made.pop()
        assert MONGO.cross_sell_claims.find_one({"_id": key})["opportunity_id"] == first
        ok(requests.patch(f"{BASE}/opportunities/{first}", headers=h("salesmgr"),
                          json={"stage": "lost", "lost_reason": "Bought a used machine"}))
        listed = ok(get("salesmgr", "/intel/cross-sell", key=key))["items"][0]
        assert listed["opportunity"] is None  # the candidate is back
        again = ok(requests.post(f"{BASE}/intel/cross-sell/{key}/opportunity", headers=h("salesmgr")))
        opp_ids.append(again["opportunity"]["id"])
        assert again["created"] and again["opportunity"]["id"] != first
        same = ok(requests.post(f"{BASE}/intel/cross-sell/{key}/opportunity", headers=h("salesmgr")))
        assert not same["created"] and same["opportunity"]["id"] == again["opportunity"]["id"]
    finally:
        MONGO.installed_equipment.delete_one({"serial_no": serial})
        MONGO.opportunities.delete_many({"_id": {"$in": opp_ids}})
        MONGO.cross_sell_claims.delete_one({"_id": key})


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
