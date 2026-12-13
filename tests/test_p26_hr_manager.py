"""P26E: People Hub in Manager.io's shape (payslip list and form, items, balances, payroll reports)."""
import uuid

import requests

from conftest import BASE


def get(admin, path, **params):
    r = requests.get(f"{BASE}{path}", headers=admin, params=params, timeout=20)
    assert r.status_code == 200, r.text
    return r.json()


def test_items_seeded_by_kind(admin):
    res = get(admin, "/hr/manager/items")
    names = {i["name"] for i in res["items"]}
    assert {"Basic pay", "Withholding tax", "SSS (employee share)", "SSS (employer share)"} <= names
    for kind in ("earnings", "deduction", "contribution"):
        rows = get(admin, "/hr/manager/items", kind=kind)["items"]
        assert rows and all(r["kind"] == kind for r in rows)
    assert all(r["account"] for r in get(admin, "/hr/manager/items", kind="contribution")["items"])


def test_item_crud_and_system_guard(admin):
    name = f"Test allowance {uuid.uuid4().hex[:6]}"
    r = requests.post(f"{BASE}/hr/manager/items", headers=admin, json={"kind": "earnings", "name": name, "account": "6100",
                                                                        "default_amount_minor": 150000}, timeout=10)
    assert r.status_code == 200, r.text
    iid = r.json()["id"]
    assert requests.post(f"{BASE}/hr/manager/items", headers=admin, json={"kind": "earnings", "name": name.upper()}, timeout=10).status_code == 409
    r = requests.patch(f"{BASE}/hr/manager/items/{iid}", headers=admin, json={"account": "6110"}, timeout=10)
    assert r.json()["account"] == "6110"
    assert requests.delete(f"{BASE}/hr/manager/items/{iid}", headers=admin, timeout=10).status_code == 200
    basic = next(i for i in get(admin, "/hr/manager/items")["items"] if i["name"] == "Basic pay")
    assert requests.delete(f"{BASE}/hr/manager/items/{basic['id']}", headers=admin, timeout=10).status_code == 409


def test_payslip_list_and_form_add_up(admin):
    res = get(admin, "/hr/manager/payslips", limit=20)
    if not res["items"]:
        return  # fresh database: nothing computed yet
    for s in res["items"]:
        assert s["net_minor"] == s["gross_minor"] - s["deduction_minor"]
    form = get(admin, f"/hr/manager/payslips/{res['items'][0]['id']}")
    sums = {k: sum(ln["amount_minor"] for ln in v) for k, v in form["lines"].items()}
    assert sums["earnings"] == form["gross_minor"]
    assert sums["deduction"] == form["deduction_minor"]
    assert sums["contribution"] == form["contribution_minor"]


def test_reports_totals_match(admin):
    by_emp = get(admin, "/hr/manager/reports/summary-employee")
    by_period = get(admin, "/hr/manager/reports/summary-period")
    assert by_emp["totals"]["net_minor"] == by_period["totals"]["net_minor"]
    assert by_emp["totals"]["gross_minor"] == by_period["totals"]["gross_minor"]
    items = get(admin, "/hr/manager/reports/items")
    assert items["kind"] == "items"
    assert requests.get(f"{BASE}/hr/manager/reports/nope", headers=admin, timeout=10).status_code == 404


def test_balances_and_access(admin):
    assert isinstance(get(admin, "/hr/manager/employee-balances")["items"], dict)
    from conftest import headers_for
    h = headers_for("rep.ph@jbelite.demo")
    assert requests.get(f"{BASE}/hr/manager/payslips", headers=h, timeout=10).status_code == 403
    assert requests.get(f"{BASE}/hr/manager/items", headers=h, timeout=10).status_code == 403


def test_counts(admin):
    c = get(admin, "/hr/manager/counts")["items"]
    assert c["employees"]["count"] > 0 and c["earnings"]["count"] > 0
