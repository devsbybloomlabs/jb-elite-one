"""EXP-03 cash advances and petty cash, EXP-07 liquidation deadline.

Advance: requested -> approval (doc_type cash_advance) -> approved -> released by Finance (bank or a petty cash fund)
-> liquidating (claims settled via the advance) -> closed once approved claims + cash returned + payroll deductions
cover it. Past the hard cutoff with a balance it is `overdue`: new advances are blocked and the unliquidated balance
is queued as a payroll deduction. Petty cash funds hold a float per company/department with a custodian; claims paid
from the fund reduce its balance, replenishment tops it up from the bank, and counts reconcile the cash on hand."""

from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from app.core import approvals, audit, seq
from app.core.dates import local_today
from app.core.db import db
from app.core.ids import new_id, now
from app.core.notifications import notify
from app.core.rbac import require, scope_filter
from app.modules.common import actor, ensure_company, get_scoped, out, search
from app.modules.expenses.common import (default_company, is_finance, month_end, person, require_finance,
                                         visibility)
from app.modules.expenses.rules import DEFAULT_LIQUIDATION, DEFAULT_PETTY_CASH
from app.modules.finance import hooks
from app.modules.finance import queries as books
from app.modules.finance.common import functional_currency
from app.modules.hr import inputs
from app.rules import get

router = APIRouter(prefix="/expenses", tags=["expenses"])
OPEN = ("released", "liquidating", "overdue")
SYSTEM = {"id": "system", "name": "System"}


# ---------- deadlines and totals ----------

async def deadlines(released_on: str) -> tuple[str, str]:
    rule = await get("liquidation_rules", DEFAULT_LIQUIDATION)
    rel = date.fromisoformat(released_on)
    due = month_end(rel)
    cutoff = (due + timedelta(days=1)).replace(day=int(rule["cutoff_day"]))
    return due.isoformat(), cutoff.isoformat()


async def totals(adv: dict) -> dict:
    spent = pending = 0
    async for c in db.expense_claims.find({"advance_id": adv["_id"], "settle_via": "advance"},
                                          {"amount_minor": 1, "status": 1}):
        if c["status"] in ("approved", "in_payroll", "reimbursed"):
            spent += c["amount_minor"]
        elif c["status"] in ("submitted", "draft"):
            pending += c["amount_minor"]
    returned = sum(r["amount_minor"] for r in adv.get("returns") or [])
    deds = [adv.get("deduction") or {}] + list(adv.get("deductions_prior") or [])
    ded_paid = sum(d.get("amount_minor", 0) for d in deds if d.get("status") == "paid")
    ded_open = sum(d.get("amount_minor", 0) for d in deds if d.get("status") in ("pending", "in_run"))
    amt = adv["amount_minor"]
    return {"spent_minor": spent, "pending_minor": pending, "returned_minor": returned, "deducted_minor": ded_paid,
            "deduction_queued_minor": ded_open,
            "outstanding_minor": max(amt - spent - returned - ded_paid, 0),
            # what a new claim or a cash return may still use
            "available_minor": max(amt - spent - pending - returned - ded_paid - ded_open, 0)}


async def refresh(adv_id: str) -> dict | None:
    """Recompute totals and move the status: released -> liquidating -> closed."""
    adv = await db.cash_advances.find_one({"_id": adv_id})
    if not adv or adv["status"] not in OPEN:
        return adv
    t = await totals(adv)
    st = adv["status"]
    if t["outstanding_minor"] == 0 and t["pending_minor"] == 0:
        st = "closed"
    elif st == "released" and (t["spent_minor"] or t["pending_minor"] or t["returned_minor"]):
        st = "liquidating"
    upd = {"totals": t, "status": st, "updated_at": now()}
    if st == "closed" and adv["status"] != "closed":
        upd["closed_on"] = local_today().isoformat()
    await db.cash_advances.update_one({"_id": adv_id}, {"$set": upd})
    adv = {**adv, **upd}
    if adv["status"] == "overdue" and await sync_deduction(adv):
        return await refresh(adv_id)
    return adv


