"""QA platform fixes: CEO access, feature flags, rule reasons, service check-in radius, expenses custodian,
finance posting accounts, support Teams unlink, dashboard export, commission segregation of duties, portal invites."""

import uuid

import requests

from conftest import BASE, headers_for
from p1_helpers import h, ok


# --- PLT-03 / PLT-07: a rule change needs a reason for the audit trail -------------------------------------------

def test_plt03_rule_change_requires_a_reason():
    admin = h("admin")
    rule = ok(requests.get(f"{BASE}/admin/rules/feature_flags", headers=admin))
    url = f"{BASE}/admin/rules/feature_flags"
    assert requests.put(url, headers=admin, json={"value": rule["value"]}).status_code == 422
    assert requests.put(url, headers=admin, json={"value": rule["value"], "reason": None}).status_code == 422
    assert requests.put(url, headers=admin, json={"value": rule["value"], "reason": "   "}).status_code == 422
    reason = f"test reason {uuid.uuid4().hex[:6]}"
    ok(requests.put(url, headers=admin, json={"value": rule["value"], "reason": reason}))
    log = ok(requests.get(f"{BASE}/admin/audit", headers=admin, params={"entity": "rule", "entity_id": "feature_flags",
                                                                        "limit": 5}))["items"]
    assert log[0]["reason"] == reason
