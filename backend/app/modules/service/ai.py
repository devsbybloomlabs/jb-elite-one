"""SVC-02 AI troubleshooting and false-urgency detection, AI-03 technical support assistant.

Suggestions draw on the machine's history, past tickets on the same serial or model (with the fix recorded in the
after-work report) and approved knowledge entries. The model only suggests: steps, likely causes and similar
tickets are shown to staff, and a false-urgency flag goes to a service manager (gateway action `false_urgency`,
always human) before any priority changes. Client-facing answers (Teams `technical_query`) only use the client's
own tickets."""

import re
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator

from app.core import quota
from app.ai import gateway, llm, safety
from app.core import audit
from app.core.db import db
from app.core.ids import now
from app.core.rbac import require, scope_filter
from app.modules.common import AI_USER, actor
from app.modules.service import common
from app.modules.service.rules import DEFAULT_REPAIR
from app.modules.service.text import stripped
from app.rules import get

router = APIRouter()
URGENT = ("high", "critical")
MINOR_FIX_HOURS = 4  # resolved faster than this with no parts used counts as a minor job
STOP = {"with", "from", "that", "this", "have", "will", "when", "after", "before", "there", "their", "they", "what",
        "does", "please", "again", "about", "into", "only", "some", "your", "been", "were", "also", "than", "then",
        "handler", "machine", "test", "unit", "units", "issue", "problem", "need", "help", "could", "would", "should"}

STEP = {"type": "object", "additionalProperties": False, "required": ["step", "why"],
        "properties": {"step": {"type": "string"}, "why": {"type": "string"}}}
TRIAGE_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["likely_causes", "steps", "confidence"],
                 "properties": {"likely_causes": {"type": "array", "items": {"type": "string"}},
                                "steps": {"type": "array", "items": STEP}, "confidence": {"type": "number"}}}
ASSIST_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["answer", "steps", "confidence"],
                 "properties": {"answer": {"type": "string"}, "steps": {"type": "array", "items": STEP},
                                "confidence": {"type": "number"}}}
TRIAGE_SYSTEM = (
    "You help JB Elite field service engineers troubleshoot semiconductor test handlers. From the problem, the "
    "machine model, past fixes on the same machine or model and the approved knowledge, list the likely causes "
    "(most likely first) and the troubleshooting steps in order, each with why. Prefer fixes that worked before. "
    "Give a confidence between 0 and 1. " + safety.UNTRUSTED_RULE)
ASSIST_SYSTEM = (
    "You are JB Elite's technical support assistant for semiconductor test handlers. Answer the question in plain "
    "words using only the past fixes and approved knowledge given, then list troubleshooting steps with why. If the "
    "context does not cover it, say an engineer should check on site. Give a confidence between 0 and 1. "
    + safety.UNTRUSTED_RULE)


# ---------- small ticket helpers shared with tickets.py ----------

def event(user: dict | None, kind: str, **kw) -> dict:
    who = actor(user) if user and user.get("_id") else {"id": "ai-gateway", "name": "JB Elite AI"}
    return {"at": now(), "by": who, "type": kind, **kw}


async def new_sla(t: dict, priority: str) -> dict:
    """Fresh SLA clocks for a ticket at a priority (contract tier kept)."""
    tier = (t.get("sla") or {}).get("tier")
    if tier is None and t.get("contract_id"):
        c = await db.service_contracts.find_one({"_id": t["contract_id"]}, {"tier": 1})
        tier = (c or {}).get("tier")
    return await common.sla_due(t["created_at"], priority, tier)


# ---------- context: history, similar tickets, knowledge ----------

def keywords(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9][a-z0-9-]{3,}", (text or "").lower()) if w not in STOP}


def _resolution(t: dict, reports: list[dict]) -> str | None:
    for r in reports:
        bits = [r.get("root_cause"), r.get("actions")]
        txt = ". ".join(b.strip() for b in bits if b and b.strip())
        if txt:
            return txt[:300]
    if t.get("resolution"):
        return str(t["resolution"])[:300]
    notes = t.get("notes") or []
    return notes[-1]["text"][:300] if notes else None


