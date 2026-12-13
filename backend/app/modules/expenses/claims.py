"""Expense claims: EXP-01 receipt capture, EXP-02 validation, EXP-04 budget check, EXP-05 routing, EXP-06 payroll.

One claim per receipt (one category, so it posts as one journal). draft -> submitted (approval doc_type "expense")
-> approved (journal posted; reimbursement queued for payroll unless paid from an advance or petty cash) ->
in_payroll -> reimbursed. A rejected claim stays rejected; the person files a new one."""

import hashlib
import re
from datetime import date as Date
from datetime import datetime

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field

from app.core import quota
from app.ai import gateway
from app.core import approvals, audit, files, offline, seq
from app.core.dates import local_today
from app.core.db import db
from app.core.ids import new_id, now
from app.core.notifications import notify
from app.core.rbac import require, scope_filter
from app.modules.common import actor, out, search
from app.modules.expenses import advances as adv_mod
from app.modules.expenses.ai import assess, read_receipt
from app.modules.expenses.common import (budget_check, default_company, is_finance, person, require_finance, to_company,
                                         to_php, visibility)
from app.modules.expenses.rules import DEFAULT_PETTY_CASH, DEFAULT_POLICY, DEFAULT_ROUTING
from app.modules.finance import hooks
from app.modules.finance import queries as books
from app.modules.finance.common import EXPENSE_CATEGORIES
from app.modules.hr import inputs
from app.rules import get

router = APIRouter(prefix="/expenses", tags=["expenses"])
RECEIPT_TYPES = {"application/pdf", "image/png", "image/jpeg", "image/webp", "image/heic"}
SETTLE = ("reimbursement", "advance", "petty_cash")
# Receipt dates: a future date is refused outright. Older than the policy's max_receipt_age_days is only flagged (the
# approvers decide), but past a hard limit of max(365 days, max_receipt_age_days) or before 2000 it is refused.
EARLIEST_RECEIPT = Date(2000, 1, 1)
HARD_MAX_AGE_DAYS = 365


def _mkey(merchant: str | None) -> str | None:
    return re.sub(r"[^a-z0-9]", "", (merchant or "").lower()) or None


@router.get("/categories")
async def categories(user: dict = Depends(require("expenses"))):
    accepted = (await get("expense_policy", DEFAULT_POLICY))["accepted_categories"]
    return {"items": [{"key": k, "label": v["label"], "account": v["account"]} for k, v in EXPENSE_CATEGORIES.items()
                      if k in accepted]}


# ---------- EXP-01 receipt capture ----------

@router.post("/receipts")
async def scan_receipt(file: UploadFile = File(...), company_id: str | None = Form(None),
                       captured_at: str | None = Form(None), user: dict = Depends(require("expenses", "create")),
                       _q: dict = Depends(quota.limit("model_ask", 60, model=True))):
    """Store the photo/PDF and read it. The result prefills a new claim (`receipt_id`). P20: `captured_at` is when the
    receipt was photographed, if it waited offline."""
    occ = await offline.when(captured_at, "receipt")
    cid = default_company(user, company_id)
    data = await files.read_capped(file)
    rid = new_id("rcp")
    ref = await files.save(file, data=data, user=user, module="expenses", entity="expense_receipt", entity_id=rid,
                           kind="receipt", company_id=cid, allowed=RECEIPT_TYPES)
    ocr = await read_receipt(data, file.filename or "receipt", ref["content_type"], company_id=cid, ref=rid)
    doc = {"_id": rid, "company_id": cid, "file": ref, "hash": hashlib.sha256(data).hexdigest(), "ocr": ocr,
           "uploaded_by": actor(user), "claim_id": None, "created_at": occ.at,
           **occ.sets(), **({"received_at": occ.received_at} if occ.stamp() else {})}
    await db.expense_receipts.insert_one(doc)
    await offline.review(occ, user, module="expenses", entity="expense_receipt", entity_id=rid,
                         summary=f"{user.get('name')}'s receipt photo was sent offline", link="/expenses",
                         company_id=cid)
    dup = await db.expense_claims.find_one({"receipt.hash": doc["hash"], "status": {"$nin": ["rejected", "cancelled"]}},
                                           {"number": 1})
    return {**out(doc), "duplicate_of": dup.get("number") if dup else None}


