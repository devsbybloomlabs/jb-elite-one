"""Manager.io power tools (P13c): custom fields and batch create from pasted rows.

Custom fields: an admin defines extra fields per entity (text, number, date, checkbox, multi); values live on the record
under `custom{}`, are printable (`print`) and filterable (`filterable`). Values need edit rights on the entity's module.

Batch create: paste rows from a spreadsheet (tab-separated with a header row, or JSON rows). A dry run validates every row
and shows what would be created; commit creates them; undo within 10 minutes removes a batch nobody has touched since."""

import csv
import io
import re
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.core import audit
from app.core.auth import current_user
from app.core.db import db
from app.core.ids import new_id, now
from app.core.rbac import can, require, scope_filter
from app.modules.common import actor, out

router = APIRouter(tags=["platform"])

ENTITIES = {  # entity -> (collection, module, key field)
    "customer": ("customers", "sales", "code"),
    "supplier": ("suppliers", "purchasing", "code"),
    "invoice": ("invoices", "finance", "_id"),
    "opportunity": ("opportunities", "sales", "_id"),
    "fixed_asset": ("fixed_assets", "finance", "_id"),
}
TYPES = ("text", "number", "date", "checkbox", "multi")
UNDO_MINUTES = 10


class FieldIn(BaseModel):
    entity: str
    key: str = Field(..., pattern=r"^[a-z][a-z0-9_]{1,40}$")
    label: str = Field(..., min_length=1, max_length=80)
    type: str = Field("text", pattern="^(text|number|date|checkbox|multi)$")
    options: list[str] = []
    print: bool = False
    filterable: bool = True


@router.get("/custom-fields")
async def list_fields(user: dict = Depends(current_user), entity: str | None = None):
    q = {"active": True, **({"entity": entity} if entity else {})}
    return {"items": [out(f) async for f in db.custom_fields.find(q).sort([("entity", 1), ("label", 1)])]}


@router.post("/custom-fields")
async def create_field(body: FieldIn, user: dict = Depends(require("admin", "edit"))):
    if body.entity not in ENTITIES:
        raise HTTPException(422, f"entity must be one of {', '.join(ENTITIES)}")
    if body.type == "multi" and not body.options:
        raise HTTPException(422, "A multiple-choice field needs options")
    if await db.custom_fields.find_one({"entity": body.entity, "key": body.key, "active": True}):
        raise HTTPException(409, "That field already exists")
    doc = {"_id": new_id("cf"), **body.model_dump(), "active": True, "created_by": actor(user), "created_at": now()}
    await db.custom_fields.insert_one(doc)
    await audit.log(user, "custom_field.created", "custom_field", doc["_id"], after=body.model_dump())
    return out(doc)


@router.delete("/custom-fields/{fid}")
async def delete_field(fid: str, user: dict = Depends(require("admin", "edit"))):
    res = await db.custom_fields.update_one({"_id": fid}, {"$set": {"active": False}})
    if not res.matched_count:
        raise HTTPException(404, "Field not found")
    await audit.log(user, "custom_field.deactivated", "custom_field", fid)
    return {"ok": True}


def _coerce(f: dict, v):
    if v in (None, ""):
        return None
    t = f["type"]
    try:
        if t == "number":
            return float(v)
        if t == "checkbox":
            return v if isinstance(v, bool) else str(v).lower() in ("1", "true", "yes", "y")
        if t == "date":
            return date.fromisoformat(str(v)[:10]).isoformat()
        if t == "multi":
            vals = v if isinstance(v, list) else [x.strip() for x in str(v).split(",") if x.strip()]
            bad = [x for x in vals if x not in f["options"]]
            if bad:
                raise ValueError(f"not an option: {', '.join(bad)}")
            return vals
        return str(v)[:2000]
    except ValueError as e:
        raise HTTPException(422, f"{f['label']}: {e}")


class ValuesIn(BaseModel):
    values: dict


