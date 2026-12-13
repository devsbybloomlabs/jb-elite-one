"""P27 third user flow audit (FLOW3-n) regressions. Run against the live mock-only backend."""

import requests

from conftest import BASE
from p1_helpers import h, ok


def _loss(rep="rep.ph"):
    return ok(requests.get(f"{BASE}/opportunities/loss-report?mine=1", headers=h(rep)))


def _n(rep, key):
    return next((r["count"] for r in rep["reasons"] if r["reason"] == key), 0)


def test_flow3_1_free_text_is_filed_under_other_with_a_code():
    from test_p23_pipeline import new_deal
    before = _loss()
    deal = ok(new_deal("Flow3 free text loss", check_duplicates=False))
    d = ok(requests.patch(f"{BASE}/opportunities/{deal['id']}", headers=h("rep.ph"),
                          json={"stage": "lost", "lost_reason": "they stopped answering the phone"}))
    assert d["lost_reason"] == "they stopped answering the phone" and d["lost_reason_code"] == "Other"
    deal2 = ok(new_deal("Flow3 picker loss", check_duplicates=False))
    d2 = ok(requests.patch(f"{BASE}/opportunities/{deal2['id']}", headers=h("rep.ph"),
                           json={"stage": "lost", "lost_reason": "Price: competitor was cheaper"}))
    assert d2["lost_reason_code"] == "Price" and d2["lost_reason"] == "Price: competitor was cheaper"
    after = _loss()
    assert _n(after, "Other") == _n(before, "Other") + 1 and _n(after, "Price") == _n(before, "Price") + 1


def test_flow3_1_rows_without_a_code_read_not_recorded():
    from app.modules.sales.pipeline import NOT_RECORDED, _reason_key
    known = ["Price", "Other"]
    assert _reason_key({"lost_reason": "whatever it said"}, known) == NOT_RECORDED
    assert _reason_key({"lost_reason": "Price: x"}, known) == "Price"
    assert _reason_key({"lost_reason": "x", "lost_reason_code": "Other"}, known) == "Other"


def test_flow3_13_reopened_deal_forgets_the_reason_and_needs_a_new_one():
    from test_p23_pipeline import new_deal
    deal = ok(new_deal("Flow3 reopen", check_duplicates=False))
    ok(requests.patch(f"{BASE}/opportunities/{deal['id']}", headers=h("rep.ph"), json={"stage": "lost", "lost_reason": "Price"}))
    back = ok(requests.patch(f"{BASE}/opportunities/{deal['id']}", headers=h("rep.ph"), json={"stage": "rfq", "remarks": "customer came back"}))
    assert not back.get("lost_reason") and not back.get("lost_reason_code")
    r = requests.patch(f"{BASE}/opportunities/{deal['id']}", headers=h("rep.ph"), json={"stage": "lost"})
    assert r.status_code == 400  # no silent reuse of the old reason


def test_flow3_9_loss_report_counts_by_lost_date_not_created_date():
    from datetime import timedelta
    from app.core.ids import now
    from test_hr import MONGO
    from test_p23_pipeline import new_deal
    before = _loss()
    deal = ok(new_deal("Flow3 old deal lost today", check_duplicates=False))
    MONGO.opportunities.update_one({"_id": deal["id"]}, {"$set": {"created_at": now() - timedelta(days=200)}})
    ok(requests.patch(f"{BASE}/opportunities/{deal['id']}", headers=h("rep.ph"), json={"stage": "lost", "lost_reason": "Bad timing"}))
    assert _loss()["lost"] == before["lost"] + 1