# ---------- petty cash funds ----------

async def fund_move(fund_id: str, delta: int, entry: dict, *, guard: bool = False) -> bool:
    """Change a fund's balance and log the movement (disbursement < 0, replenishment/return > 0). With `guard` a
    disbursement only happens while the fund holds enough cash (one conditional update); returns whether it moved."""
    q = {"_id": fund_id, **({"balance_minor": {"$gte": -delta}} if guard and delta < 0 else {})}
    res = await db.petty_cash_funds.update_one(q, {"$inc": {"balance_minor": delta},
                                                   "$push": {"movements": {"$each": [{**entry, "amount_minor": delta,
                                                                                      "at": now()}],
                                                                           "$slice": -500}}})
    return res.modified_count == 1


class FundIn(BaseModel):
    name: str = Field(..., min_length=2, max_length=80)
    company_id: str
    department: str | None = Field(None, max_length=40)
    custodian_user_id: str
    float_minor: int = Field(..., gt=0, le=10 ** 11)


async def create_fund(body: FundIn, user: dict, on: str | None = None) -> dict:
    cust = await db.users.find_one({"_id": body.custodian_user_id, "active": {"$ne": False}, "kind": {"$ne": "customer"}},
                                   {"name": 1})
    if not cust:
        raise HTTPException(404, "Custodian not found")
    fund = {"_id": new_id("pcf"), "name": body.name, "company_id": body.company_id, "department": body.department,
            "custodian": {"id": cust["_id"], "name": cust.get("name")},
            "currency": await functional_currency(body.company_id), "float_minor": body.float_minor,
            "balance_minor": 0, "movements": [], "counts": [], "active": True, "created_at": now(), "seed": None}
    await db.petty_cash_funds.insert_one(fund)
    await replenish(fund, body.float_minor, user, on=on, note="Opening float")
    await audit.log(user, "petty_cash.created", "petty_cash_fund", fund["_id"], after={"float_minor": body.float_minor},
                    company_id=body.company_id)
    return await db.petty_cash_funds.find_one({"_id": fund["_id"]})


async def replenish(fund: dict, amount: int, user: dict, *, on: str | None = None, note: str = "Replenished"):
    ref = new_id("rpl")
    await fund_move(fund["_id"], amount, {"kind": "replenishment", "ref": ref, "note": note, "on": on or local_today().isoformat(),
                                          "by": actor(user) if "_id" in user else user})
    await hooks.petty_cash_replenished(fund, amount, ref=ref, on=on, by=actor(user) if "_id" in user else user)


@router.get("/funds")
async def list_funds(user: dict = Depends(require("expenses"))):
    q = {**scope_filter(user), "active": True}
    if not is_finance(user) and "ceo" not in user.get("role_ids", []):
        q["custodian.id"] = user["_id"]
    items = []
    async for f in db.petty_cash_funds.find(q, {"movements": {"$slice": -20}}).sort("name", 1):
        f = out(f)
        f["low"] = f["balance_minor"] * 100 < f["float_minor"] * (await get("petty_cash_rules", DEFAULT_PETTY_CASH))["replenish_below_pct"]
        items.append(f)
    return {"items": items}


@router.get("/funds/options")
async def fund_options(company_id: str, user: dict = Depends(require("expenses"))):
    """Funds a claim can be paid from (any staff member can pick one)."""
    ensure_company(user, company_id)
    return {"items": [{"id": f["_id"], "name": f["name"], "balance_minor": f["balance_minor"], "currency": f["currency"]}
                      async for f in db.petty_cash_funds.find({"company_id": company_id, "active": True})]}


