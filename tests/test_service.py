"""P6 service, agent A: SVC-01 tickets (create, list, scoping, status workflow with reopen, notes, edits),
SVC-02 AI troubleshooting and false urgency, SVC-03 dispatch ranking, overrides and assign races, SVC-04
notifications, engineers, map and the engineer's own endpoints, SVC-08 SLA fields, AI-03 technical assistant and
CSX-05 Teams technical_query. Each test makes its own customer and machine so it doesn't depend on seed counts."""

import os
import threading
import uuid
from datetime import datetime

import pytest
import requests
from pymongo import MongoClient

from conftest import BASE, headers_for
from p1_helpers import h, ok, uniq
from test_support import conv, last_out, linked_client, say

MONGO = MongoClient(os.environ.get("MONGO_URL", "mongodb://localhost:27017"))[os.environ.get("DB_NAME", "jb_elite")]
TEST_ENG_PREFIX = "svc-eng-"


def svc():
    return h("service")


def ts(v: str) -> datetime:
    return datetime.fromisoformat(v)


def new_customer(company="JBE-PH", lat=14.20, lng=121.10, model="Test handler TH-9100") -> tuple[str, str]:
    """A fresh customer with one machine. Returns (customer_code, serial_no)."""
    code = uniq("CUS")
    ok(requests.post(f"{BASE}/customers", headers=h("admin"), json={
        "code": code, "name": f"Svc Test {code}", "company_id": company, "country": company[-2:], "lat": lat,
        "lng": lng, "currency": "PHP"}))
    serial = f"TH-{uuid.uuid4().int % 9000 + 1000}-{uuid.uuid4().int % 10**7:07d}"
    ok(requests.post(f"{BASE}/customers/{code}/equipment", headers=h("admin"), json={
        "serial_no": serial, "model": model, "install_date": "2024-02-01", "warranty_end": "2026-02-01"}))
    return code, serial


def new_ticket(code, serial=None, priority="normal", subject="Jam alarm on lane 2",
               description="Units dropping at the pick head, vacuum alarm", who="service", **kw) -> dict:
    body = {"customer_code": code, "subject": subject, "description": description, "priority": priority,
            "source": "staff", **kw}
    if serial:
        body["serial_no"] = serial
    return ok(requests.post(f"{BASE}/service/tickets", headers=h(who), json=body))


def status(tid, to, who="service", code=200, note=None):
    r = requests.post(f"{BASE}/service/tickets/{tid}/status", headers=h(who) if isinstance(who, str) else who,
                      json={"status": to, **({"note": note} if note else {})})
    assert r.status_code == code, r.text
    return r.json()


def assign(tid, engineer_id, reason=None, headers=None):
    return requests.post(f"{BASE}/service/tickets/{tid}/assign", headers=headers or svc(),
                         json={"engineer_id": engineer_id, **({"override_reason": reason} if reason else {})})


def audit_for(tid, action):
    return ok(requests.get(f"{BASE}/admin/audit", headers=h("admin"),
                           params={"entity_id": tid, "action": action}))["items"]


@pytest.fixture(scope="module")
def sg_engineers():
    """Two fresh engineers covering JBE-SG (no seeded engineers there), one pinned near the test site and one
    ~200 km away. Leftovers from earlier runs are deactivated so the ranking only has these two."""
    MONGO.users.update_many({"email": {"$regex": f"^{TEST_ENG_PREFIX}"}}, {"$set": {"active": False}})
    engs = []
    for i, (lat, lng) in enumerate(((1.30, 103.80), (2.95, 102.50))):
        email = f"{TEST_ENG_PREFIX}{uuid.uuid4().hex[:8]}@jbelite.demo"
        r = ok(requests.post(f"{BASE}/admin/users", headers=h("admin"), json={
            "email": email, "name": f"SG Engineer {i} {email[8:14]}", "role_ids": ["service_engineer"],
            "company_ids": ["JBE-SG"]}))
        hdr = headers_for(email, r["temporary_password"])
        ok(requests.post(f"{BASE}/service/me/location", headers=hdr, json={"lat": lat, "lng": lng, "accuracy_m": 10}))
        engs.append({"id": r["user"]["id"], "name": r["user"]["name"], "headers": hdr})
    yield engs
    MONGO.users.update_many({"_id": {"$in": [e["id"] for e in engs]}}, {"$set": {"active": False}})


