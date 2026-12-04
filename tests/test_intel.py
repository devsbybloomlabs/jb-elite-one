"""P7 competitor and market intelligence (Agent C): CMI-01 competitor database and installed base, CMI-02 installed
base changes, CMI-03 comparison sheets, CMI-04 competitor analysis, CMI-05 market trends, CMI-06 markets, CMI-07
targets, AI-04 Market Research Analyst briefs with citations, INT-09 mock market feed. Each test makes its own
competitor (unique name and brand) so it never depends on seed counts or other runs' rows."""

import os
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

import pytest
import requests
from pymongo import MongoClient

from conftest import BASE
from p1_helpers import h, ok, run_job

MONGO = MongoClient(os.environ.get("MONGO_URL", "mongodb://localhost:27017"))[os.environ.get("DB_NAME", "jb_elite")]
I = f"{BASE}/intel"
CUSTOMER = "CUS-0002"  # Laguna Microdevices, JBE-PH


CREATED: list[str] = []


@pytest.fixture(scope="module", autouse=True)
def _cleanup():
    """Remove this run's test competitors and everything hanging off them, so the Competitors page and the target
    ranking don't fill up with test rivals."""
    yield
    if CREATED:
        f = {"competitor_id": {"$in": CREATED}}
        for col in ("competitor_equipment", "installed_base_events", "product_specs"):
            MONGO[col].delete_many(f)
        MONGO.competitors.delete_many({"_id": {"$in": CREATED}})


def mgr():
    return h("salesmgr")


def new_competitor(models=("ZX-100",)) -> dict:
    tag = uuid.uuid4().hex[:6].upper()
    brand = f"Brand{tag}"
    c = ok(requests.post(f"{I}/competitors", headers=mgr(), json={
        "name": f"Test Rival {tag}", "brands": [brand], "hq_country": "KR", "strengths": ["Cheap"],
        "weaknesses": ["Slow spares"], "pricing_notes": "10% below list", "performance_notes": "Jams after a year"}))
    CREATED.append(c["id"])
    for m in models:  # spec sheets so the extractor knows the models
        MONGO.product_specs.insert_one({"_id": f"spc_t{uuid.uuid4().hex[:12]}", "model": m, "brand": brand,
                                        "ours": False, "competitor_id": c["id"], "counterpart": "TH-5800",
                                        "specs": {"uph": 8000, "kit_change_min": 40}, "test": True})
    return c


def add_eq(c: dict, model="ZX-100", qty=3, customer=CUSTOMER) -> dict:
    return ok(requests.post(f"{I}/competitor-equipment", headers=mgr(),
                            json={"customer_code": customer, "competitor_id": c["id"], "model": model, "qty": qty}))


def new_visit(notes: str, status: str = "completed") -> str:
    cust = MONGO.customers.find_one({"code": CUSTOMER})
    vid = f"vis_t{uuid.uuid4().hex[:12]}"
    t = datetime.now(timezone.utc)
    MONGO.visits.insert_one({"_id": vid, "number": f"VIS-T-{vid[-6:]}", "company_id": cust["company_id"],
                             "customer_code": CUSTOMER, "customer_name": cust["name"], "country": cust["country"],
                             "rep": {"id": "usr_rep_ph", "name": "Rep"}, "purpose": "test", "status": status,
                             "notes": notes, "transcript": None, "minutes_status": "none", "created_at": t,
                             "updated_at": t, "planned_at": t})
    return vid


# ---------- CMI-01 ----------