# ---------- claims ----------

class ClaimIn(BaseModel):
    company_id: str | None = None
    receipt_id: str | None = None
    merchant: str | None = Field(None, max_length=120)
    date: Date
    amount_minor: int = Field(..., gt=0, le=10 ** 11)
    currency: str = Field(..., pattern="^(PHP|THB|SGD|USD)$")
    category: str | None = None
    description: str | None = Field(None, max_length=500)
    settle_via: str = Field("reimbursement", pattern="^(reimbursement|advance|petty_cash)$")
    advance_id: str | None = None
    fund_id: str | None = None
    captured_at: datetime | None = None  # P20: when the claim was made, if it waited offline


class ClaimPatch(BaseModel):
    merchant: str | None = Field(None, max_length=120)
    date: Date | None = None
    amount_minor: int | None = Field(None, gt=0, le=10 ** 11)
    currency: str | None = Field(None, pattern="^(PHP|THB|SGD|USD)$")
    category: str | None = None
    description: str | None = Field(None, max_length=500)
    settle_via: str | None = Field(None, pattern="^(reimbursement|advance|petty_cash)$")
    advance_id: str | None = None
    fund_id: str | None = None


async def _amounts(c: dict) -> dict:
    """Company-currency amount for posting and PHP for the person's cap; the claim keeps the original too."""
    amt, cur, rate = await to_company(c["original"]["amount_minor"], c["original"]["currency"], c["company_id"], c["date"])
    return {"amount_minor": amt, "currency": cur, "fx_rate": rate,
            "amount_php_minor": await to_php(c["original"]["amount_minor"], c["original"]["currency"], c["date"])}


async def _check_settlement(c: dict, user: dict):
    if c["settle_via"] == "advance":
        a = await db.cash_advances.find_one({"_id": c.get("advance_id"), "employee.id": c["employee"]["id"]})
        if not a or a["status"] not in adv_mod.OPEN:
            raise HTTPException(400, "Pick one of your released cash advances to liquidate")
        if a["company_id"] != c["company_id"]:
            raise HTTPException(400, "The advance belongs to another company")
    elif c["settle_via"] == "petty_cash":
        f = await db.petty_cash_funds.find_one({"_id": c.get("fund_id"), "company_id": c["company_id"], "active": True})
        if not f:
            raise HTTPException(400, "Pick a petty cash fund of this company")
    policy = await get("expense_policy", DEFAULT_POLICY)
    accepted = [k for k in policy.get("accepted_categories") or EXPENSE_CATEGORIES if k in EXPENSE_CATEGORIES]
    if c["category"] not in accepted:
        raise HTTPException(400, f"category must be one of {', '.join(accepted)}")
    day, today = Date.fromisoformat(c["date"]), Date.today()
    if day > today:
        raise HTTPException(400, "The receipt date can't be in the future")
    max_age = max(HARD_MAX_AGE_DAYS, int(policy.get("max_receipt_age_days") or 0))
    if day < EARLIEST_RECEIPT or (today - day).days > max_age:
        raise HTTPException(400, f"Receipts older than {max_age} days can't be claimed")