# ---------- SVC-01 tickets ----------

def test_svc01_create_ticket_sets_machine_sla_and_triage():
    code, serial = new_customer()
    t = new_ticket(code, serial, priority="high")
    assert t["number"].startswith("TK-PH-") and t["source"] == "staff" and t["serial_no"] == serial
    assert t["machine"]["serial_no"] == serial and t["machine"]["model"] == "Test handler TH-9100"
    assert t["status"] in ("open", "triaged") and t["reopen_count"] == 0 and t["assigned_to"] is None
    assert t["sla"]["response_due_at"] and t["sla"]["resolution_due_at"]
    assert t["sla_state"]["state"] == "ok" and t["sla_state"]["clock"] == "response"
    assert t["history"] == [] and t["work_orders"] == [] and t["reports"] == []
    assert t["ai"]["likely_causes"] and t["ai"]["steps"]


def test_svc01_create_validates_serial_priority_and_source():
    code, _ = new_customer()
    _, other_serial = new_customer()
    for body, want in (({"serial_no": other_serial}, 400), ({"priority": "panic"}, 400), ({"source": "fax"}, 422)):
        r = requests.post(f"{BASE}/service/tickets", headers=svc(), json={
            "customer_code": code, "subject": "Something broke", "priority": "normal", **body})
        assert r.status_code == want, r.text
    assert requests.post(f"{BASE}/service/tickets", headers=svc(), json={
        "customer_code": "CUS-NOPE", "subject": "Something broke"}).status_code == 404


def test_svc01_portal_source_is_accepted():
    """`source: portal` is the seam the client portal (CSX-05, P8a) will use."""
    code, serial = new_customer()
    t = new_ticket(code, serial, source="portal")
    assert t["source"] == "portal"


def test_svc01_list_filters_and_search():
    code, serial = new_customer()
    t = new_ticket(code, serial, subject=f"Searchable {uniq('S')}")
    by_num = ok(requests.get(f"{BASE}/service/tickets", headers=svc(), params={"q": t["number"]}))
    assert by_num["total"] == 1 and by_num["items"][0]["id"] == t["id"]
    assert "sla_state" in by_num["items"][0] and "events" not in by_num["items"][0]
    by_serial = ok(requests.get(f"{BASE}/service/tickets", headers=svc(), params={"serial_no": serial}))
    assert [i["id"] for i in by_serial["items"]] == [t["id"]]
    assert ok(requests.get(f"{BASE}/service/tickets", headers=svc(), params={"q": serial}))["total"] == 1
    opened = ok(requests.get(f"{BASE}/service/tickets", headers=svc(), params={"customer_code": code, "open": "true"}))
    assert opened["total"] == 1
    status(t["id"], "cancelled")
    assert ok(requests.get(f"{BASE}/service/tickets", headers=svc(),
                           params={"customer_code": code, "open": "true"}))["total"] == 0
    assert ok(requests.get(f"{BASE}/service/tickets", headers=svc(),
                           params={"customer_code": code, "status": "cancelled"}))["total"] == 1
    unassigned = ok(requests.get(f"{BASE}/service/tickets", headers=svc(), params={"assigned_to": "none", "limit": 5}))
    assert all(not i.get("assigned_to") for i in unassigned["items"])


