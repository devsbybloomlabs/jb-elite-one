"""P26C: MCP both ways. Personal access tokens, the JB Elite One MCP server at /api/mcp (RBAC, DENY, scope, audit) and the
MCP client whose servers' tools join the JB AI catalog (mock servers, confirm card for changes, admin policy)."""

import uuid

import pytest
import requests
from conftest import BASE, headers_for, reauth

ADMIN = "admin@jbelite.demo"
REP = "rep.ph@jbelite.demo"
MCP = f"{BASE}/mcp"


_MADE: list[tuple[dict, str]] = []


def make_token(h, scope="read", name=None, **extra):
    r = requests.post(f"{BASE}/mcp-tokens", headers=reauth(h, "mcp_token"), json={"name": name or f"t-{uuid.uuid4().hex[:6]}", "scope": scope, **extra}, timeout=15)
    assert r.status_code == 200, r.text
    _MADE.append((h, r.json()["id"]))
    return r.json()


@pytest.fixture(autouse=True)
def _tidy_tokens():
    yield
    while _MADE:
        h, tid = _MADE.pop()
        requests.delete(f"{BASE}/mcp-tokens/{tid}", headers=h, timeout=15)


def rpc(token, method, params=None, rid=1):
    body = {"jsonrpc": "2.0", "id": rid, "method": method, **({"params": params} if params is not None else {})}
    return requests.post(MCP, headers={"Authorization": f"Bearer {token}"}, json=body, timeout=60)


def tools_of(token):
    r = rpc(token, "tools/list")
    assert r.status_code == 200, r.text
    return {t["name"]: t for t in r.json()["result"]["tools"]}


def call(token, name, args=None):
    r = rpc(token, "tools/call", {"name": name, "arguments": args or {}})
    assert r.status_code == 200, r.text
    return r.json()


# ---------- tokens ----------

def test_token_lifecycle(admin):
    t = make_token(admin, name="lifecycle")
    assert t["token"].startswith("jbmcp_") and t["status"] == "active" and t["scope"] == "read"
    rows = requests.get(f"{BASE}/mcp-tokens", headers=admin, timeout=15).json()["items"]
    mine = next(x for x in rows if x["id"] == t["id"])
    assert "token" not in mine and "hash" not in mine and mine["prefix"] == t["token"][:10]
    assert rpc(t["token"], "ping").status_code == 200
    after = next(x for x in requests.get(f"{BASE}/mcp-tokens", headers=admin, timeout=15).json()["items"] if x["id"] == t["id"])
    assert after["uses"] >= 1 and after["last_used_at"]
    assert requests.delete(f"{BASE}/mcp-tokens/{t['id']}", headers=admin, timeout=15).status_code == 200
    assert rpc(t["token"], "ping").status_code == 401
    assert requests.delete(f"{BASE}/mcp-tokens/{t['id']}", headers=admin, timeout=15).status_code == 404


def test_token_validation_and_ownership(admin):
    bad = requests.post(f"{BASE}/mcp-tokens", headers=admin, json={"name": "x1", "scope": "root"}, timeout=15)
    assert bad.status_code == 422
    assert requests.post(f"{BASE}/mcp-tokens", headers=admin, json={"name": "x1", "expires_days": 9999}, timeout=15).status_code == 422
    assert requests.post(f"{BASE}/mcp-tokens", headers=admin, json={"name": "x1", "modules": ["nope"]}, timeout=15).status_code == 422
    t = make_token(admin, name="not yours")
    rep = headers_for(REP)
    assert requests.delete(f"{BASE}/mcp-tokens/{t['id']}", headers=rep, timeout=15).status_code == 404  # someone else's
    assert t["id"] not in {x["id"] for x in requests.get(f"{BASE}/mcp-tokens", headers=rep, timeout=15).json()["items"]}
    requests.delete(f"{BASE}/mcp-tokens/{t['id']}", headers=admin, timeout=15)


def test_expired_token_is_refused(admin, run):
    from datetime import timedelta
    from app.core.db import db
    from app.core.ids import now
    t = make_token(admin, name="expiring")
    run(db.mcp_tokens.update_one({"_id": t["id"]}, {"$set": {"expires_at": now() - timedelta(minutes=1)}}))
    assert rpc(t["token"], "ping").status_code == 401
    row = next(x for x in requests.get(f"{BASE}/mcp-tokens", headers=admin, timeout=15).json()["items"] if x["id"] == t["id"])
    assert row["status"] == "expired"
    requests.delete(f"{BASE}/mcp-tokens/{t['id']}", headers=admin, timeout=15)


