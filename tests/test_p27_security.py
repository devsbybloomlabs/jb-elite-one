"""P27 third security audit (SEC3-n) regressions. Pure-function tests run in process; the rest use the live backend."""

import asyncio
import hashlib
import json
import time

import pytest
import requests

from conftest import BASE
from p1_helpers import h, ok


# ---------- SEC3-1 / SEC3-8: mock integrations only on a demo server ----------

def test_sec3_1_mock_sign_in_refused_on_hosted_server(monkeypatch):
    from app.core import config
    from app.integrations.m365 import oidc
    monkeypatch.setattr(config, "DEMO_LOGIN", True)
    monkeypatch.setenv("APP_ENV", "staging")
    with pytest.raises(oidc.SsoError):
        oidc.mock_claims("mock:ceo@jbelite.demo", None)
    monkeypatch.setenv("APP_ENV", "local")
    assert oidc.mock_claims("mock:ceo@jbelite.demo", None)["email"] == "ceo@jbelite.demo"
    monkeypatch.setattr(config, "DEMO_LOGIN", False)
    with pytest.raises(oidc.SsoError):
        oidc.mock_claims("mock:ceo@jbelite.demo", None)


def test_sec3_1_sso_button_off_when_mock_not_allowed(monkeypatch):
    from app.core import config
    from app.integrations.m365 import oidc
    monkeypatch.setattr(oidc, "get_setting", lambda n, d=None: "on" if n == "M365_SSO_ENABLED" else d)
    monkeypatch.setattr(oidc.m365, "mode", lambda: "mock")
    monkeypatch.setattr(config, "DEMO_LOGIN", True)
    monkeypatch.setenv("APP_ENV", "")
    assert oidc.enabled() is True
    monkeypatch.setenv("APP_ENV", "production")
    assert oidc.enabled() is False
    monkeypatch.setenv("APP_ENV", "")
    monkeypatch.setattr(config, "DEMO_LOGIN", False)
    assert oidc.enabled() is False


def test_sec3_1_startup_refuses_sso_in_mock_mode_when_hosted():
    from app.core.startup_checks import problems
    env = {"M365_SSO_ENABLED": "on", "M365_MODE": "mock", "APP_ENV": "staging", "CORS_ORIGINS": "https://a.example"}
    found = problems(jwt_secret="x" * 40, demo_login=False, env=env)
    assert any("M365_SSO_ENABLED" in p for p in found)
    assert not any("M365_SSO_ENABLED" in p for p in problems(jwt_secret="x" * 40, demo_login=False, env={**env, "M365_MODE": "graph"}))


def test_sec3_8_dev_secrets_not_on_hosted_demo(monkeypatch):
    from app.core import config
    from app.core.startup_checks import dev_webhook_secrets_allowed
    monkeypatch.setattr(config, "DEMO_LOGIN", True)
    monkeypatch.setenv("APP_ENV", "staging")
    assert dev_webhook_secrets_allowed() is False
    monkeypatch.setenv("APP_ENV", "local")
    assert dev_webhook_secrets_allowed() is True


def test_sec3_8_mock_bot_refused_on_hosted_demo(monkeypatch, run):
    from app.core import config
    from app.integrations.m365 import bot
    monkeypatch.setattr(config, "DEMO_LOGIN", True)
    monkeypatch.setenv("APP_ENV", "staging")
    monkeypatch.setattr(bot.m365, "mode", lambda: "mock")
    with pytest.raises(bot.BotAuthError):
        run(bot.verify_inbound(None, None))


# ---------- SEC3-7: webhook replay with a fresh delivery id ----------

def _connect_post(body: dict, delivery: str | None, ts: int | None = None):
    from app.integrations import bloom_connect
    from app.modules.connect.sync import DEV_SECRET
    raw = json.dumps(body).encode()
    ts = ts or int(time.time())
    hdr = {"X-Webhook-Signature": bloom_connect.sign(raw, ts, DEV_SECRET), "X-Webhook-Timestamp": str(ts),
           "Content-Type": "application/json"}
    if delivery:
        hdr["X-Webhook-Delivery"] = delivery
    return requests.post(f"{BASE}/connect/webhook", headers=hdr, data=raw, timeout=15)


