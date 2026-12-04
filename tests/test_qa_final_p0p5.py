"""Final regression QA fixes (P0-P5). Feature IDs in the test names."""

import requests

from conftest import BASE
from p1_helpers import add_stock, h, ok, uniq
from test_portal import MONGO

SKU = "SPR-BELT-TH"


def _active_reserved(qid: str) -> int:
    return sum(r["qty"] for r in MONGO.stock_reservations.find({"ref_id": qid, "status": "active"}))


# ---------- SAL-03 / INV-03 / SAL-06: a deal marked Lost closes its quotations and frees the stock ----------

def test_sal03_inv03_deal_lost_from_stage_picker_loses_quotes_and_releases_stock():
    add_stock(SKU, 4)
    opp = ok(requests.post(f"{BASE}/opportunities", headers=h("rep.ph"),
                           json={"customer_code": "CUS-0003", "title": uniq("Lost deal")}))
    q = ok(requests.post(f"{BASE}/quotations", headers=h("rep.ph"),
                         json={"customer_code": "CUS-0003", "opportunity_id": opp["id"], "lines": [{"sku": SKU, "qty": 2}]}))
    assert q["lines"][0]["reserved_qty"] == 2 and _active_reserved(q["id"]) == 2
    ok(requests.post(f"{BASE}/quotations/{q['id']}/send", headers=h("rep.ph")))
    ok(requests.patch(f"{BASE}/opportunities/{opp['id']}", headers=h("rep.ph"),
                      json={"stage": "lost", "lost_reason": "Went with a competitor"}))
    after = ok(requests.get(f"{BASE}/quotations/{q['id']}", headers=h("rep.ph")))
    assert after["status"] == "lost" and after["lost_reason"] == "Went with a competitor"
    assert after["lines"][0]["reserved_qty"] == 0  # SAL-05: no "2 reserved" on a lost quotation
    assert _active_reserved(q["id"]) == 0
    assert MONGO.audit_log.find_one({"action": "quotation.lost", "entity_id": q["id"]})
    # a sent quote that is now lost gets no more follow-ups (SAL-06 only walks sent quotations)
    assert MONGO.quotations.count_documents({"_id": q["id"], "status": "sent"}) == 0


def test_sal05_lost_quotation_lines_show_nothing_reserved():
    add_stock(SKU, 3)
    q = ok(requests.post(f"{BASE}/quotations", headers=h("rep.ph"),
                         json={"customer_code": "CUS-0003", "lines": [{"sku": SKU, "qty": 2}]}))
    assert q["lines"][0]["reserved_qty"] == 2
    lost = ok(requests.post(f"{BASE}/quotations/{q['id']}/lost", headers=h("rep.ph"), json={"reason": "No budget"}))
    assert lost["lines"][0]["reserved_qty"] == 0 and _active_reserved(q["id"]) == 0
    assert requests.post(f"{BASE}/quotations/{q['id']}/lost", headers=h("rep.ph"),
                         json={"reason": "again"}).status_code == 409


# ---------- PLT-03: a switched-off module can't be exported either ----------

def test_plt03_feature_flag_off_closes_export():
    admin = h("admin")
    flags = ok(requests.get(f"{BASE}/admin/rules/feature_flags", headers=admin))["value"]
    assert requests.get(f"{BASE}/export/opportunities", headers=admin).status_code == 200
    ok(requests.put(f"{BASE}/admin/rules/feature_flags", headers=admin,
                    json={"value": {**flags, "sales": False}, "reason": "test: switch sales off"}))
    try:
        r = requests.get(f"{BASE}/export/opportunities", headers=admin)
        assert r.status_code == 403 and "switched off" in r.text
        names = [d["name"] for d in ok(requests.get(f"{BASE}/export", headers=admin))["items"]]
        assert "opportunities" not in names and "users" in names
    finally:
        ok(requests.put(f"{BASE}/admin/rules/feature_flags", headers=admin, json={"value": flags, "reason": "test: restore"}))
    assert requests.get(f"{BASE}/export/opportunities", headers=admin).status_code == 200


