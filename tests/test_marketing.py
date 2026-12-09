"""P8a marketing (Agent M): MKT-01..06 BloomEngage / BloomConnect inside JB Elite, MKT-04 CRM sync through the signed
Bloom webhook, MKT-05 credits with a once-a-month warning, MKT-06 licence, PLT-12 export. Every test makes its own
customers, emails and event ids so it never depends on seed counts or other runs' rows."""

import json
import os
import time
import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest
import requests
from pymongo import MongoClient

from conftest import BASE
from p1_helpers import h, ok

from app.integrations.bloom.base import sign

MONGO = MongoClient(os.environ.get("MONGO_URL", "mongodb://localhost:27017"))[os.environ.get("DB_NAME", "jb_elite")]
M = f"{BASE}/marketing"
HOOK = f"{M}/bloom/webhook"
SECRET = os.environ.get("BLOOM_WEBHOOK_SECRET") or "jb-dev-bloom-secret"
LEDGER_EVENTS: list[str] = []


@pytest.fixture(scope="module", autouse=True)
def _cleanup():
    yield
    if LEDGER_EVENTS:  # test credit use must not eat the demo balance
        MONGO.bloom_credit_ledger.delete_many({"event_id": {"$in": LEDGER_EVENTS}})


def tag() -> str:
    return uuid.uuid4().hex[:8]


def event(etype: str, data: dict, *, event_id: str | None = None, ts: int | None = None) -> dict:
    return {"event_id": event_id or f"test-{tag()}", "type": etype, "timestamp": int(time.time()) if ts is None else ts,
            "data": data}


def post(evt: dict | bytes, signature: str | None = "auto", key: str = SECRET):
    raw = evt if isinstance(evt, bytes) else json.dumps(evt).encode()
    hdrs = {"Content-Type": "application/json"}
    if signature == "auto":
        hdrs["X-Bloom-Signature"] = sign(raw, key)
    elif signature is not None:
        hdrs["X-Bloom-Signature"] = signature
    return requests.post(HOOK, data=raw, headers=hdrs, timeout=30)


def lead(source="bloomengage", **kw) -> dict:
    t = tag()
    return {"source": source, "lead_id": f"L-{t}", "name": f"Test Lead {t}", "email": f"lead.{t}@nowhere-{t}.example",
            "company": f"Lead Co {t}", "title": "Engineer", "country": "PH", "channel": "linkedin",
            "campaign_id": "cmp_engage_li_ph", "campaign_name": "LinkedIn: PH test engineering managers",
            "message": "Please quote", **kw}


def new_customer(owner="rep.ph@jbelite.demo") -> dict:
    t = tag()
    return ok(requests.post(f"{BASE}/customers", headers=h("salesmgr"), json={
        "name": f"Mkt Test Customer {t}", "company_id": "JBE-PH", "country": "PH", "currency": "PHP",
        "account_owner_email": owner}))


# ---- webhook security ----

def test_mkt04_missing_signature_rejected():
    r = post(event("lead.created", lead()), signature=None)
    assert r.status_code == 401


def test_mkt04_bad_signature_rejected():
    evt = event("lead.created", lead())
    assert post(evt, signature="sha256=" + "0" * 64).status_code == 401
    assert post(evt, key="wrong-secret").status_code == 401
    assert post(evt, signature="deadbeef").status_code == 401
    raw = json.dumps(evt).encode()
    tampered = raw.replace(b"Please quote", b"Please quot3")
    assert post(tampered, signature=sign(raw, SECRET)).status_code == 401
    assert not MONGO.bloom_events.find_one({"event_id": evt["event_id"]})


def test_mkt04_stale_timestamp_rejected():
    evt = event("lead.created", lead(), ts=int(time.time()) - 600)
    assert post(evt).status_code == 401
    assert post(event("lead.created", lead(), ts=int(time.time()) + 600)).status_code == 401
    bad = event("lead.created", lead())
    bad.pop("timestamp")
    assert post(bad).status_code == 401
    assert not MONGO.bloom_events.find_one({"event_id": evt["event_id"]})