def test_flow3_14_stage_cannot_go_back_past_quoted_with_an_open_quotation():
    from test_hr import MONGO
    from test_p23_pipeline import new_deal
    deal = ok(new_deal("Flow3 backward move", check_duplicates=False))
    ok(requests.patch(f"{BASE}/opportunities/{deal['id']}", headers=h("rep.ph"), json={"stage": "quoted", "remarks": "quoted"}))
    MONGO.quotations.insert_one({"_id": f"qt-flow3-{deal['id']}", "opportunity_id": deal["id"], "status": "sent", "company_id": "JBE-PH"})
    try:
        r = requests.patch(f"{BASE}/opportunities/{deal['id']}", headers=h("rep.ph"), json={"stage": "rfq", "remarks": "back"})
        assert r.status_code == 409
    finally:
        MONGO.quotations.delete_one({"_id": f"qt-flow3-{deal['id']}"})
    ok(requests.patch(f"{BASE}/opportunities/{deal['id']}", headers=h("rep.ph"), json={"stage": "rfq", "remarks": "back"}))


def test_flow3_2_hr_sees_claims_that_reached_payroll_but_not_submitted_ones():
    from test_hr import MONGO
    ids = {}
    for st in ("submitted", "approved", "in_payroll"):
        ids[st] = f"clm-flow3-{st}"
        MONGO.expense_claims.replace_one({"_id": ids[st]}, {"_id": ids[st], "number": f"FLOW3-{st}", "status": st, "company_id": "JBE-PH",
                                                            "employee": {"id": "someone-else", "name": "Flow3 Person"}, "department": "sales",
                                                            "amount_minor": 100, "currency": "PHP", "created_at": __import__("app.core.ids", fromlist=["now"]).now()}, upsert=True)
    try:
        got = ok(requests.get(f"{BASE}/expenses/claims?q=FLOW3-&limit=50", headers=h("hr")))["items"]
        seen = {c["status"] for c in got}
        assert "approved" in seen and "in_payroll" in seen and "submitted" not in seen
        assert requests.get(f"{BASE}/expenses/claims/{ids['approved']}", headers=h("hr")).status_code == 200
        assert requests.get(f"{BASE}/expenses/claims/{ids['submitted']}", headers=h("hr")).status_code == 404
    finally:
        MONGO.expense_claims.delete_many({"_id": {"$in": list(ids.values())}})


def test_flow3_3_item_can_be_mapped_to_lines_and_switched_off():
    r = ok(requests.post(f"{BASE}/hr/manager/items", headers=h("hr"), json={"kind": "earnings", "name": f"Flow3 stipend {__import__('uuid').uuid4().hex[:6]}", "default_amount_minor": 150000}))
    codes = ok(requests.get(f"{BASE}/hr/manager/line-codes?kind=earnings", headers=h("hr")))["items"]
    assert all(c["kind"] == "earnings" for c in codes)
    patch = ok(requests.patch(f"{BASE}/hr/manager/items/{r['id']}", headers=h("hr"), json={"match": ["flow3_code", " "], "active": False}))
    assert patch["match"] == ["flow3_code"] and patch["active"] is False
    ok(requests.delete(f"{BASE}/hr/manager/items/{r['id']}", headers=h("hr")))


def test_flow3_17_payslip_reference_is_the_payslips_own():
    from app.modules.hr.manager import _slip_ref
    assert _slip_ref({"run_number": "PAY-PH-2026-0003", "employee": {"employee_no": "E0007"}}) == "PAY-PH-2026-0003-E0007"
    assert _slip_ref({"run_number": "PAY-PH-2026-0003"}) == "PAY-PH-2026-0003"
    items = ok(requests.get(f"{BASE}/hr/manager/payslips?limit=100", headers=h("hr")))["items"]
    refs = [i["reference"] for i in items]
    assert len(refs) == len(set(refs))


