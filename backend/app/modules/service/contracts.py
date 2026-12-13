"""SVC-10 service contracts and renewals. A contract covers some (or all) of a customer's machines for a period at a
tier (premium halves the SLA windows, see `service_sla.contract_tiers`); every covered machine gets a PM schedule.
A daily job flags renewals at each `contract_renewal.days_before` stage once and expires contracts after their end."""

from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator, model_validator

from app.core import audit, jobs, seq
from app.core.dates import local_today
from app.core.db import db
from app.core.export import Dataset, register
from app.core.ids import new_id, now
from app.core.money import CURRENCIES
from app.core.notifications import notify
from app.core.rbac import require, scope_filter
from app.modules.common import actor, ensure_company, out, page, search
from app.modules.service import pm
from app.modules.service.common import is_manager
from app.modules.service.rules import DEFAULT_CONTRACT_RENEWAL
from app.modules.service.text import invalid, stripped
from app.rules import get

router = APIRouter()
TIERS = ("standard", "premium")
STATUSES = ("active", "renewed", "expired", "cancelled")
MAX_VALUE_MINOR = 10**15  # keeps sums well inside MongoDB's 64-bit integers

register(Dataset("service_contracts", "Service contracts", "service_contracts", "service",
                 [("number", "No."), ("customer_name", "Customer"), ("status", "Status"), ("tier", "Tier"),
                  ("start", "Start"), ("end", "End"), ("serials", "Machines"), ("currency", "Currency"),
                  ("value_minor", "Value", "money"), ("renewal.stage", "Renewal flag (days)")],
                 scoped=True, sort=[("end", 1)]))


class ContractIn(BaseModel):
    customer_code: str
    serials: list[str] = Field([], max_length=200)
    start: date
    end: date
    tier: str = Field("standard", pattern="^(standard|premium)$")
    pm_interval_days: int | None = Field(None, ge=1, le=3650)
    value_minor: int = Field(..., ge=0, le=MAX_VALUE_MINOR)
    currency: str = "PHP"
    notes: str | None = Field(None, max_length=2000)

    @model_validator(mode="after")
    def _check(self):
        if self.end <= self.start:
            raise invalid("The end must be after the start")
        if self.currency not in CURRENCIES:
            raise invalid("Unknown currency")
        return self


class ContractPatch(BaseModel):
    serials: list[str] | None = Field(None, max_length=200)
    end: date | None = None
    tier: str | None = Field(None, pattern="^(standard|premium)$")
    pm_interval_days: int | None = Field(None, ge=1, le=3650)
    value_minor: int | None = Field(None, ge=0, le=MAX_VALUE_MINOR)
    notes: str | None = Field(None, max_length=2000)


class RenewIn(BaseModel):
    start: date | None = None
    end: date
    value_minor: int = Field(..., ge=0, le=MAX_VALUE_MINOR)
    tier: str | None = Field(None, pattern="^(standard|premium)$")


class ReasonIn(BaseModel):
    reason: str = Field(..., min_length=3, max_length=500)

    @field_validator("reason", mode="before")
    @classmethod
    def _strip(cls, v):
        return stripped(v, name="Reason", min_len=3)


def _manager(user: dict):
    if not is_manager(user):
        raise HTTPException(403, "Only a service manager can change service contracts")


def _managers_read(user: dict):
    """P28 (SEC4-6): contract values, notes and renewals are for service managers (the same people the search shows
    contracts to), not for engineers who only work the jobs."""
    if not is_manager(user):
        raise HTTPException(403, "Only a service manager can see service contracts")


async def _contract(cid: str, user: dict) -> dict:
    c = await db.service_contracts.find_one({"_id": cid, **scope_filter(user)})
    if not c:
        raise HTTPException(404, "Contract not found")
    return c


async def _machines(customer_code: str, serials: list[str]) -> list[dict]:
    serials = list(dict.fromkeys(s.strip() for s in serials if s and s.strip()))
    q = {"customer_code": customer_code}
    if serials:
        q["serial_no"] = {"$in": serials}
    eqs = [e async for e in db.installed_equipment.find(q, {"serial_no": 1, "model": 1})]
    missing = set(serials) - {e["serial_no"] for e in eqs}
    if missing:
        raise HTTPException(400, f"Not this customer's machines: {', '.join(sorted(missing))}")
    return eqs