def test_mkt04_malformed_event_rejected():
    assert post(event("lead.created", {"source": "other", "lead_id": "x", "email": "a@b.example"})).status_code == 400
    assert post(event("lead.created", {"source": "bloomengage", "lead_id": "x"})).status_code == 400
    assert post(event("nope", {})).status_code == 400


def test_mkt04_replayed_event_ignored():
    evt = event("lead.created", lead())
    first = ok(post(evt))
    assert first["duplicate"] is False and first["queued"] is True
    again = ok(post(evt))
    assert again["duplicate"] is True
    assert MONGO.bloom_events.count_documents({"event_id": evt["event_id"]}) == 1
    assert MONGO.marketing_leads.count_documents({"external_id": f"bloomengage:{evt['data']['lead_id']}"}) == 1


def test_mkt04_same_lead_new_event_not_duplicated():
    d = lead()
    ok(post(event("lead.created", d)))
    res = ok(post(event("lead.created", d)))
    assert res["duplicate_lead"] is True
    row = MONGO.marketing_leads.find_one({"external_id": f"bloomengage:{d['lead_id']}"})
    assert len(row["event_ids"]) == 2


# ---- MKT-04 sync ----

def test_mkt04_matched_by_email_creates_activity_and_opportunity():
    cust = new_customer()
    email = f"buyer.{tag()}@mkt-{tag()}.example"
    ok(requests.post(f"{BASE}/customers/{cust['code']}/contacts", headers=h("salesmgr"),
                     json={"name": "Known Buyer", "email": email}))
    res = ok(post(event("lead.created", lead(email=email.upper()))))
    assert res["matched"] == cust["code"] and res["matched_by"] == "email"
    opp = MONGO.opportunities.find_one({"_id": res["opportunity_id"]})
    assert opp["source"] == "bloomengage" and opp["stage"] == "lead" and opp["customer_code"] == cust["code"]
    assert opp["owner"]["id"] == "usr_rep_ph"  # the account owner
    act = MONGO.marketing_activities.find_one({"_id": res["activity_id"]})
    assert act["customer_code"] == cust["code"] and act["kind"] == "lead" and act["opportunity_id"] == opp["_id"]
    acts = ok(requests.get(f"{M}/activities", headers=h("salesmgr"), params={"customer_code": cust["code"]}))["items"]
    assert [a["id"] for a in acts] == [act["_id"]]
    assert MONGO.audit_log.find_one({"action": "marketing.lead_synced", "entity_id": cust["code"]})
    # a second lead for the same customer adds activity but no second open opportunity
    res2 = ok(post(event("lead.created", lead(email=email))))
    assert res2["matched"] == cust["code"] and res2["opportunity_id"] is None
    assert MONGO.opportunities.count_documents({"customer_code": cust["code"], "stage": {"$nin": ["won", "lost"]}}) == 1


def test_mkt04_parallel_leads_for_one_customer_open_one_opportunity():
    """QA P8a: two lead events for the same customer at the same moment must not open two opportunities."""
    cust = new_customer()
    emails = [f"p{i}.{tag()}@mkt-{tag()}.example" for i in range(4)]
    for e in emails:
        ok(requests.post(f"{BASE}/customers/{cust['code']}/contacts", headers=h("salesmgr"), json={"name": "Buyer", "email": e}))
    with ThreadPoolExecutor(4) as ex:
        results = list(ex.map(lambda e: ok(post(event("lead.created", lead(email=e)))), emails))
    assert all(r["matched"] == cust["code"] for r in results)
    assert sum(1 for r in results if r["opportunity_id"]) == 1
    assert MONGO.opportunities.count_documents({"customer_code": cust["code"], "stage": {"$nin": ["won", "lost"]}}) == 1
    # once that opportunity is lost, a new lead opens a fresh one
    oid = next(r["opportunity_id"] for r in results if r["opportunity_id"])
    MONGO.opportunities.update_one({"_id": oid}, {"$set": {"stage": "lost"}})
    again = ok(post(event("lead.created", lead(email=emails[0]))))
    assert again["opportunity_id"] and again["opportunity_id"] != oid