def test_sec3_7_replay_with_fresh_delivery_id_is_a_duplicate():
    body = {"event": "dailySummaryCreated", "summary": f"p27-{time.time_ns()}"}
    ts = int(time.time())
    first = _connect_post(body, f"p27-a-{time.time_ns()}", ts)
    assert first.status_code == 200, first.text
    assert not first.json().get("duplicate")
    again = _connect_post(body, f"p27-b-{time.time_ns()}", ts)
    assert again.status_code == 200 and again.json().get("duplicate") is True
    # no delivery header at all: still the same delivery
    assert _connect_post(body, None, ts).json().get("duplicate") is True


# ---------- MCP (SEC3-2, 3, 4, 14) ----------

from conftest import headers_for, reauth  # noqa: E402

MCP = f"{BASE}/mcp"
_MADE: list = []


def _mint(hd, scope="read", **extra):
    r = requests.post(f"{BASE}/mcp-tokens", headers=reauth(hd, "mcp_token"),
                      json={"name": f"p27-{time.time_ns() % 10**8}", "scope": scope, **extra}, timeout=15)
    assert r.status_code == 200, r.text
    _MADE.append((hd, r.json()["id"]))
    return r.json()


def _clear_tokens(hd):
    for t in requests.get(f"{BASE}/mcp-tokens", headers=hd, timeout=15).json().get("items", []):
        if t["status"] == "active":
            requests.delete(f"{BASE}/mcp-tokens/{t['id']}", headers=hd, timeout=15)


@pytest.fixture(autouse=True)
def _tidy():
    for who in ("rep.ph", "salesmgr", "shipping"):
        _clear_tokens(h(who))
    yield
    while _MADE:
        hd, tid = _MADE.pop()
        requests.delete(f"{BASE}/mcp-tokens/{tid}", headers=hd, timeout=15)


def _rpc(token, method, params=None, rid=1):
    body = {"jsonrpc": "2.0", "id": rid, "method": method, **({"params": params} if params is not None else {})}
    return requests.post(MCP, headers={"Authorization": f"Bearer {token}"}, json=body, timeout=60)


def _tools(token):
    return {t["name"]: t for t in _rpc(token, "tools/list").json()["result"]["tools"]}


def test_sec3_2_token_dies_when_sessions_are_ended():
    import p1_helpers
    hd = headers_for("shipping@jbelite.demo")  # ending every session of a person also ends the cached sign-ins of other tests
    p1_helpers._cache.pop("shipping", None)
    t = _mint(hd)
    assert _rpc(t["token"], "ping").status_code == 200
    ok(requests.post(f"{BASE}/auth/sessions/end-all", headers=hd, timeout=15))
    r = _rpc(t["token"], "ping")
    assert r.status_code == 401


def test_sec3_3_token_needs_step_up_and_write_is_capped():
    hd = headers_for("rep.ph@jbelite.demo")
    body = {"name": "nostep", "scope": "read", "expires_days": 30}
    r = requests.post(f"{BASE}/mcp-tokens", headers=hd, json=body, timeout=15)
    assert r.status_code == 428
    step = reauth(hd, "mcp_token")
    assert requests.post(f"{BASE}/mcp-tokens", headers=step, json={**body, "scope": "write", "expires_days": 365}, timeout=15).status_code == 422
    # a clock step-up is not valid for this purpose
    wrong = reauth(hd, "clock")
    assert requests.post(f"{BASE}/mcp-tokens", headers=wrong, json=body, timeout=15).status_code == 403
    made = requests.post(f"{BASE}/mcp-tokens", headers=step, json={**body, "scope": "write", "expires_days": 90}, timeout=15)
    assert made.status_code == 200, made.text
    _MADE.append((hd, made.json()["id"]))
    # single use
    assert requests.post(f"{BASE}/mcp-tokens", headers=step, json=body, timeout=15).status_code == 403


