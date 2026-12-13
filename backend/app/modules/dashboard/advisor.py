"""CEO-07 / AI-06 Management Advisor behind `POST /dashboard/ask`.

The question picks topics (keyword intents, deterministic). For those topics we build a facts block from the
dashboard figures, the CEO headline (target and forecast) and the top records behind them, each tagged with a
`[type:id]` reference. The model (`llm.structured("management_advice")`, mock by default) writes the answer and
recommended actions from the facts and lists the references it used; we only return sources whose reference
appeared in the facts, so a citation always points at a real record. If the model call fails, the v1 keyword
answer is returned instead."""

import re
from datetime import date, timedelta

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.core import quota
from app.ai import gateway, llm
from app.core import audit
from app.core.dates import local_today
from app.core.db import db
from app.core.rbac import can, require, scope_filter
from app.modules.dashboard import ceo, common as c
from app.modules.dashboard import router as v1
from app.modules.common import PhpConverter

router = APIRouter(tags=["dashboard"])
SCHEMA = {"type": "object", "properties": {
    "answer": {"type": "string"},
    "recommendations": {"type": "array", "items": {"type": "object", "properties": {
        "text": {"type": "string"}, "ref": {"type": "string"}}, "required": ["text"]}},
    "cited": {"type": "array", "items": {"type": "string"}},
    "confident": {"type": "boolean"},
    "confidence": {"type": "number"}}, "required": ["answer", "recommendations", "cited", "confident"]}
SYSTEM = ("You are JB Elite's management advisor for the CEO. Answer the question in plain language (3-5 sentences) "
          "using only the facts given; copy figures exactly, in PHP. Then recommend up to 4 concrete actions. Every "
          "record you rely on has a reference like [opportunity:opp_123]: put the references you used in `cited`, and "
          "the one behind each recommendation in its `ref`. Never invent figures, names or references. If the facts "
          "do not answer the question, say so and set confident to false.")
REF_RX = re.compile(r"\[([a-z_]+):([^\]\s]+)\]")
TOPIC_ORDER = ["target", "sales", "late", "deliveries", "quotes", "pos", "inventory", "pipeline", "finance", "service",
               "competitors"]


class AskIn(BaseModel):
    question: str = Field(..., min_length=3, max_length=500)


class Facts:
    def __init__(self):
        self.lines: list[str] = []
        self.sources: dict[str, dict] = {}

    def add(self, line: str):
        self.lines.append(line)

    def rec(self, tag: str, src: dict, text: str):
        ref = f"{src['type']}:{src['id']}"
        self.sources[ref] = src
        self.lines.append(f"{tag} [{ref}] {text}")

    def text(self) -> str:
        return "\n".join(self.lines)


def _opp_source(o: dict, intel: bool) -> dict:
    """Opportunity citation: the deal itself on /intel/deals for intel users, else the customer page (said so)."""
    label = f"{o.get('number')} {o.get('customer_name')}"
    if intel:
        from app.modules.intel.forecast import opp_link
        return {"type": "opportunity", "id": o["_id"], "label": label, "link": opp_link(o["_id"])}
    return c.source("opportunity", o["_id"], f"{label} (customer page)", customer_code=o.get("customer_code"))


