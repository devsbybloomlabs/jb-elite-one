"""P21 D / SVC-02: every Command Deck figure links to the list filtered to exactly what it counts.

Each test reads a tile, turns its link into the API call the target page makes with the same query params, and checks
the list's count equals the tile. That also proves the target list reads every param the tile sends."""

from urllib.parse import parse_qsl, urlsplit

import requests

from conftest import BASE
from p1_helpers import h, ok

SLIDES = ["sales", "money", "operations", "people"]

# page path -> (API path, {page param: API param}); a page param missing from the map passes through unchanged
API = {
    "/logistics": ("/logistics/orders", {"from": "created_from"}),
    "/sales/quotations": ("/quotations", {}),
    "/purchasing/orders": ("/purchasing/orders", {}),
    "/inventory": ("/inventory/items", {}),
    "/service/tickets": ("/service/tickets", {"open": ("open", "true")}),
    "/finance/receipts": ("/accounting/receipts", {"company": "company_id"}),
    "/finance/sales-invoices": ("/finance/invoices", {"company": "company_id"}),
    "/finance/purchase-invoices": ("/finance/payables", {"company": "company_id"}),
    "/kpi/commissions": ("/kpi/commissions/runs", {}),
    "/approvals": None,  # the Sign-off Desk tab, checked separately
}


def api_call(link: str, who: str = "ceo") -> dict:
    """GET the list behind a page link, with the page's query params translated the way the page sends them."""
    u = urlsplit(link)
    path, names = API[u.path]
    params = {}
    for k, v in parse_qsl(u.query, keep_blank_values=True):
        m = names.get(k, k)
        if isinstance(m, tuple):
            k, v = m
        else:
            k = m
        if v != "":
            params[k] = v
    if u.path == "/finance/sales-invoices" and params.get("status") == "overdue":  # the page's "Overdue" choice
        params.pop("status")
        params["overdue"] = "true"
    return ok(requests.get(f"{BASE}{path}", params=params, headers=h(who)))


def total(d: dict) -> int:
    return d["total"] if "total" in d else len(d["items"])


def filtered(link: str) -> bool:
    return link.startswith("/") and "?" in link and urlsplit(link).query != ""


def test_simple_every_figure_and_action_links_with_filters():
    d = ok(requests.get(f"{BASE}/dashboard/simple", headers=h("ceo")))
    assert d["numbers"], d
    for n in d["numbers"]:
        assert n.get("link") and filtered(n["link"]), n
    for a in d["actions"]:
        assert a.get("link") and filtered(a["link"]), a
    by = {n["key"]: n for n in d["numbers"]}
    # open orders, open quotations and open tickets: the list total is the figure
    assert total(api_call(by["open_deliveries"]["link"])) == by["open_deliveries"]["count"]
    assert total(api_call(by["open_quotes"]["link"])) == by["open_quotes"]["count"]
    if "service" in by:
        assert by["service"]["link"].startswith("/service/tickets?")
        assert total(api_call(by["service"]["link"])) == by["service"]["count"]
    assert by["approvals"]["link"].startswith("/approvals?tab=")


def test_simple_action_links_open_what_they_count():
    """The late-order, late-PO and stock actions are only listed when there is something to do, so check their links
    from the builder with made-up figures, then the lists they point at answer to those params."""
    import app.modules.dashboard.router  # noqa: F401  (loads simple.py the way the app does, after the router)
    from app.modules.dashboard.simple import LATE_ORDERS, LATE_POS, build_actions
    m = {"deliveries": {"late": 2, "items": []}, "purchase_orders": {"late": 1}, "quotations": {"pending_approval": 0},
         "inventory": {"urgent": 3}}
    acts = build_actions(m, {}, 0)
    links = [a["link"] for a in acts]
    assert LATE_ORDERS in links and LATE_POS in links and "/inventory?alert=urgent" in links
    full = ok(requests.get(f"{BASE}/dashboard", headers=h("ceo")))
    assert total(api_call(LATE_ORDERS)) == full["deliveries"]["late"]
    assert total(api_call(LATE_POS)) == full["purchase_orders"]["late"]
    assert total(api_call("/inventory?alert=urgent")) == full["inventory"]["urgent"]


