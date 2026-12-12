"""P23 SOP step 5: a new deal warns about a likely duplicate (open, same customer, alike title), an update carries
remarks and a next step date, a rule can require remarks with a stage change, and deals hold photos and documents."""

import requests

from conftest import BASE
from p1_helpers import h, ok, uniq
from test_hr import MONGO

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


def cust() -> str:
    return MONGO.customers.find_one({"company_id": "JBE-PH", "active": {"$ne": False}}, sort=[("code", -1)])["code"]


def new_deal(title, **body):
    return requests.post(f"{BASE}/opportunities", headers=h("rep.ph"), json={"customer_code": cust(), "title": title, **body})


def test_unit_similarity():
    from app.modules.sales.pipeline import similarity
    assert similarity("Socket kit for line 2", "Line 2 socket kit trial") == 1.0
    assert similarity("Handler spares", "Probe card repair") == 0.0


def test_possible_duplicate_warning_and_create_anyway():
    word = uniq("Zq").replace("-", "")
    first = ok(new_deal(f"{word} burn-in boards", check_duplicates=True))
    r = new_deal(f"Burn-in boards {word} phase two", check_duplicates=True)
    assert r.status_code == 409
    det = r.json()["detail"]
    assert det["code"] == "possible_duplicate" and det["matches"][0]["id"] == first["id"]
    seen = ok(requests.get(f"{BASE}/opportunities/duplicates/check", headers=h("rep.ph"),
                           params={"customer_code": cust(), "title": f"{word} boards"}))
    assert any(m["id"] == first["id"] for m in seen["items"])
    ok(new_deal(f"Burn-in boards {word} phase two", check_duplicates=False))  # Create anyway
    # a lost deal no longer counts
    ok(requests.patch(f"{BASE}/opportunities/{first['id']}", headers=h("rep.ph"), json={"stage": "lost", "lost_reason": "Budget cut"}))
    assert not [m for m in ok(requests.get(f"{BASE}/opportunities/duplicates/check", headers=h("rep.ph"),
                params={"customer_code": cust(), "title": f"{word} burn-in boards"}))["items"] if m["id"] == first["id"]]


def test_update_with_remarks_next_step_and_required_remarks(admin):
    d = ok(new_deal(uniq("Remarks deal")))
    r = ok(requests.patch(f"{BASE}/opportunities/{d['id']}", headers=h("rep.ph"), json={"next_step_at": "2027-01-15", "remarks": "Asked for a demo"}))
    assert r["next_step_at"] == "2027-01-15"
    assert MONGO.activity.find_one({"refs.id": d["id"], "title": {"$regex": "^Update on"}})["body"] == "Asked for a demo"
    ok(requests.patch(f"{BASE}/opportunities/{d['id']}", headers=h("rep.ph"), json={"stage": "rfq", "remarks": "RFQ came in by email"}))
    assert MONGO.activity.find_one({"refs.id": d["id"], "kind": "opp_stage"})["body"] == "RFQ came in by email"
    before = ok(requests.get(f"{BASE}/admin/rules/pipeline_update", headers=admin))["value"]
    try:
        ok(requests.put(f"{BASE}/admin/rules/pipeline_update", headers=admin, json={"value": {**before, "remarks_required_on_stage_change": True}, "reason": "P23 test"}))
        miss = requests.patch(f"{BASE}/opportunities/{d['id']}", headers=h("rep.ph"), json={"stage": "quoted"})
        assert miss.status_code == 422 and "remarks" in miss.json()["detail"].lower()
        ok(requests.patch(f"{BASE}/opportunities/{d['id']}", headers=h("rep.ph"), json={"stage": "quoted", "remarks": "Quote sent"}))
    finally:
        ok(requests.put(f"{BASE}/admin/rules/pipeline_update", headers=admin, json={"value": before, "reason": "P23 test restore"}))


def test_deal_files():
    d = ok(new_deal(uniq("Files deal")))
    got = ok(requests.post(f"{BASE}/opportunities/{d['id']}/files", headers=h("rep.ph"), data={"text": "Signed spec"},
                           files=[("files", ("spec.pdf", b"%PDF-1.4 x", "application/pdf")), ("files", ("site.png", PNG, "image/png"))]))
    assert len(got["files"]) == 2 and got["files"][0]["post_id"]
    post = MONGO.activity.find_one({"_id": got["files"][0]["post_id"]})
    assert post["body"] == "Signed spec" and len(post["attachments"]) == 2
