from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from app.core import approvals, jobs
from app.core.db import db
from app.core.ids import new_id
from app.core.rbac import scope_filter
from app.modules.auth.deps import current_user
from app.rules.authority import chain

jobs.register("approval_sweep", approvals.sweep, description="Approval reminders and escalation", minute="*/30")

router = APIRouter(prefix="/approvals", tags=["approvals"])


def _out(d: dict) -> dict:
    return {**d, "id": d.pop("_id")}


class PreviewIn(BaseModel):
    doc_type: str
    amount_minor: int | None = Field(None, ge=0, le=10 ** 15)
    currency: str = "PHP"
    pct: float | None = None
    department: str | None = None


@router.post("/preview")
async def preview(body: PreviewIn, user: dict = Depends(current_user)):
    try:
        return await chain(body.doc_type, amount_minor=body.amount_minor, currency=body.currency, pct=body.pct,
                           department=body.department or user.get("department"))
    except (ValueError, LookupError) as e:
        raise HTTPException(400, str(e))


class RequestIn(BaseModel):
    doc_type: str
    title: str
    amount_minor: int | None = Field(None, ge=0, le=10 ** 15)
    currency: str = "PHP"
    pct: float | None = None
    company_id: str | None = None
    reason: str | None = None
    doc_id: str | None = None


@router.post("")
async def create(body: RequestIn, user: dict = Depends(current_user)):
    # Documents with a decision handler (POs, payments, journals, payroll, claims...) ask for their own approval from
    # their module; binding a free-standing request to one of them would let a smaller chain approve it.
    if body.doc_id and body.doc_type in approvals.ON_DECIDED:
        label = body.doc_type.replace("_", " ")
        raise HTTPException(400, f"{'An' if label[0] in 'aeiou' else 'A'} {label} approval is requested from its own page")
    try:
        doc = await approvals.request(doc_type=body.doc_type, doc_id=body.doc_id or new_id("doc"), title=body.title,
                                      requester=user, amount_minor=body.amount_minor, currency=body.currency,
                                      pct=body.pct, company_id=body.company_id, reason=body.reason)
    except (ValueError, LookupError) as e:
        raise HTTPException(400, str(e))
    return _out(doc)


@router.get("/inbox")
async def inbox(user: dict = Depends(current_user)):
    roles = user.get("role_ids", [])
    q = {"status": "pending", **scope_filter(user)}
    items = []
    async for d in db.approvals.find(q).sort("created_at", 1):
        if d["steps"][d["current"]]["role"] in roles or "super_admin" in roles:
            if d["requester"]["id"] != user["_id"]:
                items.append(_out(d))
    return {"items": items}


@router.get("/mine")
async def mine(user: dict = Depends(current_user), limit: int = Query(50, le=500)):
    return {"items": [_out(d) async for d in db.approvals.find({"requester.id": user["_id"]}).sort("created_at", -1).limit(limit)]}


@router.get("/{aid}")
async def get_one(aid: str, user: dict = Depends(current_user)):
    d = await db.approvals.find_one({"_id": aid, **scope_filter(user)})
    if not d:
        raise HTTPException(404, "Not found")
    res = _out(d)
    roles = user.get("role_ids") or []
    step = d["steps"][d["current"]] if d["status"] == "pending" and d.get("steps") else None
    # the UI only offers Approve/Reject to whoever can decide the current step (the server still checks)
    res["can_decide"] = bool(step and (step["role"] in roles or "super_admin" in roles)
                             and d["requester"]["id"] != user["_id"])
    return res


class DecideIn(BaseModel):
    approve: bool
    comment: str | None = None


@router.post("/{aid}/decide")
async def decide(aid: str, body: DecideIn, user: dict = Depends(current_user)):
    return _out(await approvals.decide(aid, user, body.approve, body.comment))