def test_cmi01_competitor_and_equipment_by_customer_country_brand_model():
    c = new_competitor()
    brand = c["brands"][0]
    eq = add_eq(c)
    assert eq["status"] == "installed" and eq["qty"] == 3 and eq["country"] == "PH" and eq["brand"] == brand
    for q in (f"customer_code={CUSTOMER}&brand={brand}", f"country=PH&brand={brand}", f"competitor_id={c['id']}"):
        items = ok(requests.get(f"{I}/competitor-equipment?{q}", headers=mgr()))["items"]
        assert [x["id"] for x in items] == [eq["id"]], q
    # the competitor list shows its units
    row = next(x for x in ok(requests.get(f"{I}/competitors?q={c['name']}", headers=mgr()))["items"])
    assert row["units"] == 3 and row["accounts"] == 1
    # same model at the same account is a quantity change, not a second record
    r = requests.post(f"{I}/competitor-equipment", headers=mgr(),
                      json={"customer_code": CUSTOMER, "competitor_id": c["id"], "model": "zx-100"})
    assert r.status_code == 409
    # prospects need a name, country and covering company
    r = requests.post(f"{I}/competitor-equipment", headers=mgr(), json={"competitor_id": c["id"], "model": "ZX-100",
                                                                         "prospect_name": "Nowhere Fab"})
    assert r.status_code == 422
    p = ok(requests.post(f"{I}/competitor-equipment", headers=mgr(), json={
        "competitor_id": c["id"], "model": "ZX-100", "prospect_name": f"Prospect {brand}", "country": "my",
        "company_id": "JBE-PH", "qty": 2}))
    assert p["prospect"] and p["customer_code"] is None and p["country"] == "MY"
    # a PH manager can't file a prospect under another company
    r = requests.post(f"{I}/competitor-equipment", headers=mgr(), json={
        "competitor_id": c["id"], "model": "ZX-100", "prospect_name": "X Fab", "country": "TH", "company_id": "JBE-TH"})
    assert r.status_code == 403


def test_cmi01_competitor_crud_and_rbac():
    c = new_competitor()
    upd = ok(requests.put(f"{I}/competitors/{c['id']}", headers=mgr(), json={**{k: c[k] for k in (
        "name", "brands", "hq_country", "strengths", "weaknesses", "pricing_notes", "performance_notes")},
        "strengths": ["Cheap", "Fast delivery"]}))
    assert upd["strengths"] == ["Cheap", "Fast delivery"]
    assert requests.post(f"{I}/competitors", headers=mgr(), json={"name": c["name"], "brands": ["X"]}).status_code == 409
    # view-only and no-access roles
    assert requests.get(f"{I}/competitors", headers=h("service")).status_code == 200
    assert requests.post(f"{I}/competitors", headers=h("service"), json={"name": "Nope", "brands": ["N"]}).status_code == 403
    assert requests.get(f"{I}/competitors", headers=h("finance")).status_code == 403
    # a rep in another company doesn't see PH equipment
    add_eq(c)
    items = ok(requests.get(f"{I}/competitor-equipment?competitor_id={c['id']}", headers=h("rep.th")))["items"]
    assert items == []


def _parallel(n, fn):
    with ThreadPoolExecutor(n) as ex:
        return list(ex.map(lambda _: fn(), range(n)))


def test_cmi01_parallel_competitor_creates_make_one_row():
    tag = uuid.uuid4().hex[:6].upper()
    name = f"Race Rival {tag}"
    rs = _parallel(6, lambda: requests.post(f"{I}/competitors", headers=mgr(), json={
        "name": name, "brands": [f"Race{tag}"]}))
    made = [r.json()["id"] for r in rs if r.status_code == 200]
    CREATED.extend(made)
    assert len(made) == 1 and sorted(r.status_code for r in rs) == [200] + [409] * 5
    assert MONGO.competitors.count_documents({"name_key": name.lower()}) == 1
    # case and spacing don't make a new competitor
    r = requests.post(f"{I}/competitors", headers=mgr(), json={"name": f"  race   rival {tag.lower()} ", "brands": ["X"]})
    assert r.status_code == 409