def test_the_endpoint_needs_a_token():
    assert requests.post(MCP, json={"jsonrpc": "2.0", "id": 1, "method": "ping"}, timeout=15).status_code == 401
    assert rpc("jbmcp_not-a-real-token", "ping").status_code == 401
    assert requests.post(MCP, headers=headers_for(ADMIN), json={"jsonrpc": "2.0", "id": 1, "method": "ping"}, timeout=15).status_code == 401  # a sign-in token is not an MCP token
    assert requests.get(MCP, timeout=15).status_code in (401, 405)


# ---------- the server ----------

def test_initialize_and_unknown_method(admin):
    t = make_token(admin)
    r = rpc(t["token"], "initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}}).json()
    assert r["result"]["serverInfo"]["name"] == "jb-elite-one" and "tools" in r["result"]["capabilities"]
    assert rpc(t["token"], "no/such").json()["error"]["code"] == -32601
    note = requests.post(MCP, headers={"Authorization": f"Bearer {t['token']}"}, json={"jsonrpc": "2.0", "method": "notifications/initialized"}, timeout=15)
    assert note.status_code == 202
    requests.delete(f"{BASE}/mcp-tokens/{t['id']}", headers=admin, timeout=15)


def test_tools_list_follows_scope_and_deny(admin):
    ro, rw = make_token(admin, "read"), make_token(admin, "write")
    reads, writes = tools_of(ro["token"]), tools_of(rw["token"])
    assert reads and all(t["annotations"]["readOnlyHint"] for t in reads.values())
    assert set(reads) < set(writes) and any(not t["annotations"]["readOnlyHint"] for t in writes.values())
    assert "get_customers" in reads and reads["get_customers"]["inputSchema"]["type"] == "object"
    denied = requests.get(f"{BASE}/ai/agent/tools", headers=admin, params={"limit": 500}, timeout=30).json()["denied"]
    assert denied > 0
    # DENY holds: sign-in, passwords, approvals decisions, the MCP routes themselves and connected servers' tools are not tools
    forbidden = ("auth", "mcp", "decide", "password", "webhook")
    assert not [n for n in writes if any(f in n for f in forbidden)]
    assert not [n for n in writes if "." in n]
    for t in (ro, rw):
        requests.delete(f"{BASE}/mcp-tokens/{t['id']}", headers=admin, timeout=15)


def test_rbac_holds_for_the_token_owner(admin):
    rep = headers_for(REP)
    a, r = make_token(admin, "write"), make_token(rep, "write")
    ta, tr = tools_of(a["token"]), tools_of(r["token"])
    assert tr and set(tr) < set(ta)
    only_admin = sorted(set(ta) - set(tr))
    assert only_admin
    name = next(n for n in only_admin if n.startswith("get_") and "{" not in n and not ta[n]["inputSchema"].get("required"))
    res = call(r["token"], name)
    assert res["error"]["code"] == -32602  # the rep's token cannot reach what the rep cannot, and does not learn it exists
    for t, h in ((a, admin), (r, rep)):
        requests.delete(f"{BASE}/mcp-tokens/{t['id']}", headers=h, timeout=15)


def test_module_limited_token(admin):
    t = make_token(admin, "read", modules=["sales"])
    names = tools_of(t["token"])
    assert "get_customers" in names and "get_comms_tasks" not in names
    full = tools_of(make_token(admin, "read")["token"])
    assert 0 < len(names) < len(full)
    requests.delete(f"{BASE}/mcp-tokens/{t['id']}", headers=admin, timeout=15)


def test_read_call_runs_as_the_user(admin):
    t = make_token(admin, "read")
    res = call(t["token"], "get_customers", {"limit": 2})["result"]
    assert res["isError"] is False and res["content"][0]["text"].startswith("{")
    bad = call(t["token"], "no_such_tool_at_all")
    assert bad["error"]["code"] == -32602
    requests.delete(f"{BASE}/mcp-tokens/{t['id']}", headers=admin, timeout=15)


def test_write_needs_a_write_token_and_is_audited(admin):
    title = f"MCP task {uuid.uuid4().hex[:6]}"
    ro, rw = make_token(admin, "read", name="ro-audit"), make_token(admin, "write", name="rw-audit")
    args = {"body": {"title": title}}
    refused = call(ro["token"], "post_comms_tasks", args)["result"]
    assert refused["isError"] is True and "read-only" in refused["content"][0]["text"]
    done = call(rw["token"], "post_comms_tasks", args)["result"]
    assert done["isError"] is False and title in done["content"][0]["text"]
    audit = requests.get(f"{BASE}/admin/audit", headers=admin, params={"action": "mcp.call", "entity_id": rw["id"]}, timeout=15).json()["items"]
    assert audit and audit[0]["after"]["tool"] == "post_comms_tasks" and audit[0]["after"]["write"] is True
    refused_audit = requests.get(f"{BASE}/admin/audit", headers=admin, params={"action": "mcp.call", "entity_id": ro["id"]}, timeout=15).json()["items"]
    assert refused_audit and refused_audit[0]["after"]["status"] == 403
    created = requests.get(f"{BASE}/admin/audit", headers=admin, params={"action": "mcp.token_created", "entity_id": rw["id"]}, timeout=15).json()["items"]
    assert created
    for t in (ro, rw):
        requests.delete(f"{BASE}/mcp-tokens/{t['id']}", headers=admin, timeout=15)


def test_token_routes_are_never_agent_tools(admin):
    from app.ai.agent import catalog as cat
    from app.main import create_app
    c = cat.catalog(create_app())
    assert not [t for t in c.tools.values() if t.path.startswith(("/mcp", "/admin/mcp"))]
    denied = {d["path"]: d["reason"] for d in c.denied}
    for p in ("/api/mcp-tokens", "/api/mcp", "/api/admin/mcp/tokens"):
        assert p in denied, p


def test_admin_sees_and_revokes_any_token(admin):
    rep = headers_for(REP)
    t = make_token(rep, "read", name="rep-token")
    rows = requests.get(f"{BASE}/admin/mcp/tokens", headers=admin, timeout=15).json()["items"]
    assert any(x["id"] == t["id"] and x["user_name"] for x in rows)
    assert requests.get(f"{BASE}/admin/mcp/tokens", headers=rep, timeout=15).status_code == 403
    assert requests.delete(f"{BASE}/admin/mcp/tokens/{t['id']}", headers=admin, timeout=15).status_code == 200
    assert rpc(t["token"], "ping").status_code == 401


# ---------- the client: connected servers join the catalog ----------

def test_mock_client_speaks_mcp(run):
    from app.ai.mcp import mock
    from app.ai.mcp.client import McpClient
    c = McpClient("http://mock/mcp", transport=mock.MockTransport("connect"))
    tools = run(c.list_tools())
    assert {t["name"] for t in tools} == {"list_conversations", "get_contact", "send_message"}
    out = run(c.call_tool("list_conversations", {}))
    assert out["ok"] and "Maria" in out["text"]
    assert run(McpClient("http://mock/mcp", transport=mock.MockTransport("connect")).initialize())["name"] == "mock-connect"


def test_connected_tools_join_the_catalog_namespaced(admin):
    r = requests.get(f"{BASE}/ai/agent/tools", headers=admin, params={"q": "conversations", "limit": 50}, timeout=30).json()
    by = {t["name"]: t for t in r["items"]}
    assert "connect.list_conversations" in by and by["connect.list_conversations"]["write"] is False
    allr = requests.get(f"{BASE}/ai/agent/tools", headers=admin, params={"module": "connect"}, timeout=30).json()
    send = next(t for t in allr["items"] if t["name"] == "connect.send_message")
    assert send["write"] is True
    m365 = requests.get(f"{BASE}/ai/agent/tools", headers=admin, params={"module": "m365"}, timeout=30).json()["items"]
    assert {"m365.search_mail", "m365.create_event"} <= {t["name"] for t in m365}


def test_connected_read_runs_and_write_waits_for_confirmation(admin):
    from conftest import BASE as B  # noqa: F401
    r = requests.post(f"{BASE}/ai/agent/chat", headers=admin, json={"message": "list recent conversations"}, timeout=60).json()
    if not r.get("mock"):
        return  # a real AI provider is saved in this database; the keyword planner is not in use
    step = next(s for s in r["steps"] if s.get("tool") == "connect.list_conversations")
    assert step["ok"] and not step.get("proposed") and "Maria" in step["summary"] + str(r["answer"])
    w = requests.post(f"{BASE}/ai/agent/chat", headers=admin, json={"message": "send a whatsapp text saying hello"}, timeout=60).json()
    prop = next(s for s in w["steps"] if s.get("tool") == "connect.send_message")
    assert prop["proposed"] and prop["action_id"]
    assert requests.post(f"{BASE}/ai/agent/actions/{prop['action_id']}/cancel", headers=admin, timeout=15).json()["status"] == "cancelled"
    # confirming runs it through the MCP client
    w2 = requests.post(f"{BASE}/ai/agent/chat", headers=admin, json={"message": "send a whatsapp text saying thanks"}, timeout=60).json()
    p2 = next(s for s in w2["steps"] if s.get("tool") == "connect.send_message")
    done = requests.post(f"{BASE}/ai/agent/actions/{p2['action_id']}/confirm", headers=admin, timeout=30).json()
    assert done["ok"] and done["status"] == "executed"


def test_admin_policy_switches_tools_off(admin):
    url = f"{BASE}/admin/mcp/servers/connect"
    d = requests.get(f"{url}/tools", headers=admin, timeout=15).json()
    assert d["ok"] and {t["name"] for t in d["tools"]} >= {"list_conversations", "send_message"}
    try:
        p = requests.put(f"{url}/policy", headers=admin, json={"denied": ["get_contact"], "kinds": {"list_conversations": "write"}}, timeout=15)
        assert p.status_code == 200
        names = {t["name"]: t for t in requests.get(f"{BASE}/ai/agent/tools", headers=admin, params={"module": "connect"}, timeout=15).json()["items"]}
        assert "connect.get_contact" not in names and names["connect.list_conversations"]["write"] is True
        ro = requests.put(f"{url}/policy", headers=admin, json={"read_only": True}, timeout=15)
        assert ro.status_code == 200
        names = {t["name"] for t in requests.get(f"{BASE}/ai/agent/tools", headers=admin, params={"module": "connect"}, timeout=15).json()["items"]}
        assert "connect.send_message" not in names and "connect.get_contact" in names
    finally:
        requests.put(f"{url}/policy", headers=admin, json={}, timeout=15)
    assert requests.put(f"{url}/policy", headers=headers_for(REP), json={}, timeout=15).status_code == 403


def test_hub_card_tests_the_server(admin):
    r = requests.post(f"{BASE}/admin/integrations/mcp_connect/test", headers=admin, timeout=30).json()
    assert r["result"]["ok"] and "tools" in r["result"]["detail"]
    assert r["status"]["category"] == "MCP"


def test_custom_server_lifecycle(admin):
    key = "t" + uuid.uuid4().hex[:6]
    add = requests.post(f"{BASE}/admin/mcp/servers", headers=admin, json={"key": key, "name": "Test server", "mode": "mock"}, timeout=15)
    assert add.status_code == 200, add.text
    try:
        assert requests.post(f"{BASE}/admin/mcp/servers", headers=admin, json={"key": key, "name": "Again", "mode": "mock"}, timeout=15).status_code == 422
        card = requests.post(f"{BASE}/admin/integrations/mcp_{key}/test", headers=admin, timeout=30).json()
        assert card["result"]["ok"]
        names = {t["name"] for t in requests.get(f"{BASE}/ai/agent/tools", headers=admin, params={"module": key}, timeout=15).json()["items"]}
        assert names == {f"{key}.ping", f"{key}.create_note"}
        bad = requests.post(f"{BASE}/admin/mcp/servers", headers=admin, json={"key": "x y", "name": "Bad", "mode": "mock"}, timeout=15)
        assert bad.status_code == 422
        live = requests.post(f"{BASE}/admin/mcp/servers", headers=admin, json={"key": key + "z", "name": "Live", "mode": "live", "url": "ftp://x"}, timeout=15)
        assert live.status_code == 422
    finally:
        assert requests.delete(f"{BASE}/admin/mcp/servers/{key}", headers=admin, timeout=15).status_code == 200
    assert requests.get(f"{BASE}/admin/integrations/mcp_{key}", headers=admin, timeout=15).status_code == 404
    assert requests.delete(f"{BASE}/admin/mcp/servers/connect", headers=admin, timeout=15).status_code == 404  # built-ins stay


def test_keyword_planner_picks_connected_tools(run):
    """The mock planner (in process, so it holds even when a real AI provider is saved in this database)."""
    from app.ai.agent import catalog as cat
    from app.ai.agent import service
    from app.core.db import db
    from app.main import create_app
    app = create_app()
    user = run(db.users.find_one({"email": ADMIN}))
    tools = {t.name: t for t in run(cat.available(app, user))}
    session = {"_id": "ace_test_p26", "turns": []}
    text, steps = run(service._run_mock(app, user, "unused", session, "list recent conversations", tools))
    assert steps[0]["tool"] == "connect.list_conversations" and steps[0]["ok"] and not steps[0].get("proposed")
    assert "Maria" in text
    _, steps = run(service._run_mock(app, user, "unused", session, "send a whatsapp text saying hello", tools))
    assert steps[0]["tool"] == "connect.send_message" and steps[0]["proposed"] and steps[0]["action_id"]
    assert run(db.ai_agent_actions.find_one({"_id": steps[0]["action_id"]}))["status"] == "proposed"
    _, steps = run(service._run_mock(app, user, "unused", session, "search mail for hello", tools))
    assert steps[0]["tool"] == "m365.search_mail" and steps[0]["ok"]
    run(db.ai_agent_actions.delete_many({"session_id": "ace_test_p26"}))