async def context(text: str, *, serial_no: str | None = None, model: str | None = None, company_q: dict | None = None,
                  customer_code: str | None = None, exclude_id: str | None = None) -> dict:
    """Past tickets similar to the text (same serial or model ranks higher) with their fixes, and approved knowledge.
    customer_code limits past tickets to that client (client-facing answers)."""
    words = keywords(text)
    same_model = set()
    if model:
        same_model = {e["serial_no"] async for e in db.installed_equipment.find({"model": model}, {"serial_no": 1}).limit(1000)}
    q = {"status": {"$in": ["resolved", "closed"]}, **(company_q or {})}
    if customer_code:
        q["customer_code"] = customer_code
    if exclude_id:
        q["_id"] = {"$ne": exclude_id}
    scored = []
    async for t in db.tickets.find(q, {"number": 1, "subject": 1, "description": 1, "serial_no": 1, "machine": 1,
                                       "resolution": 1, "notes": 1, "created_at": 1}).sort("created_at", -1).limit(400):
        overlap = len(words & keywords(f"{t.get('subject', '')} {t.get('description', '')}"))
        bonus = 2 if serial_no and t.get("serial_no") == serial_no else \
            1 if (t.get("serial_no") in same_model or (model and (t.get("machine") or {}).get("model") == model)) else 0
        if overlap or (bonus == 2):
            scored.append((overlap * 2 + bonus, t))
    scored.sort(key=lambda x: -x[0])
    top = [t for _, t in scored[:5]]
    reports: dict[str, list] = {}
    if top:
        async for r in db.service_reports.find({"ticket_id": {"$in": [t["_id"] for t in top]}}).sort("created_at", -1):
            reports.setdefault(r["ticket_id"], []).append(r)
    similar = [{"id": t["_id"], "number": t.get("number"), "subject": t.get("subject"),
                "resolution": _resolution(t, reports.get(t["_id"], []))} for t in top]
    kb = []
    if words:
        rx = "|".join(re.escape(w) for w in sorted(words)[:30])
        async for k in db.knowledge.find({"approved": True, "$or": [{"title": {"$regex": rx, "$options": "i"}},
                                                                    {"body": {"$regex": rx, "$options": "i"}}]}).limit(100):
            hits = len(words & keywords(f"{k.get('title', '')} {k.get('body', '')}"))
            if model and model.split()[-1].lower() in (k.get("title") or "").lower():
                hits += 1
            kb.append((hits, k))
    kb.sort(key=lambda x: -x[0])
    manuals = [{"id": k["_id"], "title": k.get("title"), "body": (k.get("body") or "")[:600]} for _, k in kb[:3]]
    return {"similar": similar, "manuals": manuals}


def _prompt(head: list[str], problem: str, label: str, ctx: dict) -> str:
    lines = [*head, f"{label}:", safety.untrusted(problem, label.lower()), "Past fixes:"]
    lines += [f"- Past fix: {s['number']}: {s['subject']} -> {s['resolution']}" for s in ctx["similar"] if s["resolution"]] \
        or ["- none"]
    lines.append("Knowledge:")
    lines += [f"- KB: {m['title']} :: {m['body'][:300]}" for m in ctx["manuals"]] or ["- none"]
    return "\n".join(lines)


# ---------- SVC-02 triage ----------

async def troubleshoot(t: dict, user: dict | None = None) -> dict:
    """Recompute and store the AI suggestions for a ticket. Returns the `ai` block."""
    model = (t.get("machine") or {}).get("model")
    text = f"{t.get('subject', '')}\n{t.get('description', '')}"
    ctx = await context(text, serial_no=t.get("serial_no"), model=model, company_q={"company_id": t["company_id"]},
                        exclude_id=t["_id"])
    prompt = _prompt([f"Subject: {t.get('subject', '')}", f"Model: {model or 'unknown'}",
                      f"Serial: {t.get('serial_no') or 'unknown'}", f"Priority: {t.get('priority')}"],
                     t.get("description") or t.get("subject") or "", "Problem", ctx)
    data = await llm.structured("ticket_triage", TRIAGE_SYSTEM, prompt, TRIAGE_SCHEMA, company_id=t["company_id"],
                                ref=t["_id"])
    if data is None:
        data = {"likely_causes": [], "steps": [{"step": s["resolution"], "why": f"Fixed {s['number']} before"}
                                               for s in ctx["similar"] if s["resolution"]][:3], "confidence": None}
        outcome = {"outcome": "review", "reason": "The AI could not process this ticket"}
    else:
        outcome = await gateway.decide("ticket_triage", confidence=data.get("confidence"),
                                       proposed={"ticket_id": t["_id"], "likely_causes": data["likely_causes"][:5]},
                                       context={"ticket_id": t["_id"]}, company_id=t["company_id"],
                                       summary=f"{t.get('number')}: {t.get('subject', '')}"[:200])
    history = await db.tickets.count_documents({"serial_no": t["serial_no"], "_id": {"$ne": t["_id"]}}) \
        if t.get("serial_no") else 0
    block = {"at": now(), "likely_causes": data.get("likely_causes", [])[:6], "steps": data.get("steps", [])[:8],
             "similar": ctx["similar"], "manuals": [{"id": m["id"], "title": m["title"]} for m in ctx["manuals"]],
             "confidence": data.get("confidence"), "outcome": outcome.get("outcome"),
             "review_id": outcome.get("review_id"), "machine_tickets": history}
    await db.tickets.update_one({"_id": t["_id"]}, {"$set": {f"ai.{k}": v for k, v in block.items()},
                                                    "$push": {"events": event(user, "ai_triage",
                                                                              outcome=outcome.get("outcome"))}})
    saved = await db.tickets.find_one({"_id": t["_id"]}, {"ai": 1})
    return (saved or {}).get("ai") or block


