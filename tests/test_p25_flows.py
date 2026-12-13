"""P25 second audit: user-flow fixes."""
import uuid

import requests

from conftest import BASE, headers_for


def _admin():
    return headers_for("admin@jbelite.demo")


def test_flow2_1_employee_links_to_login_by_email_and_by_hand():
    admin, hr = _admin(), headers_for("hr@jbelite.demo")
    # employee first, login second: the new login is linked to the record
    email = f"p25-link-{uuid.uuid4().hex[:6]}@jbelite.demo"
    emp = requests.post(f"{BASE}/hr/employees", headers=hr, json={"name": "P25 Link", "email": email, "company_id": "JBE-PH",
                                                                   "department": "Sales"})
    assert emp.status_code == 200, emp.text
    assert not emp.json().get("user")
    u = requests.post(f"{BASE}/admin/users", headers=admin, json={"email": email, "name": "P25 Link", "role_ids": ["staff"]})
    assert u.status_code == 200, u.text
    got = requests.get(f"{BASE}/hr/employees/{emp.json()['id']}", headers=hr).json()
    assert (got.get("user") or {}).get("email") == email

    # login first, employee second: linked on create
    email2 = f"p25-link2-{uuid.uuid4().hex[:6]}@jbelite.demo"
    requests.post(f"{BASE}/admin/users", headers=admin, json={"email": email2, "name": "P25 Link2", "role_ids": ["staff"]})
    emp2 = requests.post(f"{BASE}/hr/employees", headers=hr, json={"name": "P25 Link2", "email": email2, "company_id": "JBE-PH",
                                                                    "department": "Sales"}).json()
    got2 = requests.get(f"{BASE}/hr/employees/{emp2['id']}", headers=hr).json()
    assert (got2.get("user") or {}).get("email") == email2

    # by hand
    email3 = f"p25-link3-{uuid.uuid4().hex[:6]}@jbelite.demo"
    emp3 = requests.post(f"{BASE}/hr/employees", headers=hr, json={"name": "P25 Link3", "company_id": "JBE-PH",
                                                                    "department": "Sales"}).json()
    assert requests.post(f"{BASE}/hr/employees/{emp3['id']}/link-login", headers=hr, json={"email": email3}).status_code == 404
    requests.post(f"{BASE}/admin/users", headers=admin, json={"email": email3, "name": "P25 Link3", "role_ids": ["staff"]})
    r = requests.post(f"{BASE}/hr/employees/{emp3['id']}/link-login", headers=hr, json={"email": email3})
    assert r.status_code == 200, r.text
    assert requests.get(f"{BASE}/hr/employees/{emp3['id']}", headers=hr).json()["user"]["email"] == email3


def test_flow2_4_rejected_claim_reopens_as_a_draft():
    from test_expenses import new_claim, submit, tag
    c = new_claim("qa", f"P25 reopen {tag()}", 15_000)
    s = submit("qa", c["id"])
    qa = headers_for("qa@jbelite.demo")
    aid = s.get("approval_id") or requests.get(f"{BASE}/expenses/claims/{c['id']}", headers=qa).json().get("approval_id")
    r = requests.post(f"{BASE}/approvals/{aid}/decide", headers=_admin(), json={"approve": False, "comment": "Wrong receipt"})
    assert r.status_code == 200, r.text
    assert requests.get(f"{BASE}/expenses/claims/{c['id']}", headers=qa).json()["status"] == "rejected"
    re = requests.post(f"{BASE}/expenses/claims/{c['id']}/withdraw", headers=qa)
    assert re.status_code == 200 and re.json()["status"] == "draft", re.text
