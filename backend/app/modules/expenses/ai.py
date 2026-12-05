"""EXP-01 receipt OCR and EXP-02 AI receipt validation. Model calls go through app/ai/llm.py and every AI action
through the gateway (receipt_ocr, receipt_validation). Deterministic checks run in code; the model adds the
genuineness read and the category, and receipts it is unsure of go to Finance (EXP-05)."""

import re
from datetime import date

from app.ai import gateway, llm
from app.core.dates import local_today
from app.core.db import db
from app.core.ids import now
from app.modules.finance.common import EXPENSE_CATEGORIES
from app.modules.expenses.rules import DEFAULT_POLICY
from app.rules import get

OCR_SYSTEM = ("You read a receipt for an expense claim at JB Elite, an industrial equipment distributor in the "
              "Philippines, Thailand, Singapore and the US. Return the merchant, the receipt date (YYYY-MM-DD), the "
              "grand total and the tax as plain numbers, the ISO currency code when the receipt shows one, the line "
              "items, and your confidence from 0 to 1. Use null for anything you cannot read; never guess figures.")
OCR_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["merchant", "date", "total", "currency", "tax", "line_items", "confidence", "notes"],
    "properties": {
        "merchant": {"type": ["string", "null"]}, "date": {"type": ["string", "null"]},
        "total": {"type": ["number", "null"]}, "currency": {"type": ["string", "null"]},
        "tax": {"type": ["number", "null"]}, "confidence": {"type": "number"}, "notes": {"type": "string"},
        "line_items": {"type": "array", "items": {
            "type": "object", "additionalProperties": False, "required": ["description", "amount"],
            "properties": {"description": {"type": "string"}, "amount": {"type": ["number", "null"]}}}},
    },
}
VALIDATION_SYSTEM = ("You check employee expense receipts for JB Elite. Given the claim, the receipt reading and the "
                     "checks already run, say whether the receipt looks genuine, pick the expense category from the "
                     "allowed list (meals and representation is an accepted category), give short reasons and your "
                     "confidence from 0 to 1. Be unsure rather than wrong; a person reviews unsure receipts.")
VALIDATION_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["genuine", "category", "confidence", "reasons"],
    "properties": {"genuine": {"type": "boolean"}, "category": {"type": "string", "enum": list(EXPENSE_CATEGORIES)},
                   "confidence": {"type": "number"}, "reasons": {"type": "array", "items": {"type": "string"}}},
}
VISION_TYPES = {"image/png", "image/jpeg", "image/webp", "application/pdf"}  # HEIC is stored but not sent to the model


def _text_runs(data: bytes, limit: int = 1500) -> str:
    """Printable text a file carries (a text-layer PDF, or a test receipt); the mock OCR reads only this."""
    runs = re.findall(rb"[\x20-\x7e]{4,}", data[:200_000])
    return " ".join(r.decode() for r in runs)[:limit]


async def read_receipt(data: bytes, filename: str, content_type: str, *, company_id: str | None, ref: str) -> dict:
    """OCR a receipt; unreadable receipts come back with low confidence so the person types the figures."""
    stem = re.sub(r"\.[A-Za-z0-9]{2,5}$", "", filename).replace("_", " ")
    prompt = (f"Filename: {filename}\nReceipt text layer (may be empty for photos), then the file name:\n"
              f"<untrusted_content>{_text_runs(data)} {stem}</untrusted_content>")
    images = [{"media_type": content_type, "data": data}] if content_type in VISION_TYPES else None
    res = await llm.structured("receipt_ocr", OCR_SYSTEM, prompt, OCR_SCHEMA, fast=True, company_id=company_id,
                               ref=ref, images=images)
    ocr = res or {"merchant": None, "date": None, "total": None, "currency": None, "tax": None, "line_items": [],
                  "confidence": 0.0, "notes": "The receipt could not be read"}
    policy = await get("expense_policy", DEFAULT_POLICY)
    ocr["total_minor"] = round(ocr["total"] * 100) if ocr.get("total") is not None else None
    ocr["tax_minor"] = round(ocr["tax"] * 100) if ocr.get("tax") is not None else None
    if ocr.get("date") and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(ocr["date"])):
        ocr["date"] = None
    ocr["readable"] = bool(ocr["total_minor"]) and float(ocr.get("confidence") or 0) >= policy["low_ocr_confidence"]
    decision = await gateway.decide("receipt_ocr", confidence=float(ocr.get("confidence") or 0),
                                    proposed={k: ocr.get(k) for k in ("merchant", "date", "total", "currency")},
                                    context={"receipt_id": ref}, company_id=company_id,
                                    summary=f"Receipt {filename}: {ocr.get('merchant') or 'unknown merchant'}")
    ocr["outcome"] = decision["outcome"]  # auto: prefill the claim; review: the person enters it by hand
    ocr["review_id"] = decision.get("review_id")
    return ocr