async def create_claim(body: ClaimIn, user: dict, *, seed: str | None = None) -> dict:
    cid = default_company(user, body.company_id)
    emp, dept = await person(user)
    occ = await offline.when(body.captured_at, "expense_claim")
    receipt = None
    if body.receipt_id:
        r = await db.expense_receipts.find_one({"_id": body.receipt_id, "uploaded_by.id": user["_id"]})
        if not r:
            raise HTTPException(404, "Receipt not found")
        if r.get("claim_id"):
            raise HTTPException(409, "That receipt is already on a claim")
        receipt = {"id": r["_id"], "file": r["file"], "hash": r["hash"], "ocr": r["ocr"]}
    c = {"_id": new_id("exp"), "number": None, "company_id": cid, "employee": emp, "department": dept,
         "merchant": (body.merchant or "").strip() or None, "merchant_key": _mkey(body.merchant),
         "date": body.date.isoformat(), "description": body.description,
         "original": {"amount_minor": body.amount_minor, "currency": body.currency},
         "category": body.category, "settle_via": body.settle_via,
         "advance_id": body.advance_id if body.settle_via == "advance" else None,
         "fund_id": body.fund_id if body.settle_via == "petty_cash" else None,
         "receipt": receipt, "status": "draft", "history": [{"at": occ.at, "status": "draft", "by": actor(user)}],
         "created_at": occ.at, "updated_at": occ.received_at, **occ.sets(),
         **({"received_at": occ.received_at} if occ.stamp() else {}), **({"seed": seed} if seed else {})}
    c.update(await _amounts(c))
    if not c["category"]:  # the AI picks one when the person leaves it blank
        c["category"] = "other"
        c["ai"] = await assess(c)
        c["category"] = c["ai"]["suggested_category"] or "other"
    await _check_settlement(c, user)
    c["number"] = await seq.next_number("EXP", cid)
    c["ai"] = await assess(c)
    await db.expense_claims.insert_one(c)
    if receipt:
        await db.expense_receipts.update_one({"_id": receipt["id"]}, {"$set": {"claim_id": c["_id"]}})
    await audit.log(user, "expense.created", "expense_claim", c["_id"], after={"number": c["number"],
                                                                             "amount_minor": c["amount_minor"]},
                    company_id=cid)
    await offline.review(occ, user, module="expenses", entity="expense_claim", entity_id=c["_id"],
                         summary=f"{user.get('name')}'s claim {c['number']} was sent offline",
                         link="/expenses", company_id=cid)
    return c


async def _own_draft(cid: str, user: dict) -> dict:
    c = await db.expense_claims.find_one({"_id": cid, "employee.id": user["_id"]})
    if not c:
        raise HTTPException(404, "Claim not found")
    if c["status"] != "draft":
        raise HTTPException(409, f"Claim is {c['status']}")
    return c


@router.post("/claims")
async def post_claim(body: ClaimIn, user: dict = Depends(require("expenses", "create"))):
    return out(await create_claim(body, user))


@router.patch("/claims/{cid}")
async def patch_claim(cid: str, body: ClaimPatch, user: dict = Depends(require("expenses", "edit"))):
    c = await _own_draft(cid, user)
    before = {k: c.get(k) for k in ("merchant", "date", "original", "category", "settle_via")}
    data = body.model_dump(exclude_unset=True)
    if "merchant" in data:
        c["merchant"], c["merchant_key"] = (data["merchant"] or "").strip() or None, _mkey(data["merchant"])
    if data.get("date"):
        c["date"] = data["date"].isoformat()
    if data.get("amount_minor"):
        c["original"]["amount_minor"] = data["amount_minor"]
    if data.get("currency"):
        c["original"]["currency"] = data["currency"]
    for k in ("category", "description", "settle_via", "advance_id", "fund_id"):
        if k in data:
            c[k] = data[k]
    c.update(await _amounts(c))
    await _check_settlement(c, user)
    c["ai"] = await assess(c)
    seen = c.get("updated_at")
    c["updated_at"] = now()
    # the AI check above takes seconds: only write if the claim is still the draft we read (not submitted meanwhile)
    res = await db.expense_claims.replace_one({"_id": cid, "status": "draft", "updated_at": seen}, c)
    if not res.matched_count:
        raise HTTPException(409, "The claim changed while saving (submitted or edited elsewhere); reload it")
    await audit.log(user, "expense.updated", "expense_claim", cid, before=before,
                    after={k: c.get(k) for k in before}, company_id=c["company_id"])
    return out(c)


@router.delete("/claims/{cid}")
async def delete_claim(cid: str, user: dict = Depends(require("expenses", "edit"))):
    c = await _own_draft(cid, user)
    res = await db.expense_claims.update_one({"_id": cid, "status": "draft"},
                                             {"$set": {"status": "cancelled", "updated_at": now()}})
    if not res.modified_count:
        raise HTTPException(409, "Only a draft claim can be deleted; this one was just submitted")
    if c.get("receipt"):
        await db.expense_receipts.update_one({"_id": c["receipt"]["id"]}, {"$set": {"claim_id": None}})
    await audit.log(user, "expense.cancelled", "expense_claim", cid, company_id=c["company_id"])
    return {"ok": True}


