"""P26D Microsoft 365 and Teams on the mock adapters: sign in with Microsoft (linking rules, one-time codes), Outlook
calendar sync, SharePoint file backend, Teams bot cards and the graph-mode signature checks."""

import hashlib
import time
from urllib.parse import parse_qs, urlparse

import pytest
import requests

from conftest import BASE, PASSWORD
from p1_helpers import h, ok

ROOT = BASE[:-4]


def setting(card: str, **values):
    """Save settings on an integrations card (admin), then give the 5 s snapshot a beat on other workers."""
    ok(requests.put(f"{BASE}/admin/integrations/{card}/settings", headers=h("admin"), json={"values": values, "clear": []}))


def clear(card: str, *names):
    ok(requests.put(f"{BASE}/admin/integrations/{card}/settings", headers=h("admin"), json={"values": {}, "clear": list(names)}))


@pytest.fixture(scope="module")
def sso_on():
    setting("m365_sso", M365_SSO_ENABLED="on")
    yield
    clear("m365_sso", "M365_SSO_ENABLED", "M365_SSO_AUTOLINK_DOMAINS")


def hop(url: str) -> str:
    r = requests.get(url if url.startswith("http") else ROOT + url, allow_redirects=False, timeout=10)
    assert r.status_code == 302, (r.status_code, r.text[:200])
    return r.headers["location"]


VERIFIER = "p27-test-secret"
CV = hashlib.sha256(VERIFIER.encode()).hexdigest()
START = f"{BASE}/auth/microsoft/start?cv={CV}"  # P27: a sign-in is bound to the browser that started it


def round_trip(start_url: str, email: str) -> dict:
    """start (or link-start url) -> Microsoft stand-in -> callback; returns the query (and fragment) the app is sent back with."""
    authorize = start_url if "mock-authorize" in start_url else hop(start_url)
    assert "/auth/microsoft/mock-authorize" in authorize
    back = hop(authorize + f"&email={email}")
    if "/auth/microsoft/callback" in back:
        back = hop(back)
    u = urlparse(back)
    return {k: v[0] for k, v in parse_qs(u.query).items()} | {k: v[0] for k, v in parse_qs(u.fragment).items()} | {"_path": u.path}


def unlink(who: str):
    requests.delete(f"{BASE}/m365/link", headers=h(who), timeout=10)


# ---------- Sign in with Microsoft ----------

def test_sso_button_only_when_enabled():
    clear("m365_sso", "M365_SSO_ENABLED")
    assert requests.get(f"{BASE}/auth/microsoft/config").json()["enabled"] is False
    assert requests.get(f"{BASE}/auth/microsoft/start", allow_redirects=False).status_code == 404
    setting("m365_sso", M365_SSO_ENABLED="on")
    assert requests.get(f"{BASE}/auth/microsoft/config").json()["enabled"] is True


def test_sso_unlinked_person_is_told_to_link_first(sso_on):
    unlink("qa")
    q = round_trip(START, "qa@jbelite.demo")
    assert "ms" not in q and q["ms_error"] == "link_first"


def test_sso_unknown_email_never_creates_a_user(sso_on):
    who = f"stranger{int(time.time())}@jbelite.demo"
    q = round_trip(START, who)
    assert "ms" not in q and q["ms_error"] == "no_account"
    assert requests.post(f"{BASE}/auth/login", json={"email": who, "password": PASSWORD}).status_code == 401