def test_cmi01_parallel_equipment_adds_make_one_installed_row():
    c = new_competitor()
    rs = _parallel(6, lambda: requests.post(f"{I}/competitor-equipment", headers=mgr(), json={
        "customer_code": CUSTOMER, "competitor_id": c["id"], "model": "ZX-100", "qty": 2}))
    assert sorted(r.status_code for r in rs) == [200] + [409] * 5
    rows = ok(requests.get(f"{I}/competitor-equipment?competitor_id={c['id']}", headers=mgr()))["items"]
    assert len(rows) == 1 and rows[0]["qty"] == 2
    assert ok(requests.get(f"{I}/competitors/{c['id']}", headers=mgr()))["units"] == 2
    added = MONGO.installed_base_events.count_documents({"competitor_id": c["id"], "kind": "added"})
    assert added == 1
    # prospects race the same way
    body = {"competitor_id": c["id"], "model": "ZX-200", "prospect_name": f"Race Fab {c['id'][-6:]}", "country": "MY",
            "company_id": "JBE-PH"}
    rs = _parallel(5, lambda: requests.post(f"{I}/competitor-equipment", headers=mgr(), json=body))
    assert sum(r.status_code == 200 for r in rs) == 1


def test_cmi01_rename_into_existing_model_and_country_codes():
    c = new_competitor()
    a = add_eq(c, model="ZX-100", qty=1)
    b = add_eq(c, model="ZX-300", qty=1)
    r = requests.patch(f"{I}/competitor-equipment/{b['id']}", headers=mgr(), json={"model": " zx-100 "})
    assert r.status_code == 409
    assert ok(requests.patch(f"{I}/competitor-equipment/{b['id']}", headers=mgr(), json={"model": "ZX-310"}))["model"] == "ZX-310"
    assert ok(requests.patch(f"{I}/competitor-equipment/{a['id']}", headers=mgr(), json={"model": "ZX-100"}))["model"] == "ZX-100"
    bad = {"competitor_id": c["id"], "model": "ZX-100", "prospect_name": "Nowhere Fab", "country": "ZZ",
           "company_id": "JBE-PH"}
    assert requests.post(f"{I}/competitor-equipment", headers=mgr(), json=bad).status_code == 422
    r = requests.put(f"{I}/competitors/{c['id']}", headers=mgr(), json={"name": c["name"], "brands": c["brands"],
                                                                         "hq_country": "ZZ"})
    assert r.status_code == 422
    assert ok(requests.put(f"{I}/competitors/{c['id']}", headers=mgr(), json={"name": c["name"], "brands": c["brands"],
                                                                               "hq_country": "jp"}))["hq_country"] == "JP"


# ---------- CMI-02 ----------

def test_cmi02_installed_base_changes_are_logged():
    c = new_competitor()
    eq = add_eq(c, qty=3)
    ok(requests.patch(f"{I}/competitor-equipment/{eq['id']}", headers=mgr(), json={"qty": 5}))
    ok(requests.post(f"{I}/competitor-equipment/{eq['id']}/remove", headers=mgr(),
                     json={"reason": "Swapped for our handler", "replaced_by": "TH-5800"}))
    r = requests.post(f"{I}/competitor-equipment/{eq['id']}/remove", headers=mgr(), json={"reason": "again"})
    assert r.status_code == 409
    assert requests.patch(f"{I}/competitor-equipment/{eq['id']}", headers=mgr(), json={"qty": 2}).status_code == 409
    ev = ok(requests.get(f"{I}/installed-base/changes?customer_code={CUSTOMER}&competitor_id={c['id']}",
                         headers=mgr()))["items"]
    kinds = [(e["kind"], e["qty_before"], e["qty_after"]) for e in reversed(ev)]
    assert kinds == [("added", 0, 3), ("qty_changed", 3, 5), ("removed", 5, 0)]
    assert "TH-5800" in ev[0]["reason"]
    # removed units drop out of the installed list but stay on record
    assert ok(requests.get(f"{I}/competitor-equipment?competitor_id={c['id']}", headers=mgr()))["items"] == []
    gone = ok(requests.get(f"{I}/competitor-equipment?competitor_id={c['id']}&status=removed", headers=mgr()))["items"]
    assert gone[0]["replaced_by"] == "TH-5800"