async def _split_excess(c: dict, user: dict) -> dict | None:
    """A claim liquidating an advance beyond what is left: the excess becomes its own reimbursement claim."""
    adv = await db.cash_advances.find_one({"_id": c["advance_id"]})
    t = await adv_mod.totals(adv)
    others = t["pending_minor"] - (c["amount_minor"] if c["status"] == "draft" else 0)  # this draft counts as pending
    left = max(adv["amount_minor"] - t["spent_minor"] - others - t["returned_minor"] - t["deducted_minor"]
               - t["deduction_queued_minor"], 0)
    if c["amount_minor"] <= left:
        return None
    if left <= 0:  # nothing left on the advance: the whole claim is a reimbursement
        c.update(settle_via="reimbursement", advance_id=None, note=f"Advance {adv['number']} already fully used")
        return None
    excess = c["amount_minor"] - left
    share = excess / c["amount_minor"]
    orig_excess = round(c["original"]["amount_minor"] * share)
    ex = {**c, "_id": new_id("exp"), "number": await seq.next_number("EXP", c["company_id"]),
          "original": {**c["original"], "amount_minor": orig_excess}, "amount_minor": excess,
          "amount_php_minor": round(c["amount_php_minor"] * share), "settle_via": "reimbursement", "advance_id": None,
          "split_from": c["_id"], "note": f"Spend over cash advance {adv['number']}", "created_at": now(),
          "history": [{"at": now(), "status": "draft", "by": actor(user)}]}
    c.update(original={**c["original"], "amount_minor": c["original"]["amount_minor"] - orig_excess},
             amount_minor=left, amount_php_minor=c["amount_php_minor"] - ex["amount_php_minor"],
             note=f"Liquidates {adv['number']}; excess on {ex['number']}")
    await db.expense_claims.insert_one(ex)
    return ex


async def submit_claim(c: dict, user: dict) -> dict:
    if c["status"] != "draft":
        raise HTTPException(409, f"Claim is {c['status']}")
    await _check_settlement(c, user)
    if c["settle_via"] == "petty_cash":
        cap = (await get("petty_cash_rules", DEFAULT_PETTY_CASH))["max_disbursement_minor"]
        fund = await db.petty_cash_funds.find_one({"_id": c["fund_id"]})
        if await to_php(c["amount_minor"], c["currency"], c["date"]) > cap:
            raise HTTPException(400, f"Petty cash pays up to PHP {cap / 100:,.2f}; claim it as a reimbursement")
        if fund["balance_minor"] < c["amount_minor"]:
            raise HTTPException(409, "Not enough cash in the fund; claim it as a reimbursement")
    # one conditional update: of concurrent submits only one moves the draft on and requests approval
    t = now()
    won = await db.expense_claims.update_one({"_id": c["_id"], "status": "draft"},
                                             {"$set": {"status": "submitted", "submitted_at": t, "updated_at": t}})
    if not won.modified_count:
        raise HTTPException(409, "Claim was already submitted")
    extra, routed = None, []
    try:
        if c["settle_via"] == "advance":
            extra = await _split_excess(c, user)
        for claim in [c] + ([extra] if extra else []):
            await _route(claim, user)
            routed.append(claim["_id"])
    except Exception:
        if c["_id"] not in routed:  # nothing was sent for approval: back to draft (and drop an unrouted split)
            await db.expense_claims.update_one({"_id": c["_id"], "status": "submitted", "approval_id": {"$exists": False}},
                                               {"$set": {"status": "draft", "updated_at": now()},
                                                "$unset": {"submitted_at": ""}})
            if extra:
                await db.expense_claims.delete_one({"_id": extra["_id"], "status": "draft"})
        raise
    return await db.expense_claims.find_one({"_id": c["_id"]})