async def create_contract(by: dict, cust: dict, *, serials: list[str], start: date, end: date, tier: str,
                          value_minor: int, currency: str, pm_interval_days: int | None = None,
                          notes: str | None = None, renewed_from: str | None = None, seed: str | None = None) -> dict:
    eqs = await _machines(cust["code"], serials)
    t = now()
    doc = {"_id": new_id("sc"), "number": await seq.next_number("SC", cust["company_id"]),
           "company_id": cust["company_id"], "customer_code": cust["code"], "customer_name": cust["name"],
           "serials": [e["serial_no"] for e in eqs] if serials else [], "start": start.isoformat(),
           "end": end.isoformat(), "tier": tier, "pm_interval_days": pm_interval_days, "value_minor": value_minor,
           "currency": currency, "notes": notes, "status": "expired" if end < local_today() else "active",
           "renewal": {"stages": []}, "renewed_from": renewed_from, "renewed_to": None,
           "created_by": actor(by), "created_at": t, "updated_at": t}
    if seed:
        doc["seed"] = seed
    await db.service_contracts.insert_one(doc)
    if doc["status"] == "active":
        for e in eqs:
            await pm.ensure_schedule(e, cust, doc, seed=seed)
    await audit.log(by, "service_contract.created", "service_contract", doc["_id"],
                    after={"number": doc["number"], "customer": cust["code"], "start": doc["start"], "end": doc["end"],
                           "machines": len(eqs), "renewed_from": renewed_from}, company_id=cust["company_id"])
    return doc


@router.get("/contracts")
async def list_contracts(user: dict = Depends(require("service")), status: str | None = None,
                         customer_code: str | None = None, expiring_within: int | None = Query(None, ge=0, le=3650),
                         q: str | None = None, limit: int = Query(200, ge=1, le=1000), skip: int = Query(0, ge=0)):
    _managers_read(user)
    f = {**scope_filter(user), **search(q, "number", "customer_name", "serials")}
    if status:
        if status not in STATUSES:
            raise HTTPException(400, f"status must be one of {', '.join(STATUSES)}")
        f["status"] = status
    if customer_code:
        f["customer_code"] = customer_code
    if expiring_within is not None:
        f["status"] = "active"
        f["renewed_to"] = None  # already renewed: nothing left to do before it ends
        f["end"] = {"$lte": (local_today() + timedelta(days=expiring_within)).isoformat()}
    res = await page("service_contracts", f, [("end", 1)], limit, skip)
    for it in res["items"]:
        it["days_left"] = (date.fromisoformat(it["end"]) - local_today()).days
    return res


@router.post("/contracts")
async def new_contract(body: ContractIn, user: dict = Depends(require("service", "create"))):
    _manager(user)
    cust = await db.customers.find_one({"code": body.customer_code, **scope_filter(user)})
    if not cust:
        raise HTTPException(404, "Customer not found")
    ensure_company(user, cust["company_id"])
    if body.end < local_today():
        raise HTTPException(400, "The end date has already passed")
    doc = await create_contract(user, cust, serials=body.serials, start=body.start, end=body.end, tier=body.tier,
                                value_minor=body.value_minor, currency=body.currency,
                                pm_interval_days=body.pm_interval_days, notes=body.notes)
    return await _detail(doc)


async def _detail(c: dict) -> dict:
    d = out(c)
    d["days_left"] = (date.fromisoformat(c["end"]) - local_today()).days
    serials = c["serials"] or [e["serial_no"] async for e in
                               db.installed_equipment.find({"customer_code": c["customer_code"]}, {"serial_no": 1})]
    d["machines"] = [out(e) async for e in db.installed_equipment.find({"serial_no": {"$in": serials}},
                                                                        {"serial_no": 1, "model": 1, "site": 1})]
    d["pm_schedules"] = [out(p) async for p in db.pm_schedules.find({"serial_no": {"$in": serials}},
                                                                     {"serial_no": 1, "next_due": 1, "last_done": 1,
                                                                      "status": 1, "quote": 1})]
    return d


