"""P14E: Ace, the in-app assistant. Tool catalog from the API routes, RBAC filtering, the denylist, and the rule that
every change is proposed and runs only after the same user confirms it. Runs on the mock provider's keyword planner."""

import uuid

import requests
from conftest import BASE, headers_for

from fastapi.routing import APIRoute

ADMIN = "admin@jbelite.demo"
REP = "rep.ph@jbelite.demo"


def chat(h, message, session_id=None):
    r = requests.post(f"{BASE}/ai/agent/chat", headers=h, json={"message": message, "session_id": session_id}, timeout=60)
    assert r.status_code == 200, r.text
    return r.json()


def tool_names(h, **params):
    r = requests.get(f"{BASE}/ai/agent/tools", headers=h, params={"limit": 500, **params}, timeout=30)
    assert r.status_code == 200, r.text
    return {t["name"] for t in r.json()["items"]}, r.json()


# ---------- catalog ----------

def test_catalog_covers_every_api_route():
    from app.ai.agent import catalog as cat
    from app.main import create_app

    app = create_app()
    c = cat.catalog(app)
    routes = {(m, r.path[4:]) for r in app.routes if isinstance(r, APIRoute) and r.path.startswith("/api/")
              for m in r.methods if m not in ("HEAD", "OPTIONS")}
    tools = {(t.method, t.path) for t in c.tools.values()}
    denied = {(d["method"], d["path"][4:]) for d in c.denied}
    assert routes == tools | denied and not (tools & denied)
    assert len(c.tools) > 300
    assert all(d["reason"] for d in c.denied)
    assert all(len(t.name) <= 64 for t in c.tools.values())
    assert len({t.name for t in c.tools.values()}) == len(c.tools)
    # grouped by module, and a tool carries a JSON schema Claude and OpenAI can both take
    t = c.tools["post_comms_tasks"]
    assert t.module == "comms" and t.write and t.input_schema["type"] == "object" and "body" in t.input_schema["properties"]
    g = c.tools["get_finance_invoices"]
    assert not g.write and ("finance", "view") in g.requires and g.input_schema["properties"]["limit"]["type"] == "integer"


def test_denylist_keeps_dangerous_routes_out():
    from app.ai.agent import catalog as cat
    from app.main import create_app

    c = cat.catalog(create_app())
    paths = {(t.method, t.path) for t in c.tools.values()}
    denied = {(d["method"], d["path"][4:]) for d in c.denied}
    never = [("POST", "/auth/login"), ("POST", "/auth/password"), ("POST", "/auth/mfa/disable"),
             ("POST", "/support/teams/webhook"), ("POST", "/marketing/bloom/webhook"), ("PUT", "/admin/rules/{key}"),
             ("POST", "/admin/users"), ("POST", "/admin/users/{uid}/reset-password"), ("POST", "/approvals/{aid}/decide"),
             ("POST", "/ai/reviews/{rid}/resolve"), ("POST", "/ai/decide"), ("POST", "/hr/payroll/runs/{run_id}/paid"),
             ("POST", "/finance/journals"), ("POST", "/finance/payables/{iid}/payments"), ("POST", "/portal/login"),
             ("POST", "/public/inquiry"), ("POST", "/ai/agent/chat")]
    for key in never:
        assert key not in paths, key
        assert key in denied, key
    assert not [p for _, p in paths if p.startswith(("/auth", "/portal", "/public", "/admin/users"))]
    # reads of business data and plain writes stay available
    assert ("GET", "/finance/invoices") in paths and ("POST", "/comms/tasks") in paths and ("GET", "/intel/forecast") in paths


def test_read_post_routes_are_not_writes():
    from app.ai.agent import catalog as cat
    from app.main import create_app

    c = cat.catalog(create_app())
    assert not c.tools["post_help_ask"].write and not c.tools["post_dashboard_ask"].write
    assert c.tools["post_comms_tasks"].write and c.tools["patch_customers_by_code"].write
    assert all(t.write for t in c.tools.values() if t.method in ("PUT", "PATCH", "DELETE"))


# ---------- RBAC ----------

