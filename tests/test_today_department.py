"""P21 B "Your department today": the first screen of the sales, service, purchasing, logistics and finance managers,
and `GET /api/today/team/workload`. Checks each head gets their screen, sections follow RBAC (purchasing and logistics
have no Scoreboard, so no KPI card), the workload covers only the head's own department and its numbers match the
module lists, a rep gets 403, and the department issues link to the one record."""

import os
from datetime import datetime, timedelta, timezone

import requests

from conftest import BASE
from p1_helpers import h, ok

# who -> (role, department, a department figure, the department's issues section, has the KPI card)
HEADS = {
    "salesmgr": ("sales_manager", "Sales", "team_open_deals", "quiet_deals", True),
    "service": ("service_manager", "Service", "team_open_tickets", "tickets_past_sla", True),
    "purchasing": ("purchasing_manager", "Purchasing", "team_open_pos", "late_pos", False),
    "logistics": ("logistics_manager", "Logistics", "team_open_orders", "late_orders", False),
    "finance": ("finance_manager", "Finance", "team_overdue_invoices", "overdue_invoices", True),
}


def mongo():
    from pymongo import MongoClient
    return MongoClient(os.environ.get("MONGO_URL", "mongodb://localhost:27017"))[os.environ.get("DB_NAME", "jb_elite")]


def today(who):
    return ok(requests.get(f"{BASE}/today", headers=h(who)))


def figure(d, key):
    return next((f for f in d["figures"] if f["key"] == key), None)


def lst(d, key):
    return next((s for s in d["lists"] if s["key"] == key), None)


def workload(who):
    return ok(requests.get(f"{BASE}/today/team/workload", headers=h(who)))


def me(who):
    return ok(requests.get(f"{BASE}/auth/me", headers=h(who)))["user"]["id"]


def test_each_head_gets_their_department_screen():
    for who, (role, dept, fig, _needs, kpi) in HEADS.items():
        d = today(who)
        assert d["role"] == role and d["title"] == "Your department today", who
        assert d["intro"].startswith(dept)
        assert figure(d, fig) and figure(d, "waiting_on_me") and len(d["figures"]) <= 4, who
        assert lst(d, "team_workload"), who
        assert bool(lst(d, "team_kpis")) == kpi, who
        assert {"approvals", "search"} <= {s["key"] for s in d["shortcuts"]}


def test_department_sections_follow_rbac():
    for who in HEADS:
        keys = {s["key"] for s in ok(requests.get(f"{BASE}/today/sections", headers=h(who)))["items"]}
        d = today(who)
        assert {f["key"] for f in d["figures"]} <= keys, who
        assert {it["section"] for it in d["needs"]} <= keys, who
        assert {s["key"] for s in d["lists"]} <= keys, who
    sales = {s["key"] for s in ok(requests.get(f"{BASE}/today/sections", headers=h("salesmgr")))["items"]}
    assert "late_pos" not in sales and "tickets_past_sla" not in sales and "overdue_invoices" not in sales
    pur = {s["key"] for s in ok(requests.get(f"{BASE}/today/sections", headers=h("purchasing")))["items"]}
    assert "team_kpis" not in pur and "team_open_deals" not in pur  # no Scoreboard, no sales
    # a rep holds no department: the team cards stay off their screen even where the module is open to them
    rep = today("rep.ph")
    assert not lst(rep, "team_workload") and not lst(rep, "team_kpis")


def test_workload_covers_only_the_heads_department():
    for who, (_role, dept, *_rest) in HEADS.items():
        w = workload(who)
        assert w["departments"] == [dept]
        assert w["items"] and all(r["department"] == dept for r in w["items"]), who
        assert me(who) in {r["id"] for r in w["items"]}
    sales_ids = {r["id"] for r in workload("salesmgr")["items"]}
    assert "usr_rep_ph" in sales_ids and "usr_fse_ph" not in sales_ids and "usr_purofc" not in sales_ids
    assert "usr_rep_th" not in sales_ids  # another company's rep: the sales head's scope is JBE-PH
    svc_ids = {r["id"] for r in workload("service")["items"]}
    assert "usr_fse_ph" in svc_ids and "usr_rep_ph" not in svc_ids
    assert "usr_purofc" in {r["id"] for r in workload("purchasing")["items"]}


