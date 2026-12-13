"""FIN-05 general ledger: the only writer of `journal_entries`.

Guardrails (docs/architecture.md): an entry is one document holding all its lines, so it is written
atomically; it must balance in the company's own currency; it is never edited or deleted (a correction
is a reversing entry, and the only field ever set afterwards is the `reversed_by` link); every automatic
posting carries an idempotency key, so a retried hook can't post twice; closed periods reject postings.
Manual journals are adjustments and go through the `journal` approval chain first (AI-07)."""

import datetime as dt
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, constr, field_validator
from pymongo.errors import DuplicateKeyError

from app.core import approvals, audit, jobs, seq
from app.core.dates import local_today
from app.core.db import db
from app.core.export import Dataset, register
from app.core.ids import new_id, now
from app.core.notifications import notify
from app.core.rbac import can, require, scope_filter
from app.modules.common import actor, ensure_company, out, search
from app.modules.finance.common import ACCOUNT_TYPES, CF_CLASSES, COA_TEMPLATE, DEFAULT_TAX, company, iso
from app.rules import get as get_rule

register(Dataset("journal_entries", "Journal entries", "journal_entries", "finance",
                 [("number", "Entry"), ("company_id", "Company"), ("date", "Date"), ("memo", "Memo"),
                  ("source.type", "Source"), ("source.number", "Source document"), ("total_minor", "Total", "money"),
                  ("status", "Status")], scoped=True, sort=[("date", -1), ("number", -1)]))

router = APIRouter(prefix="/finance", tags=["finance"])


async def finance_manager(user: dict = Depends(require("finance", "approve"))) -> dict:
    """Ledger control actions (reversals, periods, chart of accounts, company settings) need someone who
    both works the books (edit) and signs off (approve): finance managers, not read-and-approve roles."""
    if not await can(user, "finance", "edit"):
        raise HTTPException(403, "Only finance managers can do this")
    return user
SYSTEM = {"id": "system", "name": "System"}


class LedgerError(HTTPException):
    def __init__(self, detail: str, code: int = 400):
        super().__init__(code, detail)


# ---------- chart of accounts ----------

async def ensure_coa(company_id: str) -> int:
    """Create the placeholder chart for a company, and add template accounts a later phase introduced
    (by code, never touching existing ones). Returns accounts created."""
    have = {a["code"] async for a in db.accounts.find({"company_id": company_id}, {"code": 1})}
    missing = [row for row in COA_TEMPLATE if row[0] not in have]
    if not missing:
        return 0
    t = now()
    for code, name, typ, cf, flags in missing:
        await db.accounts.update_one({"_id": f"{company_id}:{code}"}, {"$setOnInsert": {
            "company_id": company_id, "code": code, "name": name, "type": typ, "cf": cf,
            "intercompany": bool(flags.get("intercompany")), "control": flags.get("control"),
            "category": flags.get("category"), "active": True, "placeholder": True, "created_at": t}}, upsert=True)
    return len(missing)


async def accounts_map(company_id: str) -> dict[str, dict]:
    await ensure_coa(company_id)
    return {a["code"]: a async for a in db.accounts.find({"company_id": company_id})}


# ---------- periods ----------

def period_of(d: str) -> str:
    return d[:7]


async def is_closed(company_id: str, d: str) -> bool:
    return bool(await db.periods.find_one({"_id": f"{company_id}:{period_of(d)}", "status": "closed"}, {"_id": 1}))


