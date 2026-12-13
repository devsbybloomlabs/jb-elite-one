"""AI-05 Financial Analyst: flags overdue collections, budget variances and cash risks; plus the finance
overview (receivables, payables, cash and a 13-week cash projection).

The flags are computed from the books (deterministic, so they can be trusted and tested); the model only
writes the narrative and suggested actions (`llm.structured("finance_insights")`, mock by default). Results
are stored in `finance_insights`; urgent flags notify finance managers. Runs nightly and on demand."""

from datetime import date, datetime, time, timedelta, timezone

from fastapi import APIRouter, Depends

from app.ai import llm
from app.core import audit, jobs
from app.core.dates import local_today
from app.core.db import db
from app.core.ids import new_id, now
from app.core.notifications import notify
from app.core.rbac import require, scope_filter
from app.modules.common import AI_USER, ensure_company, out, PhpConverter
from app.modules.finance import ledger
from app.modules.finance.common import ACC, DEFAULT_FINANCE_ALERTS
from app.modules.finance.reports import GROUP, budget_vs_actual_data
from app.rules import get
from app.modules.finance.common import AP_UNPAID

router = APIRouter(prefix="/finance", tags=["finance"])
SCHEMA = {"type": "object", "properties": {
    "summary": {"type": "string"},
    "actions": {"type": "array", "items": {"type": "string"}},
    "confidence": {"type": "number"}}, "required": ["summary", "actions"]}
SYSTEM = ("You are JB Elite's financial analyst. You get flags already computed from the books. Write a short summary "
          "for the finance manager (2-3 sentences, plain language, figures in PHP) and up to 5 concrete next actions. "
          "Do not invent figures that are not in the flags.")


async def cash_position(user: dict) -> dict:
    """Cash per company from the ledger (bank + cash accounts) in PHP at today's rate."""
    php = PhpConverter()
    total, by = 0, {}
    f = scope_filter(user, company_field="_id")
    async for c in db.companies.find(f):
        rows = await ledger.balances(c["_id"])
        local = sum(ledger.natural(r) for r in rows if r.get("cf") == "cash")
        p = await php(local, c["currency"])
        by[c["_id"]] = {"currency": c["currency"], "local_minor": local, "php_minor": p}
        total += p
    return {"total_php_minor": total, "by_company": by}


