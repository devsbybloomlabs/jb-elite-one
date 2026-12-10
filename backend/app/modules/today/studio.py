"""P21 I: the lead studio. A department lead (anyone who signs off: department heads, HR, the CEO) types what they need
to see today, or picks suggested chips, and gets a dashboard made of registry sections they may view.

- The planner only picks section keys, a display and a period. With the mock it matches keywords; with a provider it
  runs the AI task `lead_dashboard` and its answer is filtered to the sections the person may see. Numbers always
  come from the registry and render in fixed components; the AI never writes a figure.
- Views are saved per person in `dashboard_views` (rename, pin, delete); one can be the person's first screen.
- `GET /today/summary?period=day|week|month` compares the period with the one before from `facts.py`, template
  first, and a model may rewrite only the headline (AI task `period_summary`). Every line cites `sources`."""

from __future__ import annotations

import re

from fastapi import APIRouter, Depends, HTTPException, Query
from pymongo.errors import DuplicateKeyError
from pydantic import BaseModel, Field

from app.ai import llm
from app.ai import router as ai_router
from app.core import audit
from app.core.auth import current_user
from app.core.dates import local_today
from app.core.db import db, register_indexes
from app.core.ids import new_id, now
from app.core.rbac import can
from app.modules.today import facts, registry

router = APIRouter(prefix="/today", tags=["today"])

MAX_VIEWS = 20
MAX_SECTIONS = 10
DISPLAY = {"figure": "number", "list": "list", "needs": "list"}
PERIOD_WORDS = {"week": ("week", "weekly", "7 days"), "month": ("month", "monthly", "30 days"), "day": ("today", "daily", "day")}


async def is_lead(user: dict) -> bool:
    roles = set(user.get("role_ids") or [])
    return bool(roles & {"super_admin", "ceo"}) or await can(user, "approvals", "approve")


async def lead_user(user: dict = Depends(current_user)) -> dict:
    if not await is_lead(user):
        raise HTTPException(403, "The lead studio is for people who lead a team")
    return user


@register_indexes
async def ensure_indexes():
    await db.dashboard_views.create_index([("user_id", 1), ("pinned", -1), ("updated_at", -1)])


# ---------- suggestions and planner ----------

def _out_section(s: registry.Section) -> dict:
    return {"key": s.key, "label": s.label, "kind": s.kind, "display": DISPLAY[s.kind], "help": s.help}


@router.get("/studio/suggestions")
async def suggestions(user: dict = Depends(lead_user)):
    """The chips: every section this person may see, figures first."""
    order = {"figure": 0, "list": 1, "needs": 2}
    return {"items": [_out_section(s) for s in sorted(await registry.visible(user), key=lambda s: (order[s.kind], s.label))]}


def _period_of(text: str) -> str:
    t = text.lower()
    for p, words in PERIOD_WORDS.items():
        if any(w in t for w in words) and p != "day":
            return p
    return "day"


def mock_plan(prompt: str, visible: list[registry.Section]) -> list[str]:
    """Keyword planner: a section scores one point per keyword or label word found in the request."""
    text = " " + re.sub(r"[^a-z0-9 ]+", " ", prompt.lower()) + " "
    scored = []
    for s in visible:
        words = set(s.keywords) | {w for w in re.findall(r"[a-z]{4,}", s.label.lower())}
        score = sum(1 for w in words if f" {w}" in text)
        if score:
            scored.append((-score, s.kind != "figure", s.label, s.key))
    return [k for *_, k in sorted(scored)][:MAX_SECTIONS]


PLAN_SYSTEM = ("You arrange a dashboard for a manager. You may only choose section keys from the catalog given, in the "
               "order that best answers the request. Never invent numbers or keys. Reply as JSON.")
PLAN_SCHEMA = {"type": "object", "properties": {
    "title": {"type": "string"}, "period": {"type": "string", "enum": ["day", "week", "month"]},
    "keys": {"type": "array", "items": {"type": "string"}}}, "required": ["keys"]}


