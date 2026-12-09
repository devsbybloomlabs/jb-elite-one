"""QA 2026-12-10 regressions for the shell, search, Control Room, Radar, Command Deck and the AI review queue."""

import requests

from conftest import BASE, headers_for

_H = {}


def h(who: str) -> dict:
    if who not in _H:
        _H[who] = headers_for(f"{who}@jbelite.demo")
    return _H[who]


def ok(r):
    assert r.status_code == 200, r.text
    return r.json()


def groups(who: str, q: str) -> dict:
    return {g["group"]: g["items"] for g in ok(requests.get(f"{BASE}/search", params={"q": q}, headers=h(who)))["groups"]}


def any_number(coll_path: str, who: str = "ceo") -> str | None:
    """A record number to search for, read through the normal list API so the test does not assume seed rows."""
    d = ok(requests.get(f"{BASE}{coll_path}", params={"limit": 5}, headers=h(who)))
    items = d.get("items", d) if isinstance(d, dict) else d
    return next((i.get("number") for i in items if i.get("number")), None)


# ---------- OPS-7 / SALES-16: search groups and plain status words ----------

def test_search_finds_work_orders_shipments_requests_rfqs_contracts_reports_and_machines():
    cases = {
        "Work orders": "/service/work-orders", "Purchase requests": "/purchasing/requests", "Supplier RFQs": "/purchasing/rfqs",
        "Shipments": "/logistics/shipments", "Service contracts": "/service/contracts",
    }
    checked = 0
    for group, path in cases.items():
        num = any_number(path)
        if not num:
            continue
        found = groups("ceo", num)
        assert group in found, (group, num, list(found))
        assert found[group][0]["title"] == num  # the exact number ranks first
        checked += 1
    assert checked >= 3
    # machines by serial prefix and after-work reports by their SR number prefix
    assert "Machines" in groups("ceo", "TH-")
    assert "After-work reports" in groups("ceo", "SR-") or "After-work reports" in groups("ceo", "WO-")


def test_search_status_words_are_plain():
    for q in ("QT-", "PO-", "WO-", "TK-"):
        for items in groups("ceo", q).values():
            for it in items:
                assert "_" not in it["sub"], it  # "pending_approval" / "partially_received" never shown raw


def test_engineer_search_sees_only_own_jobs():
    eng = ok(requests.get(f"{BASE}/auth/me", headers=h("fse.ph")))
    uid = eng.get("id") or eng.get("_id") or eng.get("user", {}).get("id")
    found = groups("fse.ph", "WO-")
    for it in found.get("Work orders", []):
        wo = ok(requests.get(f"{BASE}/service/work-orders/{it['id']}", headers=h("fse.ph")))
        assert wo["engineer"]["id"] == uid
    assert "Service contracts" not in groups("fse.ph", "SC-")  # contracts live on the managers' PM page


# ---------- PLAT-17: people by name or email, only for roles that may see staff ----------

def test_people_found_by_name_and_email_for_hr_and_ceo():
    for who in ("ceo", "hr"):
        assert any(i["title"] == "Paolo Garcia" for i in groups(who, "Paolo").get("People", [])), who
    assert groups("ceo", "rep.ph@jbelite").get("People")
    assert groups("admin", "Paolo").get("People")  # super admin: the user list


def test_people_hidden_from_roles_without_staff_access():
    for who in ("qa", "rep.ph", "buyer"):
        assert "People" not in groups(who, "Paolo"), who
        assert "People" not in groups(who, "jbelite.demo"), who


# ---------- PLAT-31 / PLAT-33: the CEO's brief covers the business; "sales" on Command Deck is named bookings ----------

def test_ceo_brief_covers_sales_money_and_service():
    b = ok(requests.get(f"{BASE}/activity/brief", params={"refresh": "true"}, headers=h("ceo")))
    kinds = [x["kind"] for x in b["highlights"]]
    assert "business" in kinds and kinds[0] == "business"
    assert b["summary"].startswith("Bookings this month")
    qa = ok(requests.get(f"{BASE}/activity/brief", params={"refresh": "true"}, headers=h("qa")))
    assert "business" not in [x["kind"] for x in qa["highlights"]]  # staff get their own queue only


def test_command_deck_simple_calls_sales_bookings():
    d = ok(requests.get(f"{BASE}/dashboard/simple", headers=h("ceo")))
    assert d["numbers"][0]["label"] == "Bookings this month"


# ---------- PLAT-28: a view-only JB AI role sees only items sent to it ----------
def test_view_only_ai_roles_see_only_their_own_reviews():
    for who, uid, role in (("qa", "usr_qa", "staff"), ("hr", "usr_hr", "hr_officer")):
        d = ok(requests.get(f"{BASE}/ai/reviews", params={"mine": "false"}, headers=h(who)))
        assert d["team"] is False and d["all"] is False, who
        for it in d["items"]:
            assigned = (it.get("assigned_to") or {}).get("id") if isinstance(it.get("assigned_to"), dict) else it.get("assigned_to")
            assert assigned in (uid, None), (who, it.get("id"))
    admin = ok(requests.get(f"{BASE}/ai/reviews", params={"mine": "false"}, headers=h("admin")))
    assert admin["team"] is True and admin["all"] is True


# ---------- PLAT-45: signed-in sessions name the browser or tool and the place in words ----------
def test_sessions_name_device_and_place():
    items = ok(requests.get(f"{BASE}/auth/sessions", headers=h("ceo")))["items"]
    cur = next(i for i in items if i["current"])
    assert cur["device"] == "Script or API client"  # python-requests, not "Unknown device"
    assert cur["where"] == "This computer"
    from app.modules.auth.router import _device_label
    assert _device_label("Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605 Version/17.0 Mobile/15E148 Safari/604.1") == "Safari on iPhone"
    assert _device_label("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 HeadlessChrome/120 Safari/537.36") == "Automated Chrome on Mac"
    assert _device_label("") == "Unknown browser"


# ---------- PLAT-32: the portal order timeline never dates a step it has not ticked ----------
def test_portal_milestones_date_only_what_happened():
    r = requests.post(f"{BASE}/portal/demo-login", json={"email": "portal.purchasing@cus-0003.example"})
    pt = {"Authorization": f"Bearer {ok(r)['access_token']}"}
    orders = ok(requests.get(f"{BASE}/portal/orders", params={"limit": 50}, headers=pt))["items"]
    seen = 0
    for o in orders[:25]:
        d = ok(requests.get(f"{BASE}/portal/orders/{o['id']}", headers=pt))
        for m in d["milestones"]:
            if m.get("date") and m["key"] != "po":
                assert m["done"] or m.get("partial"), (o["id"], m)
            if m.get("partial"):
                assert m["label"] == "Partly shipped" and not m["done"]
        seen += 1
    assert seen


# ---------- PLAT-34: guides carry the module brand names; "For you" marks the guides written for the role ----------
def test_help_guides_use_brand_names_and_a_narrow_for_you():
    rows = {g["slug"]: g for g in ok(requests.get(f"{BASE}/help/guides", headers=h("ceo")))["items"]}
    assert rows["intelligence"]["title"].startswith("Radar")
    assert rows["ceo-dashboard"]["title"].startswith("Command Deck")
    assert rows["finance"]["title"].startswith("Treasury")
    mine = [s for s, g in rows.items() if "ceo" in g.get("primary", [])]
    assert "ceo-dashboard" in mine and len(mine) <= 4, mine