async def _route(c: dict, user: dict):
    """Final AI check, budget check, then the approval chain (EXP-05): the authority matrix by amount, plus Finance
    when the AI is unsure, management when over budget, and the President last when the rule says so."""
    c["ai"] = await assess(c, final=True)
    c["budget"] = await budget_check(c)
    routing = await get("expense_routing", DEFAULT_ROUTING)
    extra = []
    if c["ai"]["status"] == "unsure":
        extra.append(routing["unsure_role"])
    if c["budget"]["over"]:
        extra.append(routing["over_budget_role"])
    if routing.get("president_final"):
        extra.append("ceo")
    why = [w for w, on in (("AI unsure of the receipt", c["ai"]["status"] == "unsure"),
                           (f"over budget ({', '.join(c['budget']['over_on'])})", c["budget"]["over"])) if on]
    apr = await approvals.request(
        doc_type="expense", doc_id=c["_id"], company_id=c["company_id"], requester=await db.users.find_one({"_id": c["employee"]["id"]}) or user,
        title=f"Expense {c['number']}: {c['employee']['name']}, {EXPENSE_CATEGORIES[c['category']]['label']}",
        amount_minor=c["amount_minor"], currency=c["currency"], link=f"/expenses/claims/{c['_id']}",
        reason="; ".join(why) or c.get("description"), extra_roles=extra, department=c.get("department"))
    if routing.get("president_final"):
        await _president_last(apr)
    t = now()
    await db.expense_claims.update_one({"_id": c["_id"]}, {"$set": {
        "status": "submitted", "submitted_at": t, "ai": c["ai"], "budget": c["budget"], "approval_id": apr["_id"],
        "approvers": [s["role"] for s in apr["steps"]], "original": c["original"], "amount_minor": c["amount_minor"],
        "amount_php_minor": c["amount_php_minor"], "settle_via": c["settle_via"], "advance_id": c.get("advance_id"),
        "note": c.get("note"), "updated_at": t}, "$push": {"history": {"at": t, "status": "submitted", "by": actor(user)}}})
    await audit.log(user, "expense.submitted", "expense_claim", c["_id"],
                    after={"approvers": [s["role"] for s in apr["steps"]], "ai": c["ai"]["status"],
                           "over_budget": c["budget"]["over"]}, company_id=c["company_id"])
    if c.get("advance_id"):
        await adv_mod.refresh(c["advance_id"])
    if apr["status"] == "approved":
        await _on_expense({**apr, "doc_id": c["_id"]})


async def _president_last(apr: dict):
    """extra_roles are appended after the matrix chain, so when the matrix already ends in ceo a later extra role
    would sit after the President; move ceo back to the end (nothing is decided yet)."""
    roles_ = [s["role"] for s in apr["steps"]]
    if "ceo" in roles_ and roles_[-1] != "ceo":
        steps = [s for s in apr["steps"] if s["role"] != "ceo"] + [s for s in apr["steps"] if s["role"] == "ceo"]
        await db.approvals.update_one({"_id": apr["_id"], "current": 0}, {"$set": {"steps": steps}})
        apr["steps"] = steps


@router.post("/claims/{cid}/withdraw")
async def withdraw_claim(cid: str, user: dict = Depends(require("expenses", "create"))):
    """P24 (FLOW-6): the employee takes a submitted claim back to draft (to fix or delete it) while it waits for sign-off.
    One conditional update, so a decision landing at the same moment wins or loses cleanly; its approval is withdrawn."""
    c = await db.expense_claims.find_one({"_id": cid, "employee.id": user["_id"]})
    if not c:
        raise HTTPException(404, "Claim not found")
    # P25 (FLOW2-4): a rejected claim reopens as a draft too, so the employee fixes it instead of typing it again
    res = await db.expense_claims.update_one(
        {"_id": cid, "status": {"$in": ["submitted", "rejected"]}},
        {"$set": {"status": "draft", "updated_at": now()}, "$unset": {"approval_id": ""},
         "$push": {"history": {"at": now(), "status": "reopened" if c["status"] == "rejected" else "withdrawn",
                               "by": {"id": user["_id"], "name": user.get("name")}}}})
    if not res.modified_count:
        raise HTTPException(409, f"Only a claim waiting for sign-off or rejected can go back to draft (this one is {c['status']})")
    await approvals.withdraw(cid, user, "claim withdrawn by the employee")
    await audit.log(user, "expense.withdrawn", "expense_claim", cid, before={"status": c["status"]}, after={"status": "draft"},
                    company_id=c["company_id"])
    return out(await db.expense_claims.find_one({"_id": cid}))