@router.get("/people")
async def people(user: dict = Depends(require("expenses", "create")), q: str | None = Query(None, max_length=80),
                 company_id: str | None = None, limit: int = Query(20, ge=1, le=50)):
    """EXP-03: staff Finance can pick as a petty cash custodian (name, email, department). Finance only."""
    require_finance(user)
    f: dict = {"active": {"$ne": False}, "kind": {"$ne": "customer"}, **search(q, "name", "email", "department")}
    mine = [c for c in user.get("company_ids") or [] if c != "*"]
    if company_id:
        default_company(user, company_id)
        f["company_ids"] = {"$in": ["*", company_id]}
    elif "*" not in (user.get("company_ids") or []):
        f["company_ids"] = {"$in": ["*", *mine]}
    items = [{"id": u["_id"], "name": u.get("name"), "email": u.get("email"), "department": u.get("department")}
             async for u in db.users.find(f, {"name": 1, "email": 1, "department": 1}).sort("name", 1).limit(limit)]
    return {"items": items}


@router.post("/funds")
async def post_fund(body: FundIn, user: dict = Depends(require("expenses", "create"))):
    require_finance(user)
    default_company(user, body.company_id)
    return out(await create_fund(body, user))


@router.get("/funds/{fid}")
async def get_fund(fid: str, user: dict = Depends(require("expenses"))):
    f = await get_scoped("petty_cash_funds", fid, user, "Fund")
    if not is_finance(user) and f["custodian"]["id"] != user["_id"] and "ceo" not in user.get("role_ids", []):
        raise HTTPException(404, "Fund not found")
    return out(f)


class AmountIn(BaseModel):
    amount_minor: int | None = Field(None, gt=0, le=10 ** 11)
    note: str | None = Field(None, max_length=200)
    on: date | None = None


@router.post("/funds/{fid}/replenish")
async def post_replenish(fid: str, body: AmountIn, user: dict = Depends(require("expenses", "edit"))):
    require_finance(user)
    f = await get_scoped("petty_cash_funds", fid, user, "Fund")
    amt = body.amount_minor or (f["float_minor"] - f["balance_minor"])
    if amt <= 0:
        raise HTTPException(400, "The fund is already at its float")
    await replenish(f, amt, user, on=body.on.isoformat() if body.on else None, note=body.note or "Replenished")
    await audit.log(user, "petty_cash.replenished", "petty_cash_fund", fid, after={"amount_minor": amt},
                    company_id=f["company_id"])
    return out(await db.petty_cash_funds.find_one({"_id": fid}))


class CountIn(BaseModel):
    counted_minor: int = Field(..., ge=0, le=10 ** 11)
    note: str | None = Field(None, max_length=200)


@router.post("/funds/{fid}/count")
async def post_count(fid: str, body: CountIn, user: dict = Depends(require("expenses", "edit"))):
    """Cash count / reconciliation: counted cash against the book balance; a variance notifies Finance."""
    f = await get_scoped("petty_cash_funds", fid, user, "Fund")
    if not is_finance(user) and f["custodian"]["id"] != user["_id"]:
        raise HTTPException(403, "Only the custodian or Finance can count this fund")
    count = {"at": now(), "on": local_today().isoformat(), "by": actor(user), "counted_minor": body.counted_minor,
             "book_minor": f["balance_minor"], "variance_minor": body.counted_minor - f["balance_minor"], "note": body.note}
    await db.petty_cash_funds.update_one({"_id": fid}, {"$push": {"counts": count}, "$set": {"last_count": count}})
    if count["variance_minor"]:
        await notify(title=f"Petty cash variance: {f['name']}", roles=["finance_manager"],
                     body=f"Counted {body.counted_minor / 100:,.2f} vs book {f['balance_minor'] / 100:,.2f} {f['currency']}",
                     link="/expenses/advances", entity="petty_cash_fund", entity_id=fid)
    await audit.log(user, "petty_cash.counted", "petty_cash_fund", fid, after=count, company_id=f["company_id"])
    return out(await db.petty_cash_funds.find_one({"_id": fid}))


# ---------- cash advances ----------

class AdvanceIn(BaseModel):
    company_id: str | None = None
    purpose: str = Field(..., min_length=3, max_length=300)
    amount_minor: int = Field(..., gt=0, le=10 ** 11)
    needed_on: date | None = None


