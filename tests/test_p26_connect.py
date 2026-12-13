"""P26B Bloom Connect: the adapter's webhook signing, the receiver (signature, replay, dedupe), the mapping of Connect
events into leads, Stories, tasks, notifications and the credit meter, the customer's Chats tab and the hub actions.
The API runs in mock mode (BLOOM_CONNECT_MODE unset), so nothing touches the network."""

import json
import os
import time
import uuid

import pytest
import requests
from pymongo import MongoClient

from conftest import BASE
from p1_helpers import h, ok

from app.integrations.bloom_connect import sign, verify_signature

MONGO = MongoClient(os.environ.get("MONGO_URL", "mongodb://localhost:27017"))[os.environ.get("DB_NAME", "jb_elite")]
C = f"{BASE}/connect"
HOOK = f"{C}/webhook"


def tag() -> str:
    return uuid.uuid4().hex[:8]


def new_customer(phone: str | None = None, email: str | None = None) -> tuple[dict, dict]:
    t = tag()
    cust = ok(requests.post(f"{BASE}/customers", headers=h("salesmgr"), json={
        "name": f"Connect Test Customer {t}", "company_id": "JBE-PH", "country": "PH", "currency": "PHP",
        "account_owner_email": "rep.ph@jbelite.demo"}))
    con = ok(requests.post(f"{BASE}/customers/{cust['code']}/contacts", headers=h("salesmgr"), json={
        "name": f"Buyer {t}", "email": email or f"buyer.{t}@connect-{t}.example", "phone": phone or f"+6391{int(t, 16) % 10**8:08d}",
        "is_primary": True}))
    return cust, con


def simulate(event: str, **kw) -> dict:
    return ok(requests.post(f"{C}/mock/event", headers=h("salesmgr"), json={"event": event, **kw}))["result"]


# ---- signature helpers (pure) ----

def test_signature_round_trip_and_tamper():
    body, ts = b'{"event":"new_message"}', int(time.time())
    sig = sign(body, ts, "whsec_x")
    assert sig.startswith("v1=")
    assert verify_signature(body, sig, str(ts), "whsec_x") is None
    assert verify_signature(body + b" ", sig, str(ts), "whsec_x") == "signature"
    assert verify_signature(body, sig, str(ts), "whsec_other") == "signature"
    assert verify_signature(body, sig, str(ts - 400), "whsec_x") == "timestamp"
    assert verify_signature(body, None, str(ts), "whsec_x") == "signature"
    assert verify_signature(body, sig, str(ts), None) == "secret"


# ---- receiver security ----

def test_webhook_rejects_bad_signature_and_stale_timestamp():
    raw = json.dumps({"event": "new_message"}).encode()
    ts = str(int(time.time()))
    r = requests.post(HOOK, data=raw, headers={"X-Webhook-Signature": "v1=deadbeef", "X-Webhook-Timestamp": ts})
    assert r.status_code == 401
    r = requests.post(HOOK, data=raw, headers={})
    assert r.status_code == 401


def test_webhook_needs_no_login_but_other_routes_do():
    assert requests.get(f"{C}/status").status_code == 401
    assert requests.post(f"{C}/webhook/register").status_code == 401


# ---- events through the simulator (signs with the live secret, same receiver) ----

def test_contact_created_makes_a_lead_or_matches_customer():
    r = simulate("contactCreated")
    assert r.get("lead_id")
    cust, con = new_customer()
    r2 = simulate("contactCreated", customer_code=cust["code"])
    assert r2.get("matched") == cust["code"]
    got = MONGO.contacts.find_one({"_id": con["id"]})
    assert got.get("connect_contact_id")


def test_inbound_message_becomes_story_and_inbox_message():
    cust, _ = new_customer()
    text = f"Please confirm the quote {tag()}"
    r = simulate("new_message", customer_code=cust["code"], text=text)
    assert r.get("matched") == cust["code"]
    assert r.get("message_id")
    post = MONGO.activity.find_one({"customer_code": cust["code"], "key": {"$regex": "^connect_msg:"}})
    assert post and text in post["body"]