def test_tools_follow_the_users_roles():
    admin_tools, admin_res = tool_names(headers_for(ADMIN))
    rep_tools, rep_res = tool_names(headers_for(REP))
    assert "get_finance_invoices" in admin_tools and "get_finance_invoices" not in rep_tools
    assert "get_customers" in rep_tools and rep_res["total"] < admin_res["total"]
    assert "finance" in admin_res["modules"] and "finance" not in rep_res["modules"]
    assert requests.get(f"{BASE}/ai/agent/tools", timeout=10).status_code == 401


def test_a_role_without_access_gets_no_data_from_ace():
    out = chat(headers_for(REP), "show overdue invoices")
    step = out["steps"][0]
    assert step["ok"] is False and "role" in step["error"].lower()
    assert not out["sources"]


# ---------- reads ----------

def test_ace_reads_as_the_user_and_cites_sources():
    h = headers_for(ADMIN)
    out = chat(h, "show overdue invoices")
    step = out["steps"][0]
    assert step["tool"] == "get_finance_invoices" and step["ok"] and not step["write"]
    assert "invoice" in out["answer"].lower()
    assert out["sources"][0]["link"].startswith("/finance")
    for q, tool in [("what's the forecast", "get_intel_forecast"), ("list my tasks", "get_comms_tasks"),
                    ("any low stock?", "get_inventory_alerts"), ("open tickets", "get_service_tickets"),
                    ("how are we doing, ceo headline", "get_dashboard_ceo")]:
        out = chat(h, q)
        assert out["steps"][0]["tool"] == tool and out["steps"][0]["ok"], (q, out["steps"])


def test_unmatched_request_gets_a_helpful_answer():
    out = chat(headers_for(ADMIN), "zxqv blorp")
    assert out["steps"] == [] and "overdue invoices" in out["answer"]


# ---------- writes need confirmation ----------

def test_a_write_is_proposed_not_run_until_confirmed():
    h = headers_for(ADMIN)
    title = f"P14E call {uuid.uuid4().hex[:8]}"
    out = chat(h, f"create a task to {title}")
    step = out["steps"][0]
    assert step["tool"] == "post_comms_tasks" and step["write"] and step["proposed"] and step["action_id"]
    assert step["args"]["body"]["title"] == title

    def exists():
        r = requests.get(f"{BASE}/comms/tasks", headers=h, params={"q": title, "status": "open"}, timeout=20)
        return any(title in (t.get("title") or "") for t in r.json().get("items", r.json() if isinstance(r.json(), list) else []))

    assert not exists()  # proposing changed nothing
    other = headers_for(REP)
    assert requests.post(f"{BASE}/ai/agent/actions/{step['action_id']}/confirm", headers=other, timeout=10).status_code == 404
    done = requests.post(f"{BASE}/ai/agent/actions/{step['action_id']}/confirm", headers=h, timeout=30)
    assert done.status_code == 200, done.text
    assert done.json()["status"] == "executed" and done.json()["ok"]
    assert exists()
    again = requests.post(f"{BASE}/ai/agent/actions/{step['action_id']}/confirm", headers=h, timeout=10)
    assert again.status_code == 409  # never runs twice


def test_cancel_keeps_the_change_from_running():
    h = headers_for(ADMIN)
    out = chat(h, f"create a task to cancel me {uuid.uuid4().hex[:6]}")
    aid = out["steps"][0]["action_id"]
    assert requests.post(f"{BASE}/ai/agent/actions/{aid}/cancel", headers=h, timeout=10).json()["status"] == "cancelled"
    assert requests.post(f"{BASE}/ai/agent/actions/{aid}/confirm", headers=h, timeout=10).status_code == 409


def test_a_confirmed_write_still_obeys_the_route_rules():
    """Confirmation re-checks the user's role: a proposal for a tool the role may not use fails, nothing runs."""
    from app.core.db import db
    from conftest import run_async

    h = headers_for(REP)
    out = chat(h, f"create a task to check rules {uuid.uuid4().hex[:6]}")
    aid = out["steps"][0]["action_id"]
    # the role loses the permission after the proposal was made: tamper the stored tool to one the role may not use
    run_async(db.ai_agent_actions.update_one({"_id": aid}, {"$set": {"tool": "post_finance_invoices"}}))
    res = requests.post(f"{BASE}/ai/agent/actions/{aid}/confirm", headers=h, timeout=20).json()
    assert res["ok"] is False and res["status"] == "failed"