def test_svc01_engineer_sees_only_own_tickets():
    code, serial = new_customer()
    t = new_ticket(code, serial)
    mine = ok(requests.get(f"{BASE}/service/tickets", headers=h("fse.ph"), params={"limit": 500}))
    assert mine["items"] and all(i["assigned_to"]["id"] == "usr_fse_ph" for i in mine["items"])
    assert requests.get(f"{BASE}/service/tickets/{t['id']}", headers=h("fse.ph")).status_code == 404
    assert requests.post(f"{BASE}/service/tickets/{t['id']}/notes", headers=h("fse.ph"),
                         json={"text": "hi"}).status_code == 404
    # TH engineer never sees PH tickets, even assigned ones
    th = ok(requests.get(f"{BASE}/service/tickets", headers=h("fse.th"), params={"limit": 500}))
    assert all(i["company_id"] == "JBE-TH" for i in th["items"])


def test_svc01_status_workflow_reopen_and_first_time_fix():
    code, serial = new_customer()
    t = new_ticket(code, serial)
    status(t["id"], "resolved", code=409)  # open -> resolved is not a transition
    a = assign(t["id"], "usr_fse_ph", reason="Test: only PH engineer")
    assert a.status_code == 200, a.text
    eng = h("fse.ph")
    status(t["id"], "cancelled", who=eng, code=403)  # engineers can't cancel
    d = status(t["id"], "in_progress", who=eng)
    assert d["status"] == "in_progress" and d["started_at"]
    d = status(t["id"], "resolved", who=eng, note="Replaced the vacuum pad")
    assert d["status"] == "resolved" and d["resolved_at"] and d["first_time_fix"] is True
    assert d["notes"][-1]["text"] == "Replaced the vacuum pad"
    d = status(t["id"], "in_progress", note="Failed again next shift")  # reopen
    assert d["reopen_count"] == 1 and d["first_time_fix"] is False and not d.get("resolved_at")
    d = status(t["id"], "resolved", who=eng)
    assert d["first_time_fix"] is False
    d = status(t["id"], "closed")
    assert d["closed_at"] and d["sla_state"]["state"] in ("ok", "breached")
    status(t["id"], "cancelled", code=409)
    assert audit_for(t["id"], "ticket.reopened")
    kinds = [e["type"] for e in d["events"]]
    assert kinds.count("status") >= 4 and "assigned" in kinds


def test_svc01_note_sets_first_response_once():
    code, serial = new_customer()
    t = new_ticket(code, serial)
    assert not t.get("first_response_at")
    d = ok(requests.post(f"{BASE}/service/tickets/{t['id']}/notes", headers=svc(), json={"text": "Called the client"}))
    first = d["first_response_at"]
    assert first and d["notes"][-1]["by"]["id"] == "usr_svcmgr"
    d2 = ok(requests.post(f"{BASE}/service/tickets/{t['id']}/notes", headers=svc(), json={"text": "Second note"}))
    assert d2["first_response_at"] == first and len(d2["notes"]) == 2
    assert d2["sla_state"]["clock"] == "resolution"  # the response clock stopped


def test_svc01_svc08_patch_priority_recomputes_sla_manager_only():
    code, serial = new_customer()
    t = new_ticket(code, serial, priority="normal")
    created = ts(t["created_at"])
    assert (ts(t["sla"]["response_due_at"]) - created).total_seconds() == pytest.approx(8 * 3600, abs=2)
    assert (ts(t["sla"]["resolution_due_at"]) - created).total_seconds() == pytest.approx(72 * 3600, abs=2)
    assert requests.patch(f"{BASE}/service/tickets/{t['id']}", headers=h("fse.ph"),
                          json={"priority": "high"}).status_code in (403, 404)
    d = ok(requests.patch(f"{BASE}/service/tickets/{t['id']}", headers=svc(), json={"priority": "critical"}))
    assert d["priority"] == "critical"
    assert (ts(d["sla"]["response_due_at"]) - created).total_seconds() == pytest.approx(2 * 3600, abs=2)
    assert (ts(d["sla"]["resolution_due_at"]) - created).total_seconds() == pytest.approx(24 * 3600, abs=2)
    assert 0 < d["sla_state"]["minutes_left"] <= 120
    assert requests.patch(f"{BASE}/service/tickets/{t['id']}", headers=svc(),
                          json={"priority": "nope"}).status_code == 400
    log = audit_for(t["id"], "ticket.updated")
    assert log and log[0]["after"]["priority"] == "critical"


