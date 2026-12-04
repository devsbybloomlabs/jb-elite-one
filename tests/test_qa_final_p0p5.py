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