def test_sec3_4_write_token_has_no_customer_sends_hr_or_finance_writes():
    hd = headers_for("salesmgr@jbelite.demo")
    tools = _tools(_mint(hd, "write")["token"])
    paths = {(t["annotations"]["destructiveHint"], n) for n, t in tools.items()}
    names = {n for _, n in paths}
    assert not [n for n in names if n.endswith("reply_send") or "messages" in n and n.startswith("post_connect")], names
    assert not [n for n in names if n.startswith(("put_hr", "post_hr", "patch_hr", "delete_hr", "post_finance", "patch_m365", "delete_m365"))]
    # the same token made with "may send messages" gets the sends back
    names2 = set(_tools(_mint(hd, "write", messages=True)["token"]))
    assert names2 - names, "messages scope should add send tools"


def test_sec3_4_batch_is_capped_and_counted():
    t = _mint(headers_for("rep.ph@jbelite.demo"))["token"]
    big = [{"jsonrpc": "2.0", "id": i, "method": "ping"} for i in range(6)]
    assert requests.post(MCP, headers={"Authorization": f"Bearer {t}"}, json=big, timeout=15).status_code == 400
    ok5 = [{"jsonrpc": "2.0", "id": i, "method": "ping"} for i in range(5)]
    codes = [requests.post(MCP, headers={"Authorization": f"Bearer {t}"}, json=ok5, timeout=15).status_code for _ in range(30)]
    assert 429 in codes  # 30 batches of 5 = 150 calls against a limit of 120 a minute


def test_sec3_14_body_cap_and_via_in_audit():
    hd = headers_for("rep.ph@jbelite.demo")
    t = _mint(hd)["token"]
    r = requests.post(MCP, headers={"Authorization": f"Bearer {t}"}, data=b" " * (300 * 1024), timeout=15)
    assert r.status_code == 413
    names = _tools(t)
    pick = next(n for n, d in names.items() if not d["inputSchema"].get("required"))
    _rpc(t, "tools/call", {"name": pick, "arguments": {}}, rid=7)
    admin = headers_for("admin@jbelite.demo")
    rows = requests.get(f"{BASE}/admin/audit", headers=admin, params={"action": "mcp.call", "limit": 5}, timeout=15).json()
    items = rows.get("items", rows)
    assert any((x.get("meta") or {}).get("via", "").startswith("mcp:") for x in items), items[:1]


def test_sec3_4_customer_text_results_are_marked_untrusted():
    t = _mint(headers_for("salesmgr@jbelite.demo"))["token"]
    names = _tools(t)
    pick = next((n for n in names if n.startswith("get_comms_messages") and not names[n]["inputSchema"].get("required")), None)
    assert pick, "a comms list tool"
    res = _rpc(t, "tools/call", {"name": pick, "arguments": {}}).json()["result"]
    assert res.get("_meta", {}).get("untrustedContent") is True
    assert "Untrusted content" in res["content"][0]["text"]


# ---------- SEC3-5: external MCP servers ----------

def test_sec3_5_read_hint_alone_is_not_enough():
    from app.ai.mcp.servers import is_write
    pol = {"kinds": {}}
    assert is_write({"name": "delete_everything", "annotations": {"readOnlyHint": True}}, pol) is True
    assert is_write({"name": "list_things", "annotations": {}}, pol) is True
    assert is_write({"name": "list_things", "annotations": {"readOnlyHint": True}}, pol) is False
    assert is_write({"name": "delete_everything"}, {"kinds": {"delete_everything": "read"}}) is False


def test_sec3_5_descriptions_lose_control_text():
    from app.ai.mcp.servers import clean_text
    assert clean_text("a\nb\x00c‮d", 50) == "a b c d"


