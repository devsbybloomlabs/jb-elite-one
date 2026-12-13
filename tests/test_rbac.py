import requests

from conftest import BASE, headers_for


def test_admin_sees_every_tab(admin):
    nav = requests.get(f"{BASE}/meta/nav", headers=admin).json()
    keys = [m["key"] for m in nav["modules"]]
    assert "admin" in keys and "logistics" in keys and len(keys) >= 14


def test_staff_sees_only_allowed_tabs():
    h = headers_for("qa@jbelite.demo")
    keys = [m["key"] for m in requests.get(f"{BASE}/meta/nav", headers=h).json()["modules"]]
    assert keys == ["expenses", "ai"]  # P20: every staff member may ask JB AI, which still reads only what their role allows
    assert requests.get(f"{BASE}/admin/roles", headers=h).status_code == 403


def test_admin_can_list_roles(admin):
    r = requests.get(f"{BASE}/admin/roles", headers=admin)
    assert r.status_code == 200
    assert any(x["id"] == "super_admin" for x in r.json()["items"])


def test_scope_filter():
    from app.core.rbac import in_scope, scope_filter

    assert scope_filter({"company_ids": ["*"]}) == {}
    assert scope_filter({"company_ids": ["JBE-PH"], "countries": ["PH"]}, country_field="country") == {
        "company_id": {"$in": ["JBE-PH"]}, "country": {"$in": ["PH"]}}
    assert in_scope({"company_ids": ["JBE-PH"]}, {"company_id": "JBE-PH"})
    assert not in_scope({"company_ids": ["JBE-PH"]}, {"company_id": "JBE-SG"})


def test_every_role_has_a_demo_user(admin):
    users = requests.get(f"{BASE}/admin/users", headers=admin).json()["items"]
    roles = {r["id"] for r in requests.get(f"{BASE}/admin/roles", headers=admin).json()["items"] if not r["id"].startswith("tmp_")}
    covered = {rid for u in users for rid in u["role_ids"]}
    assert roles <= covered
    assert all(u["department"] in (None, "Sales", "Service", "Purchasing", "Logistics", "Finance", "HR", "Management") for u in users)


def test_security_headers():
    r = requests.get(f"{BASE}/health")
    assert r.headers["X-Content-Type-Options"] == "nosniff" and "max-age" in r.headers["Strict-Transport-Security"]