async def projection(user: dict, weeks: int = 13) -> dict:
    """13-week cash view: open receivables by due week in, open payables and approved payments by due week out.
    Anything already overdue lands in week one."""
    php = PhpConverter()
    t = local_today()
    start = t - timedelta(days=t.weekday())
    rows = [{"week": i, "start": (start + timedelta(weeks=i)).isoformat(), "in_minor": 0, "out_minor": 0}
            for i in range(weeks)]

    def slot(d: str) -> int | None:
        i = max(0, (date.fromisoformat(d) - start).days // 7)
        return i if i < weeks else None

    sf = scope_filter(user)
    async for inv in db.invoices.find({**sf, "status": {"$in": ["issued", "partially_paid"]}}):
        i = slot(inv.get("promise_date") or inv["due_date"])
        if i is not None:
            rows[i]["in_minor"] += await php(inv["balance_minor"], inv["currency"])
    async for si in db.supplier_invoices.find({**sf, "ap.status": {"$in": list(AP_UNPAID)}}):
        i = slot(si["ap"]["due_date"])
        if i is not None:
            rows[i]["out_minor"] += await php(si["ap"]["balance_minor"], si["currency"])
    cash = await cash_position(user)
    bal = cash["total_php_minor"]
    for r in rows:
        bal += r["in_minor"] - r["out_minor"]
        r["closing_minor"] = bal
    return {"opening_php_minor": cash["total_php_minor"], "weeks": rows, "cash": cash}


async def compute_flags(user: dict) -> dict:
    alerts = await get("finance_alerts", DEFAULT_FINANCE_ALERTS)
    php = PhpConverter()
    t = local_today().isoformat()
    sf = scope_filter(user)
    overdue = []
    async for inv in db.invoices.find({**sf, "status": {"$in": ["issued", "partially_paid"]}, "due_date": {"$lt": t}}):
        days = (local_today() - date.fromisoformat(inv["due_date"])).days
        if days >= alerts["overdue_days"]:
            overdue.append({"invoice_id": inv["_id"], "number": inv["number"], "customer": inv["customer_name"],
                            "company_id": inv["company_id"], "days": days,
                            "php_minor": await php(inv["balance_minor"], inv["currency"]), "hold": inv.get("hold", False)})
    overdue.sort(key=lambda x: -x["php_minor"])
    bva = await budget_vs_actual_data(user, GROUP, f"{local_today().year}-{local_today().month:02d}")
    variances = [{"account": r["account"], "name": r["name"], "department": r["department"], "type": r["type"],
                  "budget_minor": r["budget_minor"], "actual_minor": r["actual_minor"], "variance_pct": r["variance_pct"]}
                 for r in bva["items"] if r["flag"]]
    variances.sort(key=lambda x: -abs(x["actual_minor"] - x["budget_minor"]))
    proj = await projection(user)
    floor = alerts["cash_floor_php_minor"]
    low = [w for w in proj["weeks"] if w["closing_minor"] < floor]
    cash_risk = {"floor_php_minor": floor, "opening_php_minor": proj["opening_php_minor"],
                 "lowest_php_minor": min(w["closing_minor"] for w in proj["weeks"]),
                 "first_week_below": low[0]["start"] if low else None, "weeks_below": len(low)}
    return {"overdue": overdue[:20], "overdue_total_php_minor": sum(o["php_minor"] for o in overdue),
            "overdue_count": len(overdue), "variances": variances[:20], "cash_risk": cash_risk,
            "period": bva["period"], "variance_threshold_pct": bva.get("threshold_pct")}


def _facts(flags: dict) -> str:
    lines = [f"Overdue invoices ({flags['overdue_count']}): PHP {flags['overdue_total_php_minor'] / 100:,.0f} in total"]
    lines += [f"- {o['number']} {o['customer']}: PHP {o['php_minor'] / 100:,.0f}, {o['days']} days overdue" for o in flags["overdue"][:5]]
    lines.append(f"Budget variances over threshold ({len(flags['variances'])}) in {flags['period']}")
    lines += [f"- {v['name']} {v['department'] or ''}: actual PHP {v['actual_minor'] / 100:,.0f} vs budget "
              f"PHP {v['budget_minor'] / 100:,.0f}" for v in flags["variances"][:5]]
    c = flags["cash_risk"]
    lines.append(f"Cash: PHP {c['opening_php_minor'] / 100:,.0f} now, lowest PHP {c['lowest_php_minor'] / 100:,.0f} in 13 weeks; "
                 f"floor PHP {c['floor_php_minor'] / 100:,.0f}; first week below floor: {c['first_week_below'] or 'none'}")
    return "\n".join(lines)


def scope_key(user: dict) -> str:
    cos = user.get("company_ids") or []
    return "*" if "*" in cos else ",".join(sorted(cos))


async def run(user: dict | None = None) -> dict:
    user = user or AI_USER
    flags = await compute_flags(user)
    res = await llm.structured("finance_insights", SYSTEM, _facts(flags), SCHEMA, fast=True, ref="finance_insights")
    severity = "urgent" if (flags["cash_risk"]["first_week_below"] or
                            any(o["days"] >= 60 for o in flags["overdue"])) else \
        "watch" if (flags["overdue_count"] or flags["variances"]) else "ok"
    doc = {"_id": new_id("fin"), "at": now(), "flags": flags, "severity": severity,
           "summary": (res or {}).get("summary") or "The analyst couldn't write a summary; the flags below are current.",
           "actions": (res or {}).get("actions") or [], "ai_ok": res is not None,
           "scope": user.get("company_ids", ["*"]), "scope_key": scope_key(user)}
    await db.finance_insights.insert_one(doc)
    await audit.log({"id": "ai-gateway", "name": "JB Elite AI"}, "finance.insights", "finance_insights", doc["_id"],
                    after={"severity": severity, "overdue": flags["overdue_count"], "variances": len(flags["variances"])},
                    actor_type="ai")
    if severity == "urgent" and user is AI_USER:
        await notify(title="Financial analyst: action needed", body=doc["summary"][:300], tier="urgent",
                     roles=["finance_manager"], link="/finance", entity="finance_insights", entity_id=doc["_id"])
    return doc


async def nightly() -> dict:
    doc = await run()
    return {"severity": doc["severity"], "overdue": doc["flags"]["overdue_count"]}


jobs.register("finance_analyst", nightly, description="Financial analyst flags (AI-05)", hour=6, minute=30)


def narrowed(user: dict, company_id: str | None) -> dict:
    """FIN-13: the Treasury business picker. The same user, seeing only the picked company (which they must be
    allowed), so every figure, flag and stored run follows the picker."""
    if not company_id:
        return user
    ensure_company(user, company_id)
    return {**user, "company_ids": [company_id]}


@router.get("/insights")
async def latest(user: dict = Depends(require("finance")), company_id: str | None = None):
    """Latest analyst run for exactly this user's companies (a run is never shown to a wider or narrower
    scope), or for the one company picked; made on demand when none exists yet today."""
    user = narrowed(user, company_id)
    since = datetime.combine(local_today(), time.min, tzinfo=timezone.utc)
    doc = await db.finance_insights.find_one({"scope_key": scope_key(user), "at": {"$gte": since}}, sort=[("at", -1)])
    if not doc:
        doc = await run(user)
    return out(doc)


@router.post("/insights/run")
async def run_now(user: dict = Depends(require("finance")), company_id: str | None = None):
    return out(await run(narrowed(user, company_id)))


@router.get("/overview")
async def overview(user: dict = Depends(require("finance")), company_id: str | None = None):
    user = narrowed(user, company_id)
    php = PhpConverter()
    sf = scope_filter(user)
    t = local_today().isoformat()
    ar = ar_overdue = 0
    async for inv in db.invoices.find({**sf, "status": {"$in": ["issued", "partially_paid"]}},
                                      {"balance_minor": 1, "currency": 1, "due_date": 1}):
        p = await php(inv["balance_minor"], inv["currency"])
        ar += p
        if inv["due_date"] < t:
            ar_overdue += p
    ap = ap_due_30 = 0
    soon = (local_today() + timedelta(days=30)).isoformat()
    async for si in db.supplier_invoices.find({**sf, "ap.status": {"$in": list(AP_UNPAID)}},
                                              {"ap": 1, "currency": 1}):
        p = await php(si["ap"]["balance_minor"], si["currency"])
        ap += p
        if si["ap"]["due_date"] <= soon:
            ap_due_30 += p
    drafts = await db.invoices.count_documents({**sf, "status": "draft"})
    unmatched = await db.bank_lines.count_documents({**sf, "status": "unmatched"})
    pending_pay = await db.ap_payments.count_documents({**sf, "status": "pending_approval"})
    pending_jr = await db.journal_requests.count_documents({**sf, "status": "pending_approval"})
    proj = await projection(user)
    return {"receivables_php_minor": ar, "overdue_php_minor": ar_overdue, "payables_php_minor": ap,
            "payables_due_30_php_minor": ap_due_30, "cash_php_minor": proj["opening_php_minor"],
            "cash_by_company": proj["cash"]["by_company"], "projection": proj["weeks"],
            "todo": {"draft_invoices": drafts, "unmatched_bank_lines": unmatched, "payments_awaiting_approval": pending_pay,
                     "journals_awaiting_approval": pending_jr},
            "bank_account": ACC["bank"]}
