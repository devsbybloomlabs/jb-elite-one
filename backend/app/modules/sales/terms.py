"""Quotation terms (SALES-4, P21 F): what the printed quotation says about terms, payment, VAT and validity.

The defaults come from the rule `quotation_terms` (PLACEHOLDER until JB Elite confirms its wording); each quotation may
override them while it is still editable (`terms_override` on the quote). Validity days stay in the existing rule
`quotation_validity_days`, so sending and the printed page read the same number. The quote's own amounts are not
changed: `total_minor` stays the net amount the order and invoice start from, and VAT is shown on the document only.
"""

from decimal import ROUND_HALF_EVEN, Decimal

from app.core.dates import day_label
from app.core.db import db
from app.core.org import COMPANIES
from app.modules.finance import queries as books
from app.rules import get, validator

DETAIL_KEYS = ("address", "tin", "phone", "email", "website")
DEFAULT_QUOTATION_TERMS = {
    "terms": ("Prices are in the currency shown and exclude freight and delivery charges unless stated. "
              "Stock is reserved for this quotation until it expires; items not in stock ship within the lead time shown. "
              "An order is confirmed by the customer's purchase order quoting this quotation number. "
              "Warranty follows the manufacturer's terms."),
    "payment_terms": "Net {days} days from invoice date",  # {days} = the customer's payment terms (30 when unset)
    "vat_rate_pct": None,  # None = the selling company's VAT rate from Treasury settings (0 for export customers)
    "vat_inclusive": False,  # False: prices are before VAT, VAT is added; True: prices already include VAT
    # printed under each company's name; empty lines are left out (PLACEHOLDER until JB Elite sends them)
    "company_details": {cid: {k: "" for k in DETAIL_KEYS} for cid, *_ in COMPANIES},
}


@validator("quotation_terms")
def _v_terms(value):
    if not isinstance(value, dict):
        raise ValueError("quotation_terms must be an object")
    for k in ("terms", "payment_terms"):
        if not isinstance(value.get(k), str) or not value[k].strip():
            raise ValueError(f"{k} needs some text")
        if len(value[k]) > 4000:
            raise ValueError(f"{k} is too long (4000 characters at most)")
    rate = value.get("vat_rate_pct")
    if rate is not None and (isinstance(rate, bool) or not isinstance(rate, (int, float)) or not 0 <= rate <= 50):
        raise ValueError("vat_rate_pct must be empty (use the company's VAT rate) or a number from 0 to 50")
    if not isinstance(value.get("vat_inclusive"), bool):
        raise ValueError("vat_inclusive must be true or false")
    details = value.get("company_details", {})
    if not isinstance(details, dict) or any(not isinstance(v, dict) for v in details.values()):
        raise ValueError("company_details must map a company id to its address, tin, phone, email and website")


async def rule() -> dict:
    return {**DEFAULT_QUOTATION_TERMS, **(await get("quotation_terms", {}) or {})}


async def validity_days(qt: dict) -> int:
    days = (qt.get("terms_override") or {}).get("validity_days")
    return int(days) if days else int(await get("quotation_validity_days", 30))


async def effective(qt: dict, customer: dict | None = None) -> dict:
    """The terms this quotation prints with, and which of them the quote overrides."""
    base, ov = await rule(), {k: v for k, v in (qt.get("terms_override") or {}).items() if v is not None}
    cust = customer if customer is not None else (await db.customers.find_one({"code": qt["customer_code"]}) or {})
    pay = ov.get("payment_terms") or base["payment_terms"].replace("{days}", str(int(cust.get("payment_terms_days") or 30)))
    rate = ov.get("vat_rate_pct", base.get("vat_rate_pct"))
    vat_note = None
    if rate is None:
        rate = await books.sales_tax_rate(qt["company_id"], cust.get("country"))
        if not rate and cust.get("country"):
            vat_note = "Zero rated"
    return {"terms": ov.get("terms") or base["terms"], "payment_terms": pay, "vat_rate_pct": float(rate),
            "vat_inclusive": bool(ov.get("vat_inclusive", base["vat_inclusive"])), "vat_note": vat_note,
            "validity_days": await validity_days(qt), "overridden": sorted(ov)}


def totals(qt: dict, t: dict) -> dict:
    """Before VAT, VAT and the total in the quote currency (integer minor units)."""
    amount = int(qt.get("total_minor") or 0)
    rate = Decimal(str(t["vat_rate_pct"]))
    if t["vat_inclusive"]:
        net = int((Decimal(amount) * 100 / (100 + rate)).quantize(Decimal(1), rounding=ROUND_HALF_EVEN))
        vat, gross = amount - net, amount
    else:
        vat = int((Decimal(amount) * rate / 100).quantize(Decimal(1), rounding=ROUND_HALF_EVEN))
        net, gross = amount, amount + vat
    list_total = int(qt.get("list_total_minor") or amount)
    return {"list_total_minor": list_total, "discount_minor": int(qt.get("discount_minor") or 0),
            "subtotal_minor": net, "vat_minor": vat, "total_minor": gross}


def validity_text(qt: dict, days: int) -> str:
    if qt.get("valid_until"):
        return f"Valid until {day_label(qt['valid_until'])}"
    return f"{days} days from issue"


async def document(qt: dict) -> dict:
    """Everything the printed quotation shows besides the lines: seller, customer, terms, totals, validity."""
    cust = await db.customers.find_one({"code": qt["customer_code"]}) or {}
    co = await db.companies.find_one({"_id": qt["company_id"]}) or {}
    base = await rule()
    details = (base.get("company_details") or {}).get(qt["company_id"]) or {}
    t = await effective(qt, cust)
    rule_doc = await db.rules.find_one({"_id": "quotation_terms"}, {"placeholder": 1})
    return {
        "company": {"id": qt["company_id"], "name": co.get("name") or qt["company_id"], "country": co.get("country"),
                    **{k: (details.get(k) or "").strip() for k in DETAIL_KEYS}},
        "customer": {"code": qt["customer_code"], "name": qt.get("customer_name") or cust.get("name"),
                     "address": cust.get("address"), "country": cust.get("country")},
        "terms": t, "totals": totals(qt, t), "validity": validity_text(qt, t["validity_days"]),
        "placeholder": bool((rule_doc or {"placeholder": True}).get("placeholder")),
    }
