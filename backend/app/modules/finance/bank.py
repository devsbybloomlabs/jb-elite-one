"""FIN-04 bank reconciliation and INT-05 banks: statement import first, bank APIs where the bank offers them.

A statement (CSV, Excel or OFX; PLACEHOLDER layout until real samples arrive) is loaded into `bank_lines`.
Each line is matched to what the books already hold: a receipt (customer money already recorded), an open
invoice (matching creates the receipt), or an approved supplier payment (matching marks it paid). Lines
that only exist at the bank (charges, interest) are posted from here, or ignored with a reason. Lines that
match one booked item exactly by amount and reference are matched on import (AI-08 data entry from a
validated document); everything else waits for a person."""

import hashlib
import re
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel, Field, constr

from app.core import audit, files
from app.core.dates import local_today
from app.core.db import db
from app.core.ids import new_id, now
from app.core.money import CURRENCIES, to_minor
from app.core.rbac import require, scope_filter
from app.importers.engine import read_rows
from app.integrations.banks import get_bank
from app.modules.common import actor, ensure_company, get_scoped, out
from app.modules.finance import invoices as inv_mod
from app.modules.finance import ledger
from app.modules.finance.common import ACC, DEFAULT_BANK_MATCH, company, convert
from app.rules import get

router = APIRouter(prefix="/finance/bank", tags=["finance"])
BANK_TYPES = {"text/csv", "application/vnd.ms-excel", "text/plain", "application/octet-stream", "application/x-ofx",
              "application/ofx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}
MAX_LINES = 5000


# ---------- parsing ----------

def _num(v) -> Decimal | None:
    if v in (None, ""):
        return None
    s = str(v).strip().replace(",", "")
    neg = s.startswith("(") and s.endswith(")")
    s = s.strip("()")
    try:
        d = Decimal(s)
    except InvalidOperation:
        raise ValueError(f"'{v}' is not an amount")
    if not d.is_finite():
        raise ValueError(f"'{v}' is not an amount")
    return -d if neg else d


MAX_AMOUNT = Decimal("1000000000000")  # 1 trillion in any currency; anything bigger is a bad file


def _check_amount(d: Decimal):
    if not d.is_finite() or abs(d) >= MAX_AMOUNT:
        raise ValueError(f"'{d}' is not a sensible amount")


def _date(v) -> str:
    if isinstance(v, datetime):
        return v.date().isoformat()
    if isinstance(v, date):
        return v.isoformat()
    s = str(v).strip()[:10]
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%m/%d/%Y", "%Y%m%d", "%d-%b-%Y", "%d %b %Y"):
        try:
            return datetime.strptime(s if fmt != "%Y%m%d" else s[:8], fmt).date().isoformat()
        except ValueError:
            continue
    raise ValueError(f"'{v}' is not a date (use YYYY-MM-DD)")


def parse_tabular(rows: list[dict], currency: str) -> list[dict]:
    """Columns (case-insensitive): date, description, reference, and either amount (credits positive) or
    debit + credit; balance optional."""
    out_rows = []
    for i, raw in enumerate(rows, start=2):
        r = {str(k).strip().lower(): v for k, v in raw.items() if k}
        if not any(v not in (None, "") for v in r.values()):
            continue
        try:
            if "date" not in r:
                raise ValueError("missing a 'date' column")
            amt = _num(r.get("amount"))
            if amt is None:
                cr, dr = _num(r.get("credit")) or Decimal(0), _num(r.get("debit")) or Decimal(0)
                if cr == 0 and dr == 0:
                    raise ValueError("needs an amount, or a debit or credit")
                amt = cr - abs(dr)
            bal = _num(r.get("balance"))
            _check_amount(amt)
            if bal is not None:
                _check_amount(bal)
            if amt == 0:
                continue  # zero lines carry no money to match
            d = _date(r["date"])
            if d > local_today().isoformat():
                raise ValueError(f"date {d} is in the future")
            out_rows.append({"date": d, "description": str(r.get("description") or "").strip()[:200],
                             "reference": str(r.get("reference") or r.get("ref") or "").strip()[:80],
                             "amount_minor": to_minor(amt, currency),
                             "balance_minor": to_minor(bal, currency) if bal is not None else None})
        except ValueError as e:
            raise HTTPException(400, f"Row {i}: {e}")
    return out_rows


def parse_ofx(text: str, currency: str) -> list[dict]:
    rows = []
    for block in re.findall(r"<STMTTRN>(.*?)(?:</STMTTRN>|(?=<STMTTRN>)|$)", text, flags=re.S | re.I):
        def tag(name):
            m = re.search(rf"<{name}>([^<\r\n]*)", block, flags=re.I)
            return m.group(1).strip() if m else ""
        if not tag("TRNAMT"):
            continue
        try:
            amt, d = _num(tag("TRNAMT")), _date(tag("DTPOSTED")[:8])
            _check_amount(amt)
            if d > local_today().isoformat():
                raise ValueError(f"date {d} is in the future")
            if amt == 0:
                continue
            rows.append({"date": d, "description": (tag("NAME") or tag("MEMO"))[:200],
                         "reference": (tag("FITID") or tag("CHECKNUM"))[:80],
                         "amount_minor": to_minor(amt, currency), "balance_minor": None})
        except (ValueError, InvalidOperation) as e:
            raise HTTPException(400, f"OFX transaction: {e}")
    if not rows:
        raise HTTPException(400, "No transactions found in the OFX file")
    return rows


def line_hash(account_id: str, ln: dict, n: int) -> str:
    key = f"{account_id}|{ln['date']}|{ln['amount_minor']}|{ln['reference']}|{ln['description']}|{n}"
    return hashlib.sha256(key.encode()).hexdigest()[:32]


# ---------- matching ----------

def _ref_hit(line: dict, *numbers: str | None) -> bool:
    text = f"{line.get('reference', '')} {line.get('description', '')}".upper()
    return any(n and n.upper() in text for n in numbers)


async def suggestions(line: dict, acct: dict) -> list[dict]:
    tol = await get("bank_match_tolerance", DEFAULT_BANK_MATCH)
    d = date.fromisoformat(line["date"])
    lo = (d - timedelta(days=tol["date_window_days"])).isoformat()
    hi = (d + timedelta(days=tol["date_window_days"])).isoformat()
    amt, t = abs(line["amount_minor"]), tol["amount_tolerance_minor"]
    base = {"company_id": acct["company_id"], "currency": acct["currency"]}
    found = []
    if line["amount_minor"] > 0:
        async for r in db.receipts.find({**base, "reconciled": False, "amount_minor": {"$gte": amt - t, "$lte": amt + t},
                                         "date": {"$gte": lo, "$lte": hi}}).limit(10):
            hit = _ref_hit(line, r.get("reference"), r.get("invoice_number"))
            found.append({"type": "receipt", "id": r["_id"], "label": f"Receipt {r.get('reference') or ''} for "
                                                                      f"{r['invoice_number']} ({r['customer_name']})",
                          "amount_minor": r["amount_minor"], "date": r["date"], "score": 0.97 if hit else 0.75})
        # only invoices that could match: balance within tolerance or a number quoted on the line (scanning the first
        # 500 open invoices missed newer ones once the book grew)
        text = f"{line.get('reference', '')} {line.get('description', '')}".upper()
        tokens = sorted(set(re.findall(r"[A-Z0-9][A-Z0-9/_-]{3,}", text)))[:50]
        near = {"$or": [{"balance_minor": {"$gte": max(amt - t, 0), "$lte": amt + t}},
                        {"number": {"$in": tokens}}, {"so_number": {"$in": tokens}}]}
        async for i in db.invoices.find({**base, "status": {"$in": list(inv_mod.OPEN)}, **near}).limit(500):
            close = abs(i["balance_minor"] - amt) <= t
            hit = _ref_hit(line, i.get("number"), i.get("so_number"))
            if (close or hit) and amt <= i["balance_minor"]:
                found.append({"type": "invoice", "id": i["_id"], "label": f"Invoice {i['number']} ({i['customer_name']})",
                              "amount_minor": i["balance_minor"], "date": i.get("due_date"),
                              "score": 0.9 if (close and hit) else 0.7 if close else 0.6})
    else:
        async for p in db.ap_payments.find({**base, "status": {"$in": ["approved", "paid"]},
                                            "amount_minor": {"$gte": amt - t, "$lte": amt + t}}).limit(20):
            if p["status"] == "paid" and p.get("reconciled"):
                continue
            hit = _ref_hit(line, p.get("number"), p.get("invoice_no"))
            found.append({"type": "ap_payment", "id": p["_id"], "label": f"{p['number']} to {p['supplier_name']} "
                                                                         f"({p['invoice_no']})",
                          "amount_minor": p["amount_minor"], "date": p.get("paid_date") or p["pay_date"],
                          "score": 0.97 if hit and p["status"] == "paid" else 0.85 if hit else 0.7})
    taken = {x["match"]["id"] async for x in db.bank_lines.find({"status": "matched", "match.id": {"$in": [f["id"] for f in found]}},
                                                                 {"match.id": 1})}
    return sorted([f for f in found if f["id"] not in taken], key=lambda f: -f["score"])[:5]


async def _apply_match(line: dict, acct: dict, mtype: str, target_id: str, by: dict) -> dict:
    if mtype == "receipt":
        r = await db.receipts.find_one_and_update(  # one conditional update: two lines can't take one receipt
            {"_id": target_id, "company_id": acct["company_id"], "reconciled": {"$ne": True}},
            {"$set": {"reconciled": True, "bank_line_id": line["_id"]}})
        if not r:
            raise HTTPException(409, "That receipt is already reconciled or doesn't exist")
        return {"type": "receipt", "id": target_id, "label": f"Receipt for {r['invoice_number']}"}
    if mtype == "invoice":
        inv = await db.invoices.find_one({"_id": target_id, "company_id": acct["company_id"]})
        if not inv:
            raise HTTPException(404, "Invoice not found")
        if inv["currency"] != acct["currency"]:
            raise HTTPException(400, "The invoice is in a different currency from this bank account")
        if line["amount_minor"] > inv["balance_minor"]:
            raise HTTPException(400, f"This line is more than the {inv['currency']} {inv['balance_minor'] / 100:,.2f} "
                                     f"still owed on {inv['number']}; record the payment against the right invoices instead")
        on = max(line["date"], inv.get("issue_date") or line["date"])
        rcp = await inv_mod.apply_receipt(inv, amount_minor=line["amount_minor"], on=on, by=by,
                                          method="bank_transfer", reference=line.get("reference") or line["description"],
                                          bank_line_id=line["_id"])
        return {"type": "invoice", "id": target_id, "receipt_id": rcp["_id"], "label": f"Invoice {inv['number']}",
                "created": True}
    if mtype == "ap_payment":
        p = await db.ap_payments.find_one({"_id": target_id, "company_id": acct["company_id"]})
        if not p:
            raise HTTPException(404, "Payment not found")
        if p["status"] == "approved":
            await inv_mod.settle_ap_payment(p, on=line["date"], by=by, bank_line_id=line["_id"])
            return {"type": "ap_payment", "id": target_id, "label": f"{p['number']} to {p['supplier_name']}", "created": True}
        if p["status"] == "paid" and (await db.ap_payments.update_one(
                {"_id": target_id, "status": "paid", "reconciled": {"$ne": True}},
                {"$set": {"reconciled": True, "bank_line_id": line["_id"]}})).modified_count:
            return {"type": "ap_payment", "id": target_id, "label": f"{p['number']} to {p['supplier_name']}"}
        raise HTTPException(409, "That payment isn't approved yet, or is already reconciled")
    raise HTTPException(400, "Unknown match type")


async def _claim(line_id: str) -> dict:
    line = await db.bank_lines.find_one_and_update({"_id": line_id, "status": "unmatched"}, {"$set": {"status": "matching"}})
    if not line:
        raise HTTPException(409, "This line is already matched or being matched")
    return line


async def match_line(line_id: str, mtype: str, target_id: str, by: dict, auto: bool = False) -> dict:
    line = await _claim(line_id)
    acct = await db.bank_accounts.find_one({"_id": line["bank_account_id"]})
    try:
        m = await _apply_match(line, acct, mtype, target_id, by)
    except Exception:
        await db.bank_lines.update_one({"_id": line_id}, {"$set": {"status": "unmatched"}})
        raise
    await db.bank_lines.update_one({"_id": line_id}, {"$set": {"status": "matched", "match": {**m, "auto": auto},
                                                               "matched_by": by, "matched_at": now()}})
    await audit.log(by, "bank_line.matched", "bank_line", line_id, after={"type": mtype, "target": target_id, "auto": auto},
                    actor_type="ai" if auto else "user", company_id=acct["company_id"])
    return await db.bank_lines.find_one({"_id": line_id})


async def ingest(acct: dict, rows: list[dict], *, by: dict, source: str, filename: str | None = None,
                 file_ref: dict | None = None) -> dict:
    if not rows:
        raise HTTPException(400, "The statement has no transactions")
    if len(rows) > MAX_LINES:
        raise HTTPException(400, f"A statement can have at most {MAX_LINES} lines")
    stmt = {"_id": new_id("bst"), "bank_account_id": acct["_id"], "company_id": acct["company_id"], "source": source,
            "filename": filename, "file": file_ref, "start": min(r["date"] for r in rows),
            "end": max(r["date"] for r in rows), "lines": 0, "duplicates": 0, "auto_matched": 0,
            "closing_balance_minor": next((r["balance_minor"] for r in reversed(rows) if r.get("balance_minor") is not None), None),
            "imported_by": by, "created_at": now()}
    seen: dict[str, int] = {}
    docs = []
    for r in rows:
        k = f"{r['date']}|{r['amount_minor']}|{r['reference']}|{r['description']}"
        seen[k] = seen.get(k, 0) + 1
        h = line_hash(acct["_id"], r, seen[k])
        if await db.bank_lines.find_one({"hash": h}, {"_id": 1}):
            stmt["duplicates"] += 1
            continue
        docs.append({"_id": new_id("bln"), "hash": h, "statement_id": stmt["_id"], "bank_account_id": acct["_id"],
                     "company_id": acct["company_id"], "currency": acct["currency"], **r, "status": "unmatched",
                     "match": None, "created_at": now()})
    stmt["lines"] = len(docs)
    if docs:  # lines first: if they fail, no empty statement is left behind
        await db.bank_lines.insert_many(docs)
    await db.bank_statements.insert_one(stmt)
    for ln in docs:  # exact, already-booked matches are applied straight away
        sugg = await suggestions(ln, acct)
        top = [s for s in sugg if s["score"] >= 0.95 and s["type"] in ("receipt", "ap_payment")]
        if len(top) == 1 and abs(top[0]["amount_minor"] - abs(ln["amount_minor"])) == 0:
            target = top[0]
            if target["type"] == "ap_payment":
                p = await db.ap_payments.find_one({"_id": target["id"]}, {"status": 1})
                if p["status"] != "paid":
                    continue  # paying an approved payment still waits for a person
            await match_line(ln["_id"], target["type"], target["id"], {"id": "ai-gateway", "name": "JB Elite AI"}, auto=True)
            stmt["auto_matched"] += 1
    await db.bank_statements.update_one({"_id": stmt["_id"]}, {"$set": {"auto_matched": stmt["auto_matched"]}})
    await db.bank_accounts.update_one({"_id": acct["_id"]}, {"$set": {"last_import_at": now()}})
    if stmt["closing_balance_minor"] is not None:  # only a statement at least as recent moves the balance
        await db.bank_accounts.update_one(
            {"_id": acct["_id"], "$or": [{"statement_date": None}, {"statement_date": {"$exists": False}},
                                         {"statement_date": {"$lte": stmt["end"]}}]},
            {"$set": {"statement_balance_minor": stmt["closing_balance_minor"], "statement_date": stmt["end"]}})
    return out(stmt)


# ---------- routes ----------

class AccountIn(BaseModel):
    company_id: str
    name: str = Field(..., min_length=2, max_length=80)
    bank: str = Field(..., min_length=2, max_length=80)
    currency: str
    account_last4: str = Field(..., pattern=r"^\d{4}$")
    api: str | None = Field(None, pattern=r"^(mock)$")


@router.get("/accounts")
async def list_accounts(user: dict = Depends(require("finance"))):
    items = []
    async for a in db.bank_accounts.find(scope_filter(user)).sort([("company_id", 1), ("name", 1)]):
        d = out(a)
        d["unmatched"] = await db.bank_lines.count_documents({"bank_account_id": a["_id"], "status": "unmatched"})
        d["lines"] = await db.bank_lines.count_documents({"bank_account_id": a["_id"]})
        items.append(d)
    return {"items": items}


@router.post("/accounts")
async def create_account(body: AccountIn, user: dict = Depends(ledger.finance_manager)):
    ensure_company(user, body.company_id)
    await company(body.company_id)
    if body.currency not in CURRENCIES:
        raise HTTPException(400, "Unknown currency")
    doc = {"_id": new_id("bank"), **body.model_dump(), "gl_account": ACC["bank"], "active": True,
           "statement_balance_minor": None, "created_at": now()}
    await db.bank_accounts.insert_one(doc)
    await audit.log(user, "bank_account.created", "bank_account", doc["_id"], after=body.model_dump(),
                    company_id=body.company_id)
    return out(doc)


@router.post("/accounts/{aid}/import")
async def import_statement(aid: str, file: UploadFile = File(...), user: dict = Depends(require("finance", "edit"))):
    acct = await get_scoped("bank_accounts", aid, user, "Bank account")
    data = await files.read_capped(file)
    name = (file.filename or "statement").lower()
    if name.endswith(".ofx") or name.endswith(".qfx"):
        rows = parse_ofx(data.decode("utf-8", errors="replace"), acct["currency"])
    elif name.endswith(".csv") or name.endswith(".xlsx"):
        try:
            raw = read_rows(name, data)
        except Exception:
            raise HTTPException(400, "Couldn't read that file. Use CSV, Excel (.xlsx) or OFX.")
        rows = parse_tabular(raw, acct["currency"])
    else:
        raise HTTPException(415, "Upload a CSV, Excel (.xlsx) or OFX bank statement")
    if not rows:
        raise HTTPException(400, "The statement has no transactions with an amount")
    ref = await files.save(file, user=user, module="finance", entity="bank_account", entity_id=aid, kind="bank_statement",
                           company_id=acct["company_id"], allowed=BANK_TYPES, data=data)
    return await ingest(acct, rows, by=actor(user), source="file", filename=file.filename, file_ref=ref)


@router.post("/accounts/{aid}/sync")
async def sync_from_bank(aid: str, user: dict = Depends(require("finance", "edit"))):
    """INT-05 bank API, where the bank offers one (mock adapter until a bank is connected)."""
    acct = await get_scoped("bank_accounts", aid, user, "Bank account")
    if not acct.get("api"):
        raise HTTPException(409, "This bank account has no API connection; import a statement file instead")
    since = acct.get("synced_through") or (local_today() - timedelta(days=30)).isoformat()
    through = local_today().isoformat()
    rows = await get_bank(acct["api"]).fetch(acct, since)
    res = await ingest(acct, rows, by=actor(user), source=f"api:{acct['api']}") if rows else \
        {"lines": 0, "duplicates": 0, "auto_matched": 0}
    # only after the lines are in: a failed ingest re-fetches the same window next time (ingest dedupes)
    await db.bank_accounts.update_one({"_id": aid}, {"$set": {"synced_through": through}})
    return res


@router.get("/accounts/{aid}/lines")
async def list_lines(aid: str, status: str | None = None, user: dict = Depends(require("finance"))):
    acct = await get_scoped("bank_accounts", aid, user, "Bank account")
    f = {"bank_account_id": aid, **({"status": status} if status else {})}
    items = []
    # newest statement lines first, so the statement just imported is on top (FIN-04)
    async for ln in db.bank_lines.find(f).sort([("date", -1), ("created_at", -1), ("_id", 1)]).limit(500):
        d = out(ln)
        if ln["status"] == "unmatched":
            d["suggestions"] = await suggestions(ln, acct)
        items.append(d)
    return {"items": items, "account": out(acct)}


class MatchIn(BaseModel):
    type: str = Field(..., pattern=r"^(receipt|invoice|ap_payment)$")
    id: str


@router.post("/lines/{lid}/match")
async def match(lid: str, body: MatchIn, user: dict = Depends(require("finance", "edit"))):
    line = await get_scoped("bank_lines", lid, user, "Bank line")
    if body.type in ("receipt", "invoice") and line["amount_minor"] < 0:
        raise HTTPException(400, "Money out can't match a customer receipt")
    if body.type == "ap_payment" and line["amount_minor"] > 0:
        raise HTTPException(400, "Money in can't match a supplier payment")
    return out(await match_line(lid, body.type, body.id, actor(user)))


@router.post("/lines/{lid}/unmatch")
async def unmatch(lid: str, user: dict = Depends(require("finance", "edit"))):
    line = await get_scoped("bank_lines", lid, user, "Bank line")
    if line["status"] != "matched":
        raise HTTPException(409, "This line isn't matched")
    m = line["match"]
    if m.get("created"):
        raise HTTPException(409, "Matching this line recorded a receipt or payment in the books; it stays matched")
    if m["type"] == "receipt":
        await db.receipts.update_one({"_id": m["id"]}, {"$set": {"reconciled": False, "bank_line_id": None}})
    elif m["type"] == "ap_payment":
        await db.ap_payments.update_one({"_id": m["id"]}, {"$set": {"reconciled": False, "bank_line_id": None}})
    await db.bank_lines.update_one({"_id": lid}, {"$set": {"status": "unmatched", "match": None}})
    await audit.log(user, "bank_line.unmatched", "bank_line", lid, before=m, company_id=line["company_id"])
    return out(await db.bank_lines.find_one({"_id": lid}))


class IgnoreIn(BaseModel):
    reason: constr(strip_whitespace=True, min_length=3, max_length=300)


@router.post("/lines/{lid}/ignore")
async def ignore(lid: str, body: IgnoreIn, user: dict = Depends(require("finance", "edit"))):
    await get_scoped("bank_lines", lid, user, "Bank line")
    line = await _claim(lid)
    await db.bank_lines.update_one({"_id": lid}, {"$set": {"status": "ignored", "ignore_reason": body.reason.strip(),
                                                           "matched_by": actor(user), "matched_at": now()}})
    await audit.log(user, "bank_line.ignored", "bank_line", lid, reason=body.reason, company_id=line["company_id"])
    return out(await db.bank_lines.find_one({"_id": lid}))


class PostIn(BaseModel):
    account: str = Field(..., pattern=r"^\d{4,6}$")
    memo: constr(strip_whitespace=True, min_length=3, max_length=200)


@router.post("/lines/{lid}/post")
async def post_line(lid: str, body: PostIn, user: dict = Depends(require("finance", "edit"))):
    """Bank-only items (charges, interest): post against an income or expense account."""
    line = await get_scoped("bank_lines", lid, user, "Bank line")
    accs = await ledger.accounts_map(line["company_id"])
    acc = accs.get(body.account)
    if not acc or acc["type"] not in ("income", "expense") or acc.get("intercompany") or acc.get("active") is False:
        raise HTTPException(400, "Choose an income or expense account (for example 6600 Bank charges)")
    line = await _claim(lid)
    try:
        func_cur = (await company(line["company_id"]))["currency"]
        f, rate = await convert(abs(line["amount_minor"]), line["currency"], func_cur, line["date"])
        bank_side = {"account": ACC["bank"], ("debit_minor" if line["amount_minor"] > 0 else "credit_minor"): f}
        other = {"account": body.account, ("credit_minor" if line["amount_minor"] > 0 else "debit_minor"): f,
                 "dims": {"department": "Finance"}}
        je = await ledger.post(company_id=line["company_id"], on=line["date"], lines=[bank_side, other], memo=body.memo,
                               source={"type": "bank", "id": lid, "number": line.get("reference")},
                               idempotency_key=f"bank:{lid}", by=actor(user), auto=False,
                               txn={"currency": line["currency"], "amount_minor": line["amount_minor"], "rate": rate})
    except Exception:
        await db.bank_lines.update_one({"_id": lid}, {"$set": {"status": "unmatched"}})
        raise
    await db.bank_lines.update_one({"_id": lid}, {"$set": {"status": "matched", "match": {
        "type": "journal", "id": je["_id"], "label": f"{je['number']} {body.memo}", "created": True},
        "matched_by": actor(user), "matched_at": now()}})
    return out(await db.bank_lines.find_one({"_id": lid}))


@router.get("/accounts/{aid}/reconciliation")
async def reconciliation(aid: str, user: dict = Depends(require("finance"))):
    acct = await get_scoped("bank_accounts", aid, user, "Bank account")
    rows = db.bank_lines.aggregate([{"$match": {"bank_account_id": aid}},
                                    {"$group": {"_id": "$status", "n": {"$sum": 1}, "amount": {"$sum": "$amount_minor"}}}])
    by = {r["_id"]: r async for r in rows}
    last = await db.bank_statements.find_one({"bank_account_id": aid}, sort=[("end", -1)])
    func_cur = (await company(acct["company_id"]))["currency"]
    gl = None
    if acct["currency"] == func_cur and last:
        gl = await ledger.account_balance(acct["company_id"], ACC["bank"], last["end"])
    unreconciled_receipts = await db.receipts.count_documents({"company_id": acct["company_id"],
                                                               "currency": acct["currency"], "reconciled": False})
    return {"account": out(acct), "statement_end": acct.get("statement_date") or (last["end"] if last else None),
            "statement_balance_minor": acct.get("statement_balance_minor"),
            "matched": {"lines": by.get("matched", {}).get("n", 0), "amount_minor": by.get("matched", {}).get("amount", 0)},
            "unmatched": {"lines": by.get("unmatched", {}).get("n", 0),
                          "amount_minor": by.get("unmatched", {}).get("amount", 0)},
            "ignored": {"lines": by.get("ignored", {}).get("n", 0), "amount_minor": by.get("ignored", {}).get("amount", 0)},
            "book_receipts_not_on_statement": unreconciled_receipts,
            "gl_balance_minor": gl, "gl_note": None if gl is not None else
            "The ledger keeps cash in the company's currency; this account's balance is checked line by line"}