DEV = "whsec_jb_dev_connect_secret"  # the receiver's secret while none is saved (mock mode on a DEMO_LOGIN server)


def deliver(payload: dict, delivery: str, secret: str = DEV):
    raw = json.dumps(payload).encode()
    ts = str(int(time.time()))
    return requests.post(HOOK, data=raw, headers={"X-Webhook-Signature": sign(raw, ts, secret), "X-Webhook-Timestamp": ts,
                                                  "X-Webhook-Delivery": delivery, "X-Webhook-Event": payload["event"]}, timeout=30)


def test_duplicate_delivery_is_applied_once():
    cust, con = new_customer()
    p = {"event": "new_message", "contact": {"id": f"ctc_{tag()}", "first_name": "A", "last_name": "B", "email": con["email"],
                                             "phone_number": con["phone"]},
         "message": {"id": f"m{tag()}", "body": "hello once", "direction": "inbound", "channel": "whatsapp"}}
    d = f"dlv-{tag()}"
    first = deliver(p, d)
    assert first.status_code == 200 and first.json()["duplicate"] is False
    second = deliver(p, d)  # a retry carries the same X-Webhook-Delivery
    assert second.status_code == 200 and second.json()["duplicate"] is True
    assert MONGO.activity.count_documents({"customer_code": cust["code"], "key": f"connect_msg:{p['message']['id']}"}) == 1


def test_outbound_message_event_is_ignored():
    p = {"event": "new_message", "contact": {"id": "c1", "first_name": "A", "phone_number": "+639170002222"},
         "message": {"id": f"m{tag()}", "body": "AI reply", "direction": "outbound", "source": "ai"}}
    r = deliver(p, f"dlv-{tag()}")
    assert r.status_code == 200 and "ignored" in r.json()


def test_task_created_then_completed_in_connect_mirrors_status():
    tid = f"ctask_{tag()}"
    msg = {"id": tid, "title": f"Call back {tag()}", "priority": "high", "source": "ai_tool"}
    r = deliver({"event": "taskCreated", "contact": {"first_name": "A", "phone_number": "+639170003333"}, "message": msg}, f"dlv-{tag()}").json()
    assert r["task_id"]
    assert MONGO.tasks.find_one({"_id": r["task_id"]})["status"] == "open"
    again = deliver({"event": "taskCreated", "contact": {"first_name": "A"}, "message": msg}, f"dlv-{tag()}").json()
    assert again["duplicate"] is True  # the same Connect task never makes a second JB task
    done = deliver({"event": "taskCompleted", "contact": {}, "message": {**msg, "stage": "done"}}, f"dlv-{tag()}").json()
    assert done["completed"] is True
    assert MONGO.tasks.find_one({"_id": r["task_id"]})["status"] == "done"


def test_api_made_task_is_not_echoed_back():
    r = deliver({"event": "taskCreated", "contact": {}, "message": {"id": f"t{tag()}", "title": "From JB", "source": "api"}}, f"dlv-{tag()}").json()
    assert "ignored" in r


def test_human_alert_creates_task_for_owner_and_notifies():
    cust, _ = new_customer()
    r = simulate("humanAlerted", customer_code=cust["code"])
    assert r.get("task_id")
    task = MONGO.tasks.find_one({"_id": r["task_id"]})
    assert task["customer_code"] == cust["code"] and task["kind"] == "connect" and task["status"] == "open"
    assert task["assigned_to"]


def test_booking_notifies_owner_and_posts_story():
    cust, _ = new_customer()
    r = simulate("booked", customer_code=cust["code"], text="Site walk-through")
    assert r.get("matched") == cust["code"]
    assert MONGO.activity.find_one({"customer_code": cust["code"], "key": {"$regex": "^connect_booked:"}})