@router.post("/claims/{cid}/submit")
async def post_submit(cid: str, user: dict = Depends(require("expenses", "create"))):  # noqa: D401
    c = await _own_draft(cid, user)
    done = await submit_claim(c, user)
    from app.modules.activity import service as activity  # P13a: the expense report shows on the feed, team only
    await activity.post("expense", user=user, module="expenses", company_id=done.get("company_id"),
                        title=f"Expense report: {done.get('merchant') or 'claim'}",
                        body=f"{done.get('currency')} {done.get('amount_minor', 0) / 100:,.2f} · "
                             f"{(EXPENSE_CATEGORIES.get(done.get('category') or '') or {}).get('label') or ''}".strip(" ·"),
                        refs=[{"type": "expense_claim", "id": done["_id"], "label": done.get("number") or "Claim",
                               "link": f"/expenses/claims/{done['_id']}"}],
                        tags=[activity.activity_tag("Expense_report", auto=True)], key=f"expense_submit:{done['_id']}")
    return out(done)


# ---------- EXP-06 approval and payroll ----------

async def finalize(c: dict, *, on: str | None = None, period: str | None = None, by: dict | None = None):
    """Approved: post the journal, then settle: reimbursement to payroll (Accounting notified), or record the
    liquidation of the advance, or the petty cash disbursement."""
    on = on or local_today().isoformat()
    # one conditional update: only the call that moves the claim off submitted posts, queues and moves petty cash
    won = await db.expense_claims.update_one({"_id": c["_id"], "status": "submitted"},
                                             {"$set": {"status": "approved", "approved_on": on, "updated_at": now()},
                                              "$push": {"history": {"at": now(), "status": "approved",
                                                                    "by": by or {"id": "system"}}}})
    if not won.modified_count:
        return False
    await hooks.expense_approved(c["_id"], by=by)
    if c["settle_via"] == "reimbursement":
        inp = await inputs.queue(company_id=c["company_id"], currency=c["currency"], user=c["employee"],
                                 kind="reimbursement", amount_minor=c["amount_minor"], period=period or on[:7],
                                 label=f"Expense {c['number']}: {EXPENSE_CATEGORIES[c['category']]['label']}",
                                 source={"type": "expense_claim", "id": c["_id"], "number": c["number"]})
        await db.expense_claims.update_one({"_id": c["_id"]}, {"$set": {"payroll_input_id": inp and inp["_id"]}})
        await notify(title=f"Reimbursement queued for payroll: {c['number']}", roles=["accountant"],
                     body=f"{c['employee']['name']}, {c['currency']} {c['amount_minor'] / 100:,.2f}",
                     link=f"/expenses/claims/{c['_id']}", entity="expense_claim", entity_id=c["_id"])
    elif c["settle_via"] == "petty_cash" and c.get("fund_id"):
        await adv_mod.fund_move(c["fund_id"], -c["amount_minor"], {"kind": "disbursement", "ref": c["number"], "on": on,
                                                                   "employee": c["employee"], "claim_id": c["_id"]})
    if c.get("advance_id"):
        await adv_mod.refresh(c["advance_id"])
    return True


@approvals.on_decided("expense")
async def _on_expense(apr: dict):
    c = await db.expense_claims.find_one({"_id": apr["doc_id"]})
    if not c or c["status"] != "submitted":
        return
    if apr["status"] == "approved":
        last = next((s.get("decided_by") for s in reversed(apr["steps"]) if s.get("decided_by")), None)
        await finalize(c, by=last)
    else:
        step = next((s for s in apr["steps"] if s["status"] == "rejected"), {})
        await db.expense_claims.update_one({"_id": c["_id"], "status": "submitted"}, {"$set": {"status": "rejected", "updated_at": now(),
                                                                        "rejection": step.get("comment")},
                                                               "$push": {"history": {"at": now(), "status": "rejected",
                                                                                     "by": step.get("decided_by")}}})
        if c.get("advance_id"):
            await adv_mod.refresh(c["advance_id"])


