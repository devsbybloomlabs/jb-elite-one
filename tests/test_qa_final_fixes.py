"""Final regression QA fixes (P6-P10). Feature IDs in the test names."""

import requests

from conftest import BASE
from p1_helpers import h, ok, uniq
from test_portal import MONGO, P, invite_token, new_customer, onboard, pending, request_access

PW = "Portal!Pass2026"


# ---------- CSX-02/03: a deactivated portal user can't come back through an old invite link ----------

def _invited(code: str, dom: str, approver: dict | None = None) -> tuple[str, str, str]:
    """Request + approval (staff or the customer's admin), no password yet. Returns (user_id, email, token)."""
    email = f"{uniq('u').lower()}@{dom}"
    assert request_access(email).status_code == 202
    req = pending(email)
    url = f"{P}/requests/{req['_id']}/approve" if approver else f"{P}/admin/requests/{req['_id']}/approve"
    res = ok(requests.post(url, headers=approver or h("salesmgr"), json={"portal_role": "engineer"}))
    return res["user"]["id"], email, invite_token(email)


def _set_pw(token: str) -> requests.Response:
    return requests.post(f"{P}/set-password", json={"token": token, "password": PW})


def test_csx02_csx03_staff_deactivating_invited_user_kills_the_link():
    code, dom = new_customer()
    uid, email, token = _invited(code, dom)
    out = ok(requests.put(f"{P}/admin/users/{uid}", headers=h("salesmgr"), json={"active": False}))
    assert out["active"] is False and out["deactivated"] is True
    assert MONGO.portal_invites.count_documents({"user_id": uid, "used_at": None, "revoked": {"$ne": True}}) == 0
    r = _set_pw(token)
    assert r.status_code == 400, r.text
    u = MONGO.users.find_one({"_id": uid})
    assert not u["active"] and not u.get("password_hash")
    # reactivation is only through a fresh invite from an admin
    assert requests.put(f"{P}/admin/users/{uid}", headers=h("salesmgr"), json={"active": True}).status_code == 400
    ok(requests.post(f"{P}/admin/users/{uid}/resend-invite", headers=h("salesmgr")))
    s = ok(_set_pw(invite_token(email)))
    assert s["user"]["active"] is True and s["user"]["deactivated"] is False


def test_csx02_csx03_customer_admin_deactivation_paths():
    code, dom = new_customer()
    adm, _, _ = onboard(code, dom, "admin")
    # an invited colleague the customer admin switches off
    uid, email, token = _invited(code, dom, approver=adm)
    ok(requests.put(f"{P}/users/{uid}", headers=adm, json={"active": False}))
    assert _set_pw(token).status_code == 400
    assert not MONGO.users.find_one({"_id": uid})["active"]
    # an active colleague who was deactivated can't sign in again, and a leftover open invite can't flip them back
    eng, eng_id, eng_email = onboard(code, dom, "engineer", approver=adm)
    MONGO.portal_invites.insert_one({"_id": f"pinv-{uniq()}", "token_hash": "x", "user_id": eng_id, "used_at": None,
                                     "email": eng_email, "customer_code": code})
    ok(requests.put(f"{P}/users/{eng_id}", headers=adm, json={"active": False}))
    assert requests.get(f"{P}/me", headers=eng).status_code == 401
    assert MONGO.portal_invites.count_documents({"user_id": eng_id, "used_at": None, "revoked": {"$ne": True}}) == 0
    assert requests.post(f"{P}/login", json={"email": eng_email, "password": PW}).status_code in (400, 401)
    # the customer admin reactivates: they sign in again
    ok(requests.put(f"{P}/users/{eng_id}", headers=adm, json={"active": True}))
    assert requests.post(f"{P}/login", json={"email": eng_email, "password": PW}).status_code == 200
    # the deactivated invitee comes back only through the admin's re-invite
    ok(requests.post(f"{P}/users/{uid}/resend-invite", headers=adm))
    assert ok(_set_pw(invite_token(email)))["user"]["active"] is True
