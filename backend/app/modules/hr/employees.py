"""HR-01 employee records and organisation structure: departments per company, the manager tree, org chart."""

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from app.core import audit, seq
from app.core.db import db
from app.core.export import Dataset, register
from app.core.ids import new_id, now
from app.core.org import COMPANIES, DEPARTMENTS
from app.core.rbac import require, scope_filter
from app.modules.common import company_currency, ensure_company, out, search
from app.modules.hr.common import COUNTRY_OF, employee_out, encrypt_fields, get_employee, reveal

router = APIRouter()

HR_DEPARTMENTS = list(dict.fromkeys(DEPARTMENTS + ["HR", "Management"]))
STATUSES = ("active", "inactive")
TYPES = ("regular", "probationary", "contractual", "part_time")

register(Dataset("employees", "Employees", "employees", "hr",
                 [("employee_no", "Employee number"), ("name", "Name"), ("email", "Email"), ("company_id", "Company"),
                  ("department", "Department"), ("position", "Position"), ("hire_date", "Hire date", "date"),
                  ("employment_type", "Type"), ("status", "Status")], scoped=True, sort=[("employee_no", 1)]))


class Allowance(BaseModel):
    code: str
    label: str
    amount_minor: int = Field(ge=0, le=10 ** 13)
    taxable: bool = True


class Pay(BaseModel):
    basis: str = Field("monthly", pattern="^(monthly|daily)$")
    base_minor: int = Field(ge=0, le=10 ** 13)
    allowances: list[Allowance] = []


class EmployeeIn(BaseModel):
    name: str = Field(min_length=2)
    email: str | None = None
    company_id: str
    department: str
    position: str | None = None
    manager_id: str | None = None
    hire_date: str | None = None
    employment_type: str = "regular"
    status: str = "active"
    user_id: str | None = None
    phone: str | None = None
    birth_date: str | None = None
    pay: Pay | None = None
    gov_ids: dict[str, str] | None = None
    bank: dict[str, str] | None = None


class EmployeePatch(BaseModel):
    name: str | None = None
    email: str | None = None
    department: str | None = None
    position: str | None = None
    manager_id: str | None = None
    hire_date: str | None = None
    employment_type: str | None = None
    status: str | None = None
    user_id: str | None = None
    phone: str | None = None
    birth_date: str | None = None
    pay: Pay | None = None
    gov_ids: dict[str, str] | None = None
    bank: dict[str, str] | None = None


class DepartmentIn(BaseModel):
    company_id: str
    name: str = Field(min_length=2)
    head_employee_id: str | None = None


async def ensure_departments(company_id: str):
    for name in HR_DEPARTMENTS:
        await db.departments.update_one({"_id": f"{company_id}:{name}"},
                                        {"$setOnInsert": {"company_id": company_id, "name": name, "head_employee_id": None,
                                                          "created_at": now()}}, upsert=True)


async def _check(body: dict, company_id: str, eid: str | None = None):
    if body.get("department") and not await db.departments.find_one({"company_id": company_id, "name": body["department"]}):
        await ensure_departments(company_id)
        if not await db.departments.find_one({"company_id": company_id, "name": body["department"]}):
            raise HTTPException(400, f"{body['department']} is not a department of {company_id}")
    if body.get("employment_type") and body["employment_type"] not in TYPES:
        raise HTTPException(400, f"employment_type must be one of {TYPES}")
    if body.get("status") and body["status"] not in STATUSES:
        raise HTTPException(400, f"status must be one of {STATUSES}")
    for k in ("hire_date", "birth_date"):
        if body.get(k):
            try:
                date.fromisoformat(body[k])
            except ValueError:
                raise HTTPException(400, f"{k} must be YYYY-MM-DD")
    if body.get("manager_id"):
        if body["manager_id"] == eid:
            raise HTTPException(400, "An employee can't manage themselves")
        mgr = await db.employees.find_one({"_id": body["manager_id"]}, {"manager_id": 1})
        if not mgr:
            raise HTTPException(400, "Manager not found")
        seen = set()
        while mgr and eid:  # no loops in the manager tree
            if mgr["_id"] == eid:
                raise HTTPException(400, "That manager reports to this employee; it would make a loop")
            if mgr["_id"] in seen or not mgr.get("manager_id"):
                break
            seen.add(mgr["_id"])
            mgr = await db.employees.find_one({"_id": mgr["manager_id"]}, {"manager_id": 1})
    if body.get("user_id"):
        if not await db.users.find_one({"_id": body["user_id"]}, {"_id": 1}):
            raise HTTPException(400, "User not found")
        other = await db.employees.find_one({"user_id": body["user_id"], "_id": {"$ne": eid}}, {"name": 1})
        if other:
            raise HTTPException(409, f"That user is already linked to {other['name']}")