@inputs.on_status("expense_claim")
async def _payroll_status(inp: dict, status: str):
    """Payroll picked the reimbursement up (in_run), paid it, or released it again (pending)."""
    st = {"in_run": "in_payroll", "paid": "reimbursed", "pending": "approved"}.get(status)
    if st:
        await db.expense_claims.update_one({"_id": inp["source"]["id"], "status": {"$in": ["approved", "in_payroll",
                                                                                           "reimbursed"]}},
                                           {"$set": {"status": st, "payroll_run_id": inp.get("run_id"),
                                                     "updated_at": now()},
                                            "$push": {"history": {"at": now(), "status": st,
                                                                  "by": {"id": "payroll", "name": "Payroll"}}}})


# ---------- lists, detail, review ----------

def _own_view(d: dict, user: dict) -> dict:
    """Budget positions (department and business unit totals include other people's claims) are for approvers and
    finance; the person who filed the claim sees its status only."""
    if d.get("employee", {}).get("id") == user["_id"] and not (is_finance(user) or "ceo" in user.get("role_ids", [])):
        d["budget"] = None
    return d


@router.get("/claims")
async def list_claims(user: dict = Depends(require("expenses")), scope: str = Query("all", pattern="^(mine|team|all)$"),
                      status: str | None = None, company_id: str | None = None, q: str | None = None,
                      review: bool = False, skip: int = Query(0, ge=0), limit: int = Query(200, le=1000)):
    parts = [await visibility(user, scope), {"status": {"$ne": "cancelled"}}]
    if status:
        parts.append({"status": {"$in": status.split(",")}})
    if company_id:
        parts.append({"company_id": company_id})
    if q:
        parts.append(search(q, "number", "merchant", "employee.name", "description"))
    if review:  # EXP-05: Finance's queue
        if "ceo" not in user.get("role_ids", []):
            require_finance(user)
        parts.append({"status": "submitted", "$or": [{"ai.status": "unsure"}, {"budget.over": True}],
                      "ai.verified_by": {"$exists": False}})
    q_ = {"$and": parts}
    total = await db.expense_claims.count_documents(q_)
    items = [_own_view(out(c), user) async for c in db.expense_claims.find(q_, {"history": 0}).sort("created_at", -1).skip(skip).limit(limit)]
    # who a submitted claim is waiting on (the current approval step's role)
    ids = [c["approval_id"] for c in items if c.get("status") == "submitted" and c.get("approval_id")]
    if ids:
        step = {a["_id"]: a["steps"][a["current"]]["role"] async for a in db.approvals.find(
            {"_id": {"$in": ids}, "status": "pending"}, {"steps": 1, "current": 1})}
        for c in items:
            c["waiting_on"] = step.get(c.get("approval_id"))
    return {"items": items, "total": total}


@router.get("/claims/{cid}")
async def get_claim(cid: str, user: dict = Depends(require("expenses"))):
    c = await db.expense_claims.find_one({"$and": [{"_id": cid}, await visibility(user)]})
    if not c:
        # an approver on the current step sees what they approve
        apr = await db.approvals.find_one({"doc_type": "expense", "doc_id": cid, **scope_filter(user)})
        if not apr or not set(s["role"] for s in apr["steps"]) & set(user.get("role_ids", [])):
            raise HTTPException(404, "Claim not found")
        c = await db.expense_claims.find_one({"_id": cid})
    d = _own_view(out(c), user)
    d["approval"] = out(await db.approvals.find_one({"_id": c.get("approval_id")})) if c.get("approval_id") else None
    if c.get("advance_id"):
        a = await db.cash_advances.find_one({"_id": c["advance_id"]}, {"number": 1})
        d["advance_number"] = a and a["number"]
    d["journal"] = await books.entry_by_key(f"exp:{cid}")
    pin = await db.payroll_inputs.find_one({"source.type": "expense_claim", "source.id": cid},
                                           {"status": 1, "period": 1, "amount_minor": 1, "kind": 1})
    d["payroll_input"] = out(pin)
    return d


class VerifyIn(BaseModel):
    category: str | None = None
    note: str | None = Field(None, max_length=300)