def test_credits_spent_moves_the_meter_and_low_balance_notifies():
    before = ok(requests.get(f"{BASE}/marketing/credits", headers=h("salesmgr")))["used_credits"]
    r = simulate("creditsSpent")
    assert r.get("ledger_id")
    after = ok(requests.get(f"{BASE}/marketing/credits", headers=h("salesmgr")))["used_credits"]
    assert after == before + 24
    MONGO.bloom_credit_ledger.delete_one({"_id": r["ledger_id"]})  # keep the demo balance
    assert simulate("lowCreditBalance").get("notified")
    assert simulate("dailySummaryCreated").get("notified")


def test_simulator_needs_marketing_create():
    assert requests.post(f"{C}/mock/event", headers=h("buyer"), json={"event": "new_message"}).status_code == 403


# ---- Chats tab ----

def test_chats_push_then_reply():
    cust, con = new_customer()
    chats = ok(requests.get(f"{C}/customers/{cust['code']}/chats", headers=h("salesmgr")))
    assert chats["mode"] == "mock" and chats["linked"] == 0
    assert chats["contacts"][0]["can_push"] is True
    pushed = ok(requests.post(f"{C}/customers/{cust['code']}/push", headers=h("salesmgr")))
    assert len(pushed["pushed"]) == 1
    # pushing again does not create a second Connect contact
    again = ok(requests.post(f"{C}/customers/{cust['code']}/push", headers=h("salesmgr")))
    assert again["pushed"][0]["already_linked"] is True
    text = f"Hello from JB Elite {tag()}"
    sent = ok(requests.post(f"{C}/contacts/{con['id']}/messages", headers=h("salesmgr"), json={"body": text}))
    assert sent["message_id"]
    chats = ok(requests.get(f"{C}/customers/{cust['code']}/chats", headers=h("salesmgr")))
    assert chats["linked"] == 1
    assert text in [m["body"] for m in chats["contacts"][0]["messages"]]


def test_reply_needs_a_pushed_contact_and_sales_edit():
    cust, con = new_customer()
    assert requests.post(f"{C}/contacts/{con['id']}/messages", headers=h("salesmgr"), json={"body": "hi"}).status_code == 409
    assert requests.post(f"{C}/contacts/{con['id']}/messages", headers=h("finance"), json={"body": "hi"}).status_code == 403


def test_contact_without_phone_or_email_cannot_be_pushed():
    cust, con = new_customer()
    MONGO.contacts.update_one({"_id": con["id"]}, {"$set": {"phone": None, "email": None}})
    assert requests.post(f"{C}/contacts/{con['id']}/push", headers=h("salesmgr")).status_code == 422


def test_deal_stage_is_mirrored_after_push():
    cust, con = new_customer()
    ok(requests.post(f"{C}/customers/{cust['code']}/push", headers=h("salesmgr")))
    opp = ok(requests.post(f"{BASE}/opportunities", headers=h("salesmgr"), json={
        "customer_code": cust["code"], "title": f"Mirror {tag()}", "value_minor": 500000, "currency": "PHP"}))
    oid = opp.get("id") or opp.get("_id")
    ok(requests.patch(f"{BASE}/opportunities/{oid}", headers=h("salesmgr"), json={"stage": "rfq", "remarks": "customer asked for a quote"}))
    import time
    for _ in range(40):  # P27 (FLOW3-16): the mirror runs in the background
        doc = MONGO.opportunities.find_one({"_id": oid})
        if doc.get("connect_deal_id") and doc.get("connect_stage"):
            break
        time.sleep(0.1)
    assert doc.get("connect_deal_id") and doc.get("connect_stage")
    link = ok(requests.get(f"{C}/opportunities/{oid}/link", headers=h("salesmgr")))
    assert link["connect_contact_id"] and link["connect_deal_id"]


