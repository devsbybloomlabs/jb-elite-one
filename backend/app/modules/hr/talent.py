"""HR-05 training, certifications and the skills matrix (also read by P6 engineer dispatch), and HR-06 recruitment:
requisitions, the candidate pipeline, hiring and onboarding checklists from the `onboarding_template` rule."""

import re
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from app.core import audit, jobs, seq
from app.core.db import db
from app.core.export import Dataset, register
from app.core.ids import new_id, now
from app.core.notifications import notify
from app.core.rbac import require, scope_filter
from app.modules.common import ensure_company, out
from app.core.dates import local_today
from app.modules.hr.common import emp_ref, get_employee, parse_day
from app.modules.hr.rules import DEFAULT_HR_ALERTS, DEFAULT_ONBOARDING
from app.rules import get

router = APIRouter()
LEVELS = {0: "None", 1: "Aware", 2: "Assisted", 3: "Independent", 4: "Advanced", 5: "Expert / trainer"}
STAGES = ("applied", "screening", "interview", "offer", "hired", "rejected")

register(Dataset("certifications", "Certifications", "certifications", "hr",
                 [("employee.name", "Employee"), ("name", "Certification"), ("issuer", "Issuer"),
                  ("issued_on", "Issued"), ("expires_on", "Expires"), ("company_id", "Company")],
                 scoped=True, sort=[("expires_on", 1)]))


# ---------- skills ----------

class SkillIn(BaseModel):
    employee_id: str
    skill: str = Field(min_length=2, max_length=80)
    level: int = Field(ge=0, le=5)


async def _valid_certs(emp_ids: list[str]) -> dict:
    today = local_today().isoformat()
    res: dict = {}
    async for c in db.certifications.find({"employee_id": {"$in": emp_ids},
                                           "$or": [{"expires_on": None}, {"expires_on": {"$gte": today}}]}):
        res.setdefault(c["employee_id"], []).append(c["name"])
    return res


@router.get("/skills/matrix")
async def matrix(user: dict = Depends(require("hr")), skill: str | None = None, company_id: str | None = None,
                 min_level: int = Query(1, ge=0, le=5), department: str | None = None):
    """Employee x skill levels. With `skill`, the people who have it (level >= min_level), best first, with their
    valid certifications: the list P6 engineer dispatch reads."""
    f = {**scope_filter(user), "status": "active"}
    if company_id:
        ensure_company(user, company_id)
        f["company_id"] = company_id
    if department:
        f["department"] = department
    emps = {e["_id"]: e async for e in db.employees.find(f, {"name": 1, "user_id": 1, "company_id": 1, "department": 1,
                                                              "position": 1})}
    sf = {"employee_id": {"$in": list(emps)}}
    if skill:
        sf.update(skill={"$regex": f"^{re.escape(skill.strip())}$", "$options": "i"}, level={"$gte": min_level})
        certs = await _valid_certs(list(emps))
        rows = [s async for s in db.employee_skills.find(sf).sort("level", -1)]
        return {"skill": skill, "levels": LEVELS, "items": [
            {"employee_id": s["employee_id"], "user_id": emps[s["employee_id"]].get("user_id"),
             "name": emps[s["employee_id"]]["name"], "company_id": emps[s["employee_id"]]["company_id"],
             "department": emps[s["employee_id"]].get("department"), "position": emps[s["employee_id"]].get("position"),
             "skill": s["skill"], "level": s["level"], "certifications": certs.get(s["employee_id"], [])} for s in rows]}
    skills, grid = set(), {}
    async for s in db.employee_skills.find(sf):
        skills.add(s["skill"])
        grid.setdefault(s["employee_id"], {})[s["skill"]] = s["level"]
    rows = [{"employee_id": eid, "name": e["name"], "department": e.get("department"), "company_id": e["company_id"],
             "levels": grid.get(eid, {})} for eid, e in sorted(emps.items(), key=lambda kv: kv[1]["name"])
            if grid.get(eid)]
    return {"skills": sorted(skills), "levels": LEVELS, "rows": rows}


