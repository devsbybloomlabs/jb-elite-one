"""P14D: integrations hub (registry, status, test now, history, monitoring alerts)."""

import os

import requests

from conftest import BASE, headers_for

URL = f"{BASE}/admin/integrations"
SECRET_HINTS = ("sk-", "secret-value")


def get_all(admin):
    r = requests.get(URL, headers=admin, timeout=30)
    assert r.status_code == 200, r.text
    return r.json()


def test_p14d_list_covers_every_adapter(admin):
    data = get_all(admin)
    keys = {i["key"] for i in data["items"]}
    for k in ("m365_mail", "m365_teams", "bloom_connect_api", "bloom_engage", "push", "banks", "couriers", "payroll_tools",
              "market", "machine_exports", "fx", "maps", "transcription", "mongodb", "email_outbox", "ai_mock",
              "ai_anthropic"):
        assert k in keys, k
    s = data["summary"]
    assert s["total"] == len(data["items"])
    assert sum(s[h] for h in ("healthy", "mock", "failing", "degraded", "off", "unknown")) == s["total"]
    for i in data["items"]:
        assert i["mode"] in ("mock", "live", "off")
        assert i["docs"] and i["blurb"]
        for c in i["config"]:
            assert set(c) == {"name", "set"} and isinstance(c["set"], bool)  # names and set/unset only


def test_p14d_never_leaks_config_values(admin):
    body = requests.get(URL, headers=admin, timeout=30).text
    for name in ("JWT_SECRET", "ANTHROPIC_API_KEY", "GRAPH_CLIENT_SECRET", "BLOOM_WEBHOOK_SECRET", "MONGO_URL"):
        val = os.environ.get(name)
        if val and len(val) > 6:
            assert val not in body


def test_p14d_mock_checks_are_green_and_labelled_mock(admin):
    for key in ("mongodb", "banks", "couriers", "payroll_tools", "market", "machine_exports", "transcription", "ai_mock",
                "m365_mail", "bloom_connect_api"):
        r = requests.post(f"{URL}/{key}/test", headers=admin, timeout=60)
        assert r.status_code == 200, r.text
        res = r.json()["result"]
        assert res["ok"], (key, res)
        assert res["latency_ms"] >= 0
        st = r.json()["status"]
        assert st["last_check"]["ok"]
        if st["mode"] == "mock":
            assert st["health"] == "mock"
        assert st["uptime_24h"] is not None


def test_p14d_history_and_audit(admin):
    requests.post(f"{URL}/banks/test", headers=admin, timeout=30)
    h = requests.get(f"{URL}/banks/history", headers=admin, timeout=30).json()["items"]
    assert h and h[0]["by"] == "manual" and h[0]["key"] == "banks"
    a = requests.get(f"{BASE}/admin/audit", params={"action": "integration.test", "entity_id": "banks"}, headers=admin,
                     timeout=30).json()
    assert a["total"] >= 1


def test_p14d_unknown_key_404(admin):
    assert requests.post(f"{URL}/nope/test", headers=admin, timeout=10).status_code == 404
    assert requests.get(f"{URL}/nope/history", headers=admin, timeout=10).status_code == 404


def test_p14d_needs_admin_role():
    h = headers_for("rep.ph@jbelite.demo")
    assert requests.get(URL, headers=h, timeout=10).status_code == 403
    assert requests.post(f"{URL}/banks/test", headers=h, timeout=10).status_code == 403


def test_p14d_inbound_counters_present(admin):
    items = {i["key"]: i for i in get_all(admin)["items"]}
    assert "count_24h" in items["bloom_connect_api"]["inbound"]
    assert "count_24h" in items["m365_teams"]["inbound"]


def test_p14d_failing_live_integration_alerts_once_and_recovers(run):
    """In-process: a live integration that fails twice notifies super admins once; recovery notifies again."""
    from app.core import integrations as hub
    from app.core.db import db

    state = {"ok": False}

    async def check():
        return {"ok": state["ok"], "detail": "boom" if not state["ok"] else "fine"}

    hub.register("p14d_probe", "P14D probe", "Platform", mode_fn=lambda: "live", config_names=["P14D_NOPE"], check=check,
                 docs="d", blurb="b")
    events = []

    async def hook(e):
        events.append(e["type"])

    hub.TRANSITION_HOOKS.append(hook)
    try:
        async def scenario():
            await db.integration_checks.delete_many({"key": "p14d_probe"})
            await db.notifications.delete_many({"entity_id": "p14d_probe"})
            await hub.run_check("p14d_probe", "manual")
            assert events == []  # one failure is not enough
            st = await hub.status("p14d_probe")
            assert st["health"] == "degraded"
            await hub.run_check("p14d_probe", "manual")
            assert events == ["failing"]
            await hub.run_check("p14d_probe", "manual")
            assert events == ["failing"]  # alerted once, not on every failure
            st = await hub.status("p14d_probe")
            assert st["health"] == "failing" and st["config_missing"] == ["P14D_NOPE"]
            state["ok"] = True
            await hub.run_check("p14d_probe", "manual")
            assert events == ["failing", "recovered"]
            st = await hub.status("p14d_probe")
            assert st["health"] == "healthy" and st["last_failure"] and st["uptime_24h"] == 25.0
            n = await db.notifications.count_documents({"entity_id": "p14d_probe"})
            assert n >= 2
            await db.integration_checks.delete_many({"key": "p14d_probe"})
            await db.notifications.delete_many({"entity_id": "p14d_probe"})

        run(scenario())
    finally:
        hub.TRANSITION_HOOKS.remove(hook)
        hub.REGISTRY.pop("p14d_probe", None)


def test_p14d_off_integration_skips_check_and_is_not_alerted(run):
    from app.core import integrations as hub
    from app.core.db import db

    called = []

    async def check():
        called.append(1)
        return {"ok": True, "detail": ""}

    hub.register("p14d_off", "off", "Platform", mode_fn=lambda: "off", config_names=[], check=check, docs="d", blurb="b")
    try:
        res = run(hub.run_check("p14d_off", "manual"))
        assert res["skipped"] and not res["ok"] and not called
        assert run(hub.status("p14d_off"))["health"] == "off"
        run(db.integration_checks.delete_many({"key": "p14d_off"}))
    finally:
        hub.REGISTRY.pop("p14d_off", None)