# ---------- SAL-01 / SAL-02: clearing an optional field really clears it; required ones can't be blanked ----------

def _customer(**extra) -> dict:
    return ok(requests.post(f"{BASE}/customers", headers=h("salesmgr"),
                            json={"name": uniq("Clear Co"), "company_id": "JBE-PH", "country": "PH", **extra}))


def test_sal01_sal02_explicit_null_clears_optional_fields():
    c = _customer(industry="Mining", address="1 Ayala", credit_limit=100_000, account_owner_email="rep.ph@jbelite.demo")
    out = ok(requests.patch(f"{BASE}/customers/{c['code']}", headers=h("salesmgr"),
                            json={"industry": None, "address": None, "credit_limit": None, "account_owner_email": None}))
    assert out["industry"] is None and out["address"] is None and out["credit_limit"] is None
    assert out["account_owner_email"] is None and out["name"] == c["name"]
    assert requests.patch(f"{BASE}/customers/{c['code']}", headers=h("salesmgr"), json={"name": None}).status_code == 422
    con = ok(requests.post(f"{BASE}/customers/{c['code']}/contacts", headers=h("salesmgr"),
                           json={"name": "Clara Clear", "email": f"{uniq('c').lower()}@ex.com", "phone": "0917", "title": "Buyer"}))
    con2 = ok(requests.patch(f"{BASE}/contacts/{con['id']}", headers=h("salesmgr"), json={"phone": None, "title": None}))
    assert con2["phone"] is None and con2["title"] is None and con2["name"] == "Clara Clear"
    assert requests.patch(f"{BASE}/contacts/{con['id']}", headers=h("salesmgr"), json={"email": None}).status_code == 422
    eq = ok(requests.post(f"{BASE}/customers/{c['code']}/equipment", headers=h("salesmgr"),
                          json={"serial_no": uniq("SN"), "model": "X1", "site": "Plant 2", "upgrade_note": "soon"}))
    eq2 = ok(requests.patch(f"{BASE}/equipment/{eq['id']}", headers=h("salesmgr"), json={"site": None, "upgrade_note": None}))
    assert eq2["site"] is None and eq2["upgrade_note"] is None and eq2["model"] == "X1"
    assert requests.patch(f"{BASE}/equipment/{eq['id']}", headers=h("salesmgr"), json={"model": None}).status_code == 422


# ---------- SAL-01 / FIN-02 / FIN-03 / COM-05: customer bounds, real account owner, safe codes ----------

def test_sal01_fin02_customer_create_bounds():
    base = {"name": uniq("Bounds Co"), "company_id": "JBE-PH", "country": "PH"}
    for bad in ({"payment_terms_days": -5}, {"payment_terms_days": 400}, {"credit_limit": -1},
                {"credit_limit": 10**18}, {"account_owner_email": "not-an-email"}):
        r = requests.post(f"{BASE}/customers", headers=h("salesmgr"), json={**base, **bad})
        assert r.status_code == 422, (bad, r.text)


def test_sal01_com05_account_owner_must_be_active_staff():
    base = {"name": uniq("Owner Co"), "company_id": "JBE-PH", "country": "PH"}
    for who in ("stranger@example.com", "portal.admin@cus-0003.example"):
        r = requests.post(f"{BASE}/customers", headers=h("salesmgr"), json={**base, "account_owner_email": who})
        assert r.status_code == 422 and "staff" in r.text, r.text
    c = _customer(account_owner_email="Rep.PH@jbelite.demo")
    assert c["account_owner_email"] == "rep.ph@jbelite.demo"
    r = requests.patch(f"{BASE}/customers/{c['code']}", headers=h("salesmgr"), json={"account_owner_email": "stranger@example.com"})
    assert r.status_code == 422