def test_mkt04_matched_by_portal_domain_bloomconnect():
    cust = new_customer()
    dom = f"portal-{tag()}.example"
    MONGO.customers.update_one({"code": cust["code"]}, {"$set": {"portal_domains": [dom]}})
    res = ok(post(event("lead.created", lead("bloomconnect", email=f"someone@{dom}", channel="whatsapp",
                                              campaign_id="cmp_connect_wa"))))
    assert res["matched"] == cust["code"] and res["matched_by"] == "domain"
    opp = MONGO.opportunities.find_one({"_id": res["opportunity_id"]})
    assert opp["source"] == "bloomconnect" and opp["owner"]["id"] == "usr_rep_ph"


def test_mkt04_matched_by_contact_domain():
    cust = new_customer(owner=None)
    dom = f"contactdom-{tag()}.example"
    ok(requests.post(f"{BASE}/customers/{cust['code']}/contacts", headers=h("salesmgr"),
                     json={"name": "Someone", "email": f"a@{dom}"}))
    res = ok(post(event("lead.created", lead(email=f"new.person@{dom}"))))
    assert res["matched"] == cust["code"] and res["matched_by"] == "domain"
    opp = MONGO.opportunities.find_one({"_id": res["opportunity_id"]})
    owner = MONGO.users.find_one({"_id": opp["owner"]["id"]})
    assert "sales_manager" in owner["role_ids"]  # no account owner: bloom_sync default role


def test_mkt04_free_mail_domain_never_matches():
    cust = new_customer()
    ok(requests.post(f"{BASE}/customers/{cust['code']}/contacts", headers=h("salesmgr"),
                     json={"name": "Gmail Contact", "email": f"contact.{tag()}@gmail.com"}))
    res = ok(post(event("lead.created", lead(email=f"stranger.{tag()}@gmail.com"))))
    assert res.get("queued") is True and "matched" not in res


def test_mkt04_unmatched_convert_once_under_parallel_calls():
    d = lead(company=f"Parallel Prospect {tag()}")
    res = ok(post(event("lead.created", d)))
    lid = res["lead_id"]
    queue = ok(requests.get(f"{M}/leads", headers=h("rep.ph"), params={"q": d["name"]}))["items"]
    assert [x["id"] for x in queue] == [lid]
    with ThreadPoolExecutor(2) as ex:
        rs = list(ex.map(lambda _: requests.post(f"{M}/leads/{lid}/convert", headers=h("rep.ph"), json={}, timeout=30),
                         range(2)))
    codes = sorted(r.status_code for r in rs)
    assert codes == [200, 409], [r.text for r in rs]
    body = next(r.json() for r in rs if r.status_code == 200)
    assert MONGO.customers.count_documents({"marketing_lead_id": lid}) == 1
    cust = MONGO.customers.find_one({"marketing_lead_id": lid})
    assert cust["prospect"] is True and cust["name"] == d["company"] and cust["company_id"] == "JBE-PH"
    assert MONGO.contacts.count_documents({"customer_code": cust["code"]}) == 1
    opps = list(MONGO.opportunities.find({"customer_code": cust["code"]}))
    assert len(opps) == 1 and opps[0]["stage"] == "lead" and opps[0]["source"] == "bloomengage"
    assert body["status"] == "converted" and body["customer_code"] == cust["code"]
    # the customer page in Sales has the new prospect
    page = ok(requests.get(f"{BASE}/customers/{cust['code']}", headers=h("rep.ph")))
    assert page["contacts"][0]["email"] == d["email"] and page["opportunities"][0]["id"] == opps[0]["_id"]
    assert requests.post(f"{M}/leads/{lid}/convert", headers=h("rep.ph"), json={}).status_code == 409
    assert MONGO.audit_log.find_one({"action": "marketing.lead_converted", "entity_id": lid})
    # a later lead from the same company domain now matches the prospect
    res2 = ok(post(event("lead.created", lead(email=f"colleague@{d['email'].split('@')[1]}"))))
    assert res2["matched"] == cust["code"]