# ---------- SVC-02 false urgency ----------

async def _was_minor(t: dict) -> bool:
    reports = [r async for r in db.service_reports.find({"ticket_id": t["_id"]}, {"severity": 1, "parts_used": 1})]
    if reports:
        return all(r.get("severity") == "minor" for r in reports)
    if t.get("resolved_at") and t.get("created_at"):
        return t["resolved_at"] - t["created_at"] < timedelta(hours=MINOR_FIX_HOURS)
    return False


async def urgency_history(customer_code: str, exclude_id: str | None = None) -> dict:
    q = {"customer_code": customer_code, "status": {"$in": ["resolved", "closed"]},
         "$or": [{"priority": {"$in": list(URGENT)}}, {"priority_requested": {"$in": list(URGENT)}}]}
    if exclude_id:
        q["_id"] = {"$ne": exclude_id}
    past = [t async for t in db.tickets.find(q, {"created_at": 1, "resolved_at": 1, "number": 1})
            .sort("created_at", -1).limit(20)]
    minor = [t for t in past if await _was_minor(t)]
    return {"urgent": len(past), "minor": len(minor), "numbers": [t.get("number") for t in minor][:10]}


async def check_false_urgency(t: dict, user: dict | None = None) -> dict | None:
    """When a ticket is (or is raised to) high/critical and the customer's urgent tickets mostly turned out minor,
    ask a service manager whether to downgrade it. One pending review per ticket."""
    if t.get("priority") not in URGENT or t.get("status") not in common.OPEN_STATUSES:
        return None
    policy = await get("repair_policy", DEFAULT_REPAIR) or DEFAULT_REPAIR
    need = policy.get("false_urgency_min_history", 3)
    h = await urgency_history(t["customer_code"], t["_id"])
    if h["urgent"] < need or h["minor"] * 2 <= h["urgent"]:
        return None
    reason = (f"{h['minor']} of this customer's last {h['urgent']} urgent tickets turned out minor "
              f"({', '.join(n for n in h['numbers'][:5] if n)})")
    claim = await db.tickets.update_one(
        {"_id": t["_id"], "ai.false_urgency.status": {"$ne": "pending"}},
        {"$set": {"ai.false_urgency": {"flag": True, "reason": reason, "review_id": None, "status": "pending",
                                       "from": t["priority"], "at": now()}}})
    if not claim.modified_count:
        return (await db.tickets.find_one({"_id": t["_id"]}, {"ai": 1})).get("ai", {}).get("false_urgency")
    dec = await gateway.decide("false_urgency", confidence=round(h["minor"] / h["urgent"], 2),
                               proposed={"ticket_id": t["_id"], "number": t.get("number"), "from": t["priority"],
                                         "priority": "normal"},
                               context={"ticket_id": t["_id"], "history": h}, company_id=t["company_id"],
                               summary=f"{t.get('number')} {t.get('customer_name')}: marked {t['priority']}, "
                                       f"history suggests normal")
    await db.tickets.update_one({"_id": t["_id"]}, {"$set": {"ai.false_urgency.review_id": dec.get("review_id")},
                                                    "$push": {"events": event(user, "false_urgency_flagged",
                                                                              reason=reason)}})
    if dec["outcome"] == "auto":  # an admin set the action to automatic
        await apply_downgrade(t["_id"], AI_USER, None)
    return (await db.tickets.find_one({"_id": t["_id"]}, {"ai": 1}))["ai"]["false_urgency"]