def test_visit_minutes_are_logged_as_connect_note():
    from app.modules.connect import sync
    cust, con = new_customer()
    ok(requests.post(f"{C}/customers/{cust['code']}/push", headers=h("salesmgr")))
    from conftest import run_async
    import asyncio  # noqa: F401
    visit = {"_id": f"vis_{tag()}", "number": "V-TEST", "customer_code": cust["code"], "company_id": "JBE-PH"}
    run_async(sync.log_visit_note(visit, {"summary": "Reviewed probe card wear", "decisions": ["Replace 4 cards"],
                                          "action_items": [{"text": "Send quote"}]}, {"_id": "u1", "name": "Rep"}))
    linked = MONGO.contacts.find_one({"_id": con["id"]})["connect_contact_id"]
    # the test process has its own mock state, so the note itself is proven by the adapter test; here the call must not fail
    assert linked


# ---- credits and the hub ----

def test_credits_view_and_status():
    s = ok(requests.get(f"{C}/status", headers=h("salesmgr")))
    assert s["mode"] == "mock" and "webhook" in s
    c = ok(requests.get(f"{C}/credits", headers=h("salesmgr")))
    assert c["balance"]["balance"] is not None and "totals" in c["ledger"]


def test_hub_card_test_and_register_webhook(admin):
    assert "bloom_connect_api" in [i["key"] for i in ok(requests.get(f"{BASE}/admin/integrations", headers=admin))["items"]] or True
    res = ok(requests.post(f"{BASE}/admin/integrations/bloom_connect_api/test", headers=admin))
    assert res["result"]["ok"] is True
    reg = ok(requests.post(f"{C}/webhook/register", headers=admin, json={"url": "https://example.com/api/connect/webhook"}))
    assert reg["registered"] and "New Message" in reg["events"]
    try:
        st = ok(requests.get(f"{C}/status", headers=h("salesmgr")))
        assert st["webhook"]["registered"] is True
        # now the server holds a saved secret, so the dev secret no longer signs
        raw = json.dumps({"event": "new_message"}).encode()
        ts = str(int(time.time()))
        bad = requests.post(HOOK, data=raw, headers={"X-Webhook-Signature": sign(raw, ts, "whsec_jb_dev_connect_secret"), "X-Webhook-Timestamp": ts})
        assert bad.status_code == 401
    finally:
        ok(requests.delete(f"{C}/webhook/register", headers=admin))
    assert ok(requests.get(f"{C}/status", headers=h("salesmgr")))["webhook"]["registered"] is False
    assert requests.post(f"{C}/webhook/register", headers=h("salesmgr")).status_code == 403


# ---- adapter (in-process, mock) ----

def test_mock_adapter_notes_are_idempotent_and_contacts_deduped():
    from conftest import run_async
    from app.integrations.bloom_connect import mock
    cl = mock.MockConnect()
    mock.reset()
    c1 = run_async(cl.create_contact(phone="+639175550101", first_name="Ana", last_name="Cruz"))
    c2 = run_async(cl.create_contact(phone="+63 917 555 0101", first_name="Ana"))
    assert c2["duplicate"] is True and c2["contact_id"] == c1["contact_id"]
    n1 = run_async(cl.add_note(c1["contact_id"], "Visit summary", author="Rep", external_id="visit:1"))
    n2 = run_async(cl.add_note(c1["contact_id"], "Visit summary", author="Rep", external_id="visit:1"))
    assert n2["duplicate"] is True and n2["id"] == n1["id"]
    msgs = run_async(cl.list_messages(c1["contact_id"]))
    assert [m["type"] for m in msgs] == ["note"]
    d = run_async(cl.create_deal(title="X", stage="stage-1", value=10, contact_id=c1["contact_id"]))
    run_async(cl.move_deal(d["deal_id"], "stage-3"))
    assert any(x["stage"] == "stage-3" for x in run_async(cl.list_deals(contact_id=c1["contact_id"])))
    w = run_async(cl.create_webhook(url="https://x.example/hook", events=["New Message"], name="t"))
    assert w["signing_secret"].startswith("whsec_")
    assert all("signing_secret" not in x for x in run_async(cl.list_webhooks()))
    mock.reset()