@router.get("/contracts/{cid}")
async def get_contract(cid: str, user: dict = Depends(require("service"))):
    _managers_read(user)
    return await _detail(await _contract(cid, user))


@router.patch("/contracts/{cid}")
async def update_contract(cid: str, body: ContractPatch, user: dict = Depends(require("service", "edit"))):
    _manager(user)
    c = await _contract(cid, user)
    upd = body.model_dump(exclude_none=True)
    if not upd:
        return await _detail(c)
    if "end" in upd:
        if upd["end"] <= date.fromisoformat(c["start"]):
            raise HTTPException(400, "The end must be after the start")
        upd["end"] = upd["end"].isoformat()
    eqs = None
    if "serials" in upd:
        eqs = await _machines(c["customer_code"], upd["serials"])
        upd["serials"] = [e["serial_no"] for e in eqs] if upd["serials"] else []
    if "end" in upd and upd["end"] != c["end"]:
        upd["renewal"] = {"stages": []}  # a new end date re-arms the renewal flags
    res = await db.service_contracts.update_one({"_id": cid, "status": "active"}, {"$set": {**upd, "updated_at": now()}})
    if not res.modified_count:
        raise HTTPException(409, f"A {c['status']} contract can't be changed")
    new = await db.service_contracts.find_one({"_id": cid})
    cust = await db.customers.find_one({"code": c["customer_code"]})
    if cust and (eqs is not None or "pm_interval_days" in upd):
        for e in eqs if eqs is not None else await _machines(c["customer_code"], new["serials"]):
            await pm.ensure_schedule(e, cust, new)
    await audit.log(user, "service_contract.updated", "service_contract", cid, before={k: c.get(k) for k in upd},
                    after=upd, company_id=c["company_id"])
    return await _detail(new)


@router.post("/contracts/{cid}/renew")
async def renew_contract(cid: str, body: RenewIn, user: dict = Depends(require("service", "create"))):
    """A new contract follows this one. Claimed with one conditional update on `renewed_to`, so two renewals can't
    both win; the old contract keeps covering until its end and only then turns `renewed` (renewal job)."""
    _manager(user)
    c = await _contract(cid, user)
    start = body.start or date.fromisoformat(c["end"]) + timedelta(days=1)
    if body.end <= start:
        raise HTTPException(400, "The end must be after the start")
    if body.end < local_today():
        raise HTTPException(400, "The renewal's end date has already passed")
    cust = await db.customers.find_one({"code": c["customer_code"]})
    if not cust:
        raise HTTPException(404, "Customer not found")
    if c["status"] not in ("active", "expired") or c.get("renewed_to"):
        raise HTTPException(409, "This contract was already renewed or cancelled")
    t = now()
    # an early renewal leaves the old contract active (and covering) until its end; the renewal job then marks it
    # renewed. One that already ended is marked renewed now.
    still_running = c["status"] == "active" and date.fromisoformat(c["end"]) >= local_today()
    res = await db.service_contracts.update_one({"_id": cid, "status": c["status"], "renewed_to": None},
                                                {"$set": {"status": "active" if still_running else "renewed",
                                                          "renewed_at": t, "updated_at": t,
                                                          "renewed_to": "pending"}})
    if not res.modified_count:
        raise HTTPException(409, "This contract was already renewed or cancelled")
    try:
        new = await create_contract(user, cust, serials=c["serials"], start=start, end=body.end,
                                    tier=body.tier or c["tier"], value_minor=body.value_minor, currency=c["currency"],
                                    pm_interval_days=c.get("pm_interval_days"), notes=c.get("notes"), renewed_from=cid)
    except Exception:
        await db.service_contracts.update_one({"_id": cid, "renewed_to": "pending"},
                                              {"$set": {"status": c["status"], "renewed_to": None, "renewed_at": None}})
        raise
    await db.service_contracts.update_one({"_id": cid}, {"$set": {"renewed_to": new["_id"]}})
    await audit.log(user, "service_contract.renewed", "service_contract", cid,
                    after={"new_contract": new["number"], "start": new["start"], "end": new["end"]},
                    company_id=c["company_id"])
    return await _detail(new)


