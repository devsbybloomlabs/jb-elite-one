"""FIN-03 collections: automatic payment reminders and follow-ups.

The nightly `collection_reminders` job checks every open invoice against the rule `collection_reminders`
(days relative to the due date, PLACEHOLDER until input 3). Each reminder is drafted by the AI and sent
alone when the gateway allows it (AI-08 routine reminders); otherwise it waits in the AI review queue.
Invoices on hold (dispute) or with a promise to pay in the future are skipped. Past the escalation point
the account owner's manager is told."""

from datetime import date

from fastapi import APIRouter, Depends, HTTPException

from app.ai import gateway, llm
from app.core import audit, jobs
from app.core.dates import local_today
from app.core.db import db
from app.core.ids import now
from app.core.notifications import notify
from app.core.rbac import require, scope_filter
from app.integrations.m365 import mail
from app.modules.common import get_scoped, out
from app.modules.finance.common import DEFAULT_REMINDERS
from app.rules import get

router = APIRouter(prefix="/finance", tags=["finance"])
AI = {"type": "ai", "id": "ai-gateway", "name": "JB Elite AI"}
SYSTEM_PROMPT = ("You write short, polite payment reminders for JB Elite, an industrial equipment distributor. "
                 "State the invoice number, amount and due date, ask for payment or a payment date, and offer help "
                 "if there is a problem with the invoice. Never threaten. Sign off as JB Elite Finance.")


def _stage(days_rel: int, days: list[int], sent: set[int]) -> int | None:
    """The latest reminder point reached, unless it was already sent (earlier missed points are skipped)."""
    reached = [d for d in sorted(days) if d <= days_rel]
    return reached[-1] if reached and reached[-1] not in sent else None


async def draft(inv: dict, days_rel: int) -> str:
    prompt = "\n".join([
        "Category: collection_reminder", f"Sender name: {inv['customer_name']}",
        f"Invoice: {inv['number']}", f"Amount: {inv['currency']} {inv['balance_minor'] / 100:,.2f}",
        f"Due date: {inv['due_date']}", f"Days overdue: {days_rel}"])
    text = await llm.complete("collection_reminder", SYSTEM_PROMPT, prompt, fast=True, company_id=inv["company_id"],
                              ref=inv["_id"])
    if text:
        return text
    when = "is due on" if days_rel < 0 else "was due on"
    return (f"Dear {inv['customer_name']},\n\nThis is a reminder that invoice {inv['number']} for {inv['currency']} "
            f"{inv['balance_minor'] / 100:,.2f} {when} {inv['due_date']}. Please let us know when we can expect "
            f"payment.\n\nBest regards,\nJB Elite Finance")


async def remind(inv: dict, day: int, days_rel: int) -> dict:
    body = await draft(inv, days_rel)
    subject = f"Payment reminder: invoice {inv['number']}"
    decision = await gateway.decide("collection_reminder", confidence=0.95 if inv.get("customer_email") else 0.4,
                                    proposed={"to": inv.get("customer_email"), "subject": subject, "body": body},
                                    context={"invoice_id": inv["_id"], "number": inv["number"], "stage": day},
                                    summary=f"Collection reminder for {inv['number']} ({inv['customer_name']})",
                                    company_id=inv["company_id"])
    entry = {"at": now(), "stage": day, "days_from_due": days_rel, "subject": subject, "body": body,
             "to": inv.get("customer_email"), "outcome": decision["outcome"], "review_id": decision.get("review_id")}
    if decision["outcome"] == "auto":
        entry["message_id"] = await mail().send(inv["customer_email"], subject, body,
                                                meta={"invoice_id": inv["_id"], "kind": "collection_reminder"})
        entry["status"] = "sent"
    else:
        entry["status"] = "awaiting_review"
    await db.invoices.update_one({"_id": inv["_id"]}, {"$push": {"reminders": entry}, "$set": {"last_reminder_at": now()}})
    await audit.log(AI, "invoice.reminder", "invoice", inv["_id"], after={"stage": day, "status": entry["status"]},
                    actor_type="ai", company_id=inv["company_id"])
    return entry