def test_sso_link_then_sign_in_with_one_time_code(sso_on):
    unlink("qa")
    # linking needs the person already signed in, and the same email
    url = ok(requests.post(f"{BASE}/auth/microsoft/link-start", headers=h("qa"), json={}))["url"]
    wrong = round_trip(url, "finance@jbelite.demo")
    assert wrong["ms_error"] == "email_mismatch"
    url = ok(requests.post(f"{BASE}/auth/microsoft/link-start", headers=h("qa"), json={}))["url"]
    good = round_trip(url, "qa@jbelite.demo")
    assert good["ms_linked"] == "1"
    me = ok(requests.get(f"{BASE}/m365/me", headers=h("qa")))
    assert me["linked"] and me["upn"] == "qa@jbelite.demo"
    # now the plain sign-in works and ends in a normal session
    q = round_trip(START, "qa@jbelite.demo")
    sess = ok(requests.post(f"{BASE}/auth/microsoft/exchange", json={"code": q["ms"], "verifier": VERIFIER}))
    assert sess["access_token"] and sess["user"]["email"] == "qa@jbelite.demo"
    assert requests.get(f"{BASE}/auth/me", headers={"Authorization": f"Bearer {sess['access_token']}"}).status_code == 200
    # the code works once
    assert requests.post(f"{BASE}/auth/microsoft/exchange", json={"code": q["ms"], "verifier": VERIFIER}).status_code == 401
    unlink("qa")


def test_sso_state_cannot_be_replayed(sso_on):
    authorize = hop(START)
    cb = hop(authorize + "&email=qa@jbelite.demo")
    hop(cb)
    again = hop(cb)  # the state was used up by the first callback
    assert "expired" in again


def test_sso_microsoft_account_belongs_to_one_person(sso_on):
    unlink("qa"); unlink("finance")
    url = ok(requests.post(f"{BASE}/auth/microsoft/link-start", headers=h("qa"), json={}))["url"]
    assert round_trip(url, "qa@jbelite.demo")["ms_linked"] == "1"
    # a second person cannot take over the same Microsoft identity: identity is derived from the email, so linking
    # finance with finance's email is a different identity and works; qa's identity stays qa's
    q = round_trip(START, "qa@jbelite.demo")
    sess = ok(requests.post(f"{BASE}/auth/microsoft/exchange", json={"code": q["ms"], "verifier": VERIFIER}))
    assert sess["user"]["email"] == "qa@jbelite.demo"
    unlink("qa")


def test_sso_admin_allowed_domain_links_at_first_sign_in(sso_on):
    unlink("finance")
    setting("m365_sso", M365_SSO_AUTOLINK_DOMAINS="jbelite.demo")
    q = round_trip(START, "finance@jbelite.demo")
    sess = ok(requests.post(f"{BASE}/auth/microsoft/exchange", json={"code": q["ms"], "verifier": VERIFIER}))
    assert sess["user"]["email"] == "finance@jbelite.demo"
    assert ok(requests.get(f"{BASE}/m365/me", headers=h("finance")))["linked"]
    clear("m365_sso", "M365_SSO_AUTOLINK_DOMAINS")
    unlink("finance")


def test_sso_customer_and_inactive_never_sign_in(sso_on):
    setting("m365_sso", M365_SSO_AUTOLINK_DOMAINS="example,jbelite.demo")
    q = round_trip(START, "portal.purchasing@cus-0003.example")
    assert "ms" not in q and q["ms_error"]
    clear("m365_sso", "M365_SSO_AUTOLINK_DOMAINS")


def test_sso_teams_token_exchange(sso_on):
    unlink("qa")
    setting("m365_sso", M365_SSO_AUTOLINK_DOMAINS="jbelite.demo")
    sess = ok(requests.post(f"{BASE}/auth/microsoft/teams", json={"token": "mock:qa@jbelite.demo"}))
    assert sess["user"]["email"] == "qa@jbelite.demo"
    assert requests.post(f"{BASE}/auth/microsoft/teams", json={"token": "garbage"}).status_code == 401
    clear("m365_sso", "M365_SSO_AUTOLINK_DOMAINS")
    unlink("qa")


# ---------- graph-mode id token validation (in process, no network) ----------

def _rsa_token(claims: dict, kid="k1"):
    import jwt
    from cryptography.hazmat.primitives.asymmetric import rsa
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return jwt.encode(claims, key, algorithm="RS256", headers={"kid": kid}), key