class PlanIn(BaseModel):
    prompt: str = Field(..., min_length=2, max_length=400)


@router.post("/studio/plan")
async def plan(body: PlanIn, user: dict = Depends(lead_user)):
    visible = await registry.visible(user)
    by_key = {s.key: s for s in visible}
    keys, title, period, planner = [], None, _period_of(body.prompt), "mock"
    if not await ai_router.chat_is_mock():
        catalog = "\n".join(f"- {s.key}: {s.label} ({s.kind}). {s.help}" for s in visible)
        res = await llm.structured("lead_dashboard", PLAN_SYSTEM, f"Request: {body.prompt}\n\nCatalog:\n{catalog}",
                                   PLAN_SCHEMA, fast=True, ref=f"studio:{user['_id']}")
        if res and isinstance(res.get("keys"), list):
            keys = [k for k in res["keys"] if k in by_key][:MAX_SECTIONS]  # the model may only pick what the person may see
            title, period, planner = res.get("title"), res.get("period") or period, "ai"
    if not keys:
        keys, planner = mock_plan(body.prompt, visible), "mock"
    matched = bool(keys)
    if not keys:  # nothing matched: offer the person's own figures rather than an empty page
        keys = [s.key for s in visible if s.kind == "figure"][:4]
    return {"title": (title or body.prompt.strip().rstrip("?.").capitalize())[:80], "period": period if period in facts.PERIODS else "day",
            "sections": [_out_section(by_key[k]) for k in keys], "planner": planner, "matched": matched}


# ---------- saved views ----------

class ViewIn(BaseModel):
    name: str = Field(..., min_length=1, max_length=80)
    sections: list[str] = Field(..., min_length=1, max_length=MAX_SECTIONS)
    period: str = Field("day", pattern="^(day|week|month)$")
    prompt: str | None = Field(None, max_length=400)


class ViewPatch(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=80)
    sections: list[str] | None = Field(None, min_length=1, max_length=MAX_SECTIONS)
    period: str | None = Field(None, pattern="^(day|week|month)$")
    pinned: bool | None = None
    first: bool | None = None


def _view(d: dict) -> dict:
    return {"id": d["_id"], "name": d["name"], "sections": d["sections"], "period": d.get("period", "day"),
            "prompt": d.get("prompt"), "pinned": d.get("pinned", False), "first": d.get("first", False),
            "updated_at": d.get("updated_at")}


async def _allowed_keys(user: dict, keys: list[str]) -> list[str]:
    ok = {s.key for s in await registry.visible(user)}
    bad = [k for k in keys if k not in ok]
    if bad:
        raise HTTPException(400, f"Not a section you can see: {', '.join(bad)}")
    return list(dict.fromkeys(keys))


async def _mine(vid: str, user: dict) -> dict:
    d = await db.dashboard_views.find_one({"_id": vid, "user_id": user["_id"]})
    if not d:
        raise HTTPException(404, "View not found")
    return d


@router.get("/studio/views")
async def list_views(user: dict = Depends(lead_user)):
    rows = [_view(d) async for d in db.dashboard_views.find({"user_id": user["_id"]}).sort([("pinned", -1), ("updated_at", -1)])]
    return {"items": rows}


@router.post("/studio/views")
async def create_view(body: ViewIn, user: dict = Depends(lead_user)):
    if await db.dashboard_views.count_documents({"user_id": user["_id"]}) >= MAX_VIEWS:
        raise HTTPException(409, f"You can keep {MAX_VIEWS} views; delete one first")
    t = now()
    d = {"_id": new_id("dv"), "user_id": user["_id"], "name": body.name.strip(), "sections": await _allowed_keys(user, body.sections),
         "period": body.period, "prompt": body.prompt, "pinned": False, "first": False, "created_at": t, "updated_at": t}
    await db.dashboard_views.insert_one(d)
    await audit.log(user, "dashboard_view.created", "dashboard_view", d["_id"], after=d)
    return _view(d)