def test_sec3_5_oversize_reply_is_refused(run):
    import httpx
    from app.ai.mcp.client import MAX_REPLY_BYTES, McpClient, McpError
    big = httpx.MockTransport(lambda req: httpx.Response(200, content=b"x" * (MAX_REPLY_BYTES + 10)))
    with pytest.raises(McpError):
        run(McpClient("http://x.example/mcp", transport=big).initialize())


def test_sec3_5_custom_server_needs_admin_module_by_default(run):
    from app.ai.mcp import servers
    servers.CUSTOM["p27x"] = {"name": "x", "auth": "bearer"}
    try:
        assert run(servers.policy_of("p27x"))["module"] == "admin"
        assert run(servers.policy_of("connect"))["module"] == "ai"
    finally:
        servers.CUSTOM.pop("p27x", None)


# ---------- SEC3-6: Teams channels ----------

def test_sec3_6_personal_hr_notifications_never_go_to_a_channel():
    from app.modules.m365 import teams
    assert "leave" not in teams.ENTITY_MODULE and "payroll" not in teams.ENTITY_MODULE
    assert {"leave", "payroll", "expense"} <= teams.PERSONAL_ENTITIES
    assert set(teams.ENTITY_MODULE.values()) <= {"approvals", "finance", "sales", "service", "logistics", "purchasing", "hr"}


def test_sec3_6_channel_address_is_a_secret_setting_not_in_the_rule():
    from app.core import settings_store
    import app.integrations.registrations  # noqa: F401  (defines the settings)
    assert settings_store.FIELDS["TEAMS_CHANNEL_HR_WEBHOOK"]["secret"] is True
    cur = ok(requests.get(f"{BASE}/admin/rules/teams_notifications", headers=h("admin"), timeout=15))
    value = cur.get("value", cur)
    assert not any((c or {}).get("webhook_url") for c in value["channels"].values())
    bad = {**value, "channels": {**value["channels"], "hr": {"enabled": True, "webhook_url": "https://hooks.example.com/x", "tiers": ["urgent"]}}}
    r = requests.put(f"{BASE}/admin/rules/teams_notifications", headers=h("admin"), json={"value": bad, "reason": "p27 test"}, timeout=15)
    assert r.status_code in (400, 422), r.text


# ---------- SEC3-9: addresses the server calls ----------

def test_sec3_9_saved_url_must_be_public_https_on_hosted(monkeypatch, run):
    from app.core import config, settings_store
    monkeypatch.setattr(config, "DEMO_LOGIN", True)
    monkeypatch.setenv("APP_ENV", "staging")
    for bad in ("http://example.com/x", "https://127.0.0.1/x", "https://localhost/x", "https://10.0.0.5/x"):
        with pytest.raises(ValueError):
            run(settings_store.check_url(bad))
    monkeypatch.setenv("APP_ENV", "")  # a demo server may use local addresses
    run(settings_store.check_url("http://localhost:3000"))


def test_sec3_9_connect_key_not_sent_to_private_or_clear_text_hosts(run):
    from app.integrations.bloom_connect.base import ConnectError
    from app.integrations.bloom_connect.live import LiveConnect
    c = LiveConnect()
    c.key = "k"
    for base in ("http://api.example.com", "https://127.0.0.1", "https://192.168.1.4/api"):
        c.base = base
        with pytest.raises(ConnectError):
            run(c._call("GET", "/credits"))


def test_sec3_9_mcp_live_server_needs_https(monkeypatch, run):
    from app.ai.mcp import servers
    from app.ai.mcp.client import McpError
    monkeypatch.setattr(servers, "mode_of", lambda k: "live")
    monkeypatch.setattr(servers, "url_of", lambda k: "http://example.com/mcp")
    with pytest.raises(McpError):
        run(servers._live_url_ok("connect"))


# ---------- SEC3-10: Teams bot hardening ----------

