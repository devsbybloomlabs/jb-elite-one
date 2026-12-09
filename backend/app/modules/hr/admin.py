"""HR-07 company assets (register, assign to an employee, return) and administrative requests
(filed from self-service, approved through doc type "admin_request", then fulfilled by HR)."""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.core import approvals, audit, seq
from app.core.db import db
from app.core.export import Dataset, register
from app.core.ids import new_id, now
from app.core.notifications import notify
from app.core.rbac import can, require, scope_filter
from app.modules.common import ensure_company, out
from app.modules.hr.common import emp_ref, get_employee
from app.modules.hr.rules import DEFAULT_ADMIN_REQUEST_TYPES
from app.rules import get

router = APIRouter()
ASSET_STATUSES = ("available", "assigned", "repair", "retired")

register(Dataset("company_assets", "Company assets", "company_assets", "hr",
                 [("tag", "Tag"), ("name", "Asset"), ("category", "Category"), ("serial_no", "Serial"),
                  ("company_id", "Company"), ("status", "Status"), ("assigned_to.name", "Assigned to")],
                 scoped=True, sort=[("tag", 1)]))


class AssetIn(BaseModel):
    company_id: str
    name: str = Field(min_length=2)
    category: str = Field("laptop", max_length=40)
    serial_no: str | None = None
    purchase_date: str | None = None
    cost_minor: int | None = Field(None, ge=0, le=10 ** 13)
    note: str | None = None


@router.get("/assets")
async def list_assets(user: dict = Depends(require("hr")), company_id: str | None = None, status: str | None = None,
                      employee_id: str | None = None):
    f = scope_filter(user)
    if company_id:
        ensure_company(user, company_id)
        f["company_id"] = company_id
    if status and status != "all":
        f["status"] = status
    if employee_id:
        f["assigned_to.id"] = employee_id
    return {"items": [out(a) async for a in db.company_assets.find(f).sort("tag", 1).limit(2000)]}


@router.post("/assets")
async def add_asset(body: AssetIn, user: dict = Depends(require("hr", "create"))):
    ensure_company(user, body.company_id)
    doc = {"_id": new_id("ast"), "tag": await seq.next_number("AST", body.company_id), **body.model_dump(),
           "status": "available", "assigned_to": None, "history": [{"event": "registered", "at": now(),
                                                                     "by": user.get("name")}], "created_at": now()}
    await db.company_assets.insert_one(doc)
    await audit.log(user, "asset.created", "company_asset", doc["_id"], after=doc, company_id=body.company_id)
    return out(doc)


async def _asset(aid: str, user: dict) -> dict:
    a = await db.company_assets.find_one({"_id": aid, **scope_filter(user)})
    if not a:
        raise HTTPException(404, "Asset not found")
    return a


class AssignIn(BaseModel):
    employee_id: str
    note: str | None = None


@router.post("/assets/{aid}/assign")
async def assign(aid: str, body: AssignIn, user: dict = Depends(require("hr", "edit"))):
    a = await _asset(aid, user)
    if a["status"] != "available":
        raise HTTPException(409, f"The asset is {a['status']}; return it first")
    emp = await get_employee(body.employee_id, user)
    who = emp_ref(emp)
    await db.company_assets.update_one({"_id": aid}, {"$set": {"status": "assigned", "assigned_to": who,
                                                               "assigned_on": now()},
                                                      "$push": {"history": {"event": "assigned", "to": who, "at": now(),
                                                                            "by": user.get("name"), "note": body.note}}})
    await audit.log(user, "asset.assigned", "company_asset", aid, before={"status": a["status"]},
                    after={"status": "assigned", "to": who}, company_id=a["company_id"])
    return out(await db.company_assets.find_one({"_id": aid}))


class ReturnIn(BaseModel):
    condition: str = Field("good", pattern="^(good|damaged|lost)$")
    note: str | None = None


@router.post("/assets/{aid}/return")
async def give_back(aid: str, body: ReturnIn, user: dict = Depends(require("hr", "edit"))):
    a = await _asset(aid, user)
    if a["status"] != "assigned":
        raise HTTPException(409, "The asset is not assigned")
    st = {"good": "available", "damaged": "repair", "lost": "retired"}[body.condition]
    await db.company_assets.update_one({"_id": aid}, {"$set": {"status": st, "assigned_to": None},
                                                      "$push": {"history": {"event": "returned", "from": a["assigned_to"],
                                                                            "condition": body.condition, "at": now(),
                                                                            "by": user.get("name"), "note": body.note}}})
    await audit.log(user, "asset.returned", "company_asset", aid, before={"status": "assigned"},
                    after={"status": st, "condition": body.condition}, company_id=a["company_id"])
    return out(await db.company_assets.find_one({"_id": aid}))