def test_svc08_sla_state_lazily_computed_for_old_tickets():
    """Tickets from before P6 (Teams, history) have no stored SLA; detail computes it from created_at."""
    old = MONGO.tickets.find_one({"source": "history", "sla": {"$exists": False}}, {"_id": 1})
    if not old:
        pytest.skip("no pre-P6 ticket without SLA")
    d = ok(requests.get(f"{BASE}/service/tickets/{old['_id']}", headers=svc()))
    assert d["sla"]["resolution_due_at"] and d["sla_state"]["state"] in ("ok", "at_risk", "breached")


# ---------- SVC-02 / AI-03 ----------

def test_svc02_troubleshoot_uses_past_fix_on_same_machine():
    code, serial = new_customer()
    past = new_ticket(code, serial, subject="Vacuum jam at pick head", description="Vacuum alarm, units dropping")
    assign(past["id"], "usr_fse_ph", reason="Test setup")
    status(past["id"], "in_progress")
    status(past["id"], "resolved", note="Replaced SPR-VAC-PAD and re-taught the pick height")
    t = new_ticket(code, serial, subject="Vacuum jam again", description="Vacuum alarm at the pick head")
    assert t["history"][0]["id"] == past["id"]
    ai = ok(requests.post(f"{BASE}/service/tickets/{t['id']}/troubleshoot", headers=svc()))
    assert any("jam" in c.lower() for c in ai["likely_causes"])
    sim = next(s for s in ai["similar"] if s["id"] == past["id"])
    assert "SPR-VAC-PAD" in sim["resolution"]
    assert "SPR-VAC-PAD" in ai["steps"][0]["step"] and ai["steps"][0]["why"]
    assert ai["confidence"] >= 0.8 and ai["outcome"] == "auto"
    assert requests.post(f"{BASE}/service/tickets/{t['id']}/troubleshoot", headers=h("fse.ph")).status_code == 404


def _urgent_history(code, serial, n=3):
    for i in range(n):
        p = new_ticket(code, serial, priority="high", subject=f"Line down {i}", description="Handler stopped")
        assign(p["id"], "usr_fse_ph", reason="Test setup")
        status(p["id"], "in_progress")
        status(p["id"], "resolved", note="Reset the door interlock")


def _review(rid):
    items = ok(requests.get(f"{BASE}/ai/reviews", headers=svc(), params={"mine": "false"}))["items"]
    return next(r for r in items if r["id"] == rid)


def test_svc02_false_urgency_flag_then_approved_downgrade():
    code, serial = new_customer()
    first = new_ticket(code, serial, priority="high", subject="Line down", description="Handler stopped")
    assert not (first.get("ai") or {}).get("false_urgency")  # no history yet
    status(first["id"], "cancelled")
    _urgent_history(code, serial)
    t = new_ticket(code, serial, priority="high", subject="URGENT line down", description="Handler stopped again")
    fu = t["ai"]["false_urgency"]
    assert fu["flag"] is True and fu["status"] == "pending" and fu["review_id"] and "3 of" in fu["reason"]
    assert t["priority"] == "high"  # nothing changes before a person decides
    rv = _review(fu["review_id"])
    assert rv["action"] == "false_urgency" and rv["proposed"]["priority"] == "normal"
    # re-running troubleshooting does not raise a second review
    ok(requests.post(f"{BASE}/service/tickets/{t['id']}/troubleshoot", headers=svc()))
    assert MONGO.ai_reviews.count_documents({"action": "false_urgency", "context.ticket_id": t["id"]}) == 1
    res = ok(requests.post(f"{BASE}/ai/reviews/{fu['review_id']}/resolve", headers=svc(),
                           json={"approve": True, "comment": "Client always says line down"}))
    assert res["result"]["outcome"] == "downgraded"
    d = ok(requests.get(f"{BASE}/service/tickets/{t['id']}", headers=svc()))
    assert d["priority"] == "normal" and d["priority_requested"] == "high"
    assert d["ai"]["false_urgency"]["status"] == "approved"
    created = ts(d["created_at"])
    assert (ts(d["sla"]["resolution_due_at"]) - created).total_seconds() == pytest.approx(72 * 3600, abs=2)
    assert audit_for(t["id"], "ticket.priority_downgraded")


