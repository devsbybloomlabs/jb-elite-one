"""Integrations hub registry, saved settings and health monitoring (P14D, P16B).

Each adapter package registers itself (see `app/integrations/registrations.py`): a key, a mode function, the config
NAMES it reads (names and set/unset only, never values), the editable `fields` (saved in the app through
`app/core/settings_store.py`), setup `steps` and an async `check`. `run_check` times a check and stores it
in `integration_checks` (TTL), and a scheduled job runs them all. Live integrations that fail repeatedly alert the
super admins once, and say so again when they recover. Mock checks exercise the mock adapter and are labelled mock.
Core never imports modules; modules subscribe to state changes through `on_transition`.
"""

import inspect
import logging
import time
from datetime import timedelta
from typing import Any, Awaitable, Callable

from app.core import jobs, settings_store
from app.core.db import db, register_indexes
from app.core.ids import new_id, now

log = logging.getLogger("integrations")

REGISTRY: dict[str, dict] = {}
TRANSITION_HOOKS: list[Callable[[dict], Awaitable[None]]] = []
CATEGORIES = ["AI", "Microsoft", "Messaging", "Money", "Logistics", "Maps", "Data", "MCP", "Monitoring", "Core"]
DEFAULT_MONITORING = {"enabled": True, "interval_minutes": 15, "alert_after_failures": 2}
SPARK_POINTS = 24


def field(name: str, label: str, *, secret: bool = False, kind: str = "text", choices: list[str] | None = None,
          help: str = "", placeholder: str = "", default: str = "", optional: bool = False, readonly: bool = False,
          generate: bool = False) -> dict:
    """One setting on a card. secret: encrypted, shown masked. choices: a pick list. optional: not counted in the
    "saved" total. readonly: shown as set or unset only (set in the server environment, never from the browser)."""
    return {"name": name, "label": label, "secret": secret, "kind": "choice" if choices else kind, "choices": choices or [],
            "help": help, "placeholder": placeholder, "default": default, "optional": optional, "readonly": readonly,
            "generate": generate}


def register(key: str, name: str, category: str, *, mode_fn: Callable[[], Any], config_names: list[str] | None = None,
             check: Callable[[], Awaitable[dict]], docs: str, blurb: str,
             inbound: Callable[[], Awaitable[dict]] | None = None, icon: str = "plug",
             fields: list[dict] | None = None, steps: list[str] | None = None, links: list[dict] | None = None,
             optional: bool = False, frontend_env: list[str] | None = None):
    """mode_fn returns "mock", "live" or "off" (sync or async). check returns {ok, detail}; latency is measured here.
    inbound (optional) returns {label, last_received, count_24h} for webhook-fed integrations.
    fields (see `field`) are editable on the card and saved through the settings store; steps are the numbered setup
    instructions; links are {label, url} buttons (url may be a function, e.g. a link built from saved settings); optional marks an integration the business can do without;
    frontend_env lists build-time variables of the web app (shown read-only; the browser reports their state)."""
    fields = fields or []
    for f in fields:
        if not f["readonly"]:
            settings_store.define(f["name"], secret=f["secret"], kind=f["kind"])
    names = config_names if config_names is not None else [f["name"] for f in fields]
    REGISTRY[key] = {"key": key, "name": name, "category": category, "mode_fn": mode_fn, "config_names": names,
                     "check": check, "docs": docs, "blurb": blurb, "inbound": inbound, "icon": icon, "fields": fields,
                     "steps": steps or [], "links": links or [], "optional": optional, "frontend_env": frontend_env or []}


def on_transition(fn):
    """Modules register an async fn(event) called when a live integration starts failing or recovers."""
    TRANSITION_HOOKS.append(fn)
    return fn


@register_indexes
async def _indexes():
    await db.integration_checks.create_index([("key", 1), ("at", -1)])
    await db.integration_checks.create_index("at", expireAfterSeconds=30 * 86400)  # ~30 days of history


async def _maybe(v):
    return await v if inspect.isawaitable(v) else v


async def monitoring_config() -> dict:
    from app import rules  # lazy: rules imports core.audit
    return {**DEFAULT_MONITORING, **(await rules.get("integration_monitoring", {}) or {})}