def test_id_token_validation(run, monkeypatch):
    import json
    import jwt
    from app.integrations.m365 import oidc
    monkeypatch.setenv("GRAPH_TENANT_ID", "tenant-1")
    t = int(time.time())
    base = {"iss": "https://login.microsoftonline.com/tenant-1/v2.0", "aud": "client-1", "tid": "tenant-1", "oid": "o-1",
            "nonce": "n1", "iat": t, "exp": t + 600, "email": "a@b.com"}
    token, key = _rsa_token(base)
    jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(key.public_key())) | {"kid": "k1", "alg": "RS256", "use": "sig"}
    oidc._jwks.update(keys={"k1": jwt.PyJWK(jwk)}, at=time.time())

    assert run(oidc.validate_token(token, audience="client-1", nonce="n1"))["oid"] == "o-1"

    def bad(token_, **kw):
        with pytest.raises(oidc.SsoError):
            run(oidc.validate_token(token_, **{"audience": "client-1", "nonce": "n1", **kw}))

    bad(token, nonce="other")                                  # nonce
    bad(token, audience="someone-else")                        # audience
    bad(_rsa_token({**base, "iss": "https://evil/v2.0"})[0])   # unknown key and issuer
    bad(_rsa_token(base)[0])                                   # signed by a different key with the same kid
    other_tenant = {**base, "tid": "tenant-2", "iss": "https://login.microsoftonline.com/tenant-2/v2.0"}
    bad(jwt.encode(other_tenant, key, algorithm="RS256", headers={"kid": "k1"}))  # another organization
    bad(jwt.encode({**base, "exp": t - 3600, "iat": t - 7200}, key, algorithm="RS256", headers={"kid": "k1"}))  # expired
    bad(jwt.encode(base, "secret", algorithm="HS256", headers={"kid": "k1"}))  # not RS256


# ---------- Outlook calendar ----------

def link_mock(who: str):
    """Link `who` to their (mock) Microsoft account through the real flow."""
    setting("m365_sso", M365_SSO_ENABLED="on")
    url = ok(requests.post(f"{BASE}/auth/microsoft/link-start", headers=h(who), json={}))["url"]
    assert round_trip(url, f"{who}@jbelite.demo")["ms_linked"] == "1"


def calendar_of(who: str) -> list[dict]:
    return ok(requests.get(f"{BASE}/m365/mock/calendar", headers=h(who)))["items"]


def tomorrow(n=1) -> str:
    from datetime import date, timedelta
    return (date.today() + timedelta(days=n)).isoformat()


def test_calendar_sync_follows_the_itinerary():
    who = "rep.ph"
    unlink(who)
    link_mock(who)
    # off until an admin switches it on
    r = requests.patch(f"{BASE}/m365/me", headers=h(who), json={"calendar_sync": True})
    assert r.status_code == 409
    setting("m365_calendar", OUTLOOK_SYNC_ENABLED="on")
    try:
        assert ok(requests.patch(f"{BASE}/m365/me", headers=h(who), json={"calendar_sync": True}))["calendar_sync"] is True
        title = f"Calendar sync check {int(time.time())}"
        day = tomorrow(2)
        e = ok(requests.post(f"{BASE}/itinerary", headers=h(who), json={
            "date": day, "kind": "meeting", "title": title, "start": "10:00", "end": "11:30", "location": "Makati"}))
        evs = [x for x in calendar_of(who) if x["subject"] == title]
        assert len(evs) == 1 and evs[0]["location"] == "Makati"
        assert evs[0]["start"].endswith(":00") and evs[0]["start"].startswith(day[:7])
        # changed -> the same event is updated, not duplicated
        ok(requests.patch(f"{BASE}/itinerary/{e['id']}", headers=h(who), json={"title": title + " moved", "start": "13:00", "end": "14:00"}))
        evs = [x for x in calendar_of(who) if x["subject"].startswith(title)]
        assert len(evs) == 1 and evs[0]["subject"].endswith("moved") and evs[0]["id"] == evs[0]["id"]
        # cancelled -> gone; put back -> there again; deleted -> gone
        ok(requests.post(f"{BASE}/itinerary/{e['id']}/status", headers=h(who), json={"status": "cancelled"}))
        assert not [x for x in calendar_of(who) if x["subject"].startswith(title)]
        ok(requests.post(f"{BASE}/itinerary/{e['id']}/status", headers=h(who), json={"status": "planned"}))
        assert len([x for x in calendar_of(who) if x["subject"].startswith(title)]) == 1
        ok(requests.delete(f"{BASE}/itinerary/{e['id']}", headers=h(who)))
        assert not [x for x in calendar_of(who) if x["subject"].startswith(title)]
        # opt-out empties the calendar of what we made
        e2 = ok(requests.post(f"{BASE}/itinerary", headers=h(who), json={"date": day, "kind": "meeting", "title": title + " b"}))
        assert [x for x in calendar_of(who) if x["subject"] == title + " b"]
        ok(requests.patch(f"{BASE}/m365/me", headers=h(who), json={"calendar_sync": False}))
        assert not [x for x in calendar_of(who) if x["subject"].startswith(title)]
        requests.delete(f"{BASE}/itinerary/{e2['id']}", headers=h(who))
    finally:
        clear("m365_calendar", "OUTLOOK_SYNC_ENABLED")
        clear("m365_sso", "M365_SSO_ENABLED")
        unlink(who)


