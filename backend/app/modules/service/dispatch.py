"""SVC-03 engineer dispatch: rank the engineers who cover a ticket's company by skill, distance and workload.

Skill comes from the machine model (PLACEHOLDER map until the client's skill matrix arrives) or keywords in the
ticket text; levels come from HR skills (`employee_skills` via `employees.user_id`), valid certifications are
listed, and engineers on approved leave or marked absent today are unavailable. Weights and limits come from the
`dispatch_policy` rule. Engineers lack the hr permission, so the HR collections are read directly here."""

import re

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.core import audit
from app.core.db import db
from app.core.ids import now
from app.core.notifications import notify
from app.core.rbac import require
from app.modules.common import actor
from app.modules.field.common import distance_m
from app.core.dates import local_today
from app.modules.service import common
from app.modules.service.rules import DEFAULT_DISPATCH
from app.rules import get

router = APIRouter()

# PLACEHOLDER: machine model -> skill an engineer needs (skill names as seeded in seed/p5_hr.py)
MODEL_SKILLS = {"TH-9100": "Test handler calibration", "TH-5800": "Thermal chuck repair", "TH-3200": "Kit changeover"}
KEYWORD_SKILLS = [
    (r"vision|camera|align", "Vision alignment"),
    (r"\bplc\b|controller|communication|software|interface", "PLC troubleshooting"),
    (r"thermal|chuck|temperature|tri-temp|heater|chiller|soak", "Thermal chuck repair"),
    (r"\bkit\b|changeover|conversion|change kit", "Kit changeover"),
    # OPS-12: handler mechanics (pick-and-place, vacuum, jams) are handler calibration work whatever the model
    (r"vacuum|suction|pick[- ]?up|nozzle|plunger|\bjam|pneumatic|gripper|index(er|ing)",
     "Test handler calibration"),
]
DEFAULT_SKILL = "Test handler calibration"
MAX_LEVEL = 5


def required_skill(model: str | None, text: str = "") -> str:
    low = (text or "").lower()
    for rx, skill in KEYWORD_SKILLS:
        if re.search(rx, low):
            return skill
    for key, skill in MODEL_SKILLS.items():
        if key in (model or ""):
            return skill
    return DEFAULT_SKILL


async def open_jobs(uid: str) -> int:
    """One person's open jobs: open tickets assigned to them plus open work orders that have no ticket (a ticket's own
    work orders are the same job). Dispatch ranks on it; the department workload (P21 /today/team/workload) counts it."""
    open_tickets = await db.tickets.count_documents({"assigned_to.id": uid, "status": {"$in": list(common.OPEN_STATUSES)},
                                                  "source": {"$ne": "history"}})
    other_wos = await db.work_orders.count_documents({"engineer.id": uid, "status": {"$in": list(common.WO_OPEN)},
                                                      "ticket_id": None})
    return open_tickets + other_wos


async def engineer_state(u: dict, today: str | None = None) -> dict:
    """Skills, certifications, leave/attendance today, open jobs and last known position of one engineer."""
    day = today or local_today().isoformat()
    emp = await db.employees.find_one({"user_id": u["_id"]}, {"_id": 1, "company_id": 1})
    skills = {}
    if emp:
        async for s in db.employee_skills.find({"employee_id": emp["_id"]}, {"skill": 1, "level": 1}):
            skills[s["skill"]] = max(skills.get(s["skill"], 0), s.get("level") or 0)
    cq = {"$or": [{"user_id": u["_id"]}] + ([{"employee_id": emp["_id"]}] if emp else []),
          "$and": [{"$or": [{"expires_on": None}, {"expires_on": {"$gte": day}}]}]}
    certs = sorted({c["name"] async for c in db.certifications.find(cq, {"name": 1})})
    lq = {"status": "approved", "start": {"$lte": day}, "end": {"$gte": day},
          "$or": [{"user_id": u["_id"]}] + ([{"employee_id": emp["_id"]}] if emp else [])}
    on_leave = bool(await db.leave_requests.find_one(lq, {"_id": 1}))
    absent = bool(await db.attendance.find_one({"user_id": u["_id"], "date": day, "status": "absent"}, {"_id": 1}))
    on_job = bool(await db.tickets.find_one({"assigned_to.id": u["_id"], "status": "in_progress"}, {"_id": 1})) or \
        bool(await db.work_orders.find_one({"engineer.id": u["_id"], "status": {"$in": ["en_route", "on_site"]}}, {"_id": 1}))
    pos = await db.engineer_positions.find_one({"user_id": u["_id"]}, sort=[("at", -1)])
    status = "on_leave" if on_leave else "absent" if absent else "on_job" if on_job else "available"
    return {"user_id": u["_id"], "name": u.get("name"), "company_id": (u.get("company_ids") or [None])[0],
            "company_ids": u.get("company_ids") or [], "skills": skills, "certifications": certs,
            "on_leave": on_leave, "absent": absent, "open_jobs": await open_jobs(u["_id"]), "status": status,
            "position": {"lat": pos["lat"], "lng": pos["lng"], "at": pos["at"]} if pos else None}