async def _target_facts(user: dict, fx: Facts, f: c.Filters):
    """Bookings vs target, the reps and customers behind the gap, and the deals to push."""
    php = PhpConverter()
    head, extra = await ceo.headline(user, f, {})
    today = local_today()
    s, e = date.fromisoformat(f.start), date.fromisoformat(f.end)
    elapsed = max(1, min((today - s).days + 1, (e - s).days))
    span = (e - s).days
    for h in head:
        bits = [f"actual {c.peso(h['value_minor'])}"]
        if h.get("target_minor"):
            bits.append(f"target {c.peso(h['target_minor'])}")
            if h["key"] == "bookings" and s <= today < e:
                bits.append(f"pace target to date {c.peso(int(h['target_minor'] * elapsed / span))}")
        if h.get("forecast_minor") is not None:
            bits.append(f"forecast {c.peso(h['forecast_minor'])}")
        fx.add(f"HEADLINE {h['key']}: " + "; ".join(bits))
    bk = head[0]
    if bk.get("target_minor"):
        gap = bk["target_minor"] - bk["value_minor"]
        fx.add(f"GAP bookings: {c.peso(max(gap, 0))} short of target ({c.pct(bk['value_minor'], bk['target_minor'])}% reached)"
               if gap > 0 else f"GAP bookings: above target by {c.peso(-gap)}")
    reps = extra["rep_targets"]
    by_rep = extra["bookings"]["by_rep"]
    rows = sorted(({"id": uid, "name": r["name"], "target": r["target_minor"],
                    "actual": (by_rep.get(uid) or {}).get("php_minor", 0)} for uid, r in reps.items()),
                  key=lambda x: x["actual"] - x["target"])
    for r in [x for x in rows if not x["name"].startswith("Test ")][:3]:  # SVC-07: leave test accounts out of answers
        if r["actual"] < r["target"]:
            fx.rec("REP", c.source("rep", r["id"], r["name"]),
                   f"{r['name']}: actual {c.peso(r['actual'])}; target {c.peso(r['target'])}; "
                   f"gap {c.peso(r['target'] - r['actual'])}")
    # customers buying less than at the same point of the previous period
    prev_s = (s - timedelta(days=span)) if f.period != "month" else date(s.year - (s.month == 1), (s.month - 2) % 12 + 1, 1)
    prev_f = c.Filters(**{**f.__dict__, "start": prev_s.isoformat(),
                          "end": (prev_s + timedelta(days=elapsed)).isoformat()})
    prev = (await ceo.bookings(prev_f, {}, php))["by_customer"]
    now_c = extra["bookings"]["by_customer"]
    drops = sorted(((code, p["name"], (now_c.get(code) or {}).get("php_minor", 0), p["php_minor"]) for code, p in prev.items()),
                   key=lambda x: x[2] - x[3])
    for code, name, cur, before in drops[:3]:
        if cur < before:
            fx.rec("CUSTOMER", c.source("customer", code, name),
                   f"{name}: this period {c.peso(cur)}; same point last period {c.peso(before)}; change {c.peso(cur - before)}")
    # open deals to push, largest first
    deals = []
    async for o in db.opportunities.find({**c.co_match(f), "stage": {"$in": ["quoted", "rfq"]}},
                                         {"number": 1, "title": 1, "customer_code": 1, "customer_name": 1, "stage": 1,
                                          "value_minor": 1, "currency": 1, "owner": 1, "expected_close": 1}):
        if o.get("expected_close") and not (f.start <= o["expected_close"] < f.end):
            continue
        deals.append((await php(o.get("value_minor"), o.get("currency")), o))
    deals.sort(key=lambda x: -x[0])
    intel = await can(user, "intel", "view")
    for v, o in deals[:3]:
        fx.rec("DEAL", _opp_source(o, intel),
               f"{o.get('number')} {o.get('customer_name')} (owner {(o.get('owner') or {}).get('name', 'unassigned')}): "
               f"{o['stage']}, {c.peso(v)}")


def _late_facts(m: dict, fx: Facts):
    """The same oldest late orders the v1 answer names, so the text and the citations agree."""
    today = local_today()
    for x in [x for x in m["deliveries"]["items"] if x["late"]][:3]:
        days = (today - date.fromisoformat(x["committed_date"])).days
        fx.rec("LATE", c.source("sales_order", x["id"], f"{x['number']} {x['customer']}"),
               f"{x['number']} {x['customer']}: due {x['committed_date']}, {days} days late")


async def _quote_facts(user: dict, fx: Facts):
    php = PhpConverter()
    async for q in db.quotations.find({**scope_filter(user), "status": "pending_approval"},
                                      {"number": 1, "customer_name": 1, "total_minor": 1, "currency": 1}).sort("total_minor", -1).limit(3):
        fx.rec("QUOTE", c.source("quotation", q["_id"], f"{q['number']} {q['customer_name']}"),
               f"{q['number']} {q['customer_name']}: waiting for approval, {c.peso(await php(q['total_minor'], q['currency']))}")


async def _po_facts(user: dict, fx: Facts):
    async for po in db.purchase_orders.find({**scope_filter(user), "status": {"$in": c.OPEN_PO},
                                             "committed_date": {"$lt": local_today().isoformat()}},
                                            {"number": 1, "supplier_name": 1, "committed_date": 1}).sort("committed_date", 1).limit(3):
        fx.rec("PO", c.source("purchase_order", po["_id"], f"{po['number']} {po.get('supplier_name')}"),
               f"{po['number']} {po.get('supplier_name')}: supplier date {po['committed_date']} passed")


async def _finance_facts(user: dict, fx: Facts):
    if not await can(user, "finance", "view"):
        return
    php = PhpConverter()
    rows = []
    async for inv in db.invoices.find({**scope_filter(user), "status": {"$in": ["issued", "partially_paid"]},
                                       "due_date": {"$lt": local_today().isoformat()}},
                                      {"number": 1, "customer_name": 1, "balance_minor": 1, "currency": 1, "due_date": 1}):
        rows.append((await php(inv["balance_minor"], inv["currency"]), inv))
    rows.sort(key=lambda x: -x[0])
    fx.add(f"FACT finance: {len(rows)} invoices are overdue, {c.peso(sum(v for v, _ in rows))} in total.")
    for v, inv in rows[:3]:
        days = (local_today() - date.fromisoformat(inv["due_date"])).days
        fx.rec("OVERDUE", c.source("invoice", inv["_id"], f"{inv['number']} {inv['customer_name']}"),
               f"{inv['number']} {inv['customer_name']}: {c.peso(v)}, {days} days overdue")


