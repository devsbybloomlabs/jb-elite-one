"""SALES-4 (P21 F): quotation PDF, the `quotation_terms` rule and per-quote terms, validity wording, RBAC."""

import base64
import re
import zlib
from datetime import date, timedelta

import requests

from conftest import BASE
from p1_helpers import add_stock, h, ok

SKU = "SPR-BELT-TH"  # seeded with a PHP list price


def _quote(lines=None, customer="CUS-0003", **extra):
    return ok(requests.post(f"{BASE}/quotations", headers=h("rep.ph"),
                            json={"customer_code": customer, "lines": lines or [{"sku": SKU, "qty": 1}], **extra}))


def _get(qid):
    return ok(requests.get(f"{BASE}/quotations/{qid}", headers=h("rep.ph")))


def _lost(qid):
    requests.post(f"{BASE}/quotations/{qid}/lost", headers=h("rep.ph"), json={"reason": "test cleanup"})


def _pdf(qid, who="rep.ph"):
    return requests.get(f"{BASE}/quotations/{qid}/pdf", headers=h(who))


def _text(pdf: bytes) -> str:
    """The PDF's raw bytes plus every stream decoded (reportlab writes ASCII85 over Flate), as text: enough to find
    the words it drew without a PDF library."""
    parts = [pdf.decode("latin-1")]
    for m in re.finditer(rb"stream\r?\n(.*?)endstream", pdf, re.S):
        raw = m.group(1)
        for decode in (lambda b: zlib.decompress(b),
                       lambda b: zlib.decompress(base64.a85decode(re.sub(rb"\s", b"", b).removesuffix(b"~>")))):
            try:
                parts.append(decode(raw).decode("latin-1"))
                break
            except (zlib.error, ValueError):
                continue
    return "\n".join(parts).replace("\\(", "(").replace("\\)", ")")  # PDF strings escape their brackets


def test_sales4_pdf_download_is_a_pdf_with_the_quote():
    add_stock(SKU, 2)
    q = _quote(notes="Installation support included.")
    r = _pdf(q["id"])
    assert r.status_code == 200, r.text
    assert r.headers["content-type"] == "application/pdf"
    assert r.content.startswith(b"%PDF")
    assert f'quotation-{q["number"]}.pdf' in r.headers["content-disposition"]
    text = _text(r.content)
    assert q["number"] in text
    assert "Cavite Test Services" in text and "Terms and conditions" in text and "Installation support included." in text
    assert "QUOTATION (DRAFT)" in text  # not sent yet
    _lost(q["id"])


def test_sales4_pdf_rbac():
    q = _quote()
    assert _pdf(q["id"], "hr").status_code == 403  # no sales access
    assert requests.get(f"{BASE}/quotations/{q['id']}/pdf").status_code == 401
    portal = ok(requests.post(f"{BASE}/portal/demo-login", json={"email": "portal.admin@cus-0003.example"}))
    r = requests.get(f"{BASE}/quotations/{q['id']}/pdf", headers={"Authorization": f"Bearer {portal['access_token']}"})
    assert r.status_code in (401, 403)  # a portal token never opens staff routes
    assert _pdf("qt_missing").status_code == 404
    _lost(q["id"])


def test_sales4_rule_defaults_and_per_quote_override_wins():
    q = _quote()
    doc = _get(q["id"])["document"]
    rule = ok(requests.get(f"{BASE}/admin/rules/quotation_terms", headers=h("admin")))
    assert rule["placeholder"] is True
    assert doc["terms"]["terms"] == rule["value"]["terms"] and doc["terms"]["overridden"] == []
    assert doc["terms"]["payment_terms"].startswith("Net ")
    assert doc["company"]["name"] == "JB Elite Philippines"

    before = _get(q["id"])
    custom = {"terms": "Special project terms: delivery to Clark freeport.", "payment_terms": "50% down, 50% on delivery",
              "vat_rate_pct": 0, "validity_days": 45}
    upd = ok(requests.put(f"{BASE}/quotations/{q['id']}", headers=h("rep.ph"), json={"terms": custom}))
    assert upd["status"] == "draft" and upd["total_minor"] == before["total_minor"]  # terms alone don't reprice
    doc = _get(q["id"])["document"]
    t = doc["terms"]
    assert t["terms"] == custom["terms"] and t["payment_terms"] == custom["payment_terms"]
    assert t["vat_rate_pct"] == 0 and t["validity_days"] == 45
    assert set(t["overridden"]) == {"terms", "payment_terms", "vat_rate_pct", "validity_days"}
    assert doc["totals"]["vat_minor"] == 0 and doc["totals"]["total_minor"] == before["total_minor"]
    text = _text(_pdf(q["id"]).content)
    assert "Clark freeport" in text and "50% down" in text and "45 days from issue" in text

    # an empty override goes back to the rule
    ok(requests.put(f"{BASE}/quotations/{q['id']}", headers=h("rep.ph"), json={"terms": {}}))
    assert _get(q["id"])["document"]["terms"]["terms"] == rule["value"]["terms"]
    # nothing at all to change is refused
    assert requests.put(f"{BASE}/quotations/{q['id']}", headers=h("rep.ph"), json={}).status_code == 400
    _lost(q["id"])