def test_workload_is_forbidden_to_people_who_head_nothing():
    for who in ("rep.ph", "buyer", "fse.ph", "shipping", "accountant"):
        r = requests.get(f"{BASE}/today/team/workload", headers=h(who))
        assert r.status_code == 403, (who, r.status_code)


def test_workload_numbers_match_the_module_lists():
    row = next(r for r in workload("salesmgr")["items"] if r["id"] == "usr_rep_ph")
    tasks = ok(requests.get(f"{BASE}/comms/tasks?mine=true&status=open&limit=1", headers=h("rep.ph")))
    assert row["tasks"] == tasks["total"]
    # the rep's own screen no longer shows this figure (P21 A), so read the one section directly
    assert row["tasks"] == ok(requests.get(f"{BASE}/today/sections/my_open_tasks", headers=h("rep.ph")))["count"]
    deals = ok(requests.get(f"{BASE}/opportunities?mine=1&open=1", headers=h("rep.ph")))
    assert row["deals"] == len(deals.get("items", deals))
    engineers = {e["user_id"]: e for e in ok(requests.get(f"{BASE}/service/engineers", headers=h("service")))}
    for r in workload("service")["items"]:
        if r["id"] in engineers:
            assert r["jobs"] == engineers[r["id"]]["open_jobs"], r["name"]
    # the card on the screen shows the same rows
    card = lst(today("salesmgr"), "team_workload")
    assert {it["key"] for it in card["items"]} == {f"user:{r['id']}" for r in workload("salesmgr")["items"]}


def test_department_figures_match_the_module_lists():
    from app.modules.dashboard.common import OPEN_PO, OPEN_SO
    pos = ok(requests.get(f"{BASE}/purchasing/orders?status={','.join(OPEN_PO)}&limit=1000", headers=h("purchasing")))
    assert figure(today("purchasing"), "team_open_pos")["count"] == pos["total"]
    sos = ok(requests.get(f"{BASE}/logistics/orders?status={','.join(OPEN_SO)}&limit=1000", headers=h("logistics")))
    assert figure(today("logistics"), "team_open_orders")["count"] == sos["total"]
    sla = ok(requests.get(f"{BASE}/service/sla?limit=1", headers=h("service")))
    breached = ok(requests.get(f"{BASE}/service/sla?state=breached&limit=1", headers=h("service")))
    f = figure(today("service"), "team_open_tickets")
    assert f["count"] == sla["total"] and f["sub"].startswith(f"{breached['total']} past SLA")
    inv = ok(requests.get(f"{BASE}/finance/invoices?overdue=true&limit=1000", headers=h("finance")))
    assert figure(today("finance"), "team_overdue_invoices")["count"] == len(inv["items"])
    quotes = ok(requests.get(f"{BASE}/quotations?open=1&limit=1000", headers=h("salesmgr")))
    assert figure(today("salesmgr"), "team_open_quotes")["count"] == quotes["total"]


def test_team_kpis_are_the_scoreboard_figures():
    kpi = ok(requests.get(f"{BASE}/kpi/dashboard?department=Sales", headers=h("salesmgr")))
    card = lst(today("salesmgr"), "team_kpis")
    sales = next((it for it in card["items"] if it["key"] == "sales"), None)
    if kpi["sales"]["target_php_minor"]:
        assert sales and sales["badge"] == f"{round(kpi['sales']['attainment_pct'] or 0)}%"
    svc = ok(requests.get(f"{BASE}/kpi/dashboard?department=Service", headers=h("service")))
    rows = {it["key"]: it for it in lst(today("service"), "team_kpis")["items"]}
    if svc["service"]["response_minutes"] is not None:
        assert str(svc["service"]["response_minutes"]) in rows["response_minutes"]["detail"]
    assert card["more_link"] == "/kpi"


