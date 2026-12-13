"""Customers, contacts and installed equipment (SAL-01, SAL-02). Field names match the importer."""

from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from pymongo import ReturnDocument

EMAIL = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
MAX_MINOR = 10**13  # money bound shared with finance lines: keeps sums inside Mongo's int64

from app.core import audit
from app.core.dates import local_today
from app.core.db import db
from app.core.export import Dataset, register
from app.core.ids import new_id, now
from app.core.money import CURRENCIES
from app.core.rbac import require, scope_filter
from app.modules.common import ensure_company, get_scoped, out, page, search
from app.modules.sales.pipeline import CLOSED_STAGES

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
    payment_terms_days: int | None = Field(30, ge=0, le=365)
    credit_limit: int | None = Field(None, ge=0, le=MAX_MINOR, description="minor units")
    currency: str = "PHP"
    account_owner_email: str | None = Field(None, pattern=EMAIL)
    lat: float | None = Field(None, ge=-90, le=90)
    lng: float | None = Field(None, ge=-180, le=180)


class CustomerPatch(BaseModel):
    name: str | None = Field(None, min_length=2)
    country: str | None = None
    industry: str | None = None
    address: str | None = None
    payment_terms_days: int | None = Field(None, ge=0, le=365)
    credit_limit: int | None = Field(None, ge=0, le=MAX_MINOR, description="minor units")
    currency: str | None = None
    account_owner_email: str | None = Field(None, pattern=EMAIL)
    active: bool | None = None
    lat: float | None = Field(None, ge=-90, le=90)  # map pin (SAL-11, INT-04)
    lng: float | None = Field(None, ge=-180, le=180)


SWITCHES = ("active", "is_primary", "decision_maker")


def _changes(body: BaseModel, required: tuple[str, ...] = ()) -> dict:
    """SAL-01/02: fields the form sent as null are cleared (exclude_unset, not exclude_none); required fields
    can't be blanked, and a null on/off switch means "leave it"."""
    changes = body.model_dump(exclude_unset=True)
    blank = [k for k in required if k in changes and changes[k] is None]
    if blank:
        raise HTTPException(422, " and ".join(k.replace("_", " ").capitalize() for k in blank) + " can't be empty")
    return {k: v for k, v in changes.items() if not (v is None and k in SWITCHES)}


async def _owner_email(email: str | None) -> str | None:
    """SAL-01 / COM-05: the account owner is an active staff user, so routing and reports reach a real person."""
    if not email:
        return None
    email = email.strip().lower()
    if not await db.users.find_one({"email": email, "active": True, "kind": {"$ne": "customer"}}):
        raise HTTPException(422, "Account owner must be an active staff user's email")
    return email


async def _next_code() -> str:
    """CUS-0001.. from an atomic counter (seeded past the existing rows), skipping codes the importer already used,
    so two people creating customers at once never collide."""
    await db.counters.update_one({"_id": "customer_code"}, {"$max": {"n": await db.customers.count_documents({})}},
                                 upsert=True)
    for _ in range(100):
        doc = await db.counters.find_one_and_update({"_id": "customer_code"}, {"$inc": {"n": 1}},
                                                    return_document=ReturnDocument.AFTER)
        code = f"CUS-{doc['n']:04d}"
        if not await db.customers.find_one({"code": code}, {"_id": 1}):
            return code
    raise HTTPException(409, "Couldn't pick a free customer code; give one")


# ---------- seams for other modules (sales owns the customers collection) ----------

async def insert_customer(doc: dict, by: dict, *, reason: str | None = None) -> dict:
    """Store a new customer under the next free CUS code (atomic counter) and audit it."""
    doc = {**doc, "code": await _next_code()}
    await db.customers.insert_one(doc)
    await audit.log(by, "customer.created", "customer", doc["code"], after=doc, company_id=doc.get("company_id"),
                    reason=reason)
    return doc