@router.put("/custom-fields/values/{entity}/{rid}")
async def set_values(entity: str, rid: str, body: ValuesIn, user: dict = Depends(current_user)):
    if entity not in ENTITIES:
        raise HTTPException(404, "Unknown entity")
    coll, module, key = ENTITIES[entity]
    if not await can(user, module, "edit"):
        raise HTTPException(403, "You can't edit these records")
    rec = await db[coll].find_one({key: rid, **scope_filter(user)})
    if not rec:
        raise HTTPException(404, "Record not found")
    defs = {f["key"]: f async for f in db.custom_fields.find({"entity": entity, "active": True})}
    unknown = [k for k in body.values if k not in defs]
    if unknown:
        raise HTTPException(422, f"Unknown fields: {', '.join(unknown)}")
    sets = {f"custom.{k}": _coerce(defs[k], v) for k, v in body.values.items()}
    await db[coll].update_one({"_id": rec["_id"]}, {"$set": sets})
    await audit.log(user, "custom_field.values_set", entity, rid, after=sets, company_id=rec.get("company_id"))
    return {"custom": {**(rec.get("custom") or {}), **{k.split(".", 1)[1]: v for k, v in sets.items()}}}


# ---------- batch create ----------

class BatchIn(BaseModel):
    text: str | None = Field(None, max_length=500_000, description="tab-separated rows with a header row, as pasted from a sheet")
    rows: list[dict] | None = None
    dry_run: bool = True


def _rows(body: BatchIn) -> list[dict]:
    if body.rows is not None:
        return body.rows
    if not body.text or not body.text.strip():
        raise HTTPException(422, "Paste rows with a header row first")
    delim = "\t" if "\t" in body.text.splitlines()[0] else ","
    rdr = csv.DictReader(io.StringIO(body.text.strip()), delimiter=delim)
    return [{_header(k): (v or "").strip() for k, v in r.items()} for r in rdr]


# SALES-28: a sheet's header may say "Payment terms (days)" or "Terms"; all land on the field name
HEADER_ALIASES = {"payment_terms": "payment_terms_days", "terms": "payment_terms_days", "terms_days": "payment_terms_days",
                  "customer": "name", "customer_name": "name", "company": "company_id", "account_owner": "account_owner_email",
                  "lead_time": "lead_time_days"}


def _header(k: str | None) -> str:
    key = re.sub(r"[^a-z0-9]+", "_", (k or "").strip().lower()).strip("_")
    return HEADER_ALIASES.get(key, key)


async def _validate_customer(r: dict, user: dict) -> tuple[dict | None, str | None]:
    name, company = r.get("name"), r.get("company_id") or (next((c for c in user.get("company_ids") or [] if c != "*"), None))
    if not name or len(name) < 2:
        return None, "name is required"
    if not company:
        return None, "company_id is required"
    if "*" not in (user.get("company_ids") or []) and company not in (user.get("company_ids") or []):
        return None, f"you can't add customers to {company}"
    if await db.customers.find_one({"name": name, "company_id": company}, {"_id": 1}):
        return None, "a customer with this name already exists"
    raw_terms = str(r.get("payment_terms_days") or "30").strip()
    if not (raw_terms.isascii() and raw_terms.isdigit()) or not 0 <= int(raw_terms) <= 365:  # P28 (SEC4-15)
        return None, "Payment terms must be a whole number of days from 0 to 365"
    terms = int(raw_terms)
    return {"name": name, "company_id": company, "country": (r.get("country") or company.split("-")[-1] or "PH").upper()[:2],
            "industry": r.get("industry") or None, "address": r.get("address") or None, "payment_terms_days": terms,
            "currency": (r.get("currency") or "PHP").upper(), "account_owner_email": r.get("account_owner_email") or None,
            "lat": None, "lng": None, "credit_limit": None}, None


async def _validate_supplier(r: dict, user: dict) -> tuple[dict | None, str | None]:
    name = r.get("name")
    if not name or len(name) < 2:
        return None, "name is required"
    if await db.suppliers.find_one({"name": name}, {"_id": 1}):
        return None, "a supplier with this name already exists"
    company = r.get("company_id") or None
    mine = user.get("company_ids") or []
    if "*" not in mine:
        # P28 (SEC4-15): a blank company used to skip the check; a scoped user's suppliers always carry one of their companies
        company = company or (mine[0] if mine else None)
        if company not in mine:
            return None, f"you can't add suppliers to {company}"
    lead = str(r.get("lead_time_days") or "").strip()
    if lead and not (lead.isascii() and lead.isdigit() and int(lead) <= 3650):
        return None, "Lead time must be a whole number of days"
    return {"name": name, "country": (r.get("country") or "PH").upper()[:2], "email": r.get("email") or None,
            "currency": (r.get("currency") or "USD").upper(), "lead_time_days": int(lead) if lead else None,
            "company_id": company}, None