async def blocked(user_id: str) -> dict | None:
    rule = await get("liquidation_rules", DEFAULT_LIQUIDATION)
    if not rule.get("block_new_advances"):
        return None
    return await db.cash_advances.find_one({"employee.id": user_id, "status": "overdue"}, {"number": 1})


async def request_advance(body: AdvanceIn, user: dict) -> dict:
    cid = default_company(user, body.company_id)
    over = await blocked(user["_id"])
    if over:
        raise HTTPException(409, f"Liquidate overdue advance {over['number']} before requesting a new one")
    emp, dept = await person(user)
    cur = await functional_currency(cid)
    adv = {"_id": new_id("adv"), "number": await seq.next_number("CA", cid), "company_id": cid, "employee": emp,
           "department": dept, "purpose": body.purpose, "amount_minor": body.amount_minor, "currency": cur,
           "needed_on": (body.needed_on or local_today()).isoformat(), "status": "requested", "returns": [],
           "reminders": [], "created_at": now(), "updated_at": now()}
    await db.cash_advances.insert_one(adv)
    apr = await approvals.request(doc_type="cash_advance", doc_id=adv["_id"], company_id=cid, requester=user,
                                  title=f"Cash advance {adv['number']}: {emp['name']}", amount_minor=body.amount_minor,
                                  currency=cur, reason=body.purpose, link=f"/expenses/advances/{adv['_id']}",
                                  department=dept)
    await db.cash_advances.update_one({"_id": adv["_id"]}, {"$set": {"approval_id": apr["_id"]}})
    await audit.log(user, "cash_advance.requested", "cash_advance", adv["_id"], after={"amount_minor": body.amount_minor},
                    company_id=cid)
    if apr["status"] == "approved":
        await _on_advance({**apr, "doc_id": adv["_id"]})
    return await db.cash_advances.find_one({"_id": adv["_id"]})


@approvals.on_decided("cash_advance")
async def _on_advance(apr: dict):
    adv = await db.cash_advances.find_one({"_id": apr["doc_id"]})
    if not adv or adv["status"] != "requested":
        return
    st = "approved" if apr["status"] == "approved" else "rejected"
    await db.cash_advances.update_one({"_id": adv["_id"]}, {"$set": {"status": st, "decided_at": now()}})
    if st == "approved":
        await notify(title=f"Cash advance {adv['number']} approved: release it", roles=["accountant", "finance_manager"],
                     body=f"{adv['employee']['name']}, {adv['currency']} {adv['amount_minor'] / 100:,.2f}, needed "
                          f"{adv['needed_on']}", link=f"/expenses/advances/{adv['_id']}", entity="cash_advance",
                     entity_id=adv["_id"])


@router.post("/advances")
async def post_advance(body: AdvanceIn, user: dict = Depends(require("expenses", "create"))):
    return out(await request_advance(body, user))


@router.get("/advances")
async def list_advances(user: dict = Depends(require("expenses")), scope: str = Query("all", pattern="^(mine|team|all)$"),
                        status: str | None = None, limit: int = Query(200, le=1000)):
    q = await visibility(user, scope)
    if status == "open":
        q = {"$and": [q, {"status": {"$in": list(OPEN)}}]}
    elif status:
        q = {"$and": [q, {"status": status}]}
    items = [out(a) async for a in db.cash_advances.find(q).sort("created_at", -1).limit(limit)]
    return {"items": items, "blocked": bool(await blocked(user["_id"]))}


class WithdrawIn(BaseModel):
    reason: str | None = Field(None, max_length=300)