def test_cmi02_visit_notes_feed_the_installed_base_once():
    c = new_competitor(models=("ZX-100", "ZX-200"))
    brand = c["brands"][0]
    add_eq(c, model="ZX-200", qty=2)
    vid = new_visit(f"Toured line 3. They run 4 {brand} ZX-100 handlers on the QFN line. "
                    f"Last month they replaced the {brand} ZX-200 units with a newer handler.")
    r = ok(requests.post(f"{I}/competitor-equipment/from-visit/{vid}", headers=mgr()))
    assert r["status"] == "applied", r
    changes = {(x["change"], x["model"]) for x in r["changes"]}
    assert changes == {("added", "ZX-100"), ("removed", "ZX-200")}
    items = ok(requests.get(f"{I}/competitor-equipment?competitor_id={c['id']}", headers=mgr()))["items"]
    assert [(x["model"], x["qty"], x["source"], x["visit_id"]) for x in items] == [("ZX-100", 4, "visit", vid)]
    # idempotent per visit: a second call returns the same result and changes nothing
    again = ok(requests.post(f"{I}/competitor-equipment/from-visit/{vid}", headers=mgr()))
    assert again["id"] == vid and again["changes"] == r["changes"]
    assert len(ok(requests.get(f"{I}/competitor-equipment?competitor_id={c['id']}", headers=mgr()))["items"]) == 1
    # visible in the visit list with its result
    vis = ok(requests.get(f"{I}/visit-intel?q={vid[-6:]}", headers=mgr()))["items"]
    assert vis and vis[0]["extraction"]["status"] == "applied"
    # a visit with nothing to read
    empty = MONGO.visits.insert_one({**MONGO.visits.find_one({"_id": vid}), "_id": vid + "x", "notes": None}).inserted_id
    assert requests.post(f"{I}/competitor-equipment/from-visit/{empty}", headers=mgr()).status_code == 409


def test_cmi02_unclear_mention_goes_to_a_person_and_applies_on_approval():
    c = new_competitor()
    brand = c["brands"][0]
    vid = new_visit(f"The customer said a couple of {brand} handlers sit in building 2.")  # no model: low confidence
    r = ok(requests.post(f"{I}/competitor-equipment/from-visit/{vid}", headers=mgr()))
    assert r["status"] == "in_review" and r["review_id"]
    assert ok(requests.get(f"{I}/competitor-equipment?competitor_id={c['id']}", headers=mgr()))["items"] == []
    edited = {"visit_id": vid, "mentions": [{"brand": brand, "model": "ZX-100", "qty": 2, "status": "installed"}]}
    ok(requests.post(f"{BASE}/ai/reviews/{r['review_id']}/resolve", headers=mgr(), json={"approve": True,
                                                                                         "edited": edited}))
    items = ok(requests.get(f"{I}/competitor-equipment?competitor_id={c['id']}", headers=mgr()))["items"]
    assert [(x["model"], x["qty"]) for x in items] == [("ZX-100", 2)]
    assert MONGO.competitor_extractions.find_one({"_id": vid})["status"] == "applied"


def test_cmi02_visit_sweep_job_reads_completed_visits():
    c = new_competitor()
    brand = c["brands"][0]
    vid = new_visit(f"They still run 3 {brand} ZX-100 handlers.")
    res = run_job("competitor_visit_sweep")
    assert res["status"] == "ok", res
    assert MONGO.competitor_extractions.find_one({"_id": vid})["status"] == "applied"
    items = ok(requests.get(f"{I}/competitor-equipment?competitor_id={c['id']}", headers=mgr()))["items"]
    assert [(x["model"], x["qty"]) for x in items] == [("ZX-100", 3)]
    again = run_job("competitor_visit_sweep")
    assert again["status"] == "ok" and MONGO.competitor_equipment.count_documents({"competitor_id": c["id"]}) == 1


# ---------- CMI-03 ----------

