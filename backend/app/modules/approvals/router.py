from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from app.core import approvals, jobs, quota
from app.core.db import db
from app.core.ids import new_id
from app.core.rbac import can, in_scope, require, scope_filter
from app.core.auth import current_user
from app.rules.authority import chain
from app.modules.common import out

jobs.register("approval_sweep", approvals.sweep, description="Approval reminders and escalation", minute="*/30")

router = APIRouter(prefix="/approvals", tags=["approvals"])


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


async def _company_for(user: dict, body) -> str | None:
    """P28 (SEC4-11): a free-standing request never has company None (decide skips the scope check for those), so a
    requester who covers every company gets the default one unless they name another."""
    if body.company_id or body.doc_id:
        return body.company_id
    return None if [c for c in user.get("company_ids") or [] if c != "*"] else "JBE-PH"


@router.post("")
async def create(body: RequestIn, user: dict = Depends(current_user)):
    # Documents with a decision handler (POs, payments, journals, payroll, claims...) ask for their own approval from
    # their module; binding a free-standing request to one of them would let a smaller chain approve it.
    if not body.doc_id:
        # P28 (SEC4-11): a request with no document behind it is the social-engineering channel ("pay X, the CEO agreed"),
        # so it is capped per person, says so in the approver's notification, and is stored as free_standing at insert
        await quota.hit(user, "free_approval", 20)
    if body.company_id and not in_scope(user, {"company_id": body.company_id}):
        raise HTTPException(403, "That company is outside your access")
    if body.doc_id and body.doc_type in approvals.ON_DECIDED:
        label = body.doc_type.replace("_", " ")
        raise HTTPException(400, f"{'An' if label[0] in 'aeiou' else 'A'} {label} approval is requested from its own page")
    try:
        doc = await approvals.request(doc_type=body.doc_type, doc_id=body.doc_id or new_id("doc"), title=body.title,
                                      requester=user, amount_minor=body.amount_minor, currency=body.currency,
                                      pct=body.pct, company_id=await _company_for(user, body), reason=body.reason,
                                      free_standing=not body.doc_id)
    except (ValueError, LookupError) as e:
        raise HTTPException(400, str(e))
    return out(doc)


@router.get("/inbox")
async def inbox(user: dict = Depends(current_user)):
    return {"items": [out(d) for d in await approvals.waiting_on(user, scope_filter(user))]}


@router.get("/all")
async def everyone(user: dict = Depends(current_user)):
    """Every pending approval in the user's scope that has a step for one of their roles (all of them for the CEO and
    super admins): the wider list behind Command Deck's company-wide count (SVC-03)."""
    roles = set(user.get("role_ids", []))
    wide = bool(roles & {"ceo", "super_admin"})
    items = []
    async for d in db.approvals.find({"status": "pending", **scope_filter(user)}).sort("created_at", 1):
        if wide or roles & {s["role"] for s in d["steps"]}:
            items.append(out(d))
    return {"items": items}


@router.get("/mine")
async def mine(user: dict = Depends(current_user), limit: int = Query(50, le=500)):
    return {"items": [out(d) async for d in db.approvals.find({"requester.id": user["_id"]}).sort("created_at", -1).limit(limit)]}


@router.get("/{aid}")
async def get_one(aid: str, user: dict = Depends(current_user)):
    d = await db.approvals.find_one({"_id": aid, **scope_filter(user)})
    if not d:
        raise HTTPException(404, "Not found")
    roles = user.get("role_ids") or []
    # amounts and reasons are for the requester, the roles on its chain, and leads (CEO, super admin, approvers)
    involved = (d["requester"]["id"] == user["_id"] or bool(set(roles) & ({s["role"] for s in d.get("steps") or []} | {"ceo", "super_admin"}))
                or await can(user, "approvals", "approve"))
    if not involved:
        raise HTTPException(404, "Not found")
    res = out(d)
    # the UI only offers Approve/Reject to whoever can decide the current step (the server still checks)
    res["can_decide"] = approvals.can_decide(d, user)
    if d["doc_type"] == "discount":
        # SALES-09: show what the discount is on, so the approver need not open the quotation to judge it
        qt = await db.quotations.find_one({"_id": d["doc_id"]}, {"number": 1, "customer_name": 1, "currency": 1, "lines": 1,
                                                                  "total_minor": 1, "list_total_minor": 1, "discount_minor": 1})
        if qt:
            res["document"] = {"label": f"{qt.get('number')} for {qt.get('customer_name')}", "currency": qt.get("currency"),
                               "total_minor": qt.get("total_minor"), "list_total_minor": qt.get("list_total_minor"),
                               "discount_minor": qt.get("discount_minor"),
                               "lines": [{"sku": ln.get("sku"), "description": ln.get("description"), "qty": ln.get("qty"),
                                          "discount_pct": ln.get("discount_pct"), "line_total_minor": ln.get("line_total_minor")}
                                         for ln in (qt.get("lines") or [])]}
    if d["doc_type"] in approvals.DESCRIBE:
        res.update(await approvals.DESCRIBE[d["doc_type"]](d, user) or {})
    return res


class DecideIn(BaseModel):
    approve: bool
    comment: str | None = None


@router.post("/{aid}/decide")
async def decide(aid: str, body: DecideIn, user: dict = Depends(current_user)):
    return out(await approvals.decide(aid, user, body.approve, body.comment))