@router.put("/skills")
async def set_skill(body: SkillIn, user: dict = Depends(require("hr", "edit"))):
    emp = await get_employee(body.employee_id, user)
    name = body.skill.strip()
    before = await db.employee_skills.find_one({"employee_id": emp["_id"], "skill": name})
    if body.level == 0:
        await db.employee_skills.delete_one({"employee_id": emp["_id"], "skill": name})
    else:
        await db.employee_skills.update_one(
            {"employee_id": emp["_id"], "skill": name},
            {"$set": {"level": body.level, "company_id": emp["company_id"], "updated_at": now(),
                      "updated_by": {"id": user["_id"], "name": user.get("name")}},
             "$setOnInsert": {"_id": new_id("skl")}}, upsert=True)
    await audit.log(user, "skill.set", "employee", emp["_id"], before={"skill": name, "level": (before or {}).get("level")},
                    after={"skill": name, "level": body.level}, company_id=emp["company_id"])
    return {"ok": True}


# ---------- trainings ----------

class TrainingIn(BaseModel):
    title: str = Field(min_length=3)
    company_id: str
    provider: str | None = None
    date: str
    hours: float = Field(gt=0, le=500)
    skill: str | None = None          # attending raises this skill to at least `skill_level`
    skill_level: int = Field(2, ge=1, le=5)
    attendee_ids: list[str] = []


@router.get("/trainings")
async def list_trainings(user: dict = Depends(require("hr")), company_id: str | None = None):
    f = scope_filter(user)
    if company_id:
        ensure_company(user, company_id)
        f["company_id"] = company_id
    return {"items": [out(t) async for t in db.trainings.find(f).sort("date", -1).limit(500)]}


@router.post("/trainings")
async def add_training(body: TrainingIn, user: dict = Depends(require("hr", "create"))):
    ensure_company(user, body.company_id)
    parse_day(body.date)
    att = []
    for eid in body.attendee_ids:
        e = await get_employee(eid, user)
        att.append({**emp_ref(e), "status": "registered"})
    doc = {"_id": new_id("trn"), **body.model_dump(exclude={"attendee_ids"}), "attendees": att, "created_at": now(),
           "created_by": {"id": user["_id"], "name": user.get("name")}}
    await db.trainings.insert_one(doc)
    await audit.log(user, "training.created", "training", doc["_id"], after=doc, company_id=body.company_id)
    return out(doc)


class AttendIn(BaseModel):
    employee_id: str
    status: str = Field(pattern="^(registered|completed|no_show)$")


@router.post("/trainings/{tid}/attendance")
async def training_attendance(tid: str, body: AttendIn, user: dict = Depends(require("hr", "edit"))):
    t = await db.trainings.find_one({"_id": tid, **scope_filter(user)})
    if not t:
        raise HTTPException(404, "Training not found")
    emp = await get_employee(body.employee_id, user)
    att = [a for a in t["attendees"] if a["id"] != emp["_id"]] + [{**emp_ref(emp), "status": body.status}]
    await db.trainings.update_one({"_id": tid}, {"$set": {"attendees": att}})
    if body.status == "completed" and t.get("skill"):
        cur = await db.employee_skills.find_one({"employee_id": emp["_id"], "skill": t["skill"]})
        if not cur or cur["level"] < t["skill_level"]:
            await db.employee_skills.update_one(
                {"employee_id": emp["_id"], "skill": t["skill"]},
                {"$set": {"level": t["skill_level"], "company_id": emp["company_id"], "updated_at": now(),
                          "source": f"training {tid}"}, "$setOnInsert": {"_id": new_id("skl")}}, upsert=True)
    await audit.log(user, "training.attendance", "training", tid, after={"employee": emp["_id"], "status": body.status},
                    company_id=t["company_id"])
    return out(await db.trainings.find_one({"_id": tid}))


# ---------- certifications ----------