@router.post("/advances/{aid}/withdraw")
async def withdraw_advance(aid: str, body: WithdrawIn | None = None, user: dict = Depends(require("expenses", "create"))):
    """P28 (FLOW4-9): the employee (or Finance) calls off an advance that is waiting for sign-off or approved but not yet
    released. One conditional update; its approval leaves the approvers' queue; nothing was paid, so nothing is reversed."""
    adv = await db.cash_advances.find_one({"_id": aid})
    if not adv or not (adv["employee"]["id"] == user["_id"] or is_finance(user)):
        raise HTTPException(404, "Advance not found")
    reason = ((body.reason if body else None) or "withdrawn").strip()
    res = await db.cash_advances.update_one({"_id": aid, "status": {"$in": ["requested", "approved"]}}, {"$set": {
        "status": "cancelled", "cancelled_at": now(), "cancel_reason": reason, "updated_at": now()}})
    if not res.modified_count:
        raise HTTPException(409, f"Only an advance waiting for sign-off or not yet released can be withdrawn (this one is {adv['status']})")
    await approvals.withdraw(aid, user, "advance withdrawn")
    await audit.log(user, "cash_advance.withdrawn", "cash_advance", aid, before={"status": adv["status"]},
                    after={"status": "cancelled"}, reason=reason, company_id=adv["company_id"])
    return out(await db.cash_advances.find_one({"_id": aid}))


async def _visible_advance(aid: str, user: dict) -> dict:
    adv = await db.cash_advances.find_one({"$and": [{"_id": aid}, await visibility(user)]})
    if not adv:
        raise HTTPException(404, "Advance not found")
    return adv


@router.get("/advances/{aid}")
async def get_advance(aid: str, user: dict = Depends(require("expenses"))):
    adv = await _visible_advance(aid, user)
    d = out(adv)
    d["totals"] = await totals(adv)
    d["claims"] = [out(c) async for c in db.expense_claims.find({"advance_id": aid}, {"number": 1, "merchant": 1, "date": 1,
                                                                                      "amount_minor": 1, "currency": 1,
                                                                                      "status": 1, "settle_via": 1})]
    d["approval"] = out(await db.approvals.find_one({"_id": adv.get("approval_id")})) if adv.get("approval_id") else None
    d["journals"] = [{k: j[k] for k in ("id", "number", "date", "memo")} for j in await books.entries_for("cash_advance", aid)]
    return d


class ReleaseIn(BaseModel):
    source: str = Field("bank", pattern="^(bank|petty_cash)$")
    fund_id: str | None = None
    released_on: date | None = None  # back-dating is for Finance catching up paper releases


async def release(adv: dict, body: ReleaseIn, user: dict) -> dict:
    if adv["status"] != "approved":
        raise HTTPException(409, f"Advance is {adv['status']}, not approved")
    if body.released_on and body.released_on > local_today():
        raise HTTPException(400, "The release date can't be in the future")
    if body.released_on and body.released_on < local_today() - timedelta(days=365):
        raise HTTPException(400, "The release date can't be more than a year back")
    on = (body.released_on or local_today()).isoformat()
    fund = None
    if body.source == "petty_cash":
        fund = await db.petty_cash_funds.find_one({"_id": body.fund_id, "company_id": adv["company_id"], "active": True})
        if not fund:
            raise HTTPException(400, "Pick a petty cash fund of this company")
        if fund["balance_minor"] < adv["amount_minor"]:
            raise HTTPException(409, "Not enough cash in the fund")
    due, cutoff = await deadlines(on)
    upd = {"status": "released", "source": body.source, "fund_id": fund["_id"] if fund else None, "released_on": on,
           "due_on": due, "cutoff_on": cutoff, "released_by": actor(user) if "_id" in user else user, "updated_at": now()}
    # one conditional update: only one concurrent release wins (the others see it already released)
    res = await db.cash_advances.update_one({"_id": adv["_id"], "status": "approved"}, {"$set": upd})
    if not res.modified_count:
        raise HTTPException(409, "Advance was already released")
    if fund and not await fund_move(fund["_id"], -adv["amount_minor"], {"kind": "advance", "ref": adv["number"], "on": on,
                                                                        "employee": adv["employee"]}, guard=True):
        await db.cash_advances.update_one({"_id": adv["_id"], "status": "released"}, {"$set": {
            "status": "approved", "updated_at": now()}, "$unset": {k: "" for k in upd if k not in ("status", "updated_at")}})
        raise HTTPException(409, "Not enough cash in the fund")
    await hooks.advance_released(adv["_id"], by=actor(user) if "_id" in user else user)
    await notify(title=f"Cash advance {adv['number']} released", user_ids=[adv["employee"]["id"]],
                 body=f"Liquidate by {due} (hard cutoff {cutoff}).", link=f"/expenses/advances/{adv['_id']}",
                 entity="cash_advance", entity_id=adv["_id"])
    return await refresh(adv["_id"])