def test_mkt04_discard_keeps_row():
    d = lead()
    res = ok(post(event("lead.created", d)))
    lid = res["lead_id"]
    out = ok(requests.post(f"{M}/leads/{lid}/discard", headers=h("salesmgr"), json={"reason": "Student, not a buyer"}))
    assert out["status"] == "discarded" and out["discard_reason"] == "Student, not a buyer"
    assert MONGO.marketing_leads.find_one({"_id": lid})["status"] == "discarded"
    assert requests.post(f"{M}/leads/{lid}/convert", headers=h("salesmgr"), json={}).status_code == 409
    assert requests.post(f"{M}/leads/{lid}/discard", headers=h("salesmgr"), json={}).status_code == 409
    assert lid in [x["id"] for x in ok(requests.get(f"{M}/leads", headers=h("salesmgr"),
                                                    params={"status": "discarded", "q": d["name"]}))["items"]]


def test_mkt02_bloomconnect_reply_lands_in_inbox():
    rid = f"R-{tag()}"
    phone = f"+63 917 {int(time.time()) % 10_000_000:07d}"
    res = ok(post(event("reply.received", {"source": "bloomconnect", "reply_id": rid, "name": "WA Sender",
                                           "phone": phone, "channel": "whatsapp", "campaign_id": "cmp_connect_wa",
                                           "text": "Hi, please quote 10 pcs SKT-QFN-55"})))
    msg = MONGO.messages.find_one({"external_id": f"bloomconnect:{rid}"})
    assert msg and msg["channel"] == "bloomconnect" and msg["_id"] == res["message_id"]
    assert res.get("queued") is True  # unknown sender also waits in the leads queue
    feed = ok(requests.get(f"{M}/inbound", headers=h("salesmgr")))["items"]
    assert res["lead_id"] in [x["id"] for x in feed]


def test_mkt04_engage_reply_matched_adds_activity():
    cust = new_customer()
    email = f"replier.{tag()}@mkt-{tag()}.example"
    ok(requests.post(f"{BASE}/customers/{cust['code']}/contacts", headers=h("salesmgr"),
                     json={"name": "Replier", "email": email}))
    res = ok(post(event("reply.received", {"source": "bloomengage", "reply_id": f"R-{tag()}", "email": email,
                                           "channel": "linkedin", "text": "Yes, call me next week"})))
    assert res["matched"] == cust["code"] and "message_id" not in res
    assert MONGO.marketing_activities.find_one({"_id": res["activity_id"]})["kind"] == "reply"


# ---- MKT-05 / MKT-06 credits ----

def _warn_count(month: str) -> int:
    return MONGO.notifications.count_documents({"user_id": "usr_salesmgr", "entity": "bloom_credits",
                                                "entity_id": month})


def test_mkt05_credit_warning_fires_once_per_month():
    month = time.strftime("%Y-%m", time.gmtime())
    MONGO.bloom_credit_warnings.delete_one({"_id": month})
    MONGO.notifications.delete_many({"entity": "bloom_credits", "entity_id": month})
    try:
        evts = [event("credits.used", {"credits": 9_000, "product": "bloomengage", "campaign_id": "cmp_engage_li_ph"})
                for _ in range(2)]
        LEDGER_EVENTS.extend(e["event_id"] for e in evts)
        with ThreadPoolExecutor(2) as ex:
            results = [ok(r) for r in ex.map(post, evts)]
        assert sorted(r["warned"] for r in results) == [False, True]
        assert _warn_count(month) == 1
        more = event("credits.used", {"credits": 100, "product": "bloomconnect"})
        LEDGER_EVENTS.append(more["event_id"])
        assert ok(post(more))["warned"] is False
        assert _warn_count(month) == 1
        assert MONGO.notifications.count_documents({"user_id": "usr_rep_ph", "entity": "bloom_credits",
                                                    "entity_id": month}) == 0  # WORK does not get it
        s = ok(requests.get(f"{M}/credits", headers=h("salesmgr")))
        assert s["warning"] is True and s["warned_this_month"] is True
    finally:
        MONGO.bloom_credit_ledger.delete_many({"event_id": {"$in": LEDGER_EVENTS}})
        MONGO.bloom_credit_warnings.delete_one({"_id": month})