class CertIn(BaseModel):
    employee_id: str
    name: str = Field(min_length=2)
    issuer: str | None = None
    issued_on: str | None = None
    expires_on: str | None = None


@router.get("/certifications")
async def list_certs(user: dict = Depends(require("hr")), expiring_within: int | None = Query(None, ge=0, le=3650),
                     employee_id: str | None = None):
    f = scope_filter(user)
    if employee_id:
        f["employee_id"] = employee_id
    if expiring_within is not None:
        f["expires_on"] = {"$ne": None, "$lte": (local_today() + timedelta(days=expiring_within)).isoformat()}
    today = local_today().isoformat()
    items = []
    async for c in db.certifications.find(f).sort("expires_on", 1).limit(1000):
        st = ("no_expiry" if not c.get("expires_on") else "expired" if c["expires_on"] < today
              else "expiring" if c["expires_on"] <= (local_today() + timedelta(days=30)).isoformat() else "valid")
        items.append(out(c) | {"state": st})
    return {"items": items}


@router.post("/certifications")
async def add_cert(body: CertIn, user: dict = Depends(require("hr", "create"))):
    emp = await get_employee(body.employee_id, user)
    for d in (body.issued_on, body.expires_on):
        if d:
            parse_day(d)
    doc = {"_id": new_id("crt"), "employee_id": emp["_id"], "employee": emp_ref(emp), "user_id": emp.get("user_id"),
           "company_id": emp["company_id"], **body.model_dump(exclude={"employee_id"}), "alerted_at": None,
           "created_at": now()}
    await db.certifications.insert_one(doc)
    await audit.log(user, "certification.added", "certification", doc["_id"], after=doc, company_id=emp["company_id"])
    return out(doc)


async def cert_alerts() -> dict:
    """Alert HR and the holder once when a certification is within the alert window (HR-05)."""
    days = (await get("hr_alerts", DEFAULT_HR_ALERTS)).get("cert_expiry_days", 30)
    limit = (local_today() + timedelta(days=days)).isoformat()
    n = 0
    async for c in db.certifications.find({"expires_on": {"$ne": None, "$lte": limit}, "alerted_at": None}):
        expired = c["expires_on"] < local_today().isoformat()
        title = f"Certification {'expired' if expired else 'expiring'}: {c['name']} ({c['employee']['name']})"
        body = f"{'Expired on' if expired else 'Expires on'} {c['expires_on']}. Plan the renewal."
        await notify(title=title, body=body, roles=["hr_officer"], link="/hr/skills", entity="certification",
                     entity_id=c["_id"], tier="urgent" if expired else "standard")
        if c.get("user_id"):
            await notify(title=title, body=body, user_ids=[c["user_id"]], link="/me", entity="certification",
                         entity_id=c["_id"])
        await db.certifications.update_one({"_id": c["_id"]}, {"$set": {"alerted_at": now()}})
        n += 1
    return {"alerted": n}


jobs.register("hr_cert_expiry", cert_alerts, description="Alert HR about certifications nearing expiry (HR-05)",
              hour=7, minute=15)


# ---------- recruitment ----------

class RequisitionIn(BaseModel):
    company_id: str
    department: str
    position: str = Field(min_length=2)
    headcount: int = Field(1, ge=1, le=50)
    reason: str | None = None
    target_start: str | None = None


@router.get("/requisitions")
async def list_reqs(user: dict = Depends(require("hr")), status: str | None = None):
    f = scope_filter(user)
    if status and status != "all":
        f["status"] = status
    items = []
    async for r in db.requisitions.find(f).sort("created_at", -1).limit(500):
        counts = {s: 0 for s in STAGES}
        async for c in db.candidates.find({"requisition_id": r["_id"]}, {"stage": 1}):
            counts[c["stage"]] += 1
        items.append(out(r) | {"pipeline": counts})
    return {"items": items}


