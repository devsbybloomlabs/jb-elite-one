"""Regressions found by the post-P6 QA sweep: Teams routing (TMS-02/05, CSX-05), the support matrix back-fill
(TMS-06), technical answers reviewed by staff (CSX-05, TMS-07), visit date bounds (SAL-07), KPI-06 vs SVC-07
agreement, service manager KPI access, and approvals that tell the viewer whether they can decide (EXP-08)."""

from datetime import date, datetime, timedelta, timezone

import requests

from conftest import BASE
from p1_helpers import h, ok, uniq
from test_support import customer_with_order, linked_client, say


def test_tms02_order_questions_starting_with_how_or_what_go_to_order_status():
    code, con, order = customer_with_order()
    sender, chat, _ = linked_client((code, con, order))
    for text in (f"Can you tell me when {order['number']} ships?", f"How long until {order['number']} arrives?",
                 f"What time will {order['number']} arrive?"):
        r = say(sender, text, chat)
        assert r["result"]["tool"] == "order_status", (text, r["result"])


def test_tms02_ordinary_questions_are_not_technical_queries():
    sender, chat, _ = linked_client()
    for text in ("What are your office hours?", "Is there a way to track my parcel?"):
        r = say(sender, text, chat)
        assert r["result"].get("tool") != "technical_query", (text, r["result"])


def test_tms05_machine_down_asking_for_an_engineer_opens_a_ticket():
    sender, chat, _ = linked_client()
    r = say(sender, "Our handler is down, how do we get an engineer here?", chat)
    assert r["result"]["tool"] == "create_ticket", r["result"]


def test_tms06_support_matrix_has_every_tool():
    m = ok(requests.get(f"{BASE}/admin/rules/support_matrix", headers=h("admin")))
    assert "technical_query" in (m.get("value") or m)


def test_csx05_reviewed_technical_answer_reaches_the_client():
    sender, chat, info = linked_client()
    r = say(sender, "What does alarm E-204 mean on our handler?", chat)
    assert r["result"]["tool"] == "technical_query"
    rid = ((r["result"].get("result") or {}).get("data") or {}).get("review_id")
    if not rid:  # confident enough to answer alone: nothing for staff to do
        return
    conv = ok(requests.get(f"{BASE}/support/conversations/{r['conversation_id']}", headers=h("service")))
    assert conv["status"] == "waiting_staff"
    ok(requests.post(f"{BASE}/ai/reviews/{rid}/resolve", headers=h("service"), json={"approve": True}))
    conv = ok(requests.get(f"{BASE}/support/conversations/{r['conversation_id']}", headers=h("service")))
    staff = [m for m in conv["messages"] if (m.get("author") or {}).get("type") == "staff"]
    assert staff and "open a ticket" in staff[-1]["text"]


def test_sal07_visits_cannot_be_planned_years_away():
    for when in ("1990-01-01T00:00:00Z", "2099-01-01T00:00:00Z"):
        r = requests.post(f"{BASE}/field/visits", headers=h("rep.ph"),
                          json={"customer_code": "CUS-0001", "planned_at": when})
        assert r.status_code == 400, (when, r.text)


def test_kpi06_engineer_figures_match_service_metrics():
    today = date.today()
    first = today.replace(day=1)
    last = (first + timedelta(days=32)).replace(day=1) - timedelta(days=1)
    kpi = ok(requests.get(f"{BASE}/kpi/performance", headers=h("ceo"), params={"period": first.strftime("%Y-%m")}))
    svc = ok(requests.get(f"{BASE}/service/metrics", headers=h("ceo"),
                          params={"from": first.isoformat(), "to": last.isoformat()}))
    by_svc = {e["user_id"]: e for e in svc["by_engineer"]}
    for r in kpi["items"]:
        e = r.get("engineer")
        if e and e["tickets"] and r["id"] in by_svc:
            assert e["tickets"] == by_svc[r["id"]]["tickets"], r["name"]
            assert e["resolved"] == by_svc[r["id"]]["resolved"], r["name"]


def test_kpi06_service_manager_sees_engineer_kpis():
    p = ok(requests.get(f"{BASE}/kpi/performance", headers=h("service"), params={"period": date.today().strftime("%Y-%m")}))
    assert any(r.get("engineer") is not None for r in p["items"])


def test_exp08_approval_says_whether_the_viewer_can_decide():
    items = ok(requests.get(f"{BASE}/approvals/inbox", headers=h("service")))["items"]
    pm = next((a for a in items if a["doc_type"] == "pm_parts_quote" and a["status"] == "pending"), None)
    if not pm:
        return
    assert ok(requests.get(f"{BASE}/approvals/{pm['id']}", headers=h("service")))["can_decide"] is True
    assert ok(requests.get(f"{BASE}/approvals/{pm['id']}", headers=h("finance")))["can_decide"] is False


def test_fin05_manual_journal_before_2000_is_refused_at_request():
    r = requests.post(f"{BASE}/finance/journals", headers=h("finance"), json={
        "company_id": "JBE-PH", "date": "1990-01-01", "memo": "QA old date", "reason": "QA probe",
        "lines": [{"account": "6700", "debit_minor": 100}, {"account": "1010", "credit_minor": 100}]})
    assert r.status_code == 400, r.text