async def mode_of(spec: dict) -> str:
    try:
        return await _maybe(spec["mode_fn"]())
    except Exception:
        log.exception("mode_fn failed for %s", spec["key"])
        return "off"


def config_status(spec: dict) -> list[dict]:
    return [{"name": n, "set": settings_store.has_setting(n)} for n in spec["config_names"]]


def field_status(spec: dict) -> list[dict]:
    """Each field as the browser may see it: secrets masked (first 4 and last 4), never in full."""
    out = []
    for f in spec["fields"]:
        d = settings_store.describe(f["name"])
        row = {"name": f["name"], "label": f["label"], "secret": f["secret"], "kind": f["kind"], "choices": f["choices"],
               "help": f["help"], "placeholder": f["placeholder"], "default": f["default"], "optional": f["optional"],
               "readonly": f["readonly"], "generate": f["generate"], "set": d["set"], "source": d["source"], "masked": d["masked"]}
        row["value"] = None if (f["secret"] or f["readonly"]) else (d["value"] or f["default"])
        out.append(row)
    return out


def saved_counts(fields: list[dict]) -> tuple[int, int]:
    """(fields filled, fields that count) over the editable, non-optional fields."""
    counted = [f for f in fields if not f["optional"]]
    return sum(1 for f in counted if f["set"]), len(counted)


async def run_check(key: str, triggered_by: str = "schedule") -> dict:
    """Run one check now and store it. Never raises; a failing check is a result."""
    spec = REGISTRY[key]
    mode = await mode_of(spec)
    t0 = time.perf_counter()
    if mode == "off":
        res = {"ok": False, "detail": "Off: add the settings on this card and switch it on.", "skipped": True}
    else:
        try:
            res = await spec["check"]() or {}
            # FLOW3-5: a check may say "skipped": the feature is switched off, which is not a failure
            res = {"ok": bool(res.get("ok")) and not res.get("skipped"), "detail": str(res.get("detail", ""))[:400],
                   **({"skipped": True} if res.get("skipped") else {})}
        except Exception as e:  # a failing check is the point of the page
            res = {"ok": False, "detail": f"{type(e).__name__}: {str(e)[:300]}"}
    latency = round((time.perf_counter() - t0) * 1000)
    row = {"_id": new_id("chk"), "key": key, "at": now(), "mode": mode, "ok": res["ok"], "detail": res["detail"],
           "latency_ms": latency, "by": triggered_by, "skipped": bool(res.get("skipped"))}
    await db.integration_checks.insert_one(row)
    await _after_check(spec, row)
    return {k: v for k, v in row.items() if k != "_id"}


async def _after_check(spec: dict, row: dict):
    """Alert on a live integration's second straight failure (rule) and again when it recovers."""
    if row["mode"] != "live" or row["skipped"]:
        return
    cfg = await monitoring_config()
    need = max(1, int(cfg["alert_after_failures"]))
    recent = await db.integration_checks.find({"key": spec["key"], "skipped": {"$ne": True}}, {"ok": 1}) \
        .sort("at", -1).limit(need + 1).to_list(need + 1)
    streak = 0
    for r in recent:
        if r["ok"]:
            break
        streak += 1
    event = None
    if not row["ok"] and streak == need:
        event = {"type": "failing", "key": spec["key"], "name": spec["name"], "detail": row["detail"], "failures": streak}
    elif row["ok"] and len(recent) > 1 and not recent[1]["ok"]:
        # recovered, but only say so if we had alerted (the streak before this success reached the threshold)
        prior = 0
        for r in recent[1:]:
            if r["ok"]:
                break
            prior += 1
        if prior >= need:
            event = {"type": "recovered", "key": spec["key"], "name": spec["name"], "detail": row["detail"]}
    if not event:
        return
    from app.core import notifications
    failing = event["type"] == "failing"
    try:
        await notifications.notify(
            title=f"{spec['name']} is failing" if failing else f"{spec['name']} is back",
            body=(f"{event['failures']} checks in a row failed. Last error: {row['detail']}" if failing
                  else "The latest health check passed."),
            tier="admin", roles=["super_admin"], link="/admin/integrations", entity="integration", entity_id=spec["key"])
    except Exception:
        log.exception("integration alert failed")
    for hook in TRANSITION_HOOKS:
        try:
            await hook(event)
        except Exception:
            log.exception("integration hook failed")


