"""HR-01 employee records and organisation structure: departments per company, the manager tree, org chart.

P21 C: `probation_end` and `contract_end` (YYYY-MM-DD) on the record. A probationary employee with no end typed in gets
hire date + `hr_probation_months` months (PLACEHOLDER rule), marked `probation_end_default` so it moves with the hire
date until HR types a date. `ending_soon` is the one list of probations and contracts ending (Overview, `?ending=`)."""

import calendar
from datetime import date, timedelta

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
    probation_end: str | None = None
    contract_end: str | None = None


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
    probation_end: str | None = None  # "" clears it (a probationary one then goes back to the rule's default)
    contract_end: str | None = None   # "" clears it


class DepartmentIn(BaseModel):
    company_id: str
    name: str = Field(min_length=2)
    head_employee_id: str | None = None


async def ensure_departments(company_id: str):
    for name in HR_DEPARTMENTS:
        await db.departments.update_one({"_id": f"{company_id}:{name}"},
                                        {"$setOnInsert": {"company_id": company_id, "name": name, "head_employee_id": None,
                                                          "created_at": now()}}, upsert=True)


def add_months(d: date, n: int) -> date:
    y, m = divmod(d.month - 1 + n, 12)
    y, m = d.year + y, m + 1
    return date(y, m, min(d.day, calendar.monthrange(y, m)[1]))


async def default_probation_end(hire_date: str | None) -> str | None:
    """Hire date + the `hr_probation_months` rule (PLACEHOLDER, 6 months)."""
    if not hire_date:
        return None
    from app.modules.hr.rules import probation_rule
    return add_months(date.fromisoformat(hire_date), int((await probation_rule())["months"])).isoformat()


async def _probation(body: dict, current: dict | None = None) -> dict:
    """Fill or move the defaulted probation end. A typed date always wins; "" clears a typed one (back to the default
    for a probationary employee); a default follows the hire date and the employment type."""
    cur = current or {}
    upd: dict = {}
    if "contract_end" in body and not body["contract_end"]:
        upd["contract_end"] = None
    if body.get("probation_end"):
        return {**upd, "probation_end": body["probation_end"], "probation_end_default": False}
    if cur.get("probation_end") and not cur.get("probation_end_default") and "probation_end" not in body:
        return upd  # a date HR typed stays until HR changes it
    if (body.get("employment_type") or cur.get("employment_type")) == "probationary":
        end = await default_probation_end(body.get("hire_date") or cur.get("hire_date"))
        upd.update({"probation_end": end, "probation_end_default": bool(end)})
    elif cur.get("probation_end") or "probation_end" in body:
        upd.update({"probation_end": None, "probation_end_default": False})
    return upd


async def ending_soon(scope: dict, days: int | None = None, company_id: str | None = None,
                      on: date | None = None) -> list[dict]:
    """Active employees whose probation or contract ends between today and today + `days` (default: the rule's
    `ending_within_days`), soonest first. One row per date, so a person on a fixed-term contract that is also on
    probation shows twice."""
    from app.core.dates import local_today
    from app.modules.hr.rules import probation_rule
    if days is None:
        days = int((await probation_rule())["ending_within_days"])
    start = on or local_today()
    end = (start + timedelta(days=days)).isoformat()
    f = {**scope, "status": "active", "$or": [{"probation_end": {"$gte": start.isoformat(), "$lte": end}},
                                              {"contract_end": {"$gte": start.isoformat(), "$lte": end}}]}
    if company_id:
        f["company_id"] = company_id
    rows = []
    async for e in db.employees.find(f, {"name": 1, "employee_no": 1, "department": 1, "company_id": 1, "position": 1,
                                         "employment_type": 1, "probation_end": 1, "contract_end": 1, "hire_date": 1}):
        for k, what in (("probation_end", "probation"), ("contract_end", "contract")):
            d = e.get(k)
            if d and start.isoformat() <= d <= end:
                rows.append({"employee_id": e["_id"], "name": e["name"], "employee_no": e.get("employee_no"),
                             "department": e.get("department"), "company_id": e["company_id"],
                             "employment_type": e.get("employment_type"), "what": what, "ends": d,
                             "days_left": (date.fromisoformat(d) - start).days})
    return sorted(rows, key=lambda r: (r["ends"], r["name"]))


async def _check(body: dict, company_id: str, eid: str | None = None, current: dict | None = None):
    if body.get("department") and not await db.departments.find_one({"company_id": company_id, "name": body["department"]}):
        await ensure_departments(company_id)
        if not await db.departments.find_one({"company_id": company_id, "name": body["department"]}):
            raise HTTPException(400, f"{body['department']} is not a department of {company_id}")
    if body.get("employment_type") and body["employment_type"] not in TYPES:
        raise HTTPException(400, f"employment_type must be one of {TYPES}")
    if body.get("status") and body["status"] not in STATUSES:
        raise HTTPException(400, f"status must be one of {STATUSES}")
    for k in ("hire_date", "birth_date", "probation_end", "contract_end"):
        if body.get(k):
            try:
                date.fromisoformat(body[k])
            except (TypeError, ValueError):
                raise HTTPException(400, f"{k} must be YYYY-MM-DD")
    hire = body.get("hire_date") or (current or {}).get("hire_date")
    for k, what in (("probation_end", "Probation"), ("contract_end", "The contract")):
        if body.get(k) and hire and body[k] < hire:
            raise HTTPException(400, f"{what} can't end before the hire date ({hire})")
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