def test_sal01_parallel_customer_creates_get_distinct_codes():
    from concurrent.futures import ThreadPoolExecutor
    hdr = h("salesmgr")

    def make(_):
        return requests.post(f"{BASE}/customers", headers=hdr,
                             json={"name": uniq("Race Co"), "company_id": "JBE-PH", "country": "PH"})

    with ThreadPoolExecutor(6) as ex:
        res = list(ex.map(make, range(6)))
    assert all(r.status_code == 200 for r in res), [r.text for r in res if r.status_code != 200]
    codes = [r.json()["code"] for r in res]
    assert len(set(codes)) == 6 and all(c.startswith("CUS-") for c in codes)


# ---------- Platform: huge money values are a 422, not a 500 that reads "Can't reach the server" ----------

HUGE = 10 ** 19  # past Mongo's int64


def test_plt_money_upper_bounds_are_422():
    rep = h("rep.ph")
    r = requests.post(f"{BASE}/opportunities", headers=rep,
                      json={"customer_code": "CUS-0003", "title": uniq("Huge"), "value_minor": HUGE})
    assert r.status_code == 422, r.text
    opp = ok(requests.post(f"{BASE}/opportunities", headers=rep, json={"customer_code": "CUS-0003", "title": uniq("Ok deal")}))
    assert requests.patch(f"{BASE}/opportunities/{opp['id']}", headers=rep, json={"value_minor": HUGE}).status_code == 422
    r = requests.post(f"{BASE}/quotations", headers=rep,
                      json={"customer_code": "CUS-0003", "lines": [{"sku": SKU, "qty": 1, "unit_price_minor": HUGE}]})
    assert r.status_code == 422, r.text
    assert requests.post(f"{BASE}/approvals/preview", headers=h("admin"),
                         json={"doc_type": "purchase_order", "amount_minor": HUGE}).status_code == 422
    r = requests.post(f"{BASE}/customers", headers=h("salesmgr"),
                      json={"name": uniq("Huge Co"), "company_id": "JBE-PH", "country": "PH", "credit_limit": HUGE})
    assert r.status_code == 422


def test_plt_unhandled_error_is_a_json_500_with_cors():
    """The browser only shows "Something went wrong on the server" if the 500 carries CORS headers."""
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from starlette.middleware.cors import CORSMiddleware

    from app.core.headers import security_headers

    app = FastAPI()

    @app.get("/boom")
    async def boom():
        raise OverflowError("MongoDB can only handle up to 8-byte ints")

    app.middleware("http")(security_headers)
    app.add_middleware(CORSMiddleware, allow_origins=["http://web.test"], allow_methods=["*"], allow_headers=["*"])
    r = TestClient(app, raise_server_exceptions=False).get("/boom", headers={"Origin": "http://web.test"})
    assert r.status_code == 500 and "went wrong on the server" in r.json()["detail"]
    assert r.headers.get("access-control-allow-origin") == "http://web.test"


# ---------- HR-03: cancelling a payroll run needs a reason, kept in the audit trail ----------

def test_hr03_cancel_payroll_run_requires_a_reason():
    from test_hr import _run_for, new_person

    emp, _ = new_person()
    run = _run_for(emp)
    ok(requests.post(f"{BASE}/hr/payroll/runs/{run['id']}/compute", headers=h("hr")))
    for body in ({}, {"reason": ""}, {"reason": "x"}):
        assert requests.post(f"{BASE}/hr/payroll/runs/{run['id']}/cancel", headers=h("hr"), json=body).status_code == 422
    assert MONGO.payroll_runs.find_one({"_id": run["id"]})["status"] == "computed"
    out = ok(requests.post(f"{BASE}/hr/payroll/runs/{run['id']}/cancel", headers=h("hr"), json={"reason": "Wrong cut-off dates"}))
    assert out["status"] == "cancelled" and out["cancel_reason"] == "Wrong cut-off dates"
    assert MONGO.audit_log.find_one({"action": "payroll.cancelled", "entity_id": run["id"], "reason": "Wrong cut-off dates"})