def test_full_v1_kpis_link_with_filters():
    d = ok(requests.get(f"{BASE}/dashboard", headers=h("ceo")))
    by = {k["key"]: k for k in d["kpis"]}
    for k in d["kpis"]:
        assert k.get("link") and filtered(k["link"]), k
    assert "from=" in by["sales_mtd"]["link"]  # this month, not every order ever
    for key in ("open_quotes", "open_pos", "deliveries"):
        assert total(api_call(by[key]["link"])) == by[key]["count"], key


def test_ceo_full_view_is_four_slides_every_tile_linked():
    d = ok(requests.get(f"{BASE}/dashboard/ceo", headers=h("ceo")))
    assert [s["key"] for s in d["slides"]] == SLIDES
    for s in d["slides"]:
        assert s["tiles"], s["key"]
        for t in s["tiles"]:
            if t.get("kind") == "rate":
                assert t["link"].startswith("/"), t  # a rate opens the report it comes from
            elif t.get("parts"):
                for p in t["parts"]:
                    assert filtered(p["link"]) and "company=" in p["link"], p
            else:
                assert t.get("link") and filtered(t["link"]), t
    for hd in d["headline"]:
        assert hd.get("link") and filtered(hd["link"]), hd


def test_ceo_tiles_match_their_lists():
    d = ok(requests.get(f"{BASE}/dashboard/ceo", headers=h("ceo")))
    tiles = {t["key"]: t for s in d["slides"] for t in s["tiles"]}
    for key in ("open_quotes", "quotes_pending", "open_orders", "late_orders", "open_pos", "late_pos", "stock_urgent",
                "open_tickets", "tickets_past_sla"):
        t = tiles[key]
        assert total(api_call(t["link"])) == t["count"], (key, t["link"])
    # bookings: the orders it adds up are the customer POs dated in the period
    bk = api_call(tiles["bookings"]["link"])
    assert (total(bk) > 0) == (tiles["bookings"]["value_minor"] > 0)
    assert all(o["status"] != "cancelled" for o in bk["items"])
    # inventory value is the rows with stock on hand
    inv = api_call(tiles["inventory_value"]["link"])
    assert inv["items"] and all(r["qty_on_hand"] > 0 for r in inv["items"])
    # the money parts: each company's list holds that company's records, and the parts add up to the tile
    for key in ("collections", "receivables", "payables"):
        t = tiles[key]
        assert sum(p["value_minor"] for p in t["parts"]) == t["value_minor"], key
        for p in t["parts"]:
            rows = api_call(p["link"])["items"]
            assert (len(rows) > 0) == (p["value_minor"] > 0) or p["value_minor"] == 0, (key, p)
            assert all(r.get("company_id", p["key"]) == p["key"] for r in rows)


def test_ceo_one_company_links_carry_it():
    d = ok(requests.get(f"{BASE}/dashboard/ceo", params={"company_id": "JBE-PH"}, headers=h("ceo")))
    tiles = {t["key"]: t for s in d["slides"] for t in s["tiles"]}
    for key in ("open_quotes", "open_orders", "open_pos", "stock_urgent", "open_tickets"):
        assert "company_id=JBE-PH" in tiles[key]["link"], key
        assert total(api_call(tiles[key]["link"])) == tiles[key]["count"], key
    for key in ("collections", "receivables", "payables"):
        assert "parts" not in tiles[key] and "company=JBE-PH" in tiles[key]["link"], key
    assert "company=JBE-PH" in tiles["revenue"]["link"]


def test_ceo_slides_follow_access():
    """A dashboard viewer without finance gets no Money slide and no money figures."""
    d = ok(requests.get(f"{BASE}/dashboard/ceo", headers=h("salesmgr")))
    keys = [s["key"] for s in d["slides"]]
    assert "money" not in keys and keys[0] == "sales"