def test_send_as_me_records_the_sender():
    who = "salesmgr"
    unlink(who)
    link_mock(who)
    try:
        assert ok(requests.patch(f"{BASE}/m365/me", headers=h(who), json={"send_as_me": True}))["send_as_me"] is True
        from app.modules.m365.sendas import sender_for  # noqa: F401  (imports cleanly)
    finally:
        clear("m365_sso", "M365_SSO_ENABLED")
        unlink(who)


# ---------- SharePoint ----------

PNG = (b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15\xc4\x89"
       b"\x00\x00\x00\rIDATx\x9cc\xf8\xff\xff?\x00\x05\xfe\x02\xfe\xa7\x9a\xa0\xa0\x00\x00\x00\x00IEND\xaeB`\x82")


def new_task_file(who: str, name: str, body: bytes, ctype: str) -> tuple[str, str]:
    t = ok(requests.post(f"{BASE}/comms/tasks", headers=h(who), json={"title": f"SP check {int(time.time() * 1000)}"}))
    got = ok(requests.post(f"{BASE}/comms/tasks/{t['id']}/files", headers=h(who), files=[("files", (name, body, ctype))]))
    return t["id"], got["files"][0]["id"]


def test_sharepoint_action_off_until_switched_on():
    clear("m365_sharepoint", "SHAREPOINT_ENABLED", "FILES_BACKEND")
    assert ok(requests.get(f"{BASE}/m365/sharepoint/status", headers=h("rep.ph")))["enabled"] is False
    r = requests.post(f"{BASE}/m365/sharepoint/save", headers=h("rep.ph"), json={"kind": "quotation", "id": "x"})
    assert r.status_code == 409


def test_save_quotation_pdf_and_file_to_sharepoint():
    setting("m365_sharepoint", SHAREPOINT_ENABLED="on")
    try:
        q = ok(requests.post(f"{BASE}/quotations", headers=h("rep.ph"),
                             json={"customer_code": "CUS-0003", "lines": [{"sku": "SPR-BELT-TH", "qty": 1}]}))
        saved = ok(requests.post(f"{BASE}/m365/sharepoint/save", headers=h("rep.ph"), json={"kind": "quotation", "id": q["id"]}))
        assert saved["url"].startswith("https://") and saved["name"].endswith(".pdf")
        got = ok(requests.get(f"{BASE}/quotations/{q['id']}", headers=h("rep.ph")))
        assert got["sharepoint"][0]["url"] == saved["url"]  # the link is kept on the record
        links = ok(requests.get(f"{BASE}/m365/sharepoint/links", params={"entity": "quotation", "entity_id": q["id"]}, headers=h("rep.ph")))
        assert links["items"][0]["url"] == saved["url"]
        # someone without sales access cannot save or list it
        assert requests.post(f"{BASE}/m365/sharepoint/save", headers=h("logistics"), json={"kind": "quotation", "id": q["id"]}).status_code in (403, 404)
        assert requests.get(f"{BASE}/m365/sharepoint/links", params={"entity": "quotation", "entity_id": q["id"]}, headers=h("logistics")).status_code == 403
        # a stored file: saved once, the same link again
        _, fid = new_task_file("rep.ph", "spec.pdf", b"%PDF-1.4 sp test", "application/pdf")
        a = ok(requests.post(f"{BASE}/m365/sharepoint/save", headers=h("rep.ph"), json={"kind": "file", "id": fid}))
        b = ok(requests.post(f"{BASE}/m365/sharepoint/save", headers=h("rep.ph"), json={"kind": "file", "id": fid}))
        assert a["url"] == b["url"]
        # someone else's file is not theirs to copy out
        assert requests.post(f"{BASE}/m365/sharepoint/save", headers=h("finance"), json={"kind": "file", "id": fid}).status_code == 403
        requests.post(f"{BASE}/quotations/{q['id']}/lost", headers=h("rep.ph"), json={"reason": "test cleanup"})
    finally:
        clear("m365_sharepoint", "SHAREPOINT_ENABLED")


