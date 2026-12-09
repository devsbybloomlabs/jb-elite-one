"""Read-only views of the books for other modules. Outside finance, nothing reads `journal_entries` or `ledger`
directly: postings go through finance/hooks.py, reads come through here."""

from app.core.db import db
from app.modules.finance import ledger


async def entry_by_key(key: str) -> dict | None:
    """The entry a document posted ({id, number, date}), found by its idempotency key (e.g. "exp:<claim id>")."""
    je = await db.journal_entries.find_one({"idempotency_key": key}, {"number": 1, "date": 1})
    return {"id": je["_id"], "number": je.get("number"), "date": je.get("date")} if je else None


async def entries_for(source_type: str, source_id: str) -> list[dict]:
    """Entries posted for one source document, oldest first, with their debit and credit totals."""
    return [{"id": j["_id"], "number": j.get("number"), "date": j.get("date"), "memo": j.get("memo"),
             "debit_minor": sum(int(ln.get("debit_minor") or 0) for ln in j.get("lines") or []),
             "credit_minor": sum(int(ln.get("credit_minor") or 0) for ln in j.get("lines") or [])}
            async for j in db.journal_entries.find({"source.type": source_type, "source.id": source_id})
            .sort([("date", 1), ("created_at", 1)])]


async def account_actual(company_id: str, account: str, start: str, end: str, department: str | None = None) -> int:
    """Net debit on one account for entries dated in [start, end), optionally for one department."""
    line = {"lines.account": account, **({"lines.dims.department": department} if department else {})}
    rows = await db.journal_entries.aggregate([
        {"$match": {"company_id": company_id, "date": {"$gte": start, "$lt": end}, "lines.account": account}},
        {"$unwind": "$lines"}, {"$match": line},
        {"$group": {"_id": None, "d": {"$sum": "$lines.debit_minor"}, "c": {"$sum": "$lines.credit_minor"}}}]).to_list(1)
    return (rows[0]["d"] - rows[0]["c"]) if rows else 0


async def delivery_cogs(company_filter: dict, start: str, end: str) -> list[dict]:
    """Cost of goods sold booked by deliveries in [start, end): [{_id: {c: company, so: order id, cur}, v: minor}]."""
    return [r async for r in db.journal_entries.aggregate([
        {"$match": {**company_filter, "source.type": "delivery", "status": "posted", "reversed_by": None,
                    "date": {"$gte": start, "$lt": end}}},
        {"$unwind": "$lines"}, {"$match": {"lines.account": "5000"}},
        {"$group": {"_id": {"c": "$company_id", "so": "$source.id", "cur": "$currency"},
                    "v": {"$sum": {"$subtract": ["$lines.debit_minor", "$lines.credit_minor"]}}}}])]


async def income_and_cogs(company_id: str, start: str, end: str, dims: dict | None = None) -> tuple[int, int]:
    """(income, cost of sales) in the company currency for [start, end), intercompany lines left out."""
    match = {"lines.type": {"$in": ["income", "expense"]}, "lines.intercompany": {"$ne": True}}
    for k, v in (dims or {}).items():
        match[f"lines.dims.{k}"] = v
    income = cogs = 0
    async for r in db.journal_entries.aggregate([
            {"$match": {"company_id": company_id, "date": {"$gte": start, "$lt": end}}},
            {"$unwind": "$lines"}, {"$match": match},
            {"$group": {"_id": {"account": "$lines.account", "type": "$lines.type"},
                        "debit": {"$sum": "$lines.debit_minor"}, "credit": {"$sum": "$lines.credit_minor"}}}]):
        if r["_id"]["type"] == "income":
            income += r["credit"] - r["debit"]
        elif str(r["_id"]["account"]).startswith("5"):
            cogs += r["debit"] - r["credit"]
    return income, cogs


async def cash_balance(company_id: str, end: str | None = None) -> int:
    """Cash and bank balance (accounts flagged cf=cash) from entries dated before `end`, in the company currency."""
    rows = await ledger.balances(company_id, end=end)
    return sum(ledger.natural(r) for r in rows if r.get("cf") == "cash")


async def sales_tax_rate(company_id: str, customer_country: str | None = None) -> float:
    """VAT/GST % a sale by this company carries: the company's rate, or zero-rated export when the customer is in
    another country (PLACEHOLDER tax treatment). Invoices and the printed quotation use the same rule."""
    co = await db.companies.find_one({"_id": company_id}, {"country": 1}) or {}
    if (customer_country or co.get("country")) != co.get("country"):
        return 0.0
    return await ledger.tax_rate(company_id)


def overdue_filter(scope: dict, as_of: str) -> dict:
    """Sales invoices still owed (issued or part paid) whose due date is before `as_of`: the one filter behind
    `GET /finance/invoices?overdue=1` (Treasury > Sales invoices, Overdue) and the first screens (P21)."""
    from app.modules.finance.invoices import OPEN
    return {**scope, "status": {"$in": list(OPEN)}, "due_date": {"$lt": as_of}}


async def overdue_invoices(scope: dict, as_of: str, limit: int = 3) -> tuple[int, list[dict]]:
    """(how many are overdue, the oldest `limit` of them)."""
    f = overdue_filter(scope, as_of)
    n = await db.invoices.count_documents(f)
    rows = [i async for i in db.invoices.find(f, {"number": 1, "customer_name": 1, "due_date": 1, "balance_minor": 1,
                                                  "currency": 1}).sort("due_date", 1).limit(limit)]
    return n, rows