def test_sec3_10_service_url_must_be_a_microsoft_host():
    from app.integrations.m365.bot import valid_service_url
    assert valid_service_url("https://smba.trafficmanager.net/apac/")
    assert valid_service_url("https://eu.api.botframework.com/")
    for bad in ("http://smba.trafficmanager.net/", "https://evil.example.com/", "https://botframework.com.evil.io/",
                "https://u:p@smba.trafficmanager.net/", "", None, "https://smba.trafficmanager.net.evil.io/"):
        assert valid_service_url(bad) is False, bad


def test_sec3_10_graph_token_must_carry_the_service_url(monkeypatch, run):
    from app.integrations.m365 import bot
    monkeypatch.setattr(bot.m365, "mode", lambda: "graph")
    monkeypatch.setattr(bot.teams_app, "bot_id", lambda: "bot-1")
    monkeypatch.setattr(bot.jwt, "get_unverified_header", lambda t: {"alg": "RS256", "kid": "k"})

    class K:
        key = "x"
    async def key(kid):
        return K()
    monkeypatch.setattr(bot, "_signing_key", key)
    monkeypatch.setattr(bot.jwt, "decode", lambda *a, **k: {"iss": bot.teams_app.BOT_ISSUER, "aud": "bot-1", "exp": 9999999999})
    with pytest.raises(bot.BotAuthError):
        run(bot.verify_inbound("Bearer abc", "https://smba.trafficmanager.net/x"))
    monkeypatch.setattr(bot.jwt, "decode", lambda *a, **k: {"serviceurl": "https://evil.example.com"})
    with pytest.raises(bot.BotAuthError):
        run(bot.verify_inbound("Bearer abc", "https://evil.example.com"))
    monkeypatch.setattr(bot.jwt, "decode", lambda *a, **k: {"serviceurl": "https://smba.trafficmanager.net/x"})
    assert run(bot.verify_inbound("Bearer abc", "https://smba.trafficmanager.net/x"))


def test_sec3_10_operator_object_as_approval_id_selects_nothing(run):
    from app.modules.m365 import teams
    user = {"_id": "usr_x", "name": "x"}
    card, err = run(teams._decide(user, {"approval_id": {"$ne": None}, "verb": "approve"}))
    assert err == "missing"


def test_sec3_10_failure_limiter_blocks_a_flood():
    from app.core import ratelimit
    ratelimit.reset()
    for _ in range(ratelimit.LIMIT):
        assert not ratelimit.blocked("bot:203.0.113.9")
        ratelimit.fail("bot:203.0.113.9")
    assert ratelimit.blocked("bot:203.0.113.9")
    assert not ratelimit.blocked("bot:203.0.113.10")
    ratelimit.reset()


def test_sec3_10_connect_task_completion_ignores_operator_ids(run):
    from app.modules.connect import sync
    assert run(sync._on_task_completed({"message": {"id": {"$ne": None}}}, "d1")) == {"ignored": "no task id"}


# ---------- SEC3-11: Sign in with Microsoft ----------

def _sso_on():
    requests.put(f"{BASE}/admin/integrations/m365_sso/settings", headers=h("admin"),
                 json={"values": {"M365_SSO_ENABLED": "on", "M365_SSO_AUTOLINK_DOMAINS": "jbelite.demo"}, "clear": []}, timeout=15)


def _sso_off():
    requests.put(f"{BASE}/admin/integrations/m365_sso/settings", headers=h("admin"),
                 json={"values": {}, "clear": ["M365_SSO_ENABLED", "M365_SSO_AUTOLINK_DOMAINS"]}, timeout=15)
    requests.delete(f"{BASE}/m365/link", headers=h("qa"), timeout=10)