def test_needs_link_to_one_record_with_a_source():
    for who in HEADS:
        for it in today(who)["needs"]:
            src = it["source"]
            assert {"type", "id", "label", "link"} <= set(src), (who, it)
            assert it["link"] == src["link"] and src["id"] in it["link"], (who, it)


def test_late_po_and_late_order_show_up_for_their_heads():
    from app.modules.dashboard.common import OPEN_PO, OPEN_SO
    db = mongo()
    long_ago = (datetime.now(timezone.utc) - timedelta(days=900)).date().isoformat()
    po = db.purchase_orders.find_one({"status": {"$in": OPEN_PO}}, sort=[("committed_date", 1)])
    so = db.sales_orders.find_one({"status": {"$in": OPEN_SO}}, sort=[("committed_date", 1)])
    assert po and so, "the seed has open purchase and customer orders"
    before_po = figure(today("purchasing"), "team_open_pos")
    try:
        db.purchase_orders.update_one({"_id": po["_id"]}, {"$set": {"committed_date": long_ago}})
        db.sales_orders.update_one({"_id": so["_id"]}, {"$set": {"committed_date": long_ago}})
        d = today("purchasing")
        it = next(n for n in d["needs"] if n["key"] == f"po:{po['_id']}")
        assert it["section"] == "late_pos" and it["link"] == f"/purchasing/orders/{po['_id']}" and it["urgency"] == 0
        assert it["source"] == {"type": "purchase_order", "id": po["_id"], "label": po["number"], "link": it["link"]}
        assert figure(d, "team_open_pos")["tone"] == "red" and figure(d, "team_open_pos")["count"] == before_po["count"]
        d = today("logistics")
        it = next(n for n in d["needs"] if n["key"] == f"so:{so['_id']}")
        assert it["section"] == "late_orders" and it["link"] == f"/logistics/orders/{so['_id']}"
        # another department's head does not get it
        assert not any(n["key"] == f"po:{po['_id']}" for n in today("salesmgr")["needs"])
    finally:
        db.purchase_orders.update_one({"_id": po["_id"]}, {"$set": {"committed_date": po["committed_date"]}})
        db.sales_orders.update_one({"_id": so["_id"]}, {"$set": {"committed_date": so["committed_date"]}})


def test_quiet_deals_are_the_sales_teams_own(run):
    """In process: the section builder itself, since sign-offs (more urgent) can fill the three "needs" slots."""
    from app.core.dates import local_today
    from app.core.db import db as adb
    from app.modules.today.sections.department import quiet_deals, quotes_not_sent
    db = mongo()
    deal = db.opportunities.find_one({"owner.id": "usr_rep_ph", "stage": {"$in": ["lead", "rfq", "quoted"]}})
    assert deal
    try:
        db.opportunities.update_one({"_id": deal["_id"]}, {"$set": {"updated_at": datetime(2020, 1, 1, tzinfo=timezone.utc)}})
        mgr = run(adb.users.find_one({"_id": "usr_salesmgr"}))
        items = run(quiet_deals(mgr, local_today()))
        it = next(i for i in items if i["key"] == f"deal:{deal['_id']}")
        assert it["link"] == f"/sales?deal={deal['_id']}" and it["source"]["type"] == "opportunity"
        rep = run(adb.users.find_one({"_id": "usr_rep_ph"}))
        assert run(quiet_deals(rep, local_today())) is None  # heads nothing
        assert run(quotes_not_sent(rep, local_today())) is None
        sent = run(quotes_not_sent(mgr, local_today()))
        assert all(i["link"].startswith("/sales/quotations/") for i in sent["items"])
    finally:
        db.opportunities.update_one({"_id": deal["_id"]}, {"$set": {"updated_at": deal["updated_at"]}})


def test_more_link_opens_the_list_behind_the_first_left_off_item():
    d = today("service")
    if d["needs_total"] > len(d["needs"]):
        assert d["needs_more_link"] in ("/approvals", "/service/tickets?sla=breached")
    else:
        assert d["needs_more_link"] is None