def test_mkt05_mkt06_credit_summary_and_licence():
    s = ok(requests.get(f"{M}/credits", headers=h("ceo")))
    for k in ("balance", "used_this_month", "projected_run_out", "months_covered", "plan_end", "reload_pack_credits",
              "reload_price_minor", "currency", "license_note"):
        assert k in s
    assert s["balance"] == s["starting_credits"] + s["reloaded_credits"] - s["used_credits"]
    assert s["lifetime_license"] is True and "life" in s["license_note"]


def test_mkt01_campaigns_with_stats():
    items = ok(requests.get(f"{M}/campaigns", headers=h("rep.ph")))["items"]
    products = {c["product"] for c in items}
    assert products == {"bloomengage", "bloomconnect"}
    assert all({"sent", "replies", "leads", "credits_used"} <= set(c["stats"]) for c in items)
    assert any(c["channel"] == "linkedin" for c in items)


# ---- RBAC and export ----

def test_mkt_rbac_ceo_full_others_forbidden():
    lid = ok(post(event("lead.created", lead())))["lead_id"]
    # PLT-02: the CEO has full rights, so the view-only check uses the finance role (no marketing access at all)
    assert requests.get(f"{M}/leads", headers=h("ceo")).status_code == 200
    assert requests.post(f"{M}/leads/{lid}/convert", headers=h("finance"), json={}).status_code == 403
    assert requests.post(f"{M}/leads/{lid}/discard", headers=h("finance"), json={}).status_code == 403
    assert requests.post(f"{M}/mock/event", headers=h("finance"), json={"type": "lead.created"}).status_code == 403


def test_mkt_rbac_finance_forbidden():
    for path in ("/leads", "/credits", "/campaigns", "/inbound"):
        assert requests.get(f"{M}{path}", headers=h("finance")).status_code == 403
    assert requests.post(f"{M}/mock/event", headers=h("finance"), json={"type": "lead.created"}).status_code == 403


def test_mkt_rbac_rep_can_simulate_and_discard():
    res = ok(requests.post(f"{M}/mock/event", headers=h("rep.ph"), json={"type": "lead.created"}))
    assert res["queued"] is True
    assert ok(requests.post(f"{M}/leads/{res['lead_id']}/discard", headers=h("rep.ph"), json={}))["status"] == "discarded"


def test_plt12_marketing_leads_export():
    r = requests.get(f"{BASE}/export/marketing_leads", headers=h("salesmgr"), params={"format": "csv"})
    assert r.status_code == 200, r.text
    head = r.content.decode("utf-8-sig").splitlines()[0]
    assert "Source" in head and "Campaign" in head
    assert requests.get(f"{BASE}/export/marketing_leads", headers=h("finance"), params={"format": "csv"}).status_code == 403


def test_qa_p8a_convert_does_not_approve_a_portal_domain():
    """QA P8a: converting a lead used to approve its email domain for the customer portal, on several customers."""
    dom = f"qa-dup-{tag()}.example"
    codes = []
    for i in range(2):
        res = ok(post(event("lead.created", lead(email=f"p{i}.{tag()}@{dom}"))))
        lid = res.get("lead_id") or MONGO.marketing_leads.find_one({"email": {"$regex": dom}}, sort=[("created_at", -1)])["_id"]
        conv = requests.post(f"{M}/leads/{lid}/convert", headers=h("salesmgr"), json={})
        if conv.status_code == 200:
            codes.append(conv.json()["customer"]["code"])
    assert codes
    assert MONGO.customers.count_documents({"code": {"$in": codes}, "portal_domains": {"$exists": True, "$ne": []}}) == 0
    # a later lead from the same company still matches the converted customer through its contact
    again = ok(post(event("lead.created", lead(email=f"p9.{tag()}@{dom}"))))
    assert again["matched"] in codes


def test_qa_p8a_rep_cannot_simulate_credit_events():
    r = requests.post(f"{M}/mock/event", headers=h("rep.ph"), json={"type": "credits.reloaded"})
    assert r.status_code == 403