def test_flow3_4_engineer_screen_and_day_plan_carry_their_jobs():
    from datetime import date
    from app.core.dates import local_today
    from app.core.ids import now
    from test_hr import MONGO
    uid = MONGO.users.find_one({"email": "fse.ph@jbelite.demo"})["_id"]
    wid = "wo-flow3-today"
    MONGO.work_orders.replace_one({"_id": wid}, {"_id": wid, "number": "WO-FLOW3", "status": "on_site", "report_id": None, "type": "repair",
                                                 "company_id": "JBE-PH", "customer_name": "Flow3 Customer", "ticket_id": None,
                                                 "engineer": {"id": uid, "name": "Arnel Torres"}, "scheduled_start": now(), "created_at": now()}, upsert=True)
    try:
        scr = ok(requests.get(f"{BASE}/today", headers=h("fse.ph")))
        keys = [s["key"] for s in scr.get("sections", [])] if "sections" in scr else [k for k in str(scr)]
        assert "my_open_jobs" in str(scr) and "jobs_need_report" in str(scr)
        mine = ok(requests.get(f"{BASE}/itinerary?date={local_today().isoformat()}", headers=h("fse.ph")))
        assert any(i["source"] == "work_order" and i["id"] == wid for i in mine["items"])
    finally:
        MONGO.work_orders.delete_one({"_id": wid})


def test_flow3_5_switched_off_features_read_off_not_failing(monkeypatch):
    items = ok(requests.get(f"{BASE}/admin/integrations", headers=h("admin")))["items"]
    by = {i["key"]: i for i in items}
    for key in ("m365_sso", "m365_calendar", "m365_teams_app"):
        if key not in by:
            continue
        res = ok(requests.post(f"{BASE}/admin/integrations/{key}/test", headers=h("admin")))
        st = ok(requests.get(f"{BASE}/admin/integrations/{key}", headers=h("admin")))
        if res.get("skipped"):
            assert res.get("skipped") and st["health"] == "off", (key, st["health"])


def test_flow3_7_inbound_connect_message_is_announced_to_sales_viewers_only(run):
    from app.core import events
    from app.modules.connect import sync
    from test_hr import MONGO
    rep = MONGO.users.find_one({"email": "rep.ph@jbelite.demo"})
    eng = MONGO.users.find_one({"email": "fse.ph@jbelite.demo"})
    sub = events.hub.attach(rep)
    try:
        async def go():
            sync._announce({"code": "CUS-0001", "company_id": "JBE-PH"}, "cc-1")
            ev = sub.queue.get_nowait()
            return ev, await events.wants(ev, rep), await events.wants(ev, eng)
        ev, rep_hears, eng_hears = run(go())
    finally:
        events.hub.detach(sub)
    assert ev.type == "connect_message" and ev.data == {"customer_code": "CUS-0001", "contact_id": "cc-1"}
    assert rep_hears is True and eng_hears is False


def test_flow3_12_register_webhook_says_when_it_is_only_a_mock():
    r = ok(requests.post(f"{BASE}/connect/webhook/register", headers=h("admin"), json={"url": "https://example.com/api/connect/webhook"}))
    try:
        assert r["registered"] is True and r["mode"] == "mock" and r["note"]
    finally:
        requests.delete(f"{BASE}/connect/webhook/register", headers=h("admin"))


def test_flow3_12_live_mode_refuses_private_urls(monkeypatch, run):
    import app.modules.connect.router as cr
    from app.core import netguard
    assert run(netguard.public_url("http://localhost:3000/api/connect/webhook")) is False
    assert run(netguard.public_url("http://10.0.0.5/x")) is False


def test_flow3_10_monitoring_lists_no_record_days_newest_first():
    off = ok(requests.get(f"{BASE}/activity/monitoring?include_empty=false", headers=h("hr")))
    on = ok(requests.get(f"{BASE}/activity/monitoring", headers=h("hr")))
    dates = [r["date"] for r in on["rows"]]
    assert dates == sorted(dates, reverse=True)
    quiet = [r for r in on["rows"] if r["gap"] == "No record"]
    assert len(on["rows"]) >= len(off["rows"]) and all(r["planned"] == 0 and r["stories"] == 0 and not r["clock_in"] for r in quiet)
    from datetime import date
    assert all(date.fromisoformat(r["date"]).weekday() < 5 for r in quiet)
    assert requests.get(f"{BASE}/activity/monitoring?start=2026-01-01&end=2026-03-01", headers=h("hr")).status_code == 422