@gateway.on_resolved("collection_reminder")
async def _reviewed(review: dict, approved: bool, final, user: dict):
    """A reminder that waited for a person: send it (possibly edited) once approved."""
    inv_id = (review.get("context") or {}).get("invoice_id")
    inv = await db.invoices.find_one({"_id": inv_id})
    if not inv:
        return None
    status = "rejected"
    msg_id = None
    if approved:
        p = final if isinstance(final, dict) else review["proposed"]
        if p.get("to"):
            msg_id = await mail().send(p["to"], p.get("subject") or "Payment reminder", p.get("body") or "",
                                       meta={"invoice_id": inv_id, "kind": "collection_reminder"})
            status = "sent"
        else:
            status = "no_email"
    await db.invoices.update_one({"_id": inv_id, "reminders.review_id": review["_id"]},
                                 {"$set": {"reminders.$.status": status, "reminders.$.message_id": msg_id}})
    return {"status": status}


async def run(as_of: date | None = None) -> dict:
    cfg = await get("collection_reminders", DEFAULT_REMINDERS)
    if not cfg.get("enabled", True):
        return {"skipped": "disabled"}
    t = as_of or local_today()
    sent = escalated = skipped = 0
    async for inv in db.invoices.find({"status": {"$in": ["issued", "partially_paid"]}, "due_date": {"$ne": None}}):
        if inv.get("hold") or (inv.get("promise_date") and inv["promise_date"] >= t.isoformat()):
            skipped += 1
            continue
        days_rel = (t - date.fromisoformat(inv["due_date"])).days
        done = {r["stage"] for r in inv.get("reminders", [])}
        stage = _stage(days_rel, cfg["days"], done)
        if stage is not None:
            await remind(inv, stage, days_rel)
            sent += 1
        if days_rel >= cfg["escalate_after_days"] and not inv.get("escalated_at"):
            owner = None
            cust = await db.customers.find_one({"code": inv["customer_code"]}, {"account_owner_email": 1})
            if cust and cust.get("account_owner_email"):
                owner = await db.users.find_one({"email": cust["account_owner_email"]}, {"_id": 1})
            await notify(title=f"Overdue {days_rel} days: {inv['number']} {inv['customer_name']}", tier="urgent",
                         body=f"{inv['currency']} {inv['balance_minor'] / 100:,.2f} unpaid since {inv['due_date']}",
                         roles=[cfg["escalate_to_role"], "finance_manager"], user_ids=[owner["_id"]] if owner else None,
                         link=f"/finance/sales-invoices/{inv['_id']}", entity="invoice", entity_id=inv["_id"])
            await db.invoices.update_one({"_id": inv["_id"]}, {"$set": {"escalated_at": now()}})
            escalated += 1
    return {"reminders": sent, "escalated": escalated, "skipped": skipped}


jobs.register("collection_reminders", run, description="Payment reminders and overdue escalations (FIN-03)",
              hour=8, minute=0)


@router.get("/collections")
async def collections_board(user: dict = Depends(require("finance"))):
    """Open invoices with their reminder history, worst first."""
    t = local_today()
    items = []
    async for inv in db.invoices.find({**scope_filter(user), "status": {"$in": ["issued", "partially_paid"]}}):
        d = out(inv)
        d["days_overdue"] = (t - date.fromisoformat(inv["due_date"])).days if inv.get("due_date") else 0
        d["last_reminder"] = (inv.get("reminders") or [None])[-1]
        d["reminders_sent"] = sum(1 for r in inv.get("reminders", []) if r.get("status") == "sent")
        items.append(d)
    items.sort(key=lambda d: -d["days_overdue"])
    return {"items": items}


@router.post("/invoices/{iid}/remind")
async def remind_now(iid: str, user: dict = Depends(require("finance", "edit"))):
    """Send the next reminder now (a person asked, so it goes out once the gateway clears it)."""
    inv = await get_scoped("invoices", iid, user, "Invoice")
    if inv["status"] not in ("issued", "partially_paid"):
        raise HTTPException(409, "Only an unpaid issued invoice gets reminders")
    if inv.get("hold"):
        raise HTTPException(409, "Reminders are paused for this invoice; resume them first")
    days_rel = (local_today() - date.fromisoformat(inv["due_date"])).days
    stage = 1000 + len(inv.get("reminders", []))  # manual reminders never collide with scheduled stages
    return await remind(inv, stage, days_rel)