def test_svc02_false_urgency_rejected_keeps_priority():
    code, serial = new_customer()
    _urgent_history(code, serial)
    t = new_ticket(code, serial, priority="normal", subject="Slow cycle time", description="Cycle time up 10%")
    assert not (t.get("ai") or {}).get("false_urgency")
    d = ok(requests.patch(f"{BASE}/service/tickets/{t['id']}", headers=svc(), json={"priority": "critical"}))
    fu = d["ai"]["false_urgency"]
    assert fu["status"] == "pending"
    ok(requests.post(f"{BASE}/ai/reviews/{fu['review_id']}/resolve", headers=svc(),
                     json={"approve": False, "comment": "Really is critical this time"}))
    d = ok(requests.get(f"{BASE}/service/tickets/{t['id']}", headers=svc()))
    assert d["priority"] == "critical" and d["ai"]["false_urgency"]["status"] == "rejected"


def test_ai03_assist_answers_with_knowledge_and_past_fixes():
    code, serial = new_customer(model="Test handler TH-5800")
    r = ok(requests.post(f"{BASE}/service/ai/assist", headers=h("fse.ph"), json={
        "question": "Thermal chuck overshoots the temperature set point, how do I calibrate it?", "serial_no": serial}))
    assert "Thermal chuck" in r["answer"] and r["steps"] and r["model"] == "Test handler TH-5800"
    assert any(s["type"] == "knowledge" for s in r["sources"])
    assert all(set(s) >= {"step", "why"} for s in r["steps"])
    assert requests.post(f"{BASE}/service/ai/assist", headers=svc(), json={
        "question": "How?", "serial_no": "NOPE-0000-0000000"}).status_code == 404
    th_serial = MONGO.installed_equipment.find_one({"company_id": "JBE-TH"})["serial_no"]
    assert requests.post(f"{BASE}/service/ai/assist", headers=h("fse.ph"), json={
        "question": "How do I fix this?", "serial_no": th_serial}).status_code == 404  # outside the user's companies


# ---------- SVC-03 dispatch ----------

def test_svc03_dispatch_ranks_by_skill_distance_and_load(sg_engineers):
    code, serial = new_customer(company="JBE-SG", lat=1.31, lng=103.81)
    t = new_ticket(code, serial)
    d = ok(requests.get(f"{BASE}/service/tickets/{t['id']}/dispatch", headers=svc()))
    assert d["required_skill"] == "Test handler calibration" and d["model"] == "Test handler TH-9100"
    ids = [c["user_id"] for c in d["candidates"]]
    assert ids[:2] == [sg_engineers[0]["id"], sg_engineers[1]["id"]]
    near, far = d["candidates"][0], d["candidates"][1]
    assert near["distance_km"] < 5 < far["distance_km"] and near["score"] > far["score"]
    assert near["available"] and set(near) >= {"skill_level", "certifications", "open_jobs", "on_leave", "reasons"}
    assert any("km from the site" in r for r in near["reasons"])
    assert requests.get(f"{BASE}/service/tickets/{t['id']}/dispatch", headers=h("fse.ph")).status_code == 403
    status(t["id"], "cancelled")