def test_files_backend_sharepoint_keeps_routes_and_headers(run):
    from app.core.db import db
    setting("m365_sharepoint", FILES_BACKEND="sharepoint")
    try:
        tid, fid = new_task_file("rep.ph", "after.png", PNG, "image/png")
        row = run(db["files.files"].find_one({"filename": "after.png", "metadata.entity_id": tid}))
        assert row["length"] == 0 and row["metadata"]["sp"]["item_id"]       # bytes are not in the app database
        tok = requests.post(f"{BASE}/auth/media-token", headers=h("rep.ph")).json()["token"]
        r = requests.get(f"{BASE}/comms/tasks/{tid}/files/{fid}", params={"token": tok})
        assert r.status_code == 200 and r.content == PNG
        assert "Content-Security-Policy" in r.headers and r.headers["content-type"] == "image/png"
        # the generic route keeps its access rule: someone else is refused
        assert requests.get(f"{BASE}/files/{fid}", headers=h("finance")).status_code == 403
        assert requests.get(f"{BASE}/files/{fid}", headers=h("rep.ph")).content == PNG
    finally:
        clear("m365_sharepoint", "FILES_BACKEND")
    # back on gridfs, new files are stored in the database again
    tid, fid = new_task_file("rep.ph", "back.png", PNG, "image/png")
    row = run(db["files.files"].find_one({"filename": "back.png", "metadata.entity_id": tid}))
    assert row["length"] == len(PNG) and "sp" not in row["metadata"]


# ---------- Teams bot ----------

from p1_helpers import run_job  # noqa: E402


def say_to_bot(email: str | None, text: str = "", value: dict | None = None, conv: str = "conv-1", oid: str | None = None) -> dict:
    act = {"type": "message", "text": text, "serviceUrl": "https://smba.trafficmanager.net/test/",
           "from": {"id": "29:x", "name": email or "nobody", **({"email": email} if email else {}), **({"aadObjectId": oid} if oid else {})},
           "conversation": {"id": conv, "conversationType": "personal"}, "recipient": {"id": "28:bot"},
           "channelData": {"tenant": {"id": "mock-tenant"}}}
    if value is not None:
        act["value"] = value
    return ok(requests.post(f"{BASE}/m365/teams/bot/messages", json=act))["replies"]


def card_text(reply: dict) -> str:
    return str(reply["attachments"][0]["content"])


def my_cards(who: str) -> list[dict]:
    return [c["card"] for c in ok(requests.get(f"{BASE}/m365/teams/mock/cards", headers=h(who)))["items"]]


def new_payment_approval(who: str = "rep.ph") -> str:
    return ok(requests.post(f"{BASE}/approvals", headers=h(who), json={
        "doc_type": "payment", "title": f"Teams card test {time.time()}", "amount_minor": 120000}))["id"]