async def rank(*, company_id: str, skill: str, lat: float | None = None, lng: float | None = None) -> list[dict]:
    """Candidates best first: available engineers before unavailable ones, then by weighted score."""
    policy = await get("dispatch_policy", DEFAULT_DISPATCH) or DEFAULT_DISPATCH
    w = policy.get("weights") or DEFAULT_DISPATCH["weights"]
    total_w = sum(w.values()) or 1
    max_jobs = policy.get("max_open_jobs", 5)
    max_km = policy.get("max_distance_km", 300)
    out = []
    for u in await common.engineers(company_id):
        st = await engineer_state(u)
        level = st["skills"].get(skill, 0)
        skill_score = min(level, MAX_LEVEL) / MAX_LEVEL
        dist_km = None
        if st["position"] and lat is not None and lng is not None:
            dist_km = round(distance_m(st["position"]["lat"], st["position"]["lng"], lat, lng) / 1000, 1)
        dist_score = 0.5 if dist_km is None else max(0.0, 1 - dist_km / max_km)
        load_score = max(0.0, 1 - st["open_jobs"] / max_jobs)
        score = round((w["skill"] * skill_score + w["distance"] * dist_score + w["load"] * load_score) / total_w, 3)
        reasons = [f"{skill} level {level}/{MAX_LEVEL}" if level else f"No recorded {skill} skill"]
        reasons.append(f"{dist_km} km from the site" if dist_km is not None else "Location unknown")
        reasons.append(f"{st['open_jobs']} open job(s)")
        if st["certifications"]:
            reasons.append("Certified: " + ", ".join(st["certifications"]))
        # OPS-13: only leave or absence makes an engineer unavailable. A full queue (the rule's max_open_jobs) is a
        # warning that ranks them below engineers with room, not a block that forces an override on every ticket.
        available = not st["on_leave"] and not st["absent"]
        at_limit = st["open_jobs"] >= max_jobs
        if st["on_leave"]:
            reasons.append("On approved leave today")
        elif st["absent"]:
            reasons.append("Marked absent today")
        elif at_limit:
            reasons.append(f"Busy: {st['open_jobs']} open jobs, the guide is {max_jobs}")
        if dist_km is not None and dist_km > max_km:
            reasons.append(f"Beyond {max_km} km")
        out.append({"user_id": st["user_id"], "name": st["name"], "company_id": company_id, "score": score,
                    "skill": skill, "skill_level": level, "certifications": st["certifications"],
                    "distance_km": dist_km, "open_jobs": st["open_jobs"], "available": available, "at_limit": at_limit,
                    "on_leave": st["on_leave"], "status": st["status"], "reasons": reasons})
    out.sort(key=lambda c: (not c["available"], c["at_limit"], -c["score"],
                            c["distance_km"] if c["distance_km"] is not None else 1e9,
                            c["name"] or ""))
    return out


async def for_ticket(t: dict) -> dict:
    model = (t.get("machine") or {}).get("model")
    if not model and t.get("serial_no"):
        eq = await db.installed_equipment.find_one({"serial_no": t["serial_no"]}, {"model": 1})
        model = (eq or {}).get("model")
    skill = required_skill(model, f"{t.get('subject', '')} {t.get('description', '')}")
    cust = await db.customers.find_one({"code": t.get("customer_code")}, {"lat": 1, "lng": 1}) or {}
    cands = await rank(company_id=t["company_id"], skill=skill, lat=cust.get("lat"), lng=cust.get("lng"))
    # SVC-08: say when engineers of other companies were left out of the list
    everyone = await db.users.count_documents({"role_ids": "service_engineer", "active": True, "kind": {"$ne": "customer"}})
    return {"required_skill": skill, "model": model, "candidates": cands, "hidden_other_company": max(0, everyone - len(cands))}