@router.post("/claims/{cid}/verify")
async def verify_claim(cid: str, body: VerifyIn, user: dict = Depends(require("expenses", "edit"))):
    """Finance checked a receipt the AI was unsure of (optionally correcting the category)."""
    require_finance(user)
    c = await db.expense_claims.find_one({"_id": cid, **scope_filter(user)})
    if not c or c["status"] not in ("submitted", "approved"):
        raise HTTPException(404, "Claim not found or already settled")
    if c["employee"]["id"] == user["_id"]:
        raise HTTPException(403, "You can't check the receipt on your own claim")
    upd = {"ai.verified_by": actor(user), "ai.verified_at": now(), "ai.verify_note": body.note}
    if body.category and body.category != c["category"]:
        accepted = (await get("expense_policy", DEFAULT_POLICY))["accepted_categories"]
        if c["status"] != "submitted":
            raise HTTPException(400, "The category can only change on a submitted claim")
        if body.category not in accepted or body.category not in EXPENSE_CATEGORIES:
            raise HTTPException(400, f"category must be one of {', '.join(accepted)}")
        upd["category"] = body.category
    await db.expense_claims.update_one({"_id": cid}, {"$set": upd})
    rid = (c.get("ai") or {}).get("review_id")
    if rid:
        await db.ai_reviews.update_one({"_id": rid, "status": "open"}, {"$set": {
            "status": "approved", "resolved_by": user["_id"], "resolved_at": now(), "final": {"verified": True}}})
    await audit.log(user, "expense.verified", "expense_claim", cid, before={"category": c["category"]},
                    after={"category": upd.get("category", c["category"]), "note": body.note}, company_id=c["company_id"])
    return out(await db.expense_claims.find_one({"_id": cid}))


@gateway.on_resolved("receipt_validation")
async def _review_resolved(review: dict, approved: bool, final, user: dict):
    """Resolved from the AI review queue: approved clears the flag; rejected is shown to the approvers."""
    cid = (review.get("context") or {}).get("claim_id")
    key = "ai.verified_by" if approved else "ai.rejected_by"
    await db.expense_claims.update_one({"_id": cid}, {"$set": {key: actor(user), "ai.verified_at": now()}})


@router.get("/approvals")
async def my_approvals(user: dict = Depends(require("expenses"))):
    """Claims and advances waiting on this person, with the AI verdict and budget the approver needs (EXP-04/05)."""
    items = []
    # P28 (FLOW4-R1): the Sign-off Desk's own rule (`approvals.waiting_on`), narrowed to claims and advances
    for a in await approvals.waiting_on(user, scope_filter(user)):
        if a["doc_type"] not in ("expense", "cash_advance"):
            continue
        coll = "expense_claims" if a["doc_type"] == "expense" else "cash_advances"
        doc = await db[coll].find_one({"_id": a["doc_id"]}, {"history": 0})
        if doc:
            items.append({"approval": out(a), "kind": a["doc_type"], "doc": out(doc)})
    return {"items": items}


@router.get("/summary")
async def summary(user: dict = Depends(require("expenses"))):
    """Headline figures for the person (own claims) and, for Finance, the queues."""
    mine = {"employee.id": user["_id"]}
    agg = await db.expense_claims.aggregate([{"$match": {**mine, "status": {"$ne": "cancelled"}}},
                                             {"$group": {"_id": {"s": "$status", "c": "$currency"},
                                                         "n": {"$sum": 1}, "t": {"$sum": "$amount_minor"}}}]).to_list(100)
    by = {}
    for r in agg:
        b = by.setdefault(r["_id"]["s"], {"count": 0, "amounts": {}})
        b["count"] += r["n"]
        b["amounts"][r["_id"]["c"]] = r["t"]
    res = {"mine": by}
    if is_finance(user) or "ceo" in user.get("role_ids", []):
        sf = scope_filter(user)
        res["review"] = await db.expense_claims.count_documents({**sf, "status": "submitted", "ai.verified_by": {"$exists": False},
                                                                 "$or": [{"ai.status": "unsure"}, {"budget.over": True}]})
        res["to_release"] = await db.cash_advances.count_documents({**sf, "status": "approved"})
        res["overdue_advances"] = await db.cash_advances.count_documents({**sf, "status": "overdue"})
    return res