@router.patch("/studio/views/{vid}")
async def update_view(vid: str, body: ViewPatch, user: dict = Depends(lead_user)):
    before = await _mine(vid, user)
    sets = {k: v for k, v in body.model_dump(exclude_none=True).items()}
    if not sets:
        raise HTTPException(400, "Nothing to change")
    if "sections" in sets:
        sets["sections"] = await _allowed_keys(user, sets["sections"])
    if "name" in sets:
        sets["name"] = sets["name"].strip()
    if sets.get("first"):  # one first screen per person
        await db.dashboard_views.update_many({"user_id": user["_id"], "_id": {"$ne": vid}}, {"$set": {"first": False}})
    sets["updated_at"] = now()
    await db.dashboard_views.update_one({"_id": vid}, {"$set": sets})
    after = await _mine(vid, user)
    await audit.log(user, "dashboard_view.updated", "dashboard_view", vid, before=before, after=after)
    return _view(after)


@router.delete("/studio/views/{vid}")
async def delete_view(vid: str, user: dict = Depends(lead_user)):
    before = await _mine(vid, user)
    await db.dashboard_views.delete_one({"_id": vid})
    await audit.log(user, "dashboard_view.deleted", "dashboard_view", vid, before=before)
    return {"ok": True}


async def render_sections(user: dict, keys: list[str]) -> list[dict]:
    """Build the sections the person may still see (a role change since saving simply drops a section)."""
    return await registry.build(user, keys, local_today())


@router.post("/studio/render")
async def render(body: dict, user: dict = Depends(lead_user)):
    keys = [k for k in (body.get("sections") or []) if isinstance(k, str)][:MAX_SECTIONS]
    return {"sections": await render_sections(user, keys)}


@router.get("/studio/views/{vid}/render")
async def render_view(vid: str, user: dict = Depends(lead_user)):
    d = await _mine(vid, user)
    return {**_view(d), "rendered": await render_sections(user, d["sections"])}


async def first_view(user: dict) -> dict | None:
    """The view a lead chose as their first screen, as a screen dict for /api/today (None when they chose none)."""
    d = await db.dashboard_views.find_one({"user_id": user["_id"], "first": True})
    if not d:
        return None
    kinds = {k: registry.SECTIONS[k].kind for k in d["sections"] if k in registry.SECTIONS}
    return {"title": d["name"], "view_id": d["_id"], "figures": [k for k in d["sections"] if kinds.get(k) == "figure"][:4],
            "needs": [k for k in d["sections"] if kinds.get(k) == "needs"],
            "lists": [k for k in d["sections"] if kinds.get(k) == "list"]}


# ---------- intelligent summary ----------

SUMMARY_SYSTEM = ("You write one calm sentence that sums up a manager's period for them, in plain words, no greeting, no "
                  "em dashes, no markdown. Use only the facts given and keep every number exactly as given.")


def _moved_text(f: dict, prev_label: str) -> str:
    if f["delta"] == 0:
        return f"{f['label']}: {f['value']}, the same as {prev_label}."
    word = "up" if f["delta"] > 0 else "down"
    return f"{f['label']}: {f['value']}, {word} from {f['prev']} {prev_label}."


def _good(f: dict) -> bool:
    return (f["delta"] > 0) == (f["good"] == "up")


