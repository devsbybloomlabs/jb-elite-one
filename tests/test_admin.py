import uuid

import requests

from conftest import BASE, headers_for


def test_create_user_login_and_deactivate(admin):
    email = f"new-{uuid.uuid4().hex[:6]}@jbelite.demo"
    r = requests.post(f"{BASE}/admin/users", headers=admin, json={
        "email": email, "name": "New Rep", "role_ids": ["sales_rep"], "company_ids": ["JBE-TH"], "department": "Logistics"})
    assert r.status_code == 200, r.text
    uid, temp = r.json()["user"]["id"], r.json()["temporary_password"]
    h = headers_for(email, temp)
    keys = [m["key"] for m in requests.get(f"{BASE}/meta/nav", headers=h).json()["modules"]]
    assert "sales" in keys and "admin" not in keys
    requests.patch(f"{BASE}/admin/users/{uid}", headers=admin, json={"active": False, "reason": "left"})
    assert requests.get(f"{BASE}/auth/me", headers=h).status_code == 401  # old session revoked


def test_rejects_bad_department_and_role(admin):
    r = requests.post(f"{BASE}/admin/users", headers=admin, json={"email": "x@y.z", "name": "x", "department": "Delivery"})
    assert r.status_code == 400  # LOG-01: Delivery is now Logistics
    r = requests.post(f"{BASE}/admin/users", headers=admin, json={"email": "x@y.z", "name": "x", "role_ids": ["nope"]})
    assert r.status_code == 400


def test_last_super_admin_protected(admin):
    r = requests.patch(f"{BASE}/admin/users/usr_admin", headers=admin, json={"role_ids": ["ceo"]})
    assert r.status_code == 400


def test_role_crud_and_feature_flag_hides_tab(admin):
    rid = f"tmp_{uuid.uuid4().hex[:6]}"
    r = requests.post(f"{BASE}/admin/roles", headers=admin, json={"id": rid, "name": "Temp", "permissions": {"service": ["view"]}})
    assert r.status_code == 200
    assert requests.post(f"{BASE}/admin/roles", headers=admin, json={"name": "Bad", "permissions": {"x": ["view"]}}).status_code == 400
    assert requests.delete(f"{BASE}/admin/roles/{rid}", headers=admin).status_code == 200

    flags = requests.get(f"{BASE}/admin/rules/feature_flags", headers=admin).json()["value"]
    requests.put(f"{BASE}/admin/rules/feature_flags", headers=admin, json={"value": {**flags, "service": False}, "reason": "test"})
    keys = [m["key"] for m in requests.get(f"{BASE}/meta/nav", headers=admin).json()["modules"]]
    requests.put(f"{BASE}/admin/rules/feature_flags", headers=admin, json={"value": flags, "reason": "test restore"})
    assert "service" not in keys and "admin" in keys


def test_branding_is_public_and_companies_seeded(admin):
    b = requests.get(f"{BASE}/meta/branding").json()
    assert b["primary_color"].upper() == "#1F99DD" and "Bloom DevLabs" in b["powered_by"]
    ids = [c["id"] for c in requests.get(f"{BASE}/meta/companies", headers=admin).json()["items"]]
    assert ids == ["JBE-PH", "JBE-SG", "JBE-TH", "JBE-US"]
    assert requests.get(f"{BASE}/meta/departments", headers=admin).json()["items"] == [
        "Sales", "Service", "Purchasing", "Logistics", "Finance", "HR"]