async def _service_facts(user: dict, fx: Facts):
    if not (await can(user, "service", "view")):
        return
    from app.modules.service import sla
    rows = await sla.open_states(scope_filter(user))
    breached = [(t, s) for t, s in rows if s["state"] == "breached"]
    fx.add(f"FACT service: {len(rows)} service tickets are open; {len(breached)} are past their SLA.")
    for t, _s in sorted(breached, key=lambda r: r[0]["created_at"])[:3]:
        fx.rec("TICKET", c.source("ticket", t["_id"], f"{t.get('number')} {t.get('customer_name')}"),
               f"{t.get('number')} {t.get('customer_name')}: past SLA, {t.get('subject', '')[:80]}")
    try:
        from app.modules.service import machine_ai
        for m in (await machine_ai.fleet_risk(scope_filter(user)) or [])[:2]:
            fx.rec("MACHINE", c.source("machine", m["serial_no"], f"{m['serial_no']} {m.get('customer_name', '')}".strip()),
                   f"{m['serial_no']} {m.get('model', '')} at {m.get('customer_name', '')}: risk {m.get('risk')}, {m.get('reason', '')}")
    except Exception:  # noqa: BLE001 - Agent B's seam may be mid-build
        pass


async def _competitor_facts(user: dict, fx: Facts):
    if not await can(user, "intel", "view"):
        return
    try:
        from app.modules.intel import competitors
        s = await competitors.opportunity_summary(scope_filter(user)) or {}
    except Exception:  # noqa: BLE001 - Agent C's seam may be mid-build
        return
    fx.add(f"FACT competitors: {s.get('accounts', 0)} accounts run {s.get('units', 0)} competitor units we could replace.")
    for t in (s.get("top") or [])[:3]:
        code = t.get("customer_code")
        if code:
            fx.rec("COMPETITOR", c.source("customer", code, t.get("customer_name") or code),
                   f"{t.get('customer_name') or code}: {t.get('units', '')} units {t.get('brand', '')}".strip())


async def build_facts(user: dict, question: str, topics: list[str]) -> Facts:
    m = await v1.metrics(user)
    fx = Facts()
    fx.add(f"Question: {question.strip()}")
    fx.add(f"Topics: {', '.join(topics) or 'none'}")
    f = await c.build_filters(user, "month")
    fx.add(f"Period: {f.label} (today {local_today().isoformat()})")
    p = v1.parts(m)
    for t in topics:
        if t == "late":
            fx.add(f"FACT late: {v1.late_text(m)}")
        elif t in p:
            fx.add(f"FACT {t}: {p[t]}")
    if "target" in topics or "sales" in topics:
        await _target_facts(user, fx, f)
    if "late" in topics or "deliveries" in topics:
        _late_facts(m, fx)
    if "quotes" in topics:
        await _quote_facts(user, fx)
    if "pos" in topics:
        await _po_facts(user, fx)
    if "finance" in topics:
        await _finance_facts(user, fx)
    if "service" in topics:
        await _service_facts(user, fx)
    if "competitors" in topics:
        await _competitor_facts(user, fx)
    return fx


def resolve_topics(question: str) -> list[str]:
    hits = v1.topics_for(question)
    if "advice" in hits:  # "what should I focus on?" covers the main levers
        hits += ["target", "late", "finance", "service"]
    if "late" in hits and "target" not in hits:
        return ["late"]  # v1 behaviour: lateness questions get the lateness answer
    if "target" in hits and "below" in question.lower():
        hits = [h for h in hits if h != "late"]
    return [t for t in TOPIC_ORDER if t in hits]


@router.post("/dashboard/ask")
async def ask(body: AskIn, user: dict = Depends(require("dashboard")), _q: dict = Depends(quota.limit("model_ask", 60, model=True))):
    topics = resolve_topics(body.question)
    fx = await build_facts(user, body.question, topics)
    res = await llm.structured("management_advice", SYSTEM, fx.text(), SCHEMA, ref="dashboard_ask") if topics else None
    if res is None:
        base = v1.answer(body.question, await v1.metrics(user))
        out = {**base, "topics": topics or base["topics"], "recommendations": [], "sources": [],
               "source": "dashboard figures (keyword answer)"}
    else:
        cited = [r for r in dict.fromkeys(res.get("cited") or []) if r in fx.sources]
        recs = []
        for r in (res.get("recommendations") or [])[:4]:
            src = fx.sources.get(r.get("ref") or "")
            recs.append({"text": r.get("text", ""), "source": src})
            if src and r["ref"] not in cited:
                cited.append(r["ref"])
        out = {"answer": res.get("answer", ""), "topics": topics, "confident": bool(res.get("confident")),
               "recommendations": recs, "sources": [fx.sources[r] for r in cited],
               "source": "management advisor (company data, cited)"}
        if recs:
            d = await gateway.decide("management_advice", confidence=res.get("confidence"),
                                     proposed=[r["text"] for r in recs], summary=body.question[:200],
                                     context={"question": body.question, "sources": cited})
            out["review"] = {"outcome": d["outcome"], "review_id": d.get("review_id")}
    await audit.log(user, "dashboard.asked", "dashboard", None,
                    meta={"question": body.question, "topics": out["topics"], "sources": [s["id"] for s in out["sources"]]})
    return out