async def first_open_date(company_id: str, d: str) -> str:
    """Automatic postings dated in a closed period move to the first day of the next open month."""
    cur = date.fromisoformat(d)
    for _ in range(36):
        if not await is_closed(company_id, cur.isoformat()):
            return cur.isoformat()
        cur = date(cur.year + cur.month // 12, cur.month % 12 + 1, 1)
    raise LedgerError("No open period found", 409)


# ---------- posting ----------

def _line(acc: dict, debit: int, credit: int, dims: dict | None, memo: str | None) -> dict:
    return {"account": acc["code"], "account_name": acc["name"], "type": acc["type"], "cf": acc.get("cf"),
            "intercompany": acc.get("intercompany", False), "debit_minor": int(debit), "credit_minor": int(credit),
            "dims": {k: v for k, v in (dims or {}).items() if v not in (None, "")}, "memo": memo}


async def post(*, company_id: str, on: str, lines: list[dict], memo: str, source: dict, idempotency_key: str | None,
               by: dict | None = None, auto: bool = True, txn: dict | None = None, reversal_of: str | None = None) -> dict:
    """Post a balanced entry. `lines` items: {account, debit_minor|credit_minor, dims?, memo?} in the company's
    currency. Returns the entry (the existing one if this idempotency key was already posted)."""
    if idempotency_key:
        existing = await db.journal_entries.find_one({"idempotency_key": idempotency_key})
        if existing:
            return existing
    co = await company(company_id)
    accs = await accounts_map(company_id)
    on = iso(on)
    try:
        day = date.fromisoformat(str(on)[:10])
    except ValueError:
        raise LedgerError(f"Entry date must be YYYY-MM-DD, got {on!r}", 400)
    on = day.isoformat()
    if not (date(2000, 1, 1) <= day <= local_today() + timedelta(days=366)):
        raise LedgerError(f"Entry date {on} is outside the allowed range (2000-01-01 to a year ahead)", 400)
    if await is_closed(company_id, on):
        if not auto:
            raise LedgerError(f"Period {period_of(on)} is closed for {company_id}", 409)
        on = await first_open_date(company_id, on)
    lock = (await get_rule("finance_lock_date", {}) or {}).get(company_id)  # P13c lock date (Manager.io)
    if lock and on <= lock:
        if not auto:
            raise LedgerError(f"The books are locked up to {lock} for {company_id}. Date the entry after it.", 409)
        on = (date.fromisoformat(lock) + timedelta(days=1)).isoformat()
    built, dr, cr = [], 0, 0
    for ln in lines:
        d, c = int(ln.get("debit_minor") or 0), int(ln.get("credit_minor") or 0)
        if d == 0 and c == 0:
            continue
        if d < 0 or c < 0 or (d and c):
            raise LedgerError("Each line is either a debit or a credit, and positive")
        acc = accs.get(str(ln["account"]))
        if not acc or not acc.get("active", True):
            raise LedgerError(f"Account {ln['account']} doesn't exist or is inactive for {company_id}")
        dims = {"country": co.get("country"), **(ln.get("dims") or {})}
        built.append(_line(acc, d, c, dims, ln.get("memo")))
        dr, cr = dr + d, cr + c
    if len(built) < 2:
        raise LedgerError("A journal entry needs at least two lines")
    if dr != cr:
        raise LedgerError(f"Entry doesn't balance: debits {dr} vs credits {cr}")
    entry = {"_id": new_id("je"), "number": await seq.next_number("JE", company_id), "company_id": company_id,
             "currency": co["currency"], "date": on, "period": period_of(on), "memo": memo, "source": source,
             "idempotency_key": idempotency_key, "lines": built, "total_minor": dr, "status": "posted",
             "auto": auto, "txn": txn, "reversal_of": reversal_of, "reversed_by": None,
             "posted_by": by or SYSTEM, "created_at": now()}
    try:
        await db.journal_entries.insert_one(entry)
    except DuplicateKeyError:
        return await db.journal_entries.find_one({"idempotency_key": idempotency_key})
    await audit.log(by or SYSTEM, "journal.posted", "journal_entry", entry["_id"],
                    after={"number": entry["number"], "total_minor": dr, "source": source},
                    actor_type="user" if by and by.get("id") not in (None, "system") else "system", company_id=company_id)
    return entry


async def reverse(entry_id: str, *, reason: str, by: dict, on: str | None = None) -> dict:
    je = await db.journal_entries.find_one({"_id": entry_id})
    if not je:
        raise LedgerError("Journal entry not found", 404)
    if je.get("reversed_by"):
        raise LedgerError("Already reversed", 409)
    if je.get("reversal_of"):
        raise LedgerError("A reversal can't be reversed; post a new entry instead", 409)
    lines = [{"account": ln["account"], "debit_minor": ln["credit_minor"], "credit_minor": ln["debit_minor"],
              "dims": ln.get("dims"), "memo": ln.get("memo")} for ln in je["lines"]]
    rev = await post(company_id=je["company_id"], on=on or max(local_today().isoformat(), je["date"]), lines=lines,
                     memo=f"Reversal of {je['number']}: {reason}",
                     source={"type": "reversal", "id": je["_id"], "number": je["number"]},
                     idempotency_key=f"reverse:{je['_id']}", by=by, auto=True, reversal_of=je["_id"])
    # the one permitted write to a posted entry: link it to its reversal
    await db.journal_entries.update_one({"_id": je["_id"], "reversed_by": None},
                                        {"$set": {"reversed_by": rev["_id"], "status": "reversed"}})
    await audit.log(by, "journal.reversed", "journal_entry", je["_id"], reason=reason,
                    after={"reversal": rev["number"]}, company_id=je["company_id"])
    return rev


async def balances(company_id: str, *, start: str | None = None, end: str | None = None,
                   group_dim: str | None = None) -> list[dict]:
    """Debit/credit totals per account (and optional dimension) for entries dated in [start, end)."""
    match: dict = {"company_id": company_id}
    if start or end:
        match["date"] = {**({"$gte": start} if start else {}), **({"$lt": end} if end else {})}
    gid: dict = {"account": "$lines.account", "name": "$lines.account_name", "type": "$lines.type", "cf": "$lines.cf",
                 "ic": "$lines.intercompany"}
    if group_dim:
        gid["seg"] = f"$lines.dims.{group_dim}"
    rows = db.journal_entries.aggregate([
        {"$match": match}, {"$unwind": "$lines"},
        {"$group": {"_id": gid, "debit": {"$sum": "$lines.debit_minor"}, "credit": {"$sum": "$lines.credit_minor"}}},
        {"$sort": {"_id.account": 1}}])
    return [{**r["_id"], "debit_minor": r["debit"], "credit_minor": r["credit"]} async for r in rows]


def natural(row: dict) -> int:
    """Balance in the account's natural sign (debit-normal for assets and expenses)."""
    d = row["debit_minor"] - row["credit_minor"]
    return d if row["type"] in ("asset", "expense") else -d


async def account_balance(company_id: str, code: str, as_of: str) -> int:
    rows = await balances(company_id, end=(date.fromisoformat(as_of) + timedelta(days=1)).isoformat())
    return sum(natural(r) for r in rows if r["account"] == code)


# ---------- routes: accounts ----------

class AccountIn(BaseModel):
    company_id: str
    code: str = Field(..., pattern=r"^\d{4,6}$")
    name: str = Field(..., min_length=2, max_length=80)
    type: str
    cf: str | None = None

    @field_validator("type")
    @classmethod
    def _t(cls, v):
        if v not in ACCOUNT_TYPES:
            raise ValueError(f"type must be one of {', '.join(ACCOUNT_TYPES)}")
        return v

    @field_validator("cf")
    @classmethod
    def _cf(cls, v):
        if v not in CF_CLASSES:
            raise ValueError("cf must be cash, operating, investing or financing")
        return v


class AccountPatch(BaseModel):
    name: str | None = Field(None, min_length=2, max_length=80)
    active: bool | None = None


@router.get("/accounts")
async def list_accounts(company_id: str, user: dict = Depends(require("finance"))):
    ensure_company(user, company_id)
    await ensure_coa(company_id)
    rows = await balances(company_id)
    bal = {}
    for r in rows:
        bal[r["account"]] = bal.get(r["account"], 0) + natural(r)
    items = [out(a) | {"balance_minor": bal.get(a["code"], 0)}
             async for a in db.accounts.find({"company_id": company_id}).sort("code", 1)]
    return {"items": items, "currency": (await company(company_id))["currency"]}


@router.post("/accounts")
async def create_account(body: AccountIn, user: dict = Depends(finance_manager)):
    ensure_company(user, body.company_id)
    await company(body.company_id)
    await ensure_coa(body.company_id)
    if body.type in ("income", "expense") and body.cf:
        raise HTTPException(400, "Income and expense accounts have no cash-flow class")
    if body.type not in ("income", "expense") and not body.cf:
        raise HTTPException(400, "Balance sheet accounts need a cash-flow class")
    import re as _re
    if await db.accounts.find_one({"company_id": body.company_id,
                                   "name": {"$regex": f"^{_re.escape(body.name.strip())}$", "$options": "i"}}):
        raise HTTPException(409, f"An account named {body.name.strip()} already exists for {body.company_id}")
    doc = {"_id": f"{body.company_id}:{body.code}", **body.model_dump(), "intercompany": False, "control": None,
           "category": None, "active": True, "placeholder": False, "created_at": now()}
    try:
        await db.accounts.insert_one(doc)
    except DuplicateKeyError:
        raise HTTPException(409, f"Account {body.code} already exists for {body.company_id}")
    await audit.log(user, "account.created", "account", doc["_id"], after=body.model_dump(), company_id=body.company_id)
    return out(doc)


@router.patch("/accounts/{aid}")
async def update_account(aid: str, body: AccountPatch, user: dict = Depends(finance_manager)):
    acc = await db.accounts.find_one({"_id": aid})
    if not acc:
        raise HTTPException(404, "Account not found")
    ensure_company(user, acc["company_id"])
    upd = body.model_dump(exclude_none=True)
    if not upd:
        raise HTTPException(400, "Nothing to change")
    if upd.get("name"):
        import re as _re
        if await db.accounts.find_one({"company_id": acc["company_id"], "_id": {"$ne": aid},
                                       "name": {"$regex": f"^{_re.escape(upd['name'].strip())}$", "$options": "i"}}):
            raise HTTPException(409, f"An account named {upd['name'].strip()} already exists for {acc['company_id']}")
        upd["name"] = upd["name"].strip()
    if upd.get("active") is False and acc.get("control"):
        raise HTTPException(409, "Control accounts (receivables, payables) can't be deactivated")
    await db.accounts.update_one({"_id": aid}, {"$set": upd})
    await audit.log(user, "account.updated", "account", aid, before={k: acc.get(k) for k in upd}, after=upd,
                    company_id=acc["company_id"])
    return out(await db.accounts.find_one({"_id": aid}))


# ---------- routes: journals ----------

@router.get("/journals")
async def list_journals(user: dict = Depends(require("finance")), company_id: str | None = None,
                        start: str | None = None, end: str | None = None, account: str | None = None,
                        source: str | None = None, q: str | None = None, limit: int = Query(200, ge=1, le=1000)):
    f = scope_filter(user)
    if company_id:
        ensure_company(user, company_id)
        f["company_id"] = company_id
    if start or end:
        f["date"] = {**({"$gte": start} if start else {}), **({"$lte": end} if end else {})}
    if account:
        f["lines.account"] = account
    if source:
        f["source.type"] = source
    if q:
        f.update(search(q, "number", "memo", "source.number"))
    items = [out(j) async for j in db.journal_entries.find(f).sort([("date", -1), ("created_at", -1)]).limit(limit)]
    return {"items": items}


@router.get("/journals/{jid}")
async def get_journal(jid: str, user: dict = Depends(require("finance"))):
    je = await db.journal_entries.find_one({"_id": jid, **scope_filter(user)})
    if not je:
        raise HTTPException(404, "Journal entry not found")
    return out(je)


class JLine(BaseModel):
    account: str
    debit_minor: int = Field(0, ge=0, le=10 ** 15)
    credit_minor: int = Field(0, ge=0, le=10 ** 15)
    department: str | None = None
    memo: str | None = Field(None, max_length=200)


class ManualJournalIn(BaseModel):
    company_id: str
    date: dt.date
    memo: constr(strip_whitespace=True, min_length=3, max_length=200)
    lines: list[JLine] = Field(..., min_length=2, max_length=50)
    reason: constr(strip_whitespace=True, min_length=5, max_length=500)


@router.post("/journals")
async def request_manual_journal(body: ManualJournalIn, user: dict = Depends(require("finance", "create"))):
    """Manual journals are adjustments: validated now, posted only after the approval chain (AI-07)."""
    ensure_company(user, body.company_id)
    co = await company(body.company_id)
    accs = await accounts_map(body.company_id)
    dr = sum(ln.debit_minor for ln in body.lines)
    cr = sum(ln.credit_minor for ln in body.lines)
    for ln in body.lines:
        if bool(ln.debit_minor) == bool(ln.credit_minor):
            raise HTTPException(400, f"Line {ln.account}: enter either a debit or a credit")
        if ln.account not in accs or not accs[ln.account].get("active", True):
            raise HTTPException(400, f"Account {ln.account} doesn't exist or is inactive")
    if dr != cr:
        raise HTTPException(400, f"Entry doesn't balance: debits {dr / 100:,.2f} vs credits {cr / 100:,.2f}")
    if body.date > local_today():
        raise HTTPException(400, "A journal can't be dated in the future")
    if body.date < date(2000, 1, 1):
        raise HTTPException(400, "A journal can't be dated before 2000-01-01")
    debited = {ln.account for ln in body.lines if ln.debit_minor}
    if debited & {ln.account for ln in body.lines if ln.credit_minor}:
        raise HTTPException(400, "The same account can't be both debited and credited in one journal")
    if await is_closed(body.company_id, body.date.isoformat()):
        raise HTTPException(409, f"Period {body.date.isoformat()[:7]} is closed")
    jr = {"_id": new_id("jrq"), "company_id": body.company_id, "currency": co["currency"], "date": body.date.isoformat(),
          "memo": body.memo, "reason": body.reason, "lines": [ln.model_dump() for ln in body.lines], "total_minor": dr,
          "status": "pending_approval", "requested_by": actor(user), "created_at": now(), "entry_id": None}
    await db.journal_requests.insert_one(jr)
    apr = await approvals.request(doc_type="journal", doc_id=jr["_id"], title=f"Manual journal: {body.memo}",
                                  requester=user, amount_minor=dr, currency=co["currency"], company_id=body.company_id,
                                  reason=body.reason, link="/finance/journal-entries")
    await db.journal_requests.update_one({"_id": jr["_id"]}, {"$set": {"approval_id": apr["_id"]}})
    if apr["status"] == "approved":
        await _post_request(jr["_id"])
    return out(await db.journal_requests.find_one({"_id": jr["_id"]}))


@router.get("/journal-requests")
async def list_requests(user: dict = Depends(require("finance")), status: str | None = None):
    f = {**scope_filter(user), **({"status": status} if status else {})}
    return {"items": [out(r) async for r in db.journal_requests.find(f).sort("created_at", -1).limit(200)]}


async def _post_request(jr_id: str):
    jr = await db.journal_requests.find_one({"_id": jr_id})
    lines = [{"account": ln["account"], "debit_minor": ln["debit_minor"], "credit_minor": ln["credit_minor"],
              "dims": {"department": ln.get("department")}, "memo": ln.get("memo")} for ln in jr["lines"]]
    try:
        je = await post(company_id=jr["company_id"], on=jr["date"], lines=lines, memo=jr["memo"],
                        source={"type": "manual", "id": jr["_id"], "number": None}, idempotency_key=f"manual:{jr_id}",
                        by=jr["requested_by"], auto=False)
    except HTTPException as e:
        await db.journal_requests.update_one({"_id": jr_id}, {"$set": {"status": "failed", "error": e.detail}})
        await notify(title=f"Journal not posted: {jr['memo']}", body=f"{e.detail}. Submit it again in an open period.",
                     tier="urgent", user_ids=[jr["requested_by"]["id"]], roles=["finance_manager"],
                     link="/finance/journal-entries", entity="journal_request", entity_id=jr_id)
        return
    await db.journal_requests.update_one({"_id": jr_id}, {"$set": {"status": "posted", "entry_id": je["_id"],
                                                                   "entry_number": je["number"]}})


@approvals.on_decided("journal")
async def _on_journal(apr: dict):
    jr = await db.journal_requests.find_one({"_id": apr["doc_id"]})
    if not jr or jr["status"] != "pending_approval":
        return
    if apr["status"] == "approved":
        await _post_request(jr["_id"])
    else:
        await db.journal_requests.update_one({"_id": jr["_id"]}, {"$set": {"status": "rejected"}})


class WithdrawJournalIn(BaseModel):
    reason: constr(strip_whitespace=True, min_length=3, max_length=300) | None = None


@router.post("/journal-requests/{jid}/withdraw")
async def withdraw_journal_request(jid: str, body: WithdrawJournalIn | None = None, user: dict = Depends(require("finance", "create"))):
    """P28 (FLOW4-9): the requester (or a finance manager) takes back a manual journal still waiting for approval."""
    jr = await db.journal_requests.find_one({"_id": jid, **scope_filter(user)})
    if not jr or not (jr["requested_by"]["id"] == user["_id"] or "finance_manager" in (user.get("role_ids") or [])
                      or "super_admin" in (user.get("role_ids") or [])):
        raise HTTPException(404, "Journal request not found")
    reason = (body.reason if body and body.reason else "withdrawn")
    res = await db.journal_requests.update_one({"_id": jid, "status": "pending_approval"}, {"$set": {
        "status": "cancelled", "cancelled_at": now(), "cancel_reason": reason}})
    if not res.modified_count:
        raise HTTPException(409, f"Only a journal waiting for approval can be withdrawn (this one is {jr['status'].replace('_', ' ')})")
    await approvals.withdraw(jid, user, "journal withdrawn")
    await audit.log(user, "journal_request.withdrawn", "journal_request", jid, reason=reason, company_id=jr["company_id"])
    return out(await db.journal_requests.find_one({"_id": jid}))


class ReverseIn(BaseModel):
    reason: constr(strip_whitespace=True, min_length=5, max_length=500)


@router.post("/journals/{jid}/reverse")
async def reverse_journal(jid: str, body: ReverseIn, user: dict = Depends(finance_manager)):
    je = await db.journal_entries.find_one({"_id": jid, **scope_filter(user)})
    if not je:
        raise HTTPException(404, "Journal entry not found")
    if je.get("reversal_of"):
        raise HTTPException(409, "A reversal can't be reversed; post a new entry instead")
    if je.get("reversed_by"):
        raise HTTPException(409, "Already reversed")
    if je["source"]["type"] != "manual":
        raise HTTPException(409, "Only manual journals are reversed here. Entries from documents are corrected on the "
                                 "document (void the invoice, unmatch the bank line); opening balances by a new journal")
    return out(await reverse(jid, reason=body.reason.strip(), by=actor(user)))


# ---------- trial balance ----------

@router.get("/trial-balance")
async def trial_balance(company_id: str, as_of: date | None = None, user: dict = Depends(require("finance"))):
    ensure_company(user, company_id)
    if as_of and not 1900 <= as_of.year <= 2100:
        raise HTTPException(400, "as_of must be a real date between 1900 and 2100")
    co = await company(company_id)
    end = ((as_of or local_today()) + timedelta(days=1)).isoformat()
    rows = await balances(company_id, end=end)
    accs = await accounts_map(company_id)
    items, dr, cr = [], 0, 0
    for r in rows:
        net = r["debit_minor"] - r["credit_minor"]
        if net == 0:
            continue
        items.append({"account": r["account"], "name": accs.get(r["account"], {}).get("name", r["name"]),
                      "type": r["type"], "debit_minor": max(net, 0), "credit_minor": max(-net, 0)})
        dr, cr = dr + max(net, 0), cr + max(-net, 0)
    return {"company_id": company_id, "currency": co["currency"], "as_of": (as_of or local_today()).isoformat(),
            "items": items, "total_debit_minor": dr, "total_credit_minor": cr, "balanced": dr == cr}


async def trial_balance_job() -> dict:
    """Nightly drift check: every company's ledger must net to zero, and every entry must balance."""
    bad = []
    async for co in db.companies.find({}, {"_id": 1}):
        rows = await balances(co["_id"])
        net = sum(r["debit_minor"] - r["credit_minor"] for r in rows)
        if net:
            bad.append({"company_id": co["_id"], "net_minor": net})
    unbalanced = await db.journal_entries.count_documents({"$expr": {"$ne": [
        {"$sum": "$lines.debit_minor"}, {"$sum": "$lines.credit_minor"}]}})
    if bad or unbalanced:
        await notify(title="Ledger out of balance", tier="urgent", roles=["finance_manager", "super_admin"],
                     body=f"Companies: {', '.join(b['company_id'] for b in bad) or 'none'}; unbalanced entries: {unbalanced}",
                     link="/finance/journal-entries", entity="ledger")
    return {"companies_out_of_balance": bad, "unbalanced_entries": unbalanced}


jobs.register("trial_balance", trial_balance_job, description="Nightly trial balance drift check (FIN-05)",
              hour=1, minute=45)


# ---------- periods ----------

class PeriodIn(BaseModel):
    company_id: str
    period: str = Field(..., pattern=r"^\d{4}-(0[1-9]|1[0-2])$")
    reason: str | None = Field(None, max_length=300)


@router.get("/periods")
async def list_periods(company_id: str, user: dict = Depends(require("finance"))):
    ensure_company(user, company_id)
    return {"items": [out(p) async for p in db.periods.find({"company_id": company_id}).sort("period", -1)]}


@router.post("/periods/close")
async def close_period(body: PeriodIn, user: dict = Depends(finance_manager)):
    ensure_company(user, body.company_id)
    if body.period >= local_today().isoformat()[:7]:
        raise HTTPException(409, "Only past months can be closed")
    await db.periods.update_one({"_id": f"{body.company_id}:{body.period}"},
                                {"$set": {"company_id": body.company_id, "period": body.period, "status": "closed",
                                          "closed_by": actor(user), "closed_at": now()}}, upsert=True)
    await audit.log(user, "period.closed", "period", f"{body.company_id}:{body.period}", reason=body.reason,
                    company_id=body.company_id)
    return {"ok": True}


@router.post("/periods/reopen")
async def reopen_period(body: PeriodIn, user: dict = Depends(finance_manager)):
    ensure_company(user, body.company_id)
    if not body.reason or len(body.reason.strip()) < 5:
        raise HTTPException(400, "Say why the period is being reopened")
    r = await db.periods.update_one({"_id": f"{body.company_id}:{body.period}", "status": "closed"},
                                    {"$set": {"status": "open", "reopened_by": actor(user), "reopened_at": now()}})
    if not r.matched_count:
        raise HTTPException(409, "That period isn't closed")
    await audit.log(user, "period.reopened", "period", f"{body.company_id}:{body.period}", reason=body.reason,
                    company_id=body.company_id)
    return {"ok": True}


# ---------- company settings (PLT-04) ----------

class CompanyPatch(BaseModel):
    tax_rate_pct: float | None = Field(None, ge=0, le=50)
    tax_name: str | None = Field(None, min_length=2, max_length=20)
    fiscal_year_start_month: int | None = Field(None, ge=1, le=12)


@router.get("/companies")
async def list_companies(user: dict = Depends(require("finance"))):
    f = {} if "*" in (user.get("company_ids") or []) else {"_id": {"$in": user.get("company_ids") or []}}
    items = []
    async for c in db.companies.find(f).sort("_id", 1):
        items.append(out(c) | {"tax_rate_pct": c.get("tax_rate_pct", DEFAULT_TAX.get(c.get("country"), 0.0)),
                               "tax_name": c.get("tax_name", {"SG": "GST", "US": "Sales tax"}.get(c.get("country"), "VAT")),
                               "fiscal_year_start_month": c.get("fiscal_year_start_month", 1),
                               "accounts": await db.accounts.count_documents({"company_id": c["_id"]})})
    return {"items": items}


@router.patch("/companies/{cid}")
async def update_company(cid: str, body: CompanyPatch, user: dict = Depends(finance_manager)):
    ensure_company(user, cid)
    co = await company(cid)
    upd = body.model_dump(exclude_none=True)
    if not upd:
        raise HTTPException(400, "Nothing to change")
    await db.companies.update_one({"_id": cid}, {"$set": upd})
    await audit.log(user, "company.finance_settings", "company", cid, before={k: co.get(k) for k in upd}, after=upd,
                    company_id=cid)
    return {"ok": True}


async def tax_rate(company_id: str) -> float:
    co = await company(company_id)
    return float(co.get("tax_rate_pct", DEFAULT_TAX.get(co.get("country"), 0.0)))