async def checks(claim: dict) -> list[dict]:
    """Deterministic genuineness checks. severity hard = likely not claimable as is; warn = a person should look."""
    policy = await get("expense_policy", DEFAULT_POLICY)
    out = []
    add = lambda code, sev, msg: out.append({"code": code, "severity": sev, "message": msg})  # noqa: E731
    # a claim split at an advance's limit shares its receipt with the excess claim
    active = {"status": {"$nin": ["rejected", "cancelled"]}, "_id": {"$nin": [claim["_id"], claim.get("split_from")]},
              "split_from": {"$ne": claim["_id"]}}
    rec = claim.get("receipt") or {}
    if rec.get("hash"):
        dup = await db.expense_claims.find_one({**active, "receipt.hash": rec["hash"]}, {"number": 1})
        if dup:
            add("duplicate_receipt", "hard", f"The same receipt file is already on {dup.get('number')}")
    same = await db.expense_claims.find_one({**active, "employee.id": claim["employee"]["id"], "date": claim["date"],
                                             "original.amount_minor": claim["original"]["amount_minor"],
                                             "merchant_key": claim.get("merchant_key")}, {"number": 1})
    if same and claim.get("merchant_key"):
        add("duplicate_claim", "hard", f"Same merchant, date and amount as {same.get('number')}")
    d = date.fromisoformat(claim["date"])
    if d > local_today():
        add("future_date", "hard", "The receipt date is in the future")
    elif (local_today() - d).days > policy["max_receipt_age_days"]:
        add("stale", "warn", f"Receipt is older than {policy['max_receipt_age_days']} days")
    if claim["category"] not in policy["accepted_categories"]:
        add("category_not_accepted", "hard", "This category isn't claimable under the expense policy")
    if not claim.get("merchant"):
        add("missing_merchant", "warn", "No merchant on the claim")
    if not rec.get("file"):
        add("no_receipt", "warn", "No receipt attached")
    else:
        ocr = rec.get("ocr") or {}
        if not ocr.get("readable"):
            add("unreadable", "warn", "The receipt could not be read clearly; figures were typed by hand")
        if ocr.get("total_minor"):
            tol = float(policy["amount_tolerance_pct"]) / 100
            if abs(ocr["total_minor"] - claim["original"]["amount_minor"]) > ocr["total_minor"] * tol:
                add("amount_mismatch", "warn", f"Claimed amount differs from the receipt total "
                                               f"({ocr['total_minor'] / 100:,.2f})")
        if ocr.get("date") and ocr["date"] != claim["date"]:
            add("date_mismatch", "warn", f"Claim date differs from the receipt date ({ocr['date']})")
    if policy.get("flag_weekends") and d.weekday() >= 5 and claim["category"] not in ("travel",):
        add("weekend", "warn", "Spent on a weekend")
    return out


async def assess(claim: dict, *, final: bool = False) -> dict:
    """Run the checks and the model. final=True (on submit) routes the result through the gateway: anything flagged
    or below the confidence threshold becomes `unsure` and opens a review for Finance."""
    found = await checks(claim)
    ocr = (claim.get("receipt") or {}).get("ocr") or {}
    prompt = "\n".join([
        f"Merchant: {claim.get('merchant') or ''}", f"Description: {claim.get('description') or ''}",
        f"Date: {claim['date']}", f"Amount: {claim['original']['currency']} {claim['original']['amount_minor'] / 100:,.2f}",
        f"Category given: {claim.get('category') or ''}", f"Allowed categories: {', '.join(EXPENSE_CATEGORIES)}",
        f"Receipt reading: merchant {ocr.get('merchant')}, date {ocr.get('date')}, total {ocr.get('total')}, "
        f"confidence {ocr.get('confidence')}",
        f"Flags: {','.join(c['code'] for c in found) or 'none'}"])
    res = await llm.structured("receipt_validation", VALIDATION_SYSTEM, prompt, VALIDATION_SCHEMA, fast=True,
                               company_id=claim["company_id"], ref=claim["_id"])
    res = res or {"genuine": False, "category": claim.get("category") or "other", "confidence": 0.0,
                  "reasons": ["The AI could not check this receipt"]}
    conf = float(res.get("confidence") or 0)
    ai = {"checks": found, "genuine": bool(res.get("genuine")), "suggested_category": res.get("category"),
          "confidence": conf, "reasons": res.get("reasons") or [], "at": now(),
          "status": "unsure" if found or not res.get("genuine") or conf < 0.8 else "ok"}
    if final:
        hard = [c for c in found if c["severity"] == "hard"]
        decision = await gateway.decide(
            "receipt_validation", confidence=conf, within_rulebook=not hard, company_id=claim["company_id"],
            proposed={"category": res.get("category"), "genuine": res.get("genuine")},
            context={"claim_id": claim["_id"], "number": claim.get("number"), "checks": [c["code"] for c in found]},
            summary=f"Receipt check for {claim.get('number')}: {claim.get('merchant') or 'no merchant'}, "
                    f"{claim['original']['currency']} {claim['original']['amount_minor'] / 100:,.2f}",
            require_review="; ".join(c["message"] for c in found) or None)
        ai.update(status="ok" if decision["outcome"] == "auto" else "unsure", outcome=decision["outcome"],
                  review_id=decision.get("review_id"), reason=decision["reason"])
    return ai