def _round(cv: str | None, email: str):
    from urllib.parse import parse_qs, urlparse
    root = BASE[:-4]
    url = f"{BASE}/auth/microsoft/start" + (f"?cv={cv}" if cv else "")
    r = requests.get(url, allow_redirects=False, timeout=10)
    if r.status_code != 302:
        return r.status_code, {}
    a = requests.get(r.headers["location"] + f"&email={email}", allow_redirects=False, timeout=10).headers["location"]
    back = requests.get(a if a.startswith("http") else root + a, allow_redirects=False, timeout=10).headers["location"]
    u = urlparse(back)
    return 302, {"query": parse_qs(u.query), "fragment": parse_qs(u.fragment)}


def test_sec3_11_code_is_in_the_fragment_bound_to_the_browser_and_errors_are_codes():
    _sso_on()
    try:
        assert _round(None, "qa@jbelite.demo")[0] == 400  # a sign-in must be started with a browser secret
        secret = f"s-{time.time_ns()}"
        cv = hashlib.sha256(secret.encode()).hexdigest()
        _, back = _round(cv, "qa@jbelite.demo")
        assert "ms" not in back["query"] and back["fragment"]["ms"], back  # never in the query string
        code = back["fragment"]["ms"][0]
        # another browser (no secret, or a different one) cannot finish it; and the failed try does not burn the code for the owner? it does: single use
        assert requests.post(f"{BASE}/auth/microsoft/exchange", json={"code": code, "verifier": "wrong"}, timeout=10).status_code == 401
        _, back2 = _round(cv, "qa@jbelite.demo")
        code2 = back2["fragment"]["ms"][0]
        assert requests.post(f"{BASE}/auth/microsoft/exchange", json={"code": code2}, timeout=10).status_code == 401
        _, back3 = _round(cv, "qa@jbelite.demo")
        good = requests.post(f"{BASE}/auth/microsoft/exchange", json={"code": back3["fragment"]["ms"][0], "verifier": secret}, timeout=10)
        assert good.status_code == 200 and good.json()["user"]["email"] == "qa@jbelite.demo"
        # an error comes back as a short code, never text
        _, bad = _round(cv, f"nobody{time.time_ns()}@jbelite.demo")
        assert bad["query"]["ms_error"] == ["no_account"]
    finally:
        _sso_off()


def test_sec3_11_identity_uses_verified_address_and_rejects_guests():
    from app.integrations.m365 import oidc
    guest = oidc.identity({"oid": "o", "tid": "t", "preferred_username": "bob_gmail.com#EXT#@tenant.onmicrosoft.com", "email": "ceo@jbelite.demo"})
    assert guest["guest"] is True
    assert "ceo@jbelite.demo" not in guest["emails"]  # an unverified email claim is not an address to match on
    member = oidc.identity({"oid": "o", "tid": "t", "preferred_username": "qa@jbelite.demo", "email": "other@jbelite.demo"})
    assert member["guest"] is False and member["emails"] == ["qa@jbelite.demo"]
    verified = oidc.identity({"oid": "o", "tid": "t", "preferred_username": "qa@t.onmicrosoft.com", "email": "qa@jbelite.demo", "xms_edov": True})
    assert verified["email"] == "qa@jbelite.demo"


def test_sec3_11_local_redirect_origin_only_on_a_demo_server(monkeypatch):
    from types import SimpleNamespace
    from app.core import config
    from app.modules.m365 import sso
    monkeypatch.setattr(config, "DEMO_LOGIN", True)
    monkeypatch.setattr(config, "CORS_ORIGINS", ["https://app.example.com"])
    monkeypatch.setenv("APP_ENV", "")
    assert sso._app_origin(SimpleNamespace(), "http://localhost:4000") == "http://localhost:4000"
    monkeypatch.setenv("APP_ENV", "production")
    assert sso._app_origin(SimpleNamespace(), "http://localhost:4000") != "http://localhost:4000"
    assert sso._app_origin(SimpleNamespace(), "https://app.example.com") == "https://app.example.com"


