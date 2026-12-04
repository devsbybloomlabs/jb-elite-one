"""Customers, contacts and installed equipment (SAL-01, SAL-02). Field names match the importer."""

from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

EMAIL = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"

from app.core import audit
from app.core.db import db
from app.core.export import Dataset, register
from app.core.ids import new_id, now
from app.core.money import CURRENCIES
from app.core.rbac import require, scope_filter
from app.modules.common import ensure_company, get_scoped, out, page, search

register(Dataset("customers", "Customers", "customers", "sales",
                 [("code", "Code"), ("name", "Name"), ("company_id", "Company"), ("country", "Country"),
                  ("industry", "Industry"), ("address", "Address"), ("payment_terms_days", "Payment terms (days)"),
                  ("credit_limit", "Credit limit", "money"), ("currency", "Currency"), ("account_owner_email", "Account owner")],
                 scoped=True, sort=[("name", 1)]))
register(Dataset("contacts", "Customer contacts", "contacts", "sales",
                 [("customer_code", "Customer"), ("name", "Name"), ("title", "Title"), ("email", "Email"),
                  ("phone", "Phone"), ("is_primary", "Primary"), ("decision_maker", "Decision-maker")],
                 scoped=True, sort=[("customer_code", 1), ("name", 1)]))
register(Dataset("installed_equipment", "Installed equipment", "installed_equipment", "sales",
                 [("serial_no", "Serial no."), ("customer_code", "Customer"), ("model", "Model"),
                  ("manufacturer", "Manufacturer"), ("install_date", "Installed"), ("installer", "Installer"),
                  ("site", "Site"), ("warranty_end", "Warranty end"), ("replacement_date", "Replace/upgrade by"),
                  ("upgrade_note", "Upgrade plan")],
                 scoped=True, sort=[("customer_code", 1)]))

router = APIRouter(tags=["sales"])


class CustomerIn(BaseModel):
    code: str | None = None
    name: str = Field(..., min_length=2)
    company_id: str
    country: str
    industry: str | None = None
    address: str | None = None
    payment_terms_days: int | None = 30
    credit_limit: int | None = Field(None, description="minor units")
    currency: str = "PHP"
    account_owner_email: str | None = None
    lat: float | None = Field(None, ge=-90, le=90)
    lng: float | None = Field(None, ge=-180, le=180)


class CustomerPatch(BaseModel):
    name: str | None = Field(None, min_length=2)
    country: str | None = None
    industry: str | None = None
    address: str | None = None
    payment_terms_days: int | None = Field(None, ge=0, le=365)
    credit_limit: int | None = Field(None, ge=0, description="minor units")
    currency: str | None = None
    account_owner_email: str | None = Field(None, pattern=EMAIL)
    active: bool | None = None
    lat: float | None = Field(None, ge=-90, le=90)  # map pin (SAL-11, INT-04)
    lng: float | None = Field(None, ge=-180, le=180)


async def _customer(code: str, user: dict) -> dict:
    c = await db.customers.find_one({"code": code, **scope_filter(user)})
    if not c:
        raise HTTPException(404, "Customer not found")
    return c


@router.get("/customers")
async def list_customers(user: dict = Depends(require("sales")), q: str | None = None, country: str | None = None,
                         company_id: str | None = None, limit: int = Query(200, le=1000), skip: int = 0):
    f = {**scope_filter(user), **search(q, "code", "name", "industry")}
    if country:
        f["country"] = country
    if company_id:
        ensure_company(user, company_id)
        f["company_id"] = company_id
    res = await page("customers", f, [("name", 1)], limit, skip)
    codes = [c["code"] for c in res["items"]]
    counts = {d["_id"]: d["n"] async for d in db.installed_equipment.aggregate(
        [{"$match": {"customer_code": {"$in": codes}}}, {"$group": {"_id": "$customer_code", "n": {"$sum": 1}}}])}
    open_opps = {d["_id"]: d for d in [x async for x in db.opportunities.aggregate([
        {"$match": {"customer_code": {"$in": codes}, "stage": {"$nin": ["won", "lost"]}}},
        {"$group": {"_id": "$customer_code", "n": {"$sum": 1}}}])]}
    for c in res["items"]:
        c["equipment_count"] = counts.get(c["code"], 0)
        c["open_opportunities"] = open_opps.get(c["code"], {}).get("n", 0)
    return res