BATCH = {"customer": (_validate_customer, "sales"), "supplier": (_validate_supplier, "purchasing")}


@router.post("/batch/{entity}")
async def batch_create(entity: str, body: BatchIn, user: dict = Depends(current_user)):
    if entity not in BATCH:
        raise HTTPException(404, f"Batch create works for {', '.join(BATCH)}")
    validate, module = BATCH[entity]
    if not await can(user, module, "create"):
        raise HTTPException(403, "You can't create these records")
    # P25 (SEC-B2-16): every cell is plain text; a pasted object or list never reaches a query or a document
    rows = [{_header(str(k)): (str(v).strip() if isinstance(v, (str, int, float)) and not isinstance(v, bool) else "")
             for k, v in r.items()} for r in _rows(body) if isinstance(r, dict)]
    if len(rows) > 1000:
        raise HTTPException(422, "Paste at most 1000 rows at a time")
    checked = []
    for i, r in enumerate(rows, start=1):
        doc, err = await validate(r, user)
        checked.append({"row": i, "ok": not err, "error": err, "doc": doc})
    good = [c for c in checked if c["ok"]]
    if body.dry_run:
        return {"dry_run": True, "rows": len(rows), "valid": len(good), "invalid": len(rows) - len(good),
                "preview": [{"row": c["row"], "ok": c["ok"], "error": c["error"], "name": (c["doc"] or {}).get("name")} for c in checked]}
    bid = new_id("bat")
    created = []
    for c in good:
        if entity == "customer":
            from app.modules.sales import customers as cust
            doc = await cust.insert_customer({"_id": new_id("cus"), **c["doc"], "active": True, "created_at": now(),
                                              "created_by": user["_id"], "batch_id": bid}, user, reason="batch create")
            created.append(doc["_id"])
        else:
            from app.core import seq
            sid = new_id("sup")
            await db.suppliers.insert_one({"_id": sid, "code": await seq.next_number("SUP", "ALL"), **c["doc"], "active": True,
                                           "created_at": now(), "created_by": user["_id"], "batch_id": bid})
            created.append(sid)
    coll = ENTITIES[entity][0]
    await db.batches.insert_one({"_id": bid, "entity": entity, "collection": coll, "ids": created, "by": actor(user),
                                 "at": now(), "undone": False})
    await audit.log(user, "batch.created", entity, bid, meta={"created": len(created), "rows": len(rows)})
    return {"dry_run": False, "batch_id": bid, "created": len(created), "invalid": len(rows) - len(good),
            "errors": [{"row": c["row"], "error": c["error"]} for c in checked if not c["ok"]],
            "undo_until": now() + timedelta(minutes=UNDO_MINUTES)}


@router.post("/batch/{bid}/undo")
async def undo(bid: str, user: dict = Depends(current_user)):
    b = await db.batches.find_one({"_id": bid})
    if not b or b["by"]["id"] != user["_id"]:
        raise HTTPException(404, "Batch not found")
    at = b["at"] if b["at"].tzinfo else b["at"].replace(tzinfo=now().tzinfo)
    if b["undone"] or now() - at > timedelta(minutes=UNDO_MINUTES):
        raise HTTPException(409, f"A batch can be undone only once, within {UNDO_MINUTES} minutes")
    res = await db[b["collection"]].delete_many({"_id": {"$in": b["ids"]}, "batch_id": bid, "updated_at": {"$exists": False}})
    await db.batches.update_one({"_id": bid}, {"$set": {"undone": True}})
    await audit.log(user, "batch.undone", b["entity"], bid, meta={"removed": res.deleted_count})
    return {"removed": res.deleted_count, "kept": len(b["ids"]) - res.deleted_count}