# ---------- admin requests ----------

class AdminRequestIn(BaseModel):
    type: str
    details: str = Field(min_length=3, max_length=1000)
    needed_by: str | None = None


async def request_types() -> dict:
    return await get("admin_request_types", DEFAULT_ADMIN_REQUEST_TYPES)


async def file_admin_request(emp: dict, user: dict, body: AdminRequestIn) -> dict:
    types = await request_types()
    if body.type not in types:
        raise HTTPException(400, f"Request type must be one of {', '.join(types)}")
    doc = {"_id": new_id("adr"), "number": await seq.next_number("ADR", emp["company_id"]), "employee_id": emp["_id"],
           "user_id": emp.get("user_id"), "employee": emp_ref(emp), "employee_name": emp["name"],
           "company_id": emp["company_id"], "department": emp.get("department"), "type": body.type,
           "type_label": types[body.type], "details": body.details, "needed_by": body.needed_by, "status": "pending",
           "created_at": now(), "updated_at": now()}
    await db.admin_requests.insert_one(doc)
    apr = await approvals.request(doc_type="admin_request", doc_id=doc["_id"], requester=user, amount_minor=0,
                                  title=f"{types[body.type]}: {emp['name']}", reason=body.details,
                                  company_id=emp["company_id"], department=emp.get("department"),
                                  link=f"/hr/assets?req={doc['_id']}")
    await db.admin_requests.update_one({"_id": doc["_id"]}, {"$set": {"approval_id": apr["_id"]}})
    await audit.log(user, "admin_request.filed", "admin_request", doc["_id"], after=doc, company_id=emp["company_id"])
    if apr["status"] == "approved":
        await _decided(apr)
    return out(await db.admin_requests.find_one({"_id": doc["_id"]}))


@approvals.on_decided("admin_request")
async def _decided(apr: dict):
    req = await db.admin_requests.find_one({"_id": apr["doc_id"], "status": "pending"})
    if not req:
        return
    await db.admin_requests.update_one({"_id": req["_id"]}, {"$set": {"status": apr["status"], "updated_at": now()}})
    if apr["status"] == "approved":
        await notify(title=f"To fulfil: {req['type_label']} for {req['employee_name']}", body=req["details"],
                     roles=["hr_officer"], link="/hr/assets", entity="admin_request", entity_id=req["_id"])


@approvals.describe("admin_request")
async def _card(apr: dict, user: dict) -> dict:
    req = await db.admin_requests.find_one({"_id": apr["doc_id"]})
    if not req:
        return {}
    facts = [{"label": "Request", "value": req.get("type_label") or req["type"]},
             {"label": "Details", "value": req.get("details")}]
    if req.get("needed_by"):
        facts.append({"label": "Needed by", "kind": "date", "value": req["needed_by"]})
    if await can(user, "hr", "view"):
        link = f"/hr/assets?req={req['_id']}"
    elif req.get("user_id") == user["_id"]:
        link = "/account/work/requests"
    else:
        link = None
    return {"document": {"label": f"{req['number']}: {req['employee_name']}", "facts": facts}, "link": link}


@router.get("/admin-requests")
async def list_requests(user: dict = Depends(require("hr")), status: str | None = None):
    f = scope_filter(user)
    if status and status != "all":
        f["status"] = status
    return {"items": [out(r) async for r in db.admin_requests.find(f).sort("created_at", -1).limit(1000)],
            "types": await request_types()}


class DoneIn(BaseModel):
    note: str | None = None


@router.post("/admin-requests/{rid}/done")
async def mark_done(rid: str, body: DoneIn, user: dict = Depends(require("hr", "edit"))):
    r = await db.admin_requests.find_one({"_id": rid, **scope_filter(user)})
    if not r:
        raise HTTPException(404, "Request not found")
    if r["status"] != "approved":
        raise HTTPException(409, "Only an approved request can be marked done")
    await db.admin_requests.update_one({"_id": rid}, {"$set": {"status": "done", "done_note": body.note,
                                                               "done_at": now(), "updated_at": now()}})
    if r.get("user_id"):
        await notify(title=f"Done: {r['type_label']}", body=body.note or "", user_ids=[r["user_id"]], link="/me/requests",
                     entity="admin_request", entity_id=rid)
    await audit.log(user, "admin_request.done", "admin_request", rid, before={"status": "approved"},
                    after={"status": "done"}, reason=body.note, company_id=r["company_id"])
    return out(await db.admin_requests.find_one({"_id": rid}))