def test_svc03_override_requires_reason_and_is_audited(sg_engineers):
    code, serial = new_customer(company="JBE-SG", lat=1.31, lng=103.81)
    t = new_ticket(code, serial)
    far = sg_engineers[1]["id"]
    r = assign(t["id"], far)
    assert r.status_code == 400 and "reason" in r.json()["detail"]
    assert assign(t["id"], "usr_fse_ph", reason="x").status_code == 400  # doesn't cover JBE-SG
    assert assign(t["id"], far, headers=h("fse.ph")).status_code == 403
    d = assign(t["id"], far, reason="Near engineer is on a training course")
    assert d.status_code == 200, d.text
    d = d.json()
    assert d["status"] == "assigned" and d["assigned_to"]["id"] == far and d["first_response_at"]
    assert d["dispatch"]["override_reason"] == "Near engineer is on a training course"
    assert d["dispatch"]["top_candidate"]["id"] == sg_engineers[0]["id"]
    log = audit_for(t["id"], "ticket.dispatch_override")
    assert log and log[0]["reason"] == "Near engineer is on a training course"
    # reassigning to the recommended engineer needs no reason
    d2 = assign(t["id"], sg_engineers[0]["id"])
    assert d2.status_code == 200 and d2.json()["assigned_to"]["id"] == sg_engineers[0]["id"]
    assert assign(t["id"], sg_engineers[0]["id"]).status_code == 400  # already assigned
    status(t["id"], "cancelled")


def test_svc03_concurrent_assigns_only_one_wins(sg_engineers):
    code, serial = new_customer(company="JBE-SG", lat=1.31, lng=103.81)
    t = new_ticket(code, serial)
    results = []
    barrier = threading.Barrier(2)

    def go(eid, reason):
        barrier.wait()
        results.append(assign(t["id"], eid, reason).status_code)

    threads = [threading.Thread(target=go, args=(sg_engineers[0]["id"], None)) for _ in range(2)]
    [th.start() for th in threads]
    [th.join() for th in threads]
    # the loser either lost the conditional update (409) or saw the finished assignment (400 already assigned)
    assert sorted(results)[0] == 200 and sorted(results)[1] in (400, 409), results
    d = ok(requests.get(f"{BASE}/service/tickets/{t['id']}", headers=svc()))
    assert len([e for e in d["events"] if e["type"] == "assigned"]) == 1
    status(t["id"], "cancelled")


# ---------- SVC-04 notifications, engineers, map, me ----------

def test_svc04_assign_notifies_engineer_urgent_for_high(sg_engineers):
    code, serial = new_customer(company="JBE-SG", lat=1.31, lng=103.81)
    t = new_ticket(code, serial, priority="high", subject="Line down", description="Handler stopped")
    ok(assign(t["id"], sg_engineers[0]["id"]))
    notes = ok(requests.get(f"{BASE}/notifications", headers=sg_engineers[0]["headers"]))["items"]
    n = next(x for x in notes if x.get("entity_id") == t["id"])
    assert n["tier"] == "urgent" and n["link"] == f"/service/tickets/{t['id']}"
    # the engineer now sees it in their jobs and can work it
    jobs = ok(requests.get(f"{BASE}/service/me/jobs", headers=sg_engineers[0]["headers"]))
    assert any(j["id"] == t["id"] for j in jobs["tickets"]) and "work_orders" in jobs
    assert ok(requests.get(f"{BASE}/service/tickets/{t['id']}", headers=sg_engineers[0]["headers"]))["id"] == t["id"]
    status(t["id"], "cancelled")


def test_svc04_engineers_and_map_for_managers():
    rows = ok(requests.get(f"{BASE}/service/engineers", headers=svc()))
    ph = next(r for r in rows if r["user_id"] == "usr_fse_ph")
    assert ph["status"] in ("available", "on_job", "on_leave", "absent") and isinstance(ph["open_jobs"], int)
    assert any(s["skill"] == "Test handler calibration" for s in ph["skills"])
    only_th = ok(requests.get(f"{BASE}/service/engineers", headers=svc(), params={"company_id": "JBE-TH"}))
    assert {r["user_id"] for r in only_th} >= {"usr_fse_th"} and "usr_fse_ph" not in {r["user_id"] for r in only_th}
    m = ok(requests.get(f"{BASE}/service/map", headers=svc(), params={"company_id": "JBE-PH"}))
    assert set(m) == {"engineers", "tickets", "heat"}
    assert m["tickets"] and all({"lat", "lng", "priority", "status", "number"} <= set(x) for x in m["tickets"])
    assert m["heat"] and all(len(x) == 3 and 0 < x[2] <= 1 for x in m["heat"])
    # an engineer only sees themself
    mine = ok(requests.get(f"{BASE}/service/engineers", headers=h("fse.ph")))
    assert [r["user_id"] for r in mine] == ["usr_fse_ph"]