def test_clock_in_points_to_the_button():
    """P22: clocking needs the person's own passkey or password, so the assistant never proposes it."""
    out = chat(headers_for(ADMIN), "clock me in")
    s = out["steps"][0]
    assert not s.get("proposed") and "passkey or password" in s["say"]


def test_money_and_approvals_cannot_be_asked_for():
    h = headers_for(ADMIN)
    for text in ("approve the pending payment", "run payroll", "post a journal entry"):
        out = chat(h, text)
        assert not any(st.get("proposed") for st in out["steps"]), text


# ---------- sessions ----------

def test_sessions_keep_the_conversation():
    h = headers_for(ADMIN)
    a = chat(h, "list my tasks")
    b = chat(h, "and tickets", session_id=a["session_id"])
    assert b["session_id"] == a["session_id"]
    s = requests.get(f"{BASE}/ai/agent/sessions/{a['session_id']}", headers=h, timeout=10).json()
    assert [t["role"] for t in s["turns"]] == ["user", "assistant", "user", "assistant"]
    assert a["session_id"] in {x["id"] for x in requests.get(f"{BASE}/ai/agent/sessions", headers=h, timeout=10).json()["items"]}
    assert requests.get(f"{BASE}/ai/agent/sessions/{a['session_id']}", headers=headers_for(REP), timeout=10).status_code == 404
    assert requests.delete(f"{BASE}/ai/agent/sessions/{a['session_id']}", headers=h, timeout=10).status_code == 200


def test_message_validation():
    h = headers_for(ADMIN)
    assert requests.post(f"{BASE}/ai/agent/chat", headers=h, json={"message": ""}, timeout=10).status_code == 422
    assert requests.post(f"{BASE}/ai/agent/chat", json={"message": "hi"}, timeout=10).status_code == 401


# ---------- the model path ----------

def test_model_loop_runs_a_read_and_proposes_a_write(run):
    """A scripted provider drives the loop: a read tool, a write tool (proposed, not run), then the final text."""
    from app.ai import provider
    from app.ai import router as ai_router
    from app.ai.agent import service
    from app.core.db import db
    from app.main import create_app

    class Scripted:
        name = "claude"
        routed = False
        model = "scripted"

        def __init__(self):
            self.turns = [
                {"tool": "get_comms_tasks", "input": {"mine": True}, "id": "t1", "text": ""},
                {"tool": "post_comms_tasks", "input": {"body": {"title": "scripted task"}}, "id": "t2", "text": ""},
                {"tool": None, "input": {}, "text": "You have no open tasks. I proposed one for you to confirm."}]
            self.seen = []

        async def tool_call(self, task, system, messages, tools, *, fast=False):
            self.seen.append((task, [t["name"] for t in tools], messages))
            return {**self.turns.pop(0), "usage": {"input_tokens": 1, "output_tokens": 1}, "model": "scripted"}

        async def complete(self, *a, **k):
            raise AssertionError("unused")

        async def structured(self, *a, **k):
            raise AssertionError("unused")

    fake = Scripted()
    provider.set_provider(fake)
    try:
        assert run(ai_router.chat_is_mock()) is False
        app = create_app()
        user = run(db.users.find_one({"email": ADMIN}))
        text, steps = run(service._run_llm(app, user, headers_for(ADMIN)["Authorization"][7:], {"_id": "ace_test", "turns": []},
                                           "what tasks do I have", {t.name: t for t in run(service.cat.available(app, user))}))
        assert text.startswith("You have no open tasks")
        assert [s["tool"] for s in steps] == ["get_comms_tasks", "post_comms_tasks"]
    finally:
        provider.set_provider(None)
    assert steps[0]["write"] is False and steps[1]["proposed"] is True
    assert "find_tools" in fake.seen[0][1] and "get_comms_tasks" in fake.seen[0][1]
    # the tool result went back to the model as a tool_result block in the next turn
    last = fake.seen[1][2][-1]
    assert last["role"] == "user" and last["content"][0]["type"] == "tool_result"