@router.post("/advances/{aid}/release")
async def post_release(aid: str, body: ReleaseIn, user: dict = Depends(require("expenses", "edit"))):
    require_finance(user)
    adv = await get_scoped("cash_advances", aid, user, "Advance")
    res = await release(adv, body, user)
    await audit.log(user, "cash_advance.released", "cash_advance", aid, after={"source": body.source},
                    company_id=adv["company_id"])
    return out(res)


class ReturnIn(BaseModel):
    amount_minor: int = Field(..., gt=0, le=10 ** 11)
    reference: str | None = Field(None, max_length=80)
    on: date | None = None


async def cash_return(adv: dict, body: ReturnIn, user: dict) -> dict:
    if adv["status"] not in OPEN:
        raise HTTPException(409, f"Advance is {adv['status']}")
    if body.on and body.on > local_today():
        raise HTTPException(400, "The return date can't be in the future")
    t = await totals(adv)
    ded = adv.get("deduction") or {}
    cancelling = ded.get("status") == "pending"
    if cancelling:
        # cash handed back before payroll ran: it must clear the balance, and the queued deduction is withdrawn
        left = t["available_minor"] + ded.get("amount_minor", 0)
        if body.amount_minor != left:
            raise HTTPException(400, f"A payroll deduction is queued; return the full {left / 100:,.2f} "
                                     f"{adv['currency']} or leave it to payroll")
    elif body.amount_minor > t["available_minor"]:
        raise HTTPException(400, f"At most {t['available_minor'] / 100:,.2f} {adv['currency']} can be returned")
    # Total cash that may come back: the advance less approved/pending claims and the deductions that stay. The push is
    # conditional on the returns already recorded (and the deduction unchanged), so concurrent returns can't exceed it.
    cap = t["available_minor"] + t["returned_minor"] + (ded.get("amount_minor", 0) if cancelling else 0)
    ref = new_id("ret")
    on = (body.on or local_today()).isoformat()
    by = actor(user) if "_id" in user else user
    cond = {"_id": adv["_id"], "status": {"$in": list(OPEN)},
            "$expr": {"$lte": [{"$add": [{"$sum": {"$ifNull": ["$returns.amount_minor", []]}}, body.amount_minor]}, cap]}}
    if ded:
        cond.update({"deduction.input_id": ded.get("input_id"), "deduction.status": ded.get("status")})
    else:
        cond["deduction"] = {"$in": [None, {}]}
    res = await db.cash_advances.update_one(cond, {"$push": {"returns": {
        "ref": ref, "amount_minor": body.amount_minor, "on": on, "reference": body.reference, "by": by}}})
    if not res.modified_count:
        raise HTTPException(409, "The advance changed meanwhile (another return or a payroll deduction); reload and retry")
    if cancelling:
        await inputs.cancel("cash_advance", ded.get("source_id") or adv["_id"])
        await db.cash_advances.update_one({"_id": adv["_id"], "deduction.input_id": ded.get("input_id")},
                                          {"$set": {"deduction.status": "cancelled"}})
    if adv.get("source") == "petty_cash" and adv.get("fund_id"):
        await fund_move(adv["fund_id"], body.amount_minor, {"kind": "advance_return", "ref": adv["number"], "on": on})
    await hooks.advance_cash_returned(adv["_id"], body.amount_minor, ref=ref, on=on, by=by)
    return await refresh(adv["_id"])