async def create_employee(body: dict, user: dict | None, *, seed: str | None = None) -> dict:
    cid = body["company_id"]
    if cid not in COUNTRY_OF:
        raise HTTPException(400, "Unknown company")
    await _check(body, cid)
    pay = body.get("pay") or {"basis": "monthly", "base_minor": 0, "allowances": []}
    pay["currency"] = await company_currency(cid)
    doc = {k: v for k, v in body.items() if k not in ("gov_ids", "bank", "pay")}
    doc.update({"_id": new_id("emp"), "employee_no": body.get("employee_no") or await seq.next_number("EMP", cid),
                "country": COUNTRY_OF[cid], "pay": pay, "gov_ids_enc": encrypt_fields(body.get("gov_ids")),
                "bank_enc": encrypt_fields(body.get("bank")), "created_at": now(), "updated_at": now()})
    if not doc.get("user_id"):
        doc.pop("user_id", None)  # the unique index only covers string user ids
    if seed:
        doc["seed"] = seed
    await db.employees.insert_one(doc)
    await audit.log(user, "employee.created", "employee", doc["_id"],
                    after={k: v for k, v in doc.items() if not k.endswith("_enc")}, company_id=cid)
    return doc


@router.get("/departments")
async def list_departments(user: dict = Depends(require("hr")), company_id: str | None = None):
    f = scope_filter(user)
    if company_id:
        ensure_company(user, company_id)
        f["company_id"] = company_id
    counts = {}
    async for r in db.employees.aggregate([{"$match": {**f, "status": "active"}},
                                           {"$group": {"_id": {"c": "$company_id", "d": "$department"}, "n": {"$sum": 1}}}]):
        counts[(r["_id"]["c"], r["_id"]["d"])] = r["n"]
    items = []
    async for d in db.departments.find(f).sort([("company_id", 1), ("name", 1)]):
        head = d.get("head_employee_id") and await db.employees.find_one({"_id": d["head_employee_id"]}, {"name": 1})
        items.append(out(d) | {"headcount": counts.get((d["company_id"], d["name"]), 0),
                               "head": {"id": head["_id"], "name": head["name"]} if head else None})
    return {"items": items}


@router.post("/departments")
async def add_department(body: DepartmentIn, user: dict = Depends(require("hr", "edit"))):
    ensure_company(user, body.company_id)
    _id = f"{body.company_id}:{body.name.strip()}"
    if await db.departments.find_one({"_id": _id}):
        raise HTTPException(409, "That department already exists")
    doc = {"_id": _id, "company_id": body.company_id, "name": body.name.strip(), "head_employee_id": body.head_employee_id,
           "created_at": now()}
    await db.departments.insert_one(doc)
    await audit.log(user, "department.created", "department", _id, after=doc, company_id=body.company_id)
    return out(doc)


@router.get("/employees")
async def list_employees(user: dict = Depends(require("hr")), company_id: str | None = None,
                         department: str | None = None, status: str | None = "active", q: str | None = None,
                         limit: int = Query(500, ge=1, le=2000)):
    f = {**scope_filter(user), **search(q, "name", "employee_no", "email", "position", "department")}
    if company_id:
        ensure_company(user, company_id)
        f["company_id"] = company_id
    if department:
        f["department"] = department
    if status and status != "all":
        f["status"] = status
    names = {e["_id"]: e["name"] async for e in db.employees.find({}, {"name": 1})}
    items = []
    async for e in db.employees.find(f).sort([("company_id", 1), ("employee_no", 1)]).limit(limit):
        d = await employee_out(e, user, full=False)
        d["manager_name"] = names.get(e.get("manager_id"))
        items.append(d)
    return {"items": items, "total": await db.employees.count_documents(f)}


@router.get("/employees/{eid}")
async def get_one(eid: str, user: dict = Depends(require("hr"))):
    e = await get_employee(eid, user)
    d = await employee_out(e, user)
    mgr = e.get("manager_id") and await db.employees.find_one({"_id": e["manager_id"]}, {"name": 1, "position": 1})
    d["manager"] = {"id": mgr["_id"], "name": mgr["name"], "position": mgr.get("position")} if mgr else None
    d["reports"] = [{"id": r["_id"], "name": r["name"], "position": r.get("position")}
                    async for r in db.employees.find({"manager_id": eid, "status": "active"}, {"name": 1, "position": 1})]
    if e.get("user_id"):
        u = await db.users.find_one({"_id": e["user_id"]}, {"email": 1, "role_ids": 1})
        d["user"] = {"id": e["user_id"], "email": (u or {}).get("email"), "role_ids": (u or {}).get("role_ids", [])}
    return d