def template(fs: list[dict], period: str, needs_total: int) -> dict:
    _, now_label, prev_label = facts.PERIODS[period]
    moved = sorted([f for f in fs if f["delta"]], key=lambda f: -abs(f["delta"]) / max(f["prev"], 1))
    if moved:
        top = moved[0]
        headline = (f"{top['label']} {'rose' if top['delta'] > 0 else 'fell'} to {top['value']} in {now_label}, "
                    f"from {top['prev']} {prev_label}.")
    elif any(f["value"] for f in fs):
        headline = f"A steady stretch: nothing moved against {prev_label}."
    else:
        headline = f"Quiet so far: nothing to count yet in {now_label}."
    watch = [f"{f['label']} {'fell' if f['delta'] < 0 else 'rose'} to {f['value']} from {f['prev']}." for f in moved if not _good(f)][:3]
    opened = next((f for f in fs if f["key"] == "tickets_opened"), None)
    resolved = next((f for f in fs if f["key"] == "tickets_resolved"), None)
    if opened and resolved and opened["value"] > resolved["value"]:
        watch.append(f"More service tickets opened ({opened['value']}) than resolved ({resolved['value']}).")
    if needs_total > 3:
        watch.append(f"{needs_total} things wait on you; the first screen shows the top three.")
    return {"headline": headline, "now_label": now_label, "prev_label": prev_label,
            "moved": [{"key": f["key"], "label": f["label"], "value": f["value"], "prev": f["prev"], "delta": f["delta"],
                       "good": _good(f) if f["delta"] else None, "text": _moved_text(f, prev_label), "link": f["link"]}
                      for f in fs],
            "watch": watch}


@router.get("/summary")
async def summary(period: str = Query("week", pattern="^(day|week|month)$"), user: dict = Depends(lead_user)):
    from app.modules.today.router import assemble
    fs = await facts.gather(user, period)
    _, screen = registry.screen_for(user)
    today = await assemble(user, screen)
    out = template(fs, period, today["needs_total"])
    used_ai = False
    if any(f["value"] or f["prev"] for f in fs) and not await ai_router.chat_is_mock():
        lines = "\n".join(f"- {m['text']}" for m in out["moved"])
        text = await llm.complete("period_summary", SUMMARY_SYSTEM, f"Period: {out['now_label']}\n{lines}", fast=True,
                                  ref=f"summary:{user['_id']}:{period}")
        if text and text.strip():
            out["headline"], used_ai = text.strip().replace("—", ","), True
    # one record can back two facts (a ticket both opened and past its SLA); cite it once
    seen, sources = set(), []
    for src in (x for f in fs for x in f["sources"]):
        key = (src.get("type"), src.get("id"))
        if key not in seen:
            seen.add(key)
            sources.append(src)
    return {"period": period, **out, "needs": today["needs"], "sources": sources, "ai": used_ai, "generated_at": now()}


# ---------- weekly digest (optional, rule `lead_summary_digest`) ----------

DEFAULT_DIGEST = {"enabled": False, "period": "week"}


async def seed_rules(db_):
    from app.rules import seed
    await seed(db_, "lead_summary_digest", DEFAULT_DIGEST, category="notifications", label="Lead summary digest",
               description="Send each lead their summary once a week (Monday 07:30) through their notification channels "
                           "(push, email). Off until the client chooses.", placeholder=True)


async def weekly_digest() -> dict:
    """Job: each active lead gets their week's summary headline once per ISO week, when the rule is on."""
    from app.core.notifications import notify
    from app.rules import get
    rule = {**DEFAULT_DIGEST, **(await get("lead_summary_digest", DEFAULT_DIGEST) or {})}
    if not rule.get("enabled"):
        return {"status": "off"}
    period = rule.get("period") if rule.get("period") in facts.PERIODS else "week"
    year, week, _ = local_today().isocalendar()
    sent = 0
    async for u in db.users.find({"active": True, "kind": {"$ne": "customer"}}):
        if not await is_lead(u):
            continue
        key = f"{u['_id']}:{year}-W{week:02d}"
        try:
            await db.lead_digests.insert_one({"_id": key, "at": now()})  # once per person per week, even on reruns
        except DuplicateKeyError:
            continue
        s = await summary(period=period, user=u)
        sent += await notify(title="Your week in short", body=(s["headline"] + " " + " ".join(s["watch"][:2]))[:300],
                             user_ids=[u["_id"]], link="/today", entity="lead_digest", entity_id=key)
    return {"status": "sent", "notified": sent}


def _register_job():
    from app.core import jobs
    jobs.register("lead_summary_digest", weekly_digest, description="Weekly summary for each lead (P21 I)",
                  day_of_week="mon", hour=7, minute=30)


_register_job()