async def top_candidate(t: dict) -> dict | None:
    """Best available engineer for a ticket (used by PM work orders too)."""
    return next((c for c in (await for_ticket(t))["candidates"] if c["available"]), None)


@router.get("/tickets/{tid}/dispatch")
async def dispatch(tid: str, user: dict = Depends(require("service", "approve"))):
    return await for_ticket(await common.get_ticket(tid, user))


ASSIGNABLE = ("open", "triaged", "assigned", "on_hold")
MIN_REASON = 5  # characters an override reason needs


class AssignIn(BaseModel):
    engineer_id: str
    override_reason: str | None = Field(None, max_length=500)


@router.post("/tickets/{tid}/assign")
async def assign(tid: str, body: AssignIn, user: dict = Depends(require("service", "approve"))):
    """SVC-03/04: assign an engineer. Picking anyone but the top available candidate needs a reason (audited).
    One conditional update on the status and the current assignee, so two managers assigning at once cannot both
    win."""
    from app.modules.service import ai, tickets
    if not common.is_manager(user):
        raise HTTPException(403, "Only a service manager can assign tickets")
    t = await common.get_ticket(tid, user)
    if t["status"] not in ASSIGNABLE:
        raise HTTPException(409, f"A {t['status'].replace('_', ' ')} ticket cannot be assigned")
    prev = (t.get("assigned_to") or {}).get("id")
    if prev == body.engineer_id:
        raise HTTPException(400, "That engineer is already assigned")
    ranking = await for_ticket(t)
    cand = next((c for c in ranking["candidates"] if c["user_id"] == body.engineer_id), None)
    if not cand:
        raise HTTPException(400, "That engineer does not cover this ticket's company")
    top = next((c for c in ranking["candidates"] if c["available"]), None)
    reason = (body.override_reason or "").strip()
    override = not top or top["user_id"] != body.engineer_id
    if override and len(reason) < MIN_REASON:
        if not top:
            msg = "Nobody is available right now; give a reason to assign this engineer anyway"
        else:
            msg = f"{top['name']} is the recommended engineer; give a reason to assign someone else"
        raise HTTPException(400, msg + (f" (at least {MIN_REASON} characters)." if reason else "."))
    n = now()
    eng = {"id": cand["user_id"], "name": cand["name"]}
    st = {"assigned_to": eng, "assigned_at": n, "updated_at": n,
          "dispatch": {"by": actor(user), "at": n, "score": cand["score"], "skill": ranking["required_skill"],
                       "top_candidate": top and {"id": top["user_id"], "name": top["name"], "score": top["score"]},
                       "override_reason": reason if override else None}}
    if t["status"] in ("open", "triaged", "on_hold"):
        st["status"] = "assigned"
    res = await db.tickets.update_one(
        {"_id": tid, "status": t["status"], "assigned_to.id": prev},
        {"$set": st, "$push": {"events": ai.event(user, "assigned", engineer=eng, previous=prev,
                                                  override_reason=reason if override else None)}})
    if not res.modified_count:
        raise HTTPException(409, "The ticket was assigned or changed meanwhile; reload and try again")
    await db.tickets.update_one({"_id": tid, "first_response_at": None}, {"$set": {"first_response_at": n}})
    await audit.log(user, "ticket.assigned", "ticket", tid, before={"assigned_to": t.get("assigned_to")},
                    after={"assigned_to": eng}, company_id=t["company_id"])
    if override:
        await audit.log(user, "ticket.dispatch_override", "ticket", tid, reason=reason,
                        before={"recommended": top and {"id": top["user_id"], "name": top["name"]}},
                        after={"assigned_to": eng}, company_id=t["company_id"])
    urgent = t.get("priority") in ("high", "critical")
    await notify(title=f"{'Urgent: ' if urgent else ''}ticket {t.get('number')} assigned to you",
                 body=f"{t.get('customer_name')}: {t.get('subject', '')}"[:300], tier="urgent" if urgent else "standard",
                 user_ids=[eng["id"]], link=f"/service/tickets/{tid}", entity="ticket", entity_id=tid)
    if prev:
        await notify(title=f"Ticket {t.get('number')} reassigned", body=f"Now with {eng['name']}", user_ids=[prev],
                     link=f"/service/tickets/{tid}", entity="ticket", entity_id=tid)
    return await tickets.detail(await db.tickets.find_one({"_id": tid}))