def test_cmi03_comparison_sheet_with_summary_and_sources():
    r = ok(requests.get(f"{I}/comparison?ours=TH-5800&theirs=NX-700", headers=mgr()))
    rows = {x["key"]: x for x in r["rows"]}
    assert rows["uph"]["ours"] == 9500 and rows["uph"]["theirs"] == 9000 and rows["uph"]["better"] == "ours"
    assert rows["temp_span_c"]["better"] == "theirs"
    assert rows["kit_change_min"]["better"] == "ours"  # lower is better
    assert r["placeholder"] is True
    assert "TH-5800" in r["summary"] and r["advantages"] and r["disadvantages"]
    assert any("Throughput" in a for a in r["advantages"])
    assert {s["type"] for s in r["sources"]} >= {"product_spec", "competitor"}
    # deterministic
    assert ok(requests.get(f"{I}/comparison?ours=TH-5800&theirs=NX-700", headers=mgr()))["summary"] == r["summary"]
    # default counterpart, and unknown models
    assert ok(requests.get(f"{I}/comparison?ours=TH-9100", headers=mgr()))["theirs"]["counterpart"] == "TH-9100"
    assert requests.get(f"{I}/comparison?ours=NOPE", headers=mgr()).status_code == 404
    specs = ok(requests.get(f"{I}/product-specs", headers=mgr()))
    assert {"TH-5800", "NX-700"} <= {s["model"] for s in specs["items"]} and specs["fields"]


# ---------- CMI-04 ----------

def test_cmi04_competitor_analysis():
    c = new_competitor()
    add_eq(c, qty=3)
    add_eq(c, model="ZX-100", qty=2, customer="CUS-0003")
    a = ok(requests.get(f"{I}/competitors/{c['id']}/analysis", headers=mgr()))
    assert a["strengths"] == ["Cheap"] and a["weaknesses"] == ["Slow spares"] and a["pricing"] == "10% below list"
    assert a["installed"]["units"] == 5 and a["installed"]["accounts"] == 2
    assert a["installed"]["by_model"] == [{"model": "ZX-100", "units": 5}]
    assert a["performance"]["notes"] == "Jams after a year"
    assert a["sources"][0] == {"type": "competitor", "id": c["id"], "label": c["name"],
                               "link": f"/intel/competitors/{c['id']}"}
    assert sum(s["type"] == "competitor_equipment" for s in a["sources"]) == 2
    assert requests.get(f"{I}/competitors/cmp_nope/analysis", headers=mgr()).status_code == 404


# ---------- CMI-05 / INT-09 ----------

def test_cmi05_int09_market_sweep_is_idempotent_and_trends_filter():
    run_job("market_data_sweep")
    n = MONGO.market_signals.count_documents({"source": "mock_public"})
    res = ok(requests.post(f"{I}/market-trends/refresh", headers=mgr()))
    assert res["sources"] == ["mock_public"] and res["new"] == 0
    assert MONGO.market_signals.count_documents({"source": "mock_public"}) == n >= 12
    t = ok(requests.get(f"{I}/market-trends?kind=expansion", headers=mgr()))
    assert t["items"] and all(x["kind"] == "expansion" for x in t["items"])
    assert all(x["url"].startswith("https://news.example/") for x in t["items"])
    assert ok(requests.get(f"{I}/market-trends?country=MY", headers=mgr()))["items"]
    assert requests.get(f"{I}/market-trends?kind=bogus", headers=mgr()).status_code == 422
    assert requests.post(f"{I}/market-trends/refresh", headers=h("service")).status_code == 403


# ---------- CMI-06 ----------

def test_cmi06_markets_by_country_with_potential_and_untapped():
    m = ok(requests.get(f"{I}/markets", headers=mgr()))
    rows = {r["country"]: r for r in m["items"]}
    assert m["placeholder"] and "per factory" in m["formula"]
    my = rows["MY"]
    assert my["customers"] == 0 and my["prospects"] >= 1 and my["untapped"] is True
    assert my["est_potential_php_minor"] >= my["prospects"] * m["per_factory_php_minor"]
    assert my["sources"] and my["sources"][0]["type"] == "market_signal"
    assert rows["PH"]["untapped"] is False and rows["PH"]["customers"] > 0


# ---------- CMI-07 ----------