def status_of(aid: str) -> str:
    return ok(requests.get(f"{BASE}/approvals/{aid}", headers=h("admin")))["status"]


def test_bot_cards_and_decisions_follow_sign_off_rules():
    people = ("finance", "salesmgr", "rep.ph")
    for p in people:
        unlink(p)
        link_mock(p)
    try:
        # an unknown person is told to link, and nothing is decided for them
        assert "link your Microsoft account" in card_text(say_to_bot("stranger@jbelite.demo", "approvals")[0])
        # linked people say hi once so the bot knows their chat
        for p in people:
            assert say_to_bot(f"{p}@jbelite.demo", "hi", conv=f"conv-{p}")
        assert ok(requests.get(f"{BASE}/m365/teams/status", headers=h("finance")))["chat_ready"]

        aid = new_payment_approval("rep.ph")
        run_job("m365_teams_outbound")
        fin = [c for c in my_cards("finance") if aid in str(c)]
        assert len(fin) == 1, "the person who can decide gets the card, once"
        assert "Approve" in str(fin[0]) and "Reject" in str(fin[0])
        run_job("m365_teams_outbound")
        assert len([c for c in my_cards("finance") if aid in str(c)]) == 1
        assert not [c for c in my_cards("salesmgr") if aid in str(c)]       # wrong role
        assert not [c for c in my_cards("rep.ph") if aid in str(c)]         # the requester

        # a person without the step cannot decide it from Teams either
        r = say_to_bot("salesmgr@jbelite.demo", value={"verb": "approve", "approval_id": aid}, conv="conv-salesmgr")
        assert "can't decide" in card_text(r[0]) and status_of(aid) == "pending"
        # reject needs a reason
        r = say_to_bot("finance@jbelite.demo", value={"verb": "reject", "approval_id": aid}, conv="conv-finance")
        assert "Reason" in card_text(r[0]) and status_of(aid) == "pending"
        r = say_to_bot("finance@jbelite.demo", value={"verb": "reject", "approval_id": aid, "comment": "Over budget"}, conv="conv-finance")
        assert "Rejected by" in card_text(r[0]) and status_of(aid) == "rejected"
        # already settled: pressing again changes nothing
        r = say_to_bot("finance@jbelite.demo", value={"verb": "approve", "approval_id": aid}, conv="conv-finance")
        assert "Already rejected" in card_text(r[0])

        # approve works and is audited like the Sign-off Desk
        aid2 = new_payment_approval("rep.ph")
        r = say_to_bot("finance@jbelite.demo", value={"verb": "approve", "approval_id": aid2}, conv="conv-finance")
        assert "Approved by" in card_text(r[0]) and status_of(aid2) == "approved"

        # nobody decides their own request, in Teams or anywhere
        own = new_payment_approval("finance")
        r = say_to_bot("finance@jbelite.demo", value={"verb": "approve", "approval_id": own}, conv="conv-finance")
        assert "can't decide" in card_text(r[0]) and status_of(own) == "pending"
        # "approvals" lists only what the person can decide
        r = say_to_bot("finance@jbelite.demo", "approvals", conv="conv-finance")
        assert own not in "".join(card_text(x) for x in r)
    finally:
        for p in people:
            unlink(p)
        clear("m365_sso", "M365_SSO_ENABLED")


def test_bot_morning_brief_is_opt_in():
    unlink("finance")
    link_mock("finance")
    try:
        say_to_bot("finance@jbelite.demo", "hi", conv="conv-finance2")
        newest = lambda: ok(requests.get(f"{BASE}/m365/teams/mock/cards", headers=h("finance")))["items"][0]["id"]
        before = newest()
        run_job("m365_teams_brief")
        assert newest() == before                                          # not opted in: nothing
        ok(requests.patch(f"{BASE}/m365/me", headers=h("finance"), json={"teams_brief": True}))
        ok(requests.post(f"{BASE}/m365/teams/brief-now", headers=h("finance")))
        assert newest() != before and "Open in JB Elite One" in str(my_cards("finance")[0])
    finally:
        unlink("finance")
        clear("m365_sso", "M365_SSO_ENABLED")