def test_svc04_engineer_location_ping_and_my_jobs():
    p = ok(requests.post(f"{BASE}/service/me/location", headers=h("fse.ph"),
                         json={"lat": 14.21, "lng": 121.11, "accuracy_m": 12}))
    assert p["user_id"] == "usr_fse_ph"
    rows = ok(requests.get(f"{BASE}/service/engineers", headers=svc(), params={"company_id": "JBE-PH"}))
    pos = next(r for r in rows if r["user_id"] == "usr_fse_ph")["position"]
    assert pos["lat"] == 14.21 and pos["lng"] == 121.11
    m = ok(requests.get(f"{BASE}/service/map", headers=svc(), params={"company_id": "JBE-PH"}))
    assert any(e["user_id"] == "usr_fse_ph" for e in m["engineers"])
    jobs = ok(requests.get(f"{BASE}/service/me/jobs", headers=h("fse.ph")))
    assert all(j["assigned_to"]["id"] == "usr_fse_ph" and j["status"] not in ("resolved", "closed", "cancelled")
               for j in jobs["tickets"])
    assert all(w["engineer"]["id"] == "usr_fse_ph" for w in jobs["work_orders"])
    assert requests.post(f"{BASE}/service/me/location", headers=h("fse.ph"),
                         json={"lat": 200, "lng": 0}).status_code == 422


def test_svc01_service_scoped_customer_lookups():
    code, serial = new_customer()
    found = ok(requests.get(f"{BASE}/service/customers", headers=h("fse.ph"), params={"q": code}))
    assert found == [{"code": code, "name": f"Svc Test {code}", "company_id": "JBE-PH"}]
    machines = ok(requests.get(f"{BASE}/service/customers/{code}/machines", headers=h("fse.ph")))
    assert machines[0]["serial_no"] == serial and machines[0]["model"] and "warranty_end" in machines[0]
    th = ok(requests.get(f"{BASE}/service/customers", headers=h("fse.ph"), params={"q": "CUS-0007"}))
    assert th == []
    assert requests.get(f"{BASE}/service/customers/CUS-0007/machines", headers=h("fse.ph")).status_code == 404


# ---------- CSX-05 Teams technical query ----------

def _teams_client(model="Test handler TH-9100"):
    code, serial = new_customer(model=model)
    con = ok(requests.post(f"{BASE}/customers/{code}/contacts", headers=h("admin"), json={
        "name": "Tech Client", "email": f"{uuid.uuid4().hex[:8]}@client.test"}))
    sender, chat, _ = linked_client((code, con, None))
    return code, serial, sender, chat


def test_csx05_technical_query_answers_from_own_machine():
    code, serial, sender, chat = _teams_client()
    r = say(sender, f"How do I clear a vacuum jam on {serial}?", chat_id=chat)
    assert r["result"]["tool"] == "technical_query" and r["result"]["outcome"] == "done", r
    res = r["result"]["result"]
    assert res["verified"] is True and res["data"]["serial_no"] == serial
    reply = last_out(conv(r["conversation_id"]))
    assert "jam" in reply.lower() and "open a ticket" in reply
    # only this client's tickets are ever used as sources
    for s in res["data"]["sources"]:
        if s["type"] == "ticket":
            assert MONGO.tickets.find_one({"_id": s["id"]})["customer_code"] == code
    assert MONGO.tickets.count_documents({"customer_code": code}) == 0  # answering opens no ticket