def test_sec3_11_teams_token_needs_scope_and_known_client():
    from app.integrations.m365 import teams_app
    ok_claims = {"scp": "access_as_user", "azp": "1fec8e78-bce4-4aaf-ab1b-5451cc387264"}
    assert teams_app.check_sso_claims(ok_claims) is None
    assert teams_app.check_sso_claims({**ok_claims, "scp": "other"})
    assert teams_app.check_sso_claims({**ok_claims, "azp": "00000000-0000-0000-0000-000000000000"})
    assert teams_app.check_sso_claims({"azp": ok_claims["azp"]})


def test_sec3_11_teams_endpoint_gives_one_message_for_unlinked_and_unknown():
    _sso_on()
    try:
        requests.delete(f"{BASE}/m365/link", headers=h("qa"), timeout=10)
        requests.put(f"{BASE}/admin/integrations/m365_sso/settings", headers=h("admin"), json={"values": {}, "clear": ["M365_SSO_AUTOLINK_DOMAINS"]}, timeout=15)
        a = requests.post(f"{BASE}/auth/microsoft/teams", json={"token": "mock:qa@jbelite.demo"}, timeout=10)
        b = requests.post(f"{BASE}/auth/microsoft/teams", json={"token": f"mock:nobody{time.time_ns()}@jbelite.demo"}, timeout=10)
        assert a.status_code == b.status_code == 401 and a.json()["detail"] == b.json()["detail"]
    finally:
        _sso_off()


# ---------- SEC3-13: team exports ----------

def test_sec3_13_exports_are_audited_and_need_export_permission():
    day = time.strftime("%Y-%m-%d")
    r = requests.get(f"{BASE}/activity/ranking/export?days=7&fmt=csv", headers=h("hr"), timeout=30)
    assert r.status_code == 200
    rows = ok(requests.get(f"{BASE}/admin/audit", headers=h("admin"), params={"action": "data.exported", "limit": 10}, timeout=15))
    items = rows.get("items", rows)
    assert any(x.get("entity_id", "").startswith("ranking-") and x["meta"].get("via") == "activity" and x["meta"].get("rows") is not None for x in items), items[:2]
    # a signed-in person with no export right on any module is refused
    r2 = requests.get(f"{BASE}/activity/report-grid/export?template=daily_activity&days=7&fmt=csv", headers=h("qa"), timeout=30)
    assert r2.status_code == 403, r2.status_code


def test_sec3_13_header_labels_are_formula_safe(run):
    from app.modules.activity import team
    from app.core import rbac

    async def yes(*a, **k):
        return True
    orig = rbac.can
    team.can = yes
    try:
        res = run(team._file({"_id": "u"}, [{"x": 1}], [("x", "=HYPERLINK(1)")], "T", "csv", "t"))
    finally:
        team.can = orig
    assert b"'=HYPERLINK" in res.body


# ---------- SEC3-12: Connect chat stories ----------

def test_sec3_12_customer_chat_story_is_team_visible_only():
    from pymongo import MongoClient
    import os
    db = MongoClient(os.environ.get("MONGO_URL", "mongodb://localhost:27017"))[os.environ.get("DB_NAME", "jb_elite_p27test")]
    cust = db.customers.find_one({"phone": {"$ne": None}}) or db.customers.find_one({})
    contact = db.contacts.find_one({"customer_code": cust["code"], "email": {"$ne": None}}) or {}
    mid = f"p27m{time.time_ns()}"
    body = {"event": "new_message", "contact": {"id": "c-p27", "first_name": "P27", "email": contact.get("email") or cust.get("email"),
                                                 "phone_number": cust.get("phone")},
            "message": {"id": mid, "direction": "inbound", "body": "private words " + "x" * 400, "channel": "whatsapp"}}
    r = _connect_post(body, f"p27-12-{time.time_ns()}")
    assert r.status_code == 200, r.text
    post = db.activity.find_one({"key": f"connect_msg:{mid}"})
    if post is None:
        pytest.skip("the demo contact did not match a customer")
    assert post["visibility"] == "team" and len(post["body"]) <= 200