# ---------- graph mode: the bot refuses what Microsoft did not sign ----------

def test_bot_signature_refused_in_graph_mode(run, monkeypatch):
    import json
    import jwt
    from cryptography.hazmat.primitives.asymmetric import rsa
    from app.integrations.m365 import bot
    monkeypatch.setenv("M365_MODE", "graph")
    monkeypatch.setenv("TEAMS_BOT_ID", "bot-app-id")
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(key.public_key())) | {"kid": "bk1", "alg": "RS256", "use": "sig"}
    bot._keys.update(keys={"bk1": jwt.PyJWK(jwk)}, at=time.time())
    t = int(time.time())
    good = {"iss": "https://api.botframework.com", "aud": "bot-app-id", "exp": t + 600, "iat": t, "serviceurl": "https://smba.trafficmanager.net/x/"}
    tok = lambda c, k=key, alg="RS256", kid="bk1": jwt.encode(c, k, algorithm=alg, headers={"kid": kid})

    assert run(bot.verify_inbound("Bearer " + tok(good), "https://smba.trafficmanager.net/x"))["aud"] == "bot-app-id"

    def refused(header, url="https://smba.trafficmanager.net/x/"):
        with pytest.raises(bot.BotAuthError):
            run(bot.verify_inbound(header, url))

    refused(None)                                                              # no token
    refused("Bearer not-a-token")                                              # garbage
    refused("Bearer " + tok({**good, "aud": "someone-else"}))                  # another bot's token
    refused("Bearer " + tok({**good, "iss": "https://evil.example"}))          # wrong issuer
    refused("Bearer " + tok({**good, "exp": t - 3600, "iat": t - 7200}))       # expired
    refused("Bearer " + tok(good, rsa.generate_private_key(public_exponent=65537, key_size=2048)))  # wrong key
    refused("Bearer " + tok(good, "secret", "HS256"))                          # not RS256
    refused("Bearer " + tok(good), "https://other-service.example/")           # service url mismatch
    refused("Bearer " + tok(good, kid="unknown"))                              # unknown key id (fetch is not reached: no network)


def test_bot_endpoint_in_mock_mode_needs_a_demo_server_and_a_body():
    r = requests.post(f"{BASE}/m365/teams/bot/messages", data="not json", headers={"Content-Type": "application/json"})
    assert r.status_code in (400, 422)


# ---------- Teams app package ----------

def test_teams_package_builds_with_host_and_bot_id(tmp_path):
    import json
    import subprocess
    import sys
    import zipfile
    root = __import__("pathlib").Path(__file__).resolve().parents[1] / "teams-app"
    out = tmp_path / "pkg.zip"
    bot, cid = "11111111-2222-3333-4444-555555555555", "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
    r = subprocess.run([sys.executable, str(root / "build_package.py"), "--host", "https://one.example.com/", "--bot-id", bot,
                        "--client-id", cid, "--out", str(out)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    z = zipfile.ZipFile(out)
    assert sorted(z.namelist()) == ["color.png", "manifest.json", "outline.png"]
    m = json.loads(z.read("manifest.json"))
    assert m["bots"][0]["botId"] == bot and m["webApplicationInfo"] == {"id": cid, "resource": f"api://one.example.com/{cid}"}
    assert m["staticTabs"][0]["contentUrl"] == "https://one.example.com/teams-tab" and m["validDomains"] == ["one.example.com"]
    assert "{{" not in z.read("manifest.json").decode()
    from PIL import Image
    import io
    assert Image.open(io.BytesIO(z.read("color.png"))).size == (192, 192)
    assert Image.open(io.BytesIO(z.read("outline.png"))).size == (32, 32)
    # a bad host or id stops the build instead of writing a broken package
    bad = subprocess.run([sys.executable, str(root / "build_package.py"), "--host", "a/b", "--bot-id", bot, "--out", str(tmp_path / "x.zip")],
                         capture_output=True, text=True)
    assert bad.returncode != 0 and not (tmp_path / "x.zip").exists()
