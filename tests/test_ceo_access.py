"""PLT-02: the CEO works in every business module like Super Admin, but stays out of Super Admin itself."""

import requests

from conftest import BASE
from p1_helpers import h, ok, uniq


def test_plt02_ceo_can_add_and_edit_customers():
    c = ok(requests.post(f"{BASE}/customers", headers=h("ceo"), json={
        "name": f"CEO Test {uniq()}", "company_id": "JBE-PH", "country": "PH", "currency": "PHP",
        "account_owner_email": "rep.ph@jbelite.demo"}))
    r = requests.patch(f"{BASE}/customers/{c['code']}", headers=h("ceo"), json={"notes": "edited by the CEO"})
    assert r.status_code == 200, r.text


def test_plt02_ceo_has_every_action_on_business_modules_but_no_admin():
    me = ok(requests.get(f"{BASE}/meta/nav", headers=h("ceo")))
    perms = me["permissions"]
    for module in ("sales", "inventory", "purchasing", "finance", "hr", "marketing", "service"):
        assert perms[module] == ["*"], module  # every action, as for Super Admin
    assert "admin" not in perms
    for path in ("/admin/users", "/admin/roles", "/admin/rules", "/admin/jobs", "/admin/audit"):
        assert requests.get(f"{BASE}{path}", headers=h("ceo")).status_code == 403, path
