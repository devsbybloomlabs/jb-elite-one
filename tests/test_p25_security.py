"""P25 second audit: security regressions."""
import requests

from conftest import BASE, headers_for, login


def _forge(sub: str, typ: str, **claims) -> str:
    from app.core.security import make_token
    return make_token(sub, typ, 30, **claims)


def test_sec_b2_1_token_without_a_live_session_is_refused():
    """A token signed with the (default or leaked) JWT secret but naming no live device session gets nobody in."""
    me = requests.get(f"{BASE}/auth/me", headers=headers_for("admin@jbelite.demo")).json()
    uid = me.get("id") or me["user"]["id"]
    for claims in ({"tv": 0}, {"tv": 0, "sid": "ses_0000000000000000"}):
        r = requests.get(f"{BASE}/auth/me", headers={"Authorization": f"Bearer {_forge(uid, 'access', mfa=True, **claims)}"})
        assert r.status_code == 401, (claims, r.text)
    # the same secret with a live session id is accepted, so the refusals above are about the session
    import jwt
    real = login("admin@jbelite.demo")["access_token"]
    sid = jwt.decode(real, options={"verify_signature": False})["sid"]
    ok = _forge(uid, "access", mfa=True, tv=jwt.decode(real, options={"verify_signature": False})["tv"], sid=sid)
    assert requests.get(f"{BASE}/auth/me", headers={"Authorization": f"Bearer {ok}"}).status_code == 200


def test_sec_b2_1_portal_token_needs_a_session():
    r = requests.post(f"{BASE}/portal/demo-login", json={"email": "portal.purchasing@cus-0003.example"})
    if r.status_code != 200:
        import pytest
        pytest.skip("portal demo login off")
    tok = r.json()["access_token"]
    assert requests.get(f"{BASE}/portal/me", headers={"Authorization": f"Bearer {tok}"}).status_code == 200
    uid = r.json()["user"]["id"]
    forged = _forge(uid, "portal", tv=0)
    assert requests.get(f"{BASE}/portal/me", headers={"Authorization": f"Bearer {forged}"}).status_code == 401


def _delegated_admin():
    """A fresh user holding a custom role with Control Room view and edit (not super admin)."""
    import uuid
    admin = headers_for("admin@jbelite.demo")
    rid = f"p25_deleg_{uuid.uuid4().hex[:6]}"
    r = requests.post(f"{BASE}/admin/roles", headers=admin, json={"id": rid, "name": "P25 delegated admin",
                                                                   "permissions": {"admin": ["view", "edit"]}})
    assert r.status_code == 200, r.text
    email = f"p25-deleg-{uuid.uuid4().hex[:6]}@jbelite.demo"
    made = requests.post(f"{BASE}/admin/users", headers=admin, json={"email": email, "name": "P25 Delegated", "role_ids": [rid]})
    assert made.status_code == 200, made.text
    tok = requests.post(f"{BASE}/auth/login", json={"email": email, "password": made.json()["temporary_password"]}).json()
    return {"Authorization": f"Bearer {tok['access_token']}"}, admin, rid, made.json()["user"]["id"]


def test_sec_b2_3_delegated_admin_cannot_take_over_a_super_admin():
    me, admin, rid, my_id = _delegated_admin()
    supers = requests.get(f"{BASE}/admin/users", headers=admin, params={"role": "super_admin"}).json()
    sa = next(u for u in (supers.get("items") or supers.get("users") or supers) if "super_admin" in u.get("role_ids", []))
    assert requests.post(f"{BASE}/admin/users/{sa['id']}/reset-password", headers=me).status_code == 403
    assert requests.post(f"{BASE}/admin/users/{sa['id']}/reset-mfa", headers=me).status_code == 403
    assert requests.patch(f"{BASE}/admin/users/{sa['id']}", headers=me, json={"active": False}).status_code == 403
    r = requests.put(f"{BASE}/admin/rules/clock_reauth", headers=me, json={"value": {"enabled": False}, "reason": "x"})
    assert r.status_code == 403
    # clean up
    requests.patch(f"{BASE}/admin/users/{my_id}", headers=admin, json={"active": False})


def _uid(h):
    me = requests.get(f"{BASE}/auth/me", headers=h).json()
    return me["user"]["id"]


def test_sec_b2_7_presence_and_day_check_stay_inside_the_callers_companies():
    th = _uid(headers_for("rep.th@jbelite.demo"))  # JBE-TH
    ph_mgr = headers_for("salesmgr@jbelite.demo")  # JBE-PH only
    items = requests.get(f"{BASE}/activity/presence", headers=ph_mgr, params={"ids": th}).json()["items"]
    assert th not in {i["id"] for i in items}
    assert requests.get(f"{BASE}/activity/presence/photo/{th}", headers=ph_mgr).status_code == 404
    assert requests.get(f"{BASE}/itinerary/day-check/{th}", headers=ph_mgr).status_code in (403, 404)


def test_flow2_12_day_check_flag_on_auth_me():
    assert requests.get(f"{BASE}/auth/me", headers=headers_for("salesmgr@jbelite.demo")).json()["user"]["day_check"] is True
    assert requests.get(f"{BASE}/auth/me", headers=headers_for("rep.ph@jbelite.demo")).json()["user"]["day_check"] is False


def test_sec_b2_8_review_edits_keep_recipient_tool_and_ids():
    import pytest
    from fastapi import HTTPException
    from app.modules.ai.router import _final
    p = {"to": "ap@customer.example", "body": "Reminder", "tool": "reschedule", "input": {"day": "Mon"}, "po_number": "PO-1"}
    f = _final(p, {"to": "x@evil.example", "body": "Edited", "tool": "delete_all", "input": {}, "po_number": "PO-9"})
    assert f == {**p, "body": "Edited"}
    assert _final(p, None) == p
    with pytest.raises(HTTPException):
        _final(p, "not a dict")


def test_sec_b2_15_push_hosts_exact():
    from app.modules.devices.router import push_endpoint_ok
    assert push_endpoint_ok("https://fcm.googleapis.com/fcm/send/abc")
    assert not push_endpoint_ok("https://storage.googleapis.com/bucket/x")


def test_sec_b2_16_batch_rows_are_plain_text():
    h = headers_for("admin@jbelite.demo")
    r = requests.post(f"{BASE}/batch/customer", headers=h,
                      json={"dry_run": True, "rows": [{"name": {"$ne": None}, "company_id": "JBE-PH"}]})
    assert r.status_code == 200, r.text
    assert r.json()["valid"] == 0


def test_sec_b2_20_free_standing_request_runs_no_document_handler():
    h = headers_for("rep.ph@jbelite.demo")
    r = requests.post(f"{BASE}/approvals", headers=h, json={"doc_type": "payment", "title": "P25 free", "amount_minor": 100,
                                                             "company_id": "JBE-PH"})
    assert r.status_code == 200, r.text
    import os
    from pymongo import MongoClient
    mongo = MongoClient(os.environ.get("MONGO_URL", "mongodb://localhost:27017"))[os.environ.get("DB_NAME", "jb_elite")]
    assert mongo.approvals.find_one({"_id": r.json()["id"]})["free_standing"] is True