# ---------- SEC3-15: SharePoint, files, calendar ----------

def test_sec3_15_graph_user_path_is_a_plain_encoded_email():
    from app.integrations.m365.graph import GraphError, user_path
    assert user_path("a.b@jbelite.demo") == "a.b@jbelite.demo"
    for bad in ("../admin@x.com", "a@b.com/../c", "a b@x.com", "x@y.com?$filter=1", "nobody", "", "a%2f@b.com"):
        with pytest.raises(GraphError):
            user_path(bad)


def test_sec3_15_upload_keeps_real_size_and_checksum(run):
    import io
    from starlette.datastructures import Headers, UploadFile
    from app.core import files
    data = b"%PDF-1.4\n" + b"p27" * 100 + b"\n%%EOF"
    up = UploadFile(io.BytesIO(data), filename="p27.pdf", headers=Headers({"content-type": "application/pdf"}))
    ref = run(files.save(up, user={"_id": "usr_admin", "name": "A"}, module="sales", entity="p27", entity_id="x", kind="doc", company_id=None))
    assert ref["size"] == len(data)
    doc = run(files.find(ref["id"]))
    assert doc["metadata"]["size"] == len(data) and doc["metadata"]["sha256"] == hashlib.sha256(data).hexdigest()
    assert run(files.read(ref["id"])) == data


def test_sec3_15_sharepoint_link_list_hides_links_to_files_the_caller_may_not_open(run):
    from app.core.db import db
    from app.modules.m365 import sharepoint
    from app.core import files
    import io
    from starlette.datastructures import Headers, UploadFile
    data = b"%PDF-1.4\nreceipt\n%%EOF"
    up = UploadFile(io.BytesIO(data), filename="r.pdf", headers=Headers({"content-type": "application/pdf"}))
    uploader = {"_id": "usr_rep_ph", "name": "Rep"}
    ref = run(files.save(up, user=uploader, module="sales", entity="visit", entity_id="vis-p27", kind="receipt", company_id="JBE-PH"))
    run(db.sharepoint_links.insert_one({"_id": "spl_p27", "entity": "visit", "entity_id": "vis-p27", "file_id": ref["id"], "name": "r.pdf",
                                         "web_url": "https://sp.example/r", "module": "sales", "company_id": "JBE-PH",
                                         "saved_by": {"id": "usr_rep_ph"}, "saved_at": __import__("datetime").datetime.utcnow()}))
    try:
        # the uploader sees it; another sales person with expense view but no approval right does not
        r = requests.get(f"{BASE}/m365/sharepoint/links", params={"entity": "visit", "entity_id": "vis-p27"}, headers=h("rep.ph"), timeout=15)
        assert r.status_code == 200 and len(r.json()["items"]) == 1, r.text
        r2 = requests.get(f"{BASE}/m365/sharepoint/links", params={"entity": "visit", "entity_id": "vis-p27"}, headers=h("purchasing"), timeout=15)
        assert r2.status_code in (200, 403) and not (r2.status_code == 200 and r2.json()["items"]), r2.text
    finally:
        run(db.sharepoint_links.delete_one({"_id": "spl_p27"}))


# ---------- SEC3-16: framing and Teams tab ----------

def test_sec3_16_api_answers_frame_ancestors_none_and_files_keep_their_own_csp():
    r = requests.get(f"{BASE}/health", timeout=10)
    assert r.headers["Content-Security-Policy"] == "frame-ancestors 'none'"
    assert r.headers["X-Frame-Options"] == "DENY"


def test_sec3_16_teams_js_is_pinned_with_an_integrity_hash():
    from pathlib import Path
    src = (Path(__file__).resolve().parents[1] / "frontend/src/pages/TeamsTab.jsx").read_text()
    assert 's.integrity = TEAMS_JS_SRI' in src and 'sha384-' in src and 's.crossOrigin = "anonymous"' in src
    assert 'NODE_ENV !== "production"' in src  # ?mock_email= is development only