def test_cmi07_targets_ranked_with_penetration_plans():
    c = new_competitor()
    add_eq(c, qty=9)
    t = ok(requests.get(f"{I}/targets?competitor_id={c['id']}", headers=mgr()))
    assert t["placeholder"] and t["weights"]["per_unit"]
    (row,) = t["items"]
    assert row["customer_code"] == CUSTOMER and row["units"] == 9 and row["rank"] == 1
    assert row["plan"] and any("comparison sheet" in p for p in row["plan"])
    assert any("Slow spares" in p for p in row["plan"])
    assert row["sources"][0]["type"] == "competitor_equipment" and row["link"] == f"/sales/customers/{CUSTOMER}"
    assert row["est_value_php_minor"] > 0  # counterpart TH-5800 list price x 9
    allrows = ok(requests.get(f"{I}/targets?limit=20", headers=mgr()))["items"]
    scores = [r["score"] for r in allrows]
    assert scores == sorted(scores, reverse=True)
    assert all(r["company_id"] == "JBE-PH" for r in allrows)  # scoped to the manager's company


def test_cmi07_opportunity_summary_seam():
    # through its consumer, the CEO view (calling the seam in-process binds Motor to the test's own event loop)
    ceo = ok(requests.get(f"{BASE}/dashboard/ceo", headers=h("ceo"), params={"company_id": "JBE-PH"}))
    res = ceo["performance"]["competitors"]
    assert {"accounts", "units", "top"} <= set(res) and res["accounts"] > 0 and res["units"] > 0
    assert len(res["top"]) <= 5 and {"customer_name", "units", "link", "reason"} <= set(res["top"][0])
    empty = ok(requests.get(f"{BASE}/dashboard/ceo", headers=h("ceo"), params={"country": "ZZ"}))["performance"]["competitors"]
    assert empty["accounts"] == 0 and empty["units"] == 0 and empty["top"] == []


# ---------- AI-04 ----------

def _check_brief(b: dict):
    assert b["status"] == "published" and b["outcome"] == "auto"
    assert b["sources"] and b["sections"]
    ids = {s["id"] for s in b["sources"]}
    for s in b["sections"]:
        assert s["source_ids"], s["heading"]
        assert {x["id"] for x in s["sources"]} <= ids
    for s in b["sources"]:
        assert s["link"].startswith("/") and s["label"]


def test_ai04_competitor_brief_cites_real_records():
    c = new_competitor()
    eq = add_eq(c, qty=4)
    b = ok(requests.post(f"{I}/briefs", headers=mgr(), json={"kind": "competitor", "ref": c["id"]}))
    _check_brief(b)
    assert b["title"] == f"Competitor brief: {c['name']}"
    assert {"type": "competitor_equipment", "id": eq["id"]} in [{"type": s["type"], "id": s["id"]} for s in b["sources"]]
    body = " ".join(s["body"] for s in b["sections"])
    assert "4 x" in body and "Slow spares" in body  # figures copied from the facts
    assert MONGO.competitor_equipment.find_one({"_id": eq["id"]})
    got = ok(requests.get(f"{I}/briefs/{b['id']}", headers=mgr()))
    assert got["sections"] == b["sections"]
    assert any(x["id"] == b["id"] for x in ok(requests.get(f"{I}/briefs?kind=competitor", headers=mgr()))["items"])
    # another company's rep can't open it
    assert requests.get(f"{I}/briefs/{b['id']}", headers=h("rep.th")).status_code == 404
    assert requests.post(f"{I}/briefs", headers=mgr(), json={"kind": "competitor"}).status_code == 422


def test_ai04_market_and_target_briefs():
    m = ok(requests.post(f"{I}/briefs", headers=mgr(), json={"kind": "market", "ref": "MY"}))
    _check_brief(m)
    assert m["subject"] == "Malaysia" and any(s["type"] == "market_signal" for s in m["sources"])
    sig = next(s for s in m["sources"] if s["type"] == "market_signal")
    assert MONGO.market_signals.find_one({"_id": sig["id"]})
    t = ok(requests.post(f"{I}/briefs", headers=mgr(), json={"kind": "targets"}))
    _check_brief(t)
    assert any(s["heading"] == "Penetration plans" for s in t["sections"])
    assert requests.post(f"{I}/briefs", headers=mgr(), json={"kind": "market", "ref": "ZZ"}).status_code == 404
    assert requests.post(f"{I}/briefs", headers=h("service"), json={"kind": "targets"}).status_code == 403