def _uptime(rows: list[dict]) -> float | None:
    rows = [r for r in rows if not r.get("skipped")]
    return round(100 * sum(1 for r in rows if r["ok"]) / len(rows), 1) if rows else None


async def status(key: str) -> dict:
    spec = REGISTRY[key]
    mode = await mode_of(spec)
    t = now()
    week = await db.integration_checks.find({"key": key, "at": {"$gte": t - timedelta(days=7)}, "skipped": {"$ne": True}},
                                            {"_id": 0}).sort("at", -1).to_list(2000)
    day = [r for r in week if r["at"] >= t - timedelta(days=1)]
    newest = await db.integration_checks.find_one({"key": key}, {"_id": 0}, sort=[("at", -1)])
    last = week[0] if week else newest
    last_ok = next((r for r in week if r["ok"]), None)
    last_fail = next((r for r in week if not r["ok"]), None)
    lat = [r["latency_ms"] for r in week if r["ok"]]
    cfg = config_status(spec)
    fields = field_status(spec)
    filled, total = saved_counts(fields)
    if mode == "off" or (newest and newest.get("skipped")):  # FLOW3-5: switched off reads Off, never Failing
        health = "off"
    elif not last:
        health = "unknown"
    elif not last["ok"]:
        recent_fails = 0
        for r in week:
            if r["ok"]:
                break
            recent_fails += 1
        health = "failing" if recent_fails >= int((await monitoring_config())["alert_after_failures"]) else "degraded"
    else:
        health = "mock" if mode == "mock" else "healthy"
    inbound = None
    if spec["inbound"]:
        try:
            inbound = await spec["inbound"]()
        except Exception:
            inbound = None
    return {
        "key": key, "name": spec["name"], "category": spec["category"], "icon": spec["icon"], "blurb": spec["blurb"],
        "docs": spec["docs"], "mode": mode, "health": health, "config": cfg, "fields": fields, "steps": spec["steps"],
        "links": [l for l in ({**l, "url": l["url"]()} if callable(l["url"]) else l for l in spec["links"]) if l["url"]], "optional": spec["optional"], "frontend_env": spec["frontend_env"],
        "fields_saved": filled, "fields_total": total,
        "config_missing": [c["name"] for c in cfg if not c["set"]],
        "last_check": last, "last_success": last_ok["at"] if last_ok else None,
        "last_failure": last_fail["at"] if last_fail else None,
        "uptime_24h": _uptime(day), "uptime_7d": _uptime(week),
        "avg_latency_ms": round(sum(lat) / len(lat)) if lat else None,
        "sparkline": [r["latency_ms"] for r in reversed(week[:SPARK_POINTS])],
        "inbound": inbound,
    }


async def status_all() -> dict:
    items = [await status(k) for k in REGISTRY]
    summary = {"total": len(items)}
    for h in ("healthy", "mock", "failing", "degraded", "off", "unknown"):
        summary[h] = sum(1 for i in items if i["health"] == h)
    summary["connected"] = summary["healthy"]
    summary["to_set_up"] = sum(1 for i in items if i["health"] in ("off", "unknown") and not i["optional"])
    return {"items": items, "summary": summary, "categories": CATEGORIES}


async def history(key: str, limit: int = 100) -> list[dict]:
    return await db.integration_checks.find({"key": key}, {"_id": 0}).sort("at", -1).limit(limit).to_list(limit)


async def sweep() -> dict:
    """Scheduled: check every integration that has not been checked within the rule's interval."""
    cfg = await monitoring_config()
    if not cfg["enabled"]:
        return {"skipped": "monitoring is switched off"}
    cutoff = now() - timedelta(minutes=int(cfg["interval_minutes"]) - 1)
    ran = failed = 0
    for key in REGISTRY:
        if await db.integration_checks.find_one({"key": key, "at": {"$gte": cutoff}}, {"_id": 1}):
            continue
        res = await run_check(key, "schedule")
        ran += 1
        failed += 0 if res["ok"] or res.get("skipped") else 1
    return {"checked": ran, "failed": failed}


jobs.register("integration_health", sweep, description="Integration health checks (P14D)", ttl=300, minute="*/5")