@router.post("/requisitions")
async def add_req(body: RequisitionIn, user: dict = Depends(require("hr", "create"))):
    ensure_company(user, body.company_id)
    doc = {"_id": new_id("req"), "number": await seq.next_number("REQ", body.company_id), **body.model_dump(),
           "status": "open", "hired": 0, "requested_by": {"id": user["_id"], "name": user.get("name")},
           "created_at": now(), "updated_at": now()}
    await db.requisitions.insert_one(doc)
    await audit.log(user, "requisition.created", "requisition", doc["_id"], after=doc, company_id=body.company_id)
    return out(doc)


class ReqStatusIn(BaseModel):
    status: str = Field(pattern="^(open|on_hold|filled|closed)$")


@router.post("/requisitions/{rid}/status")
async def req_status(rid: str, body: ReqStatusIn, user: dict = Depends(require("hr", "edit"))):
    r = await db.requisitions.find_one({"_id": rid, **scope_filter(user)})
    if not r:
        raise HTTPException(404, "Requisition not found")
    await db.requisitions.update_one({"_id": rid}, {"$set": {"status": body.status, "updated_at": now()}})
    await audit.log(user, "requisition.status", "requisition", rid, before={"status": r["status"]},
                    after={"status": body.status}, company_id=r["company_id"])
    return {"ok": True}


class CandidateIn(BaseModel):
    requisition_id: str
    name: str = Field(min_length=2)
    email: str | None = None
    phone: str | None = None
    source: str | None = None
    note: str | None = None


@router.get("/candidates")
async def list_candidates(user: dict = Depends(require("hr")), requisition_id: str | None = None):
    f = scope_filter(user)
    if requisition_id:
        f["requisition_id"] = requisition_id
    return {"items": [out(c) async for c in db.candidates.find(f).sort("created_at", -1).limit(1000)]}


@router.post("/candidates")
async def add_candidate(body: CandidateIn, user: dict = Depends(require("hr", "create"))):
    r = await db.requisitions.find_one({"_id": body.requisition_id, **scope_filter(user)})
    if not r:
        raise HTTPException(404, "Requisition not found")
    if r["status"] != "open":
        raise HTTPException(409, f"The requisition is {r['status'].replace('_', ' ')}")
    doc = {"_id": new_id("cnd"), **body.model_dump(exclude={"note"}), "company_id": r["company_id"],
           "position": r["position"], "department": r["department"], "stage": "applied",
           "history": [{"stage": "applied", "at": now(), "by": user.get("name"), "note": body.note}],
           "created_at": now(), "updated_at": now()}
    await db.candidates.insert_one(doc)
    await audit.log(user, "candidate.added", "candidate", doc["_id"], after=doc, company_id=r["company_id"])
    return out(doc)


class StageIn(BaseModel):
    stage: str
    note: str | None = None


@router.post("/candidates/{cid}/stage")
async def move_candidate(cid: str, body: StageIn, user: dict = Depends(require("hr", "edit"))):
    c = await db.candidates.find_one({"_id": cid, **scope_filter(user)})
    if not c:
        raise HTTPException(404, "Candidate not found")
    if body.stage not in STAGES or body.stage == "hired":
        raise HTTPException(400, "Stage must be applied, screening, interview, offer or rejected (use hire to hire)")
    if c["stage"] in ("hired", "rejected"):
        raise HTTPException(409, f"The candidate is already {c['stage']}")
    await db.candidates.update_one({"_id": cid}, {"$set": {"stage": body.stage, "updated_at": now()},
                                                  "$push": {"history": {"stage": body.stage, "at": now(),
                                                                        "by": user.get("name"), "note": body.note}}})
    await audit.log(user, "candidate.stage", "candidate", cid, before={"stage": c["stage"]}, after={"stage": body.stage},
                    reason=body.note, company_id=c["company_id"])
    return out(await db.candidates.find_one({"_id": cid}))


class HireIn(BaseModel):
    hire_date: str
    base_minor: int = Field(ge=0, le=10 ** 13)
    manager_id: str | None = None
    employment_type: str = "probationary"