@router.post("/contracts/{cid}/cancel")
async def cancel_contract(cid: str, body: ReasonIn, user: dict = Depends(require("service", "edit"))):
    _manager(user)
    c = await _contract(cid, user)
    t = now()
    res = await db.service_contracts.update_one({"_id": cid, "status": "active"},
                                                {"$set": {"status": "cancelled", "updated_at": t,
                                                          "cancelled": {"at": t, "by": actor(user), "reason": body.reason}}})
    if not res.modified_count:
        raise HTTPException(409, f"A {c['status']} contract can't be cancelled")
    await audit.log(user, "service_contract.cancelled", "service_contract", cid, reason=body.reason,
                    company_id=c["company_id"])
    if c.get("renewed_from"):  # an early renewal was cancelled: the original can be renewed (and flagged) again
        await db.service_contracts.update_one({"_id": c["renewed_from"], "status": "active", "renewed_to": cid},
                                              {"$set": {"renewed_to": None, "updated_at": t}})
    await pm.contract_ended(c, user, f"Contract {c['number']} cancelled: {body.reason}")
    return await _detail(await db.service_contracts.find_one({"_id": cid}))


async def renewal_job() -> dict:
    stages = sorted((await get("contract_renewal", DEFAULT_CONTRACT_RENEWAL)).get("days_before") or [])
    today = local_today()
    flagged = expired = 0
    async for c in db.service_contracts.find({"status": "active", "end": {"$lt": today.isoformat()}}):
        renewed = bool(c.get("renewed_to"))  # renewed early: it covered until its end, now the renewal takes over
        res = await db.service_contracts.update_one(
            {"_id": c["_id"], "status": "active", "renewed_to": c.get("renewed_to")},
            {"$set": {"status": "renewed" if renewed else "expired", "expired_at": now()}})
        if not res.modified_count:
            continue
        expired += 0 if renewed else 1
        await pm.contract_ended(c, None, f"Contract {c['number']} {'renewed' if renewed else 'expired'} on {c['end']}")
    if stages:
        horizon = (today + timedelta(days=stages[-1])).isoformat()
        async for c in db.service_contracts.find({"status": "active", "renewed_to": None, "end": {"$lte": horizon}}):
            days_left = (date.fromisoformat(c["end"]) - today).days
            due = [d for d in stages if days_left <= d]
            if not due:
                continue
            if not isinstance(c.get("renewal"), dict):
                await db.service_contracts.update_one({"_id": c["_id"], "renewal": c.get("renewal")},
                                                      {"$set": {"renewal": {"stages": []}}})
            stage = due[0]  # the tightest stage reached; earlier stages are marked done with it
            r = await db.service_contracts.update_one(
                {"_id": c["_id"], "status": "active", "renewed_to": None, "renewal.stages": {"$ne": stage}},
                {"$set": {"renewal.flagged_at": now(), "renewal.days_left": days_left, "renewal.stage": stage},
                 "$addToSet": {"renewal.stages": {"$each": due}}})
            if not r.modified_count:
                continue
            flagged += 1
            cust = await db.customers.find_one({"code": c["customer_code"]}, {"account_owner_email": 1})
            owner = await db.users.find_one({"email": (cust or {}).get("account_owner_email"), "active": True}, {"_id": 1}) \
                if cust and cust.get("account_owner_email") else None
            await notify(title=f"Contract {c['number']} {c['customer_name']} ends in {days_left} days",
                         tier="urgent" if stage <= 7 else "standard", roles=["service_manager"],
                         user_ids=[owner["_id"]] if owner else None, body=f"Ends {c['end']}; prepare the renewal.",
                         link="/service/pm", entity="service_contract", entity_id=c["_id"])
    return {"flagged": flagged, "expired": expired}


jobs.register("service_contract_renewals", renewal_job, hour=7, minute=0,
              description="Flag service contracts due for renewal and expire ended ones (SVC-10)")