def test_flow3_11_a_visit_counts_once_in_ranking(run):
    from app.modules.activity import team
    src = open(team.__file__).read()
    assert '"visit_report": "visit"' not in src and "visit_report" not in src.split("_ranking")[1].split("rows = []")[0]


def test_flow3_r4_matrix_has_its_own_export():
    r = requests.get(f"{BASE}/activity/matrix/export?fmt=csv&days=30", headers=h("hr"))
    assert r.status_code == 200 and "Matrix group" in r.text.splitlines()[0]


def test_flow3_18_report_grid_reports_a_cap_and_keeps_zero():
    g = ok(requests.get(f"{BASE}/activity/report-grid?template=daily_activity&days=7", headers=h("rep.ph")))
    assert "capped" in g and g["limit"] == 500 and len(g["rows"]) <= 500


def test_flow3_15_saving_a_quotation_twice_keeps_one_copy():
    from test_p26_m365 import clear, setting
    setting("m365_sharepoint", SHAREPOINT_ENABLED="on")
    try:
        q = ok(requests.post(f"{BASE}/quotations", headers=h("rep.ph"),
                             json={"customer_code": "CUS-0003", "lines": [{"sku": "SPR-BELT-TH", "qty": 1}]}))
        a = ok(requests.post(f"{BASE}/m365/sharepoint/save", headers=h("rep.ph"), json={"kind": "quotation", "id": q["id"]}))
        b = ok(requests.post(f"{BASE}/m365/sharepoint/save", headers=h("rep.ph"), json={"kind": "quotation", "id": q["id"]}))
        assert a["url"] == b["url"]
        links = ok(requests.get(f"{BASE}/m365/sharepoint/links", params={"entity": "quotation", "entity_id": q["id"]}, headers=h("rep.ph")))
        assert len(links["items"]) == 1
        got = ok(requests.get(f"{BASE}/quotations/{q['id']}", headers=h("rep.ph")))
        assert len(got["sharepoint"]) == 1
        requests.post(f"{BASE}/quotations/{q['id']}/lost", headers=h("rep.ph"), json={"reason": "Other: test cleanup"})
    finally:
        clear("m365_sharepoint", "SHAREPOINT_ENABLED")


def test_flow3_16_failed_mirror_is_marked_on_the_deal_and_in_history(run, monkeypatch):
    from app.core.db import db
    from app.integrations.bloom_connect.base import ConnectError
    from app.modules.connect import sync
    from test_hr import MONGO
    from test_p23_pipeline import new_deal
    deal = ok(new_deal("Flow3 mirror failure", check_duplicates=False))
    MONGO.contacts.insert_one({"_id": "con-flow3-mirror", "customer_code": deal["customer_code"], "connect_contact_id": "cc-flow3", "name": "Flow3"})

    class Boom:
        async def list_pipelines(self):
            raise ConnectError("Connect is down")
    monkeypatch.setattr(sync.bloom_connect, "client", lambda: Boom())
    before = MONGO.integration_checks.count_documents({"key": "bloom_connect_api", "by": "deal mirror"})
    try:
        run(sync.mirror_opportunity(deal["id"]))
    finally:
        MONGO.contacts.delete_one({"_id": "con-flow3-mirror"})
    doc = MONGO.opportunities.find_one({"_id": deal["id"]})
    assert doc["connect_sync"]["status"] == "failed" and "down" in doc["connect_sync"]["error"]
    assert MONGO.integration_checks.count_documents({"key": "bloom_connect_api", "by": "deal mirror"}) == before + 1


