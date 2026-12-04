"""P8b public website (WEB-05): the contact and RFQ form endpoint the public site posts to without a login.

Every test sends its own X-Forwarded-For address and email so the per-IP / per-email limits of one test never touch
another test or run."""

import os
import uuid

import requests
from pymongo import MongoClient

from conftest import BASE
from p1_helpers import h, ok

MONGO = MongoClient(os.environ.get("MONGO_URL", "mongodb://localhost:27017"))[os.environ.get("DB_NAME", "jb_elite")]
URL = f"{BASE}/public/inquiry"


def tag() -> str:
    return uuid.uuid4().hex[:8]


def ip() -> str:
    n = uuid.uuid4().int
    return f"10.{n % 250}.{(n >> 8) % 250}.{(n >> 16) % 250 + 1}"


def send(body: dict, addr: str | None = None):
    return requests.post(URL, json=body, headers={"X-Forwarded-For": addr or ip()})


def form(kind="contact", **kw) -> dict:
    t = tag()
    return {"kind": kind, "name": f"Web Visitor {t}", "email": f"visitor.{t}@web-{t}.example",
            "company": f"Web Co {t}", "phone": f"+63 9{uuid.uuid4().int % 10**9:09d}", "country": "PH",
            "message": "We need a test handler for our new line.", **kw}


def lead_for(email: str) -> dict | None:
    return MONGO.marketing_leads.find_one({"email": email, "source": "website"})


def test_web05_contact_queues_lead_for_review():
    d = form()
    r = send(d)
    assert r.status_code == 202 and r.json()["ok"] is True
    lead = lead_for(d["email"])
    assert lead and lead["status"] == "pending" and lead["channel"] == "contact" and lead["company"] == d["company"]
    queue = ok(requests.get(f"{BASE}/marketing/leads", headers=h("salesmgr"), params={"q": d["name"]}))["items"]
    assert [x["id"] for x in queue] == [lead["_id"]] and queue[0]["source"] == "website"
    ack = MONGO.outbox.find_one({"to": d["email"], "meta.kind": "website_ack"})
    assert ack and "JB Elite" in ack["body"]


def test_web05_rfq_items_in_message_and_convert_to_prospect():
    d = form("rfq", message="", items=[{"part": "Contactor kit CK-200", "qty": 4}, {"part": "Test socket TS-9", "qty": 1}])
    assert send(d).status_code == 202
    lead = lead_for(d["email"])
    assert lead["channel"] == "rfq" and "Contactor kit CK-200 x 4" in lead["message"] and "Test socket TS-9 x 1" in lead["message"]
    out = ok(requests.post(f"{BASE}/marketing/leads/{lead['_id']}/convert", headers=h("rep.ph"), json={}))
    assert out["status"] == "converted"
    cust = MONGO.customers.find_one({"marketing_lead_id": lead["_id"]})
    assert cust["prospect"] is True and cust["name"] == d["company"]
    opp = MONGO.opportunities.find_one({"customer_code": cust["code"]})
    assert opp["source"] == "website" and opp["title"].startswith("Website lead")


def test_web05_known_customer_gets_activity_and_opportunity():
    t = tag()
    cust = ok(requests.post(f"{BASE}/customers", headers=h("salesmgr"), json={
        "name": f"Web Known Customer {t}", "company_id": "JBE-PH", "country": "PH", "currency": "PHP",
        "account_owner_email": "rep.ph@jbelite.demo"}))
    email = f"buyer.{t}@known-{t}.example"
    ok(requests.post(f"{BASE}/customers/{cust['code']}/contacts", headers=h("salesmgr"), json={"name": "Buyer", "email": email}))
    assert send(form(email=email)).status_code == 202
    lead = lead_for(email)
    assert lead["status"] == "matched" and lead["customer_code"] == cust["code"]
    act = MONGO.marketing_activities.find_one({"customer_code": cust["code"], "source": "website"})
    assert act and act["kind"] == "lead"
    opp = MONGO.opportunities.find_one({"customer_code": cust["code"], "source": "website"})
    assert opp and opp["stage"] == "lead" and opp["owner"]["name"]


def test_web05_same_response_for_known_and_unknown_senders():
    a = send(form())
    t = tag()
    cust = ok(requests.post(f"{BASE}/customers", headers=h("salesmgr"), json={
        "name": f"Web Enum Customer {t}", "company_id": "JBE-PH", "country": "PH", "currency": "PHP"}))
    email = f"x.{t}@enum-{t}.example"
    ok(requests.post(f"{BASE}/customers/{cust['code']}/contacts", headers=h("salesmgr"), json={"name": "Enum Buyer", "email": email}))
    b = send(form(email=email))
    assert a.status_code == b.status_code == 202 and a.json() == b.json()


def test_web05_honeypot_is_dropped_silently():
    d = form(website="http://spam.example")
    r = send(d)
    assert r.status_code == 202 and r.json()["ok"] is True
    assert lead_for(d["email"]) is None


def test_web05_validation():
    assert send(form(email="not-an-email")).status_code == 422
    assert send(form(name="")).status_code == 422
    assert send(form(message="hi")).status_code == 422                 # contact needs a real message
    assert send(form("rfq", message="", items=[])).status_code == 422  # rfq needs items or a description
    assert send(form("rfq", items=[{"part": "x", "qty": 0}])).status_code == 422
    assert send(form(kind="other")).status_code == 422
    assert send(form(country="Philippines")).status_code == 422
    assert send(form(message="x" * 4001)).status_code == 422