@router.post("/employees")
async def add_employee(body: EmployeeIn, user: dict = Depends(require("hr", "create"))):
    ensure_company(user, body.company_id)
    if body.user_id and body.user_id == user["_id"]:
        raise HTTPException(403, "You can't create your own employee record; ask another HR officer")
    doc = await create_employee(body.model_dump(exclude_none=True), user)
    return await employee_out(doc, user)


SELF_LOCKED = ("pay", "position", "status", "employment_type", "department", "manager_id", "hire_date", "user_id",
               "bank")  # nobody redirects their own salary without a second person


def _differs(key: str, new, old) -> bool:
    if key == "pay":
        old = old or {}
        return (new.get("basis"), int(new.get("base_minor") or 0), new.get("allowances") or []) != \
            (old.get("basis") or "monthly", int(old.get("base_minor") or 0), old.get("allowances") or [])
    if key == "bank":  # compare against the decrypted values; masked echoes from the form are not changes
        return any(v and "\u2022" not in str(v) and (old or {}).get(k) != v for k, v in (new or {}).items())
    return new != old


@router.patch("/employees/{eid}")
async def update_employee(eid: str, body: EmployeePatch, user: dict = Depends(require("hr", "edit"))):
    e = await get_employee(eid, user)
    upd = body.model_dump(exclude_none=True)
    if not upd:
        raise HTTPException(400, "Nothing to change")
    if e.get("user_id") and e["user_id"] == user["_id"]:
        current = {**e, "bank": reveal(e.get("bank_enc"), True)}
        changed = [k for k in SELF_LOCKED if k in upd and _differs(k, upd[k], current.get(k))]
        if changed:
            raise HTTPException(403, f"You can't change your own {', '.join(c.replace('_', ' ') for c in changed)}; "
                                     "ask another HR officer")
    if upd.get("user_id") == user["_id"] and e.get("user_id") != user["_id"]:
        raise HTTPException(403, "You can't link your own login to an employee record; ask another HR officer")
    await _check(upd, e["company_id"], eid)
    for f in ("gov_ids", "bank"):
        if f in upd:  # merge: blank values clear a key, others replace it
            enc = dict(e.get(f"{f}_enc") or {})
            for k, v in upd.pop(f).items():
                enc.pop(k, None)
                enc.update(encrypt_fields({k: v}))
            upd[f"{f}_enc"] = enc
    if "pay" in upd:
        upd["pay"]["currency"] = await company_currency(e["company_id"])
    upd["updated_at"] = now()
    await db.employees.update_one({"_id": eid}, {"$set": upd})
    clean = {k: v for k, v in upd.items() if not k.endswith("_enc")}
    await audit.log(user, "employee.updated", "employee", eid, before={k: e.get(k) for k in clean}, after=clean,
                    meta={"sensitive_changed": [k for k in upd if k.endswith("_enc")]}, company_id=e["company_id"])
    return await get_one(eid, user)


def _tree(nodes: dict, children: dict, root_id: str, depth: int = 0) -> dict:
    n = nodes[root_id]
    kids = [] if depth > 12 else [_tree(nodes, children, c, depth + 1)
                                  for c in sorted(children.get(root_id, []), key=lambda x: nodes[x]["name"])]
    return {**n, "reports": kids}


@router.get("/org/chart")
async def org_chart(user: dict = Depends(require("hr")), company_id: str | None = None):
    """Manager tree. Employees whose manager is outside the filter (or who have none) are roots."""
    f = {**scope_filter(user), "status": "active"}
    if company_id:
        ensure_company(user, company_id)
        f["company_id"] = company_id
    nodes, children = {}, {}
    async for e in db.employees.find(f, {"name": 1, "position": 1, "department": 1, "company_id": 1, "manager_id": 1}):
        nodes[e["_id"]] = {"id": e["_id"], "name": e["name"], "position": e.get("position"),
                           "department": e.get("department"), "company_id": e["company_id"],
                           "manager_id": e.get("manager_id")}
    for eid, n in nodes.items():
        mid = n["manager_id"]
        if mid in nodes:
            children.setdefault(mid, []).append(eid)
        else:
            n["root"] = True
    roots = sorted([k for k, v in nodes.items() if v.get("root")],
                   key=lambda k: (-len(children.get(k, [])), nodes[k]["name"]))
    return {"roots": [_tree(nodes, children, r) for r in roots], "count": len(nodes),
            "companies": [c[0] for c in COMPANIES]}