@router.post("/advances/{aid}/return")
async def post_return(aid: str, body: ReturnIn, user: dict = Depends(require("expenses", "edit"))):
    """Unspent cash handed back to Finance (or the fund)."""
    require_finance(user)
    adv = await get_scoped("cash_advances", aid, user, "Advance")
    res = await cash_return(adv, body, user)
    await audit.log(user, "cash_advance.returned", "cash_advance", aid, after={"amount_minor": body.amount_minor},
                    company_id=adv["company_id"])
    return out(res)


@router.get("/liquidation")
async def liquidation_board(user: dict = Depends(require("expenses"))):
    """Open advances with what is left to liquidate and the days to the due date and cutoff (EXP-07)."""
    q = {"$and": [await visibility(user), {"status": {"$in": list(OPEN)}}]}
    today = local_today()
    items = []
    async for a in db.cash_advances.find(q).sort("cutoff_on", 1):
        t = await totals(a)
        d = out(a)
        d["totals"] = t
        d["days_to_due"] = (date.fromisoformat(a["due_on"]) - today).days if a.get("due_on") else None
        d["days_to_cutoff"] = (date.fromisoformat(a["cutoff_on"]) - today).days if a.get("cutoff_on") else None
        items.append(d)
    return {"items": items, "rules": await get("liquidation_rules", DEFAULT_LIQUIDATION)}


# ---------- EXP-07 nightly liquidation job ----------

async def sweep(today: date | None = None) -> dict:
    """Remind before the due date; past the hard cutoff mark the advance overdue (which blocks new advances) and
    queue the unliquidated balance as a payroll deduction."""
    rule = await get("liquidation_rules", DEFAULT_LIQUIDATION)
    today = today or local_today()
    n = {"reminded": 0, "overdue": 0, "deductions": 0}
    async for a in db.cash_advances.find({"status": {"$in": list(OPEN)}, "due_on": {"$ne": None}}):
        a = await refresh(a["_id"])
        if a["status"] not in OPEN:
            continue
        t = a["totals"]
        due, cutoff = date.fromisoformat(a["due_on"]), date.fromisoformat(a["cutoff_on"])
        days_left = (due - today).days
        sent = {r.get("stage") for r in a.get("reminders") or []}
        # the latest stage reached (fewest days before due); earlier stages that were skipped are not sent late
        reached = [d for d in rule["reminder_days_before"] if days_left <= d]
        stage = f"d-{min(reached)}" if reached and today <= cutoff else None
        if stage in sent:
            stage = None
        if stage and t["outstanding_minor"] > 0:
            await notify(title=f"Liquidate cash advance {a['number']} by {a['due_on']}", user_ids=[a["employee"]["id"]],
                         body=f"{a['currency']} {t['outstanding_minor'] / 100:,.2f} still to liquidate. Hard cutoff "
                              f"{a['cutoff_on']}.", link=f"/expenses/advances/{a['_id']}", entity="cash_advance",
                         entity_id=a["_id"])
            await db.cash_advances.update_one({"_id": a["_id"]}, {"$push": {"reminders": {"stage": stage, "at": now()}}})
            n["reminded"] += 1
        if today > cutoff and a["status"] != "overdue":
            await db.cash_advances.update_one({"_id": a["_id"]}, {"$set": {"status": "overdue", "overdue_on": today.isoformat()}})
            await notify(title=f"Cash advance {a['number']} is overdue", tier="urgent",
                         user_ids=[a["employee"]["id"]], roles=["finance_manager", "accountant"],
                         body=f"{a['employee']['name']}: {a['currency']} {t['outstanding_minor'] / 100:,.2f} not "
                              f"liquidated by the {a['cutoff_on']} cutoff. New advances are blocked.",
                         link=f"/expenses/advances/{a['_id']}", entity="cash_advance", entity_id=a["_id"])
            await audit.log(SYSTEM, "cash_advance.overdue", "cash_advance", a["_id"], actor_type="system",
                            after={"outstanding_minor": t["outstanding_minor"]}, company_id=a["company_id"])
            n["overdue"] += 1
        if today > cutoff:
            fresh = await db.cash_advances.find_one({"_id": a["_id"]})
            if await sync_deduction(fresh, today=today):
                n["deductions"] += 1
                await refresh(a["_id"])
    return n