async def set_pin_if_missing(code: str, lat: float, lng: float, source: str) -> bool:
    """The first accurate on-site check-in places a customer with no pin on the map."""
    res = await db.customers.update_one({"code": code, "lat": None}, {"$set": {"lat": lat, "lng": lng, "pin_source": source}})
    return res.modified_count == 1


async def _owners(emails) -> dict:
    """Staff name and id by email, so lists and pages can show a person (name, photo) instead of an address."""
    emails = [e for e in set(emails) if e]
    if not emails:
        return {}
    return {u["email"]: {"id": u["_id"], "name": u.get("name") or u["email"]}
            async for u in db.users.find({"email": {"$in": emails}, "kind": {"$ne": "customer"}}, {"email": 1, "name": 1})}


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
        {"$match": {"customer_code": {"$in": codes}, "stage": {"$nin": list(CLOSED_STAGES)}}},
        {"$group": {"_id": "$customer_code", "n": {"$sum": 1}}}])]}
    owners = await _owners(c.get("account_owner_email") for c in res["items"])
    for c in res["items"]:
        c["account_owner"] = owners.get(c.get("account_owner_email"))
        c["equipment_count"] = counts.get(c["code"], 0)
        c["open_opportunities"] = open_opps.get(c["code"], {}).get("n", 0)
    return res


@router.post("/customers")
async def create_customer(body: CustomerIn, user: dict = Depends(require("sales", "create"))):
    ensure_company(user, body.company_id)
    if body.currency not in CURRENCIES:
        raise HTTPException(400, "Unknown currency")
    owner = await _owner_email(body.account_owner_email)
    code = body.code.strip() if body.code and body.code.strip() else await _next_code()
    if await db.customers.find_one({"code": code}):
        raise HTTPException(409, f"Customer code {code} already exists")
    doc = {"_id": new_id("cus"), **body.model_dump(), "code": code, "account_owner_email": owner, "active": True, "created_at": now(),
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
    owner = (await _owners([c.get("account_owner_email")])).get(c.get("account_owner_email"))
    return {**out(c), "account_owner": owner, "contacts": contacts, "equipment": equipment, "opportunities": opps, "quotations": quotes,
            "orders": orders}


@router.patch("/customers/{code}")
async def update_customer(code: str, body: CustomerPatch, user: dict = Depends(require("sales", "edit"))):
    c = await _customer(code, user)
    changes = _changes(body, ("name", "country", "currency"))
    if not changes:
        return out(c)
    if changes.get("currency") and changes["currency"] not in CURRENCIES:
        raise HTTPException(400, "Unknown currency")
    if changes.get("account_owner_email"):
        email = changes["account_owner_email"].strip().lower()  # an unchanged legacy value doesn't block other edits
        changes["account_owner_email"] = email if email == c.get("account_owner_email") else await _owner_email(email)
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
    changes = _changes(body, ("name", "email"))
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
    changes = _dates(_changes(body, ("model",)))
    if not changes:
        return out(e)
    await db.installed_equipment.update_one({"_id": eid}, {"$set": changes})
    after = await db.installed_equipment.find_one({"_id": eid})
    await audit.log(user, "equipment.updated", "customer", e["customer_code"], before=e, after=after,
                    company_id=e["company_id"])
    return out(after)


@router.get("/equipment/due")
async def equipment_due(user: dict = Depends(require("sales")), within_days: int = Query(365, le=3650)):
    """SAL-02: installed units due for replacement or upgrade (sales opportunities)."""
    until = (local_today() + timedelta(days=within_days)).isoformat()
    f = {**scope_filter(user), "replacement_date": {"$ne": None, "$lte": until}}
    res = await page("installed_equipment", f, [("replacement_date", 1)], 500)
    codes = {r.get("customer_code") for r in res["items"] if r.get("customer_code")}
    names = {c["code"]: c.get("name") async for c in db.customers.find({"code": {"$in": list(codes)}}, {"code": 1, "name": 1})}
    for r in res["items"]:  # SALES-20: the list shows customer names, not codes
        r["customer_name"] = names.get(r.get("customer_code")) or r.get("customer_name")
    return res