@router.post("/customers")
async def create_customer(body: CustomerIn, user: dict = Depends(require("sales", "create"))):
    ensure_company(user, body.company_id)
    if body.currency not in CURRENCIES:
        raise HTTPException(400, "Unknown currency")
    code = body.code or f"CUS-{await db.customers.count_documents({}) + 1:04d}"
    if await db.customers.find_one({"code": code}):
        raise HTTPException(409, f"Customer code {code} already exists")
    doc = {"_id": new_id("cus"), **body.model_dump(), "code": code, "active": True, "created_at": now(),
           "created_by": user["_id"]}
    await db.customers.insert_one(doc)
    await audit.log(user, "customer.created", "customer", code, after=doc, company_id=body.company_id)
    return out(doc)


@router.get("/customers/{code}")
async def get_customer(code: str, user: dict = Depends(require("sales"))):
    c = await _customer(code, user)
    contacts = [out(d) async for d in db.contacts.find({"customer_code": code}).sort([("decision_maker", -1), ("name", 1)])]
    equipment = [out(d) async for d in db.installed_equipment.find({"customer_code": code}).sort("install_date", -1)]
    opps = [out(d) async for d in db.opportunities.find({"customer_code": code}).sort("created_at", -1).limit(50)]
    quotes = [out(d) async for d in db.quotations.find({"customer_code": code}, {"lines": 0}).sort("created_at", -1).limit(50)]
    orders = [out(d) async for d in db.sales_orders.find({"customer_code": code}, {"lines": 0, "events": 0}).sort("created_at", -1).limit(50)]
    return {**out(c), "contacts": contacts, "equipment": equipment, "opportunities": opps, "quotations": quotes,
            "orders": orders}


@router.patch("/customers/{code}")
async def update_customer(code: str, body: CustomerPatch, user: dict = Depends(require("sales", "edit"))):
    c = await _customer(code, user)
    changes = body.model_dump(exclude_none=True)
    if not changes:
        return out(c)
    if changes.get("currency") and changes["currency"] not in CURRENCIES:
        raise HTTPException(400, "Unknown currency")
    if "account_owner_email" in changes:
        changes["account_owner_email"] = changes["account_owner_email"].lower()
    await db.customers.update_one({"_id": c["_id"]}, {"$set": {**changes, "updated_at": now()}})
    after = await db.customers.find_one({"_id": c["_id"]})
    await audit.log(user, "customer.updated", "customer", code, before=c, after=after, company_id=c["company_id"])
    return out(after)


class ContactIn(BaseModel):
    name: str = Field(..., min_length=2)
    email: str = Field(..., pattern=EMAIL)
    phone: str | None = None
    title: str | None = None
    is_primary: bool = False
    decision_maker: bool = False


class ContactPatch(BaseModel):
    name: str | None = None
    email: str | None = Field(None, pattern=EMAIL)
    phone: str | None = None
    title: str | None = None
    is_primary: bool | None = None
    decision_maker: bool | None = None
    active: bool | None = None  # deactivate instead of delete: quotes and visits keep pointing at the contact


@router.post("/customers/{code}/contacts")
async def add_contact(code: str, body: ContactIn, user: dict = Depends(require("sales", "create"))):
    c = await _customer(code, user)
    doc = {"_id": new_id("con"), **body.model_dump(), "email": str(body.email).lower(), "customer_code": code,
           "company_id": c["company_id"], "created_at": now()}
    if body.is_primary:
        await db.contacts.update_many({"customer_code": code}, {"$set": {"is_primary": False}})
    await db.contacts.insert_one(doc)
    await audit.log(user, "contact.created", "customer", code, after=doc, company_id=c["company_id"])
    return out(doc)