def test_sales4_vat_inclusive_and_exclusive_totals():
    q = _quote(terms={"vat_rate_pct": 12, "vat_inclusive": False})
    tot = _get(q["id"])["document"]["totals"]
    assert tot["subtotal_minor"] == q["total_minor"]
    assert tot["vat_minor"] == round(q["total_minor"] * 0.12) and tot["total_minor"] == q["total_minor"] + tot["vat_minor"]
    ok(requests.put(f"{BASE}/quotations/{q['id']}", headers=h("rep.ph"), json={"terms": {"vat_rate_pct": 12, "vat_inclusive": True}}))
    tot = _get(q["id"])["document"]["totals"]
    assert tot["total_minor"] == q["total_minor"] and tot["subtotal_minor"] + tot["vat_minor"] == q["total_minor"]
    assert abs(tot["subtotal_minor"] - round(q["total_minor"] / 1.12)) <= 1
    assert "(included)" in _text(_pdf(q["id"]).content)
    _lost(q["id"])


def test_sales4_validity_wording_draft_then_sent():
    add_stock(SKU, 2)
    q = _quote()
    days = ok(requests.get(f"{BASE}/admin/rules/quotation_validity_days", headers=h("admin")))["value"]
    assert _get(q["id"])["document"]["validity"] == f"{days} days from issue"
    ok(requests.put(f"{BASE}/quotations/{q['id']}", headers=h("rep.ph"), json={"terms": {"validity_days": 20}}))
    assert _get(q["id"])["document"]["validity"] == "20 days from issue"
    sent = ok(requests.post(f"{BASE}/quotations/{q['id']}/send", headers=h("rep.ph")))
    assert date.fromisoformat(sent["valid_until"]) - date.fromisoformat(sent["sent_at"][:10]) <= timedelta(days=21)
    doc = _get(q["id"])["document"]
    until = date.fromisoformat(sent["valid_until"])
    assert doc["validity"] == f"Valid until {until:%b} {until.day}, {until.year}"
    text = _text(_pdf(q["id"]).content)
    assert "Valid until" in text and "QUOTATION (DRAFT)" not in text
    # a sent quotation's terms are frozen
    assert requests.put(f"{BASE}/quotations/{q['id']}", headers=h("rep.ph"),
                        json={"terms": {"payment_terms": "Cash"}}).status_code == 409
    _lost(q["id"])


def test_sales4_rule_is_validated_and_edits_apply():
    rule = ok(requests.get(f"{BASE}/admin/rules/quotation_terms", headers=h("admin")))
    bad = {**rule["value"], "vat_rate_pct": 99}
    r = requests.put(f"{BASE}/admin/rules/quotation_terms", headers=h("admin"), json={"value": bad, "reason": "test"})
    assert r.status_code == 400
    q = _quote()
    new = {**rule["value"], "payment_terms": "Net {days} days, test wording"}
    ok(requests.put(f"{BASE}/admin/rules/quotation_terms", headers=h("admin"), json={"value": new, "reason": "SALES-4 test"}))
    try:
        assert _get(q["id"])["document"]["terms"]["payment_terms"].endswith("days, test wording")
    finally:
        ok(requests.put(f"{BASE}/admin/rules/quotation_terms", headers=h("admin"),
                        json={"value": rule["value"], "reason": "SALES-4 test restore", "placeholder": rule["placeholder"]}))
        _lost(q["id"])