async def login_for_email(email: str | None) -> str | None:
    """The staff login with this email that no employee record holds yet, else None."""
    e = (email or "").strip().lower()
    if not e:
        return None
    u = await db.users.find_one({"email": e, "kind": {"$ne": "customer"}}, {"_id": 1})
    if not u or await db.employees.find_one({"user_id": u["_id"]}, {"_id": 1}):
        return None
    return u["_id"]


async def create_employee(body: dict, user: dict | None, *, seed: str | None = None) -> dict:
    cid = body["company_id"]
    if cid not in COUNTRY_OF:
        raise HTTPException(400, "Unknown company")
    await _check(body, cid)
    pay = body.get("pay") or {"basis": "monthly", "base_minor": 0, "allowances": []}
    pay["currency"] = await company_currency(cid)
    doc = {k: v for k, v in body.items() if k not in ("gov_ids", "bank", "pay") and not (k.endswith("_end") and not v)}
    doc.update(await _probation(body))
    doc.update({"_id": new_id("emp"), "employee_no": body.get("employee_no") or await seq.next_number("EMP", cid),
                "country": COUNTRY_OF[cid], "pay": pay, "gov_ids_enc": encrypt_fields(body.get("gov_ids")),
                "bank_enc": encrypt_fields(body.get("bank")), "created_at": now(), "updated_at": now()})
    if not doc.get("user_id") and doc.get("email") and not seed:
        # P25 (FLOW2-1): a staff login with the same email is linked at once, so clock-in, leave and payslips work
        doc["user_id"] = await login_for_email(doc["email"])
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
    return {"items": await department_rows(f)}


async def department_rows(f: dict) -> list[dict]:
    """Departments in the filter with their active headcount and head: `/hr/departments` and the Overview's Headcount
    (P21 C) read this one function, so the numbers match."""
    counts = {}
    async for r in db.employees.aggregate([{"$match": {**f, "status": "active"}},
                                           {"$group": {"_id": {"c": "$company_id", "d": "$department"}, "n": {"$sum": 1}}}]):
        counts[(r["_id"]["c"], r["_id"]["d"])] = r["n"]
    items = []
    async for d in db.departments.find(f).sort([("company_id", 1), ("name", 1)]):
        head = d.get("head_employee_id") and await db.employees.find_one({"_id": d["head_employee_id"]}, {"name": 1})
        items.append(out(d) | {"headcount": counts.get((d["company_id"], d["name"]), 0),
                               "head": {"id": head["_id"], "name": head["name"]} if head else None})
    return items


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
                         limit: int = Query(500, ge=1, le=2000),
                         ending: int | None = Query(None, ge=1, le=365, description="probation or contract ends within N days")):
    f = {**scope_filter(user), **search(q, "name", "employee_no", "email", "position", "department")}
    if company_id:
        ensure_company(user, company_id)
        f["company_id"] = company_id
    if ending:  # P21 C: the Overview card's "See all" (same list as `ending_soon`)
        f["_id"] = {"$in": list({r["employee_id"] for r in await ending_soon(scope_filter(user), ending, company_id)})}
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


@router.get("/employees/ending")
async def employees_ending(user: dict = Depends(require("hr")), days: int | None = Query(None, ge=1, le=365),
                           company_id: str | None = None):
    """P21 C: probations and contracts ending within `days` (default: the `hr_probation_months` rule's
    `ending_within_days`, 30), soonest first."""
    if company_id:
        ensure_company(user, company_id)
    return {"items": await ending_soon(scope_filter(user), days, company_id)}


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


class LinkLoginIn(BaseModel):
    email: str = Field(..., max_length=254)


@router.post("/employees/{eid}/link-login")
async def link_login(eid: str, body: LinkLoginIn, user: dict = Depends(require("hr", "edit"))):
    """P25 (FLOW2-1): connect an employee record to the staff login with this email."""
    e = await get_employee(eid, user)
    email = body.email.strip().lower()
    target = await db.users.find_one({"email": email, "kind": {"$ne": "customer"}}, {"_id": 1})
    if not target:
        raise HTTPException(404, "No staff login uses that email. Ask an admin to add the user in Control Room first.")
    if target["_id"] == user["_id"]:
        raise HTTPException(403, "You can't link your own record; ask another HR officer")
    if e.get("user_id") and e["user_id"] != target["_id"]:
        raise HTTPException(409, "This record is already linked to another login")
    await _check({"user_id": target["_id"]}, e["company_id"], eid)
    await db.employees.update_one({"_id": eid}, {"$set": {"user_id": target["_id"], "updated_at": now()}})
    await audit.log(user, "employee.login_linked", "employee", eid, after={"user_id": target["_id"]}, company_id=e["company_id"])
    return await employee_out(await db.employees.find_one({"_id": eid}), user)


SELF_LOCKED = ("pay", "position", "status", "employment_type", "department", "manager_id", "hire_date", "user_id",
               "bank", "probation_end", "contract_end")  # nobody redirects their own salary without a second person


def _differs(key: str, new, old) -> bool:
    if key == "pay":
        old = old or {}
        return (new.get("basis"), int(new.get("base_minor") or 0), new.get("allowances") or []) != \
            (old.get("basis") or "monthly", int(old.get("base_minor") or 0), old.get("allowances") or [])
    if key == "bank":  # compare against the decrypted values; masked echoes from the form are not changes
        return any(v and "\u2022" not in str(v) and (old or {}).get(k) != v for k, v in (new or {}).items())
    if key.endswith("_end"):  # "" (blank in the form) and no date are the same
        return (new or None) != (old or None)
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
    await _check(upd, e["company_id"], eid, e)
    ends = await _probation(upd, e)
    upd = {k: v for k, v in upd.items() if k not in ("probation_end", "contract_end") or v} | ends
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