@router.patch("/contacts/{cid}")
async def update_contact(cid: str, body: ContactPatch, user: dict = Depends(require("sales", "edit"))):
    con = await get_scoped("contacts", cid, user, "Contact")
    changes = body.model_dump(exclude_none=True)
    if "email" in changes:
        changes["email"] = changes["email"].lower()
    if changes.get("active") is False:
        changes["is_primary"] = False  # an inactive contact can't stay the default quote recipient
    elif changes.get("is_primary") and changes.get("active", con.get("active", True)) is False:
        raise HTTPException(409, "Reactivate the contact before making it primary")
    if not changes:
        return out(con)
    if changes.get("is_primary"):
        await db.contacts.update_many({"customer_code": con["customer_code"]}, {"$set": {"is_primary": False}})
    await db.contacts.update_one({"_id": cid}, {"$set": changes})
    if changes.get("active") is False and con.get("teams_user_id"):
        # TMS-03: an inactive contact loses its verified Teams link, like an unlink by support staff
        await db.contacts.update_one({"_id": cid}, {"$unset": {"teams_user_id": "", "teams_verified_by": "",
                                                               "teams_verified_at": ""}})
        await db.support_conversations.update_many({"client.contact_id": cid}, {"$set": {"client": None}})
    after = await db.contacts.find_one({"_id": cid})
    await audit.log(user, "contact.updated", "customer", con["customer_code"], before=con, after=after,
                    company_id=con["company_id"])
    return out(after)


class EquipmentIn(BaseModel):
    serial_no: str = Field(..., min_length=2)
    model: str
    manufacturer: str | None = None
    install_date: date | None = None
    installer: str | None = None
    site: str | None = None
    warranty_end: date | None = None
    replacement_date: date | None = None
    upgrade_note: str | None = None


class EquipmentPatch(BaseModel):
    model: str | None = None
    manufacturer: str | None = None
    install_date: date | None = None
    installer: str | None = None
    site: str | None = None
    warranty_end: date | None = None
    replacement_date: date | None = None
    upgrade_note: str | None = None


def _dates(d: dict) -> dict:
    return {k: (v.isoformat() if isinstance(v, date) else v) for k, v in d.items()}


@router.post("/customers/{code}/equipment")
async def add_equipment(code: str, body: EquipmentIn, user: dict = Depends(require("sales", "create"))):
    c = await _customer(code, user)
    if await db.installed_equipment.find_one({"serial_no": body.serial_no}):
        raise HTTPException(409, "That serial number is already recorded")
    doc = {"_id": new_id("eqp"), **_dates(body.model_dump()), "customer_code": code, "company_id": c["company_id"],
           "created_at": now()}
    await db.installed_equipment.insert_one(doc)
    await audit.log(user, "equipment.created", "customer", code, after=doc, company_id=c["company_id"])
    return out(doc)


@router.patch("/equipment/{eid}")
async def update_equipment(eid: str, body: EquipmentPatch, user: dict = Depends(require("sales", "edit"))):
    e = await get_scoped("installed_equipment", eid, user, "Equipment")
    changes = _dates(body.model_dump(exclude_none=True))
    await db.installed_equipment.update_one({"_id": eid}, {"$set": changes})
    after = await db.installed_equipment.find_one({"_id": eid})
    await audit.log(user, "equipment.updated", "customer", e["customer_code"], before=e, after=after,
                    company_id=e["company_id"])
    return out(after)


@router.get("/equipment/due")
async def equipment_due(user: dict = Depends(require("sales")), within_days: int = Query(365, le=3650)):
    """SAL-02: installed units due for replacement or upgrade (sales opportunities)."""
    until = (date.today() + timedelta(days=within_days)).isoformat()
    f = {**scope_filter(user), "replacement_date": {"$ne": None, "$lte": until}}
    return await page("installed_equipment", f, [("replacement_date", 1)], 500)