async def apply_downgrade(tid: str, user: dict, comment: str | None) -> bool:
    t = await db.tickets.find_one({"_id": tid})
    if not t or t.get("priority") not in URGENT:
        return False
    sla = await new_sla(t, "normal")
    res = await db.tickets.update_one(
        {"_id": tid, "priority": t["priority"], "status": {"$in": list(common.OPEN_STATUSES)}},
        {"$set": {"priority": "normal", "priority_requested": t["priority"], "sla": sla,
                  "ai.false_urgency.status": "approved", "updated_at": now()},
         "$push": {"events": event(user, "priority_changed", **{"from": t["priority"], "to": "normal",
                                                                 "reason": "False urgency confirmed"})}})
    if res.modified_count:
        await audit.log(user, "ticket.priority_downgraded", "ticket", tid, before={"priority": t["priority"]},
                        after={"priority": "normal"}, reason=comment or "False urgency confirmed",
                        company_id=t["company_id"])
    return bool(res.modified_count)


@gateway.on_resolved("false_urgency")
async def _false_urgency_resolved(review: dict, approved: bool, final, user: dict):
    tid = (review.get("context") or {}).get("ticket_id")
    if not tid:
        return None
    if approved:
        done = await apply_downgrade(tid, user, review.get("comment"))
        if not done:  # ticket already closed or changed: keep the decision on record
            await db.tickets.update_one({"_id": tid}, {"$set": {"ai.false_urgency.status": "approved"}})
        return {"outcome": "downgraded" if done else "unchanged"}
    await db.tickets.update_one({"_id": tid}, {"$set": {"ai.false_urgency.status": "rejected"},
                                               "$push": {"events": event(user, "false_urgency_rejected",
                                                                         reason=review.get("comment"))}})
    return {"outcome": "kept"}


# ---------- AI-03 assistant ----------

async def assist(question: str, *, serial_no: str | None = None, model: str | None = None,
                 company_q: dict | None = None, customer_code: str | None = None, company_id: str | None = None,
                 task: str = "technical_assist", ref: str | None = None) -> dict:
    ctx = await context(question, serial_no=serial_no, model=model, company_q=company_q, customer_code=customer_code)
    prompt = _prompt([f"Model: {model or 'unknown'}", f"Serial: {serial_no or 'unknown'}"], question, "Question", ctx)
    data = await llm.structured(task, ASSIST_SYSTEM, prompt, ASSIST_SCHEMA, company_id=company_id, ref=ref)
    if data is None:
        data = {"answer": "The assistant is unavailable right now. Past fixes for similar problems are listed below.",
                "steps": [{"step": s["resolution"], "why": f"Fixed {s['number']} before"}
                          for s in ctx["similar"] if s["resolution"]][:3], "confidence": None}
    sources = [{"type": "knowledge", "id": m["id"], "title": m["title"]} for m in ctx["manuals"]] + \
              [{"type": "ticket", "id": s["id"], "number": s["number"], "title": s["subject"],
                "resolution": s["resolution"]} for s in ctx["similar"]]
    return {"answer": data.get("answer", ""), "steps": data.get("steps", [])[:8], "sources": sources,
            "confidence": data.get("confidence"), "model": model, "serial_no": serial_no}


class AssistIn(BaseModel):
    question: str = Field(..., min_length=3, max_length=2000)
    serial_no: str | None = None
    model: str | None = Field(None, max_length=100)

    @field_validator("question", mode="before")
    @classmethod
    def _question(cls, v):
        return stripped(v, name="Question", min_len=3)


@router.post("/ai/assist")
async def ai_assist(body: AssistIn, user: dict = Depends(require("service", "view")), _q: dict = Depends(quota.limit("model_ask", 60, model=True))):
    model = body.model
    if body.serial_no:
        eq = await db.installed_equipment.find_one({"serial_no": body.serial_no, **scope_filter(user)}, {"model": 1})
        if not eq:
            raise HTTPException(404, "Machine not found")
        model = model or eq.get("model")
    res = await assist(body.question, serial_no=body.serial_no, model=model, company_q=scope_filter(user),
                       ref=user["_id"])
    await audit.log(user, "service.ai_assist", "ai_action", None, after={"question": body.question[:300],
                                                                          "serial_no": body.serial_no})
    return res


@router.post("/tickets/{tid}/troubleshoot")
async def run_troubleshoot(tid: str, user: dict = Depends(require("service", "edit")), _q: dict = Depends(quota.limit("model_ask", 60, model=True))):
    t = await common.get_ticket(tid, user)
    block = await troubleshoot(t, user)
    if t.get("priority") in URGENT and not ((t.get("ai") or {}).get("false_urgency") or {}).get("status"):
        await check_false_urgency(t, user)
    saved = await db.tickets.find_one({"_id": tid}, {"ai": 1})
    return saved.get("ai") or block