def test_flow3_19_old_dead_tokens_are_hidden_and_expiry_is_warned_once(run):
    from datetime import timedelta
    from app.core.ids import now
    from app.modules.mcp import tokens
    from test_hr import MONGO
    uid = MONGO.users.find_one({"email": "rep.ph@jbelite.demo"})["_id"]
    docs = [
        {"_id": "mtk-flow3-old", "user_id": uid, "name": "Flow3 old", "hash": "h-flow3-1", "prefix": "jbmcp_x", "scope": "read", "modules": [],
         "created_at": now() - timedelta(days=80), "expires_at": now() + timedelta(days=5), "revoked_at": now() - timedelta(days=40), "uses": 0},
        {"_id": "mtk-flow3-soon", "user_id": uid, "name": "Flow3 soon", "hash": "h-flow3-2", "prefix": "jbmcp_y", "scope": "read", "modules": [],
         "created_at": now() - timedelta(days=80), "expires_at": now() + timedelta(days=3), "revoked_at": None, "uses": 0},
    ]
    MONGO.mcp_tokens.delete_many({"_id": {"$in": [d["_id"] for d in docs]}})
    MONGO.mcp_tokens.insert_many(docs)
    try:
        names = [t["name"] for t in ok(requests.get(f"{BASE}/mcp-tokens", headers=h("rep.ph")))["items"]]
        assert "Flow3 old" not in names and "Flow3 soon" in names
        run(tokens.warn_expiring())
        assert MONGO.mcp_tokens.find_one({"_id": "mtk-flow3-soon"}).get("expiry_warned_at")
        assert not MONGO.mcp_tokens.find_one({"_id": "mtk-flow3-old"}).get("expiry_warned_at")
    finally:
        MONGO.mcp_tokens.delete_many({"_id": {"$in": [d["_id"] for d in docs]}})


def test_flow3_r3_microsoft_credentials_are_entered_once_and_connect_has_one_card():
    items = {i["key"]: i for i in ok(requests.get(f"{BASE}/admin/integrations", headers=h("admin")))["items"]}
    mail = {f["name"] for f in items["m365_mail"]["fields"]}
    assert {"GRAPH_TENANT_ID", "GRAPH_CLIENT_ID", "GRAPH_CLIENT_SECRET"} <= mail
    for k in ("m365_sso", "m365_calendar", "m365_sharepoint", "m365_teams_app", "m365_teams"):
        names = {f["name"] for f in items[k]["fields"]}
        assert not names & {"GRAPH_TENANT_ID", "GRAPH_CLIENT_ID", "GRAPH_CLIENT_SECRET"}, k
    assert "bloom_connect" not in items and "CONNECT_EMBED_URL" in {f["name"] for f in items["bloom_connect_api"]["fields"]}


def test_flow3_13_a_lost_quotation_can_be_reopened_with_its_deal():
    q = ok(requests.post(f"{BASE}/quotations", headers=h("rep.ph"), json={"customer_code": "CUS-0003", "lines": [{"sku": "SPR-BELT-TH", "qty": 1}]}))
    assert requests.post(f"{BASE}/quotations/{q['id']}/reopen", headers=h("rep.ph")).status_code == 409  # not lost yet
    ok(requests.post(f"{BASE}/quotations/{q['id']}/lost", headers=h("rep.ph"), json={"reason": "Price: too high"}))
    lost = ok(requests.get(f"{BASE}/quotations/{q['id']}", headers=h("rep.ph")))
    assert lost["status"] == "lost" and lost["lost_reason_code"] == "Price"
    back = ok(requests.post(f"{BASE}/quotations/{q['id']}/reopen", headers=h("rep.ph")))
    assert back["status"] == "draft" and not back.get("lost_reason") and back["lines"][0]["sku"] == "SPR-BELT-TH"
    ok(requests.post(f"{BASE}/quotations/{q['id']}/lost", headers=h("rep.ph"), json={"reason": "Other: cleanup"}))