async def sync_deduction(adv: dict, today: date | None = None) -> bool:
    """Keep the payroll deduction of an overdue advance equal to its unliquidated balance (EXP-07). Runs from the
    sweep and on every refresh, so a claim rejected (or approved) after the cutoff re-sizes the deduction. A pending
    deduction of the wrong size is withdrawn and queued again; deductions payroll already took stay, and only the
    difference is queued. Returns True when it changed anything."""
    rule = await get("liquidation_rules", DEFAULT_LIQUIDATION)
    if not adv or adv.get("status") != "overdue" or not rule.get("deduct_unliquidated"):
        return False
    today = today or local_today()
    t = await totals(adv)
    ded = adv.get("deduction") or {}
    pending = ded.get("amount_minor", 0) if ded.get("status") == "pending" else 0
    target = t["available_minor"] + pending  # what payroll should still take beyond in-run/paid deductions
    if target == pending:
        return False
    # optimistic lock: of two concurrent syncs only one re-sizes (the other's view of the advance is stale)
    rev = adv.get("deduction_rev") or 0
    won = await db.cash_advances.update_one({"_id": adv["_id"], "deduction_rev": {"$in": [None, 0]} if not rev else rev},
                                            {"$set": {"deduction_rev": rev + 1}})
    if not won.modified_count:
        return False
    if pending:
        await inputs.cancel("cash_advance", ded.get("source_id") or adv["_id"])
        await db.cash_advances.update_one({"_id": adv["_id"], "deduction.input_id": ded["input_id"]},
                                          {"$set": {"deduction.status": "cancelled"}})
    if target > 0:
        await queue_deduction(adv, target, period=today.isoformat()[:7])
    return True


async def queue_deduction(adv: dict, amount: int, period: str):
    """Queue the deduction. Payroll inputs are unique per source, so a re-sized one gets its own source id
    (`<advance id>:<n>`) with `advance_id` pointing back; the earlier ones move to `deductions_prior`."""
    fresh = await db.cash_advances.find_one({"_id": adv["_id"]}, {"deduction": 1, "deductions_prior": 1})
    prior = list(fresh.get("deductions_prior") or [])
    if fresh.get("deduction"):
        prior.append(fresh["deduction"])
    sid = adv["_id"] if not prior else f"{adv['_id']}:{len(prior) + 1}"
    inp = await inputs.queue(company_id=adv["company_id"], currency=adv["currency"], user=adv["employee"],
                             kind="advance_deduction", amount_minor=amount, period=period,
                             label=f"Unliquidated cash advance {adv['number']}",
                             source={"type": "cash_advance", "id": sid, "advance_id": adv["_id"], "number": adv["number"]})
    if inp:
        await db.cash_advances.update_one({"_id": adv["_id"]}, {"$set": {"deductions_prior": prior, "deduction": {
            "input_id": inp["_id"], "source_id": sid, "amount_minor": inp["amount_minor"], "status": inp["status"],
            "period": period}}})
        await notify(title=f"Payroll deduction queued for advance {adv['number']}", roles=["accountant"],
                     body=f"{adv['employee']['name']}: {adv['currency']} {amount / 100:,.2f}",
                     link=f"/expenses/advances/{adv['_id']}", entity="cash_advance", entity_id=adv["_id"])


@inputs.on_status("cash_advance")
async def _deduction_status(inp: dict, status: str):
    """Payroll took (or released) the deduction for an unliquidated advance."""
    aid = inp["source"].get("advance_id") or inp["source"]["id"]
    await db.cash_advances.update_one({"_id": aid, "deduction.input_id": inp["_id"]},
                                      {"$set": {"deduction.status": status, "updated_at": now()}})
    await db.cash_advances.update_one({"_id": aid, "deductions_prior.input_id": inp["_id"]},
                                      {"$set": {"deductions_prior.$.status": status, "updated_at": now()}})
    await refresh(aid)