async def make_onboarding(emp: dict, start: date, user: dict | None) -> dict:
    tmpl = await get("onboarding_template", DEFAULT_ONBOARDING)
    doc = {"_id": new_id("onb"), "employee_id": emp["_id"], "employee": emp_ref(emp), "company_id": emp["company_id"],
           "start": start.isoformat(), "status": "open",
           "items": [{"key": t["key"], "task": t["task"], "owner": t.get("owner"),
                      "due_on": (start + timedelta(days=int(t.get("due_days") or 0))).isoformat(), "done": False,
                      "done_by": None, "done_at": None} for t in tmpl],
           "created_at": now()}
    await db.onboarding.insert_one(doc)
    await notify(title=f"Onboarding started: {emp['name']}", body=f"{len(doc['items'])} tasks from {start.isoformat()}",
                 roles=["hr_officer"], link="/hr/recruitment", entity="onboarding", entity_id=doc["_id"])
    return doc


@router.post("/candidates/{cid}/hire")
async def hire(cid: str, body: HireIn, user: dict = Depends(require("hr", "create"))):
    from app.modules.hr.employees import create_employee
    c = await db.candidates.find_one({"_id": cid, **scope_filter(user)})
    if not c:
        raise HTTPException(404, "Candidate not found")
    if c["stage"] != "offer":
        raise HTTPException(409, "Only a candidate at the offer stage can be hired")
    start = parse_day(body.hire_date, "hire_date")
    emp = await create_employee({"name": c["name"], "email": c.get("email"), "company_id": c["company_id"],
                                 "department": c["department"], "position": c["position"], "manager_id": body.manager_id,
                                 "hire_date": start.isoformat(), "employment_type": body.employment_type,
                                 "status": "active", "phone": c.get("phone"),
                                 "pay": {"basis": "monthly", "base_minor": body.base_minor, "allowances": []},
                                 "candidate_id": cid}, user)
    onb = await make_onboarding(emp, start, user)
    await db.candidates.update_one({"_id": cid}, {"$set": {"stage": "hired", "employee_id": emp["_id"], "updated_at": now()},
                                                  "$push": {"history": {"stage": "hired", "at": now(),
                                                                        "by": user.get("name")}}})
    r = await db.requisitions.find_one_and_update({"_id": c["requisition_id"]}, {"$inc": {"hired": 1}},
                                                  return_document=True)
    if r and r["hired"] >= r["headcount"]:
        await db.requisitions.update_one({"_id": r["_id"]}, {"$set": {"status": "filled"}})
    await audit.log(user, "candidate.hired", "candidate", cid, after={"employee_id": emp["_id"], "onboarding": onb["_id"]},
                    company_id=c["company_id"])
    return {"employee_id": emp["_id"], "onboarding_id": onb["_id"]}


@router.get("/onboarding")
async def list_onboarding(user: dict = Depends(require("hr")), status: str | None = "open"):
    f = scope_filter(user)
    if status and status != "all":
        f["status"] = status
    return {"items": [out(o) async for o in db.onboarding.find(f).sort("start", -1).limit(200)]}


class TickIn(BaseModel):
    done: bool


@router.post("/onboarding/{oid}/items/{key}")
async def tick(oid: str, key: str, body: TickIn, user: dict = Depends(require("hr", "edit"))):
    o = await db.onboarding.find_one({"_id": oid, **scope_filter(user)})
    if not o:
        raise HTTPException(404, "Checklist not found")
    if key not in [i["key"] for i in o["items"]]:
        raise HTTPException(404, "Task not found")
    for i in o["items"]:
        if i["key"] == key:
            i.update(done=body.done, done_by=user.get("name") if body.done else None, done_at=now() if body.done else None)
    status = "done" if all(i["done"] for i in o["items"]) else "open"
    await db.onboarding.update_one({"_id": oid}, {"$set": {"items": o["items"], "status": status}})
    await audit.log(user, "onboarding.tick", "onboarding", oid, after={"key": key, "done": body.done},
                    company_id=o["company_id"])
    return out(await db.onboarding.find_one({"_id": oid}))