def test_csx05_technical_query_rejects_another_clients_machine():
    _, _, sender, chat = _teams_client()
    other = MONGO.installed_equipment.find_one({"customer_code": "CUS-0001", "serial_no": {"$regex": "^TH-"}})["serial_no"]
    r = say(sender, f"How do I calibrate the vision camera on {other}?", chat_id=chat)
    assert r["result"]["tool"] == "technical_query"
    assert "couldn't find machine" in last_out(conv(r["conversation_id"]))


def test_csx05_teams_ticket_gets_sla_and_ai_triage():
    code, _, sender, chat = _teams_client()
    r = say(sender, "Our handler is not working, vacuum jam alarm on lane 2", chat_id=chat)
    assert r["result"]["tool"] == "create_ticket"
    r2 = say(sender, "yes", chat_id=chat)
    tid = r2["result"]["result"]["data"]["ticket_id"]
    d = ok(requests.get(f"{BASE}/service/tickets/{tid}", headers=svc()))
    assert d["source"] == "teams" and d["sla"]["response_due_at"] and d["ai"]["likely_causes"]


# ---------- QA fixes (P6 round 6) ----------

def test_svc01_patch_empty_serial_clears_the_machine():
    code, serial = new_customer()
    t = new_ticket(code, serial)
    r = requests.patch(f"{BASE}/service/tickets/{t['id']}", headers=svc(), json={"serial_no": ""})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["serial_no"] is None and not MONGO.tickets.find_one({"_id": t["id"]})["machine"]
    # and back again
    d = ok(requests.patch(f"{BASE}/service/tickets/{t['id']}", headers=svc(), json={"serial_no": serial}))
    assert d["serial_no"] == serial
    status(t["id"], "cancelled")


def test_svc01_ai03_whitespace_only_text_is_rejected_with_a_plain_message():
    code, serial = new_customer()
    r = requests.post(f"{BASE}/service/tickets", headers=svc(), json={
        "customer_code": code, "subject": "     ", "description": "x", "priority": "normal", "source": "staff"})
    assert r.status_code == 422 and r.json()["detail"][0]["msg"] == "Subject is required"
    r = requests.post(f"{BASE}/service/tickets", headers=svc(), json={
        "customer_code": code, "subject": "  ab  ", "priority": "normal", "source": "staff"})
    assert r.status_code == 422 and r.json()["detail"][0]["msg"] == "Subject needs at least 3 characters"
    t = new_ticket(code, serial, subject="  Jam on lane 3  ", description="   ")
    assert t["subject"] == "Jam on lane 3" and t["description"] == ""
    r = requests.patch(f"{BASE}/service/tickets/{t['id']}", headers=svc(), json={"subject": "   "})
    assert r.status_code == 422 and "Value error" not in r.text
    r = requests.post(f"{BASE}/service/tickets/{t['id']}/notes", headers=svc(), json={"text": "   "})
    assert r.status_code == 422 and r.json()["detail"][0]["msg"] == "Note is required"
    r = requests.post(f"{BASE}/service/ai/assist", headers=h("fse.ph"), json={"question": "    "})
    assert r.status_code == 422 and r.json()["detail"][0]["msg"] == "Question is required"
    status(t["id"], "cancelled")


def test_svc03_override_reason_is_stripped_and_needs_five_characters(sg_engineers):
    code, serial = new_customer(company="JBE-SG", lat=1.31, lng=103.81)
    t = new_ticket(code, serial)
    far = sg_engineers[1]["id"]
    r = assign(t["id"], far, reason="      ")
    assert r.status_code == 400 and "give a reason" in r.json()["detail"]
    r = assign(t["id"], far, reason="  ab  ")
    assert r.status_code == 400 and "at least 5 characters" in r.json()["detail"]
    d = ok(assign(t["id"], far, reason="  Customer asked  "))
    assert d["dispatch"]["override_reason"] == "Customer asked"
    status(t["id"], "cancelled")