def test_web05_email_flood_dropped_after_cap():
    t = tag()
    email = f"flood.{t}@flood-{t}.example"
    for _ in range(7):  # default cap: 5 per email per hour, each from a different address
        assert send(form(email=email)).status_code == 202
    assert MONGO.marketing_leads.count_documents({"email": email, "source": "website"}) == 5


def test_web05_ip_flood_dropped_after_cap():
    addr = ip()
    emails = [f"ipflood.{tag()}@ipflood-{tag()}.example" for _ in range(12)]
    for e in emails:  # default cap: 10 per IP per hour
        assert send(form(email=e), addr).status_code == 202
    assert MONGO.marketing_leads.count_documents({"email": {"$in": emails}, "source": "website"}) == 10


def test_web05_bloom_webhook_still_rejects_website_source():
    """The website source is for the public form only; Bloom events can't claim it."""
    from test_marketing import event, post, lead
    r = post(event("lead.created", lead(source="website")))
    assert r.status_code == 400


# ---- QA P8b regressions ----

def test_qa_p8b_honeypot_silent_even_with_invalid_body():
    r = send({"website": "spam", "email": "nope", "name": ""})
    assert r.status_code == 202 and r.json()["ok"] is True


def test_qa_p8b_whitespace_name_rejected():
    assert send(form(name="   ")).status_code == 422
    d = form(name="  Ana   Cruz  ")
    assert send(d).status_code == 202
    assert lead_for(d["email"])["name"] == "Ana Cruz"


def test_qa_p8b_validation_errors_keep_fastapi_shape():
    r = send(form("rfq", items=[{"part": "x", "qty": 0}]))
    assert r.status_code == 422
    assert r.json()["detail"][0]["loc"] == ["body", "items", 0, "qty"]


def test_qa_p8b_domain_match_waits_for_review_not_attached():
    """An unverified sender on a customer's domain must not write onto that customer or open a deal."""
    t = tag()
    dom = f"dom-{t}.example"
    cust = ok(requests.post(f"{BASE}/customers", headers=h("salesmgr"), json={
        "name": f"Web Domain Customer {t}", "company_id": "JBE-PH", "country": "PH", "currency": "PHP"}))
    ok(requests.post(f"{BASE}/customers/{cust['code']}/contacts", headers=h("salesmgr"),
                     json={"name": "Known Buyer", "email": f"known@{dom}"}))
    d = form(email=f"stranger@{dom}")
    assert send(d).status_code == 202
    lead = lead_for(d["email"])
    assert lead["status"] == "pending" and lead.get("customer_code") is None
    assert lead["suggested_customer_code"] == cust["code"] and lead["suggested_by"] == "domain"
    assert MONGO.marketing_activities.count_documents({"customer_code": cust["code"]}) == 0
    assert MONGO.opportunities.count_documents({"customer_code": cust["code"]}) == 0


def test_qa_p8b_rate_limit_uses_right_most_forwarded_address():
    """Rotating the client-supplied part of X-Forwarded-For must not reset the per-IP cap."""
    proxy_seen = ip()
    emails = [f"rot.{tag()}@rot-{tag()}.example" for _ in range(12)]
    for n, e in enumerate(emails):
        assert send(form(email=e), f"1.2.3.{n + 1}, {proxy_seen}").status_code == 202
    assert MONGO.marketing_leads.count_documents({"email": {"$in": emails}, "source": "website"}) == 10


def test_qa_p8b_export_neutralises_formulas():
    d = form(name='=HYPERLINK("http://probe.invalid","fp")', message="+cmd probe from the web form")
    assert send(d).status_code == 202
    r = requests.get(f"{BASE}/export/marketing_leads", headers=h("salesmgr"),
                     params={"format": "csv"})
    assert r.status_code == 200
    text = r.content.decode("utf-8-sig")
    assert "'=HYPERLINK" in text and '\n"=HYPERLINK' not in text and ",=HYPERLINK" not in text


def test_qa_p8b_campaign_label_reads_rfq():
    d = form("rfq", items=[{"part": "Socket", "qty": 2}])
    assert send(d).status_code == 202
    assert lead_for(d["email"])["campaign_name"] == "Website RFQ form"


def test_qa_p8b_staff_attach_suggested_lead_to_customer():
    t = tag()
    dom = f"att-{t}.example"
    cust = ok(requests.post(f"{BASE}/customers", headers=h("salesmgr"), json={
        "name": f"Web Attach Customer {t}", "company_id": "JBE-PH", "country": "PH", "currency": "PHP",
        "account_owner_email": "rep.ph@jbelite.demo"}))
    ok(requests.post(f"{BASE}/customers/{cust['code']}/contacts", headers=h("salesmgr"),
                     json={"name": "Known Buyer", "email": f"known@{dom}"}))
    d = form(email=f"newbie@{dom}")
    assert send(d).status_code == 202
    lid = lead_for(d["email"])["_id"]
    out = ok(requests.post(f"{BASE}/marketing/leads/{lid}/attach", headers=h("rep.ph"), json={"customer_code": cust["code"]}))
    assert out["status"] == "matched" and out["customer_code"] == cust["code"]
    assert MONGO.marketing_activities.count_documents({"customer_code": cust["code"], "source": "website"}) == 1
    assert MONGO.opportunities.find_one({"customer_code": cust["code"], "source": "website"})
    assert requests.post(f"{BASE}/marketing/leads/{lid}/attach", headers=h("rep.ph"),
                         json={"customer_code": cust["code"]}).status_code == 409
    assert MONGO.audit_log.find_one({"action": "marketing.lead_attached", "entity_id": lid})
    assert requests.post(f"{BASE}/marketing/leads/{lid}/attach", headers=h("finance"),
                         json={"customer_code": cust["code"]}).status_code == 403
