"""Sales pipeline (SAL-03): opportunities, customer RFQs, quotations and POs in one place."""

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from app.core import audit, seq
from app.core.dates import local_today
from app.core.db import db
from app.core.export import Dataset, register
from app.core.ids import new_id, now
from app.core.rbac import require, scope_filter
from app.modules.activity import service as activity
from app.modules.common import actor, ensure_company, get_scoped, out, search

STAGES = [("lead", "Lead"), ("rfq", "RFQ received"), ("quoted", "Quoted"), ("won", "PO received"), ("lost", "Lost")]
STAGE_KEYS = [s for s, _ in STAGES]

register(Dataset("opportunities", "Sales pipeline", "opportunities", "sales",
                 [("number", "No."), ("title", "Title"), ("customer_name", "Customer"), ("stage", "Stage"),
                  ("value_minor", "Value", "money"), ("currency", "Currency"), ("owner.name", "Owner"),
                  ("expected_close", "Expected close"), ("created_at", "Created", "date")],
                 scoped=True, sort=[("created_at", -1)]))

router = APIRouter(prefix="/opportunities", tags=["sales"])


class RfqItem(BaseModel):
    sku: str
    qty: int = Field(..., gt=0, le=1_000_000)
    note: str | None = None


class RfqIn(BaseModel):
    reference: str | None = None
    received_at: date | None = None
    items: list[RfqItem] = []
    notes: str | None = None


class OppIn(BaseModel):
    customer_code: str
    title: str = Field(..., min_length=3)
    value_minor: int = Field(0, ge=0, le=10 ** 13)
    currency: str = Field("PHP", pattern="^(PHP|USD|THB|SGD)$")
    expected_close: date | None = None
    rfq: RfqIn | None = None
    source: str | None = None


class OppPatch(BaseModel):
    title: str | None = None
    stage: str | None = None
    value_minor: int | None = Field(None, ge=0, le=10 ** 13)
    expected_close: date | None = None
    lost_reason: str | None = None
    rfq: RfqIn | None = None


def _rfq(r: RfqIn | None) -> dict | None:
    if not r:
        return None
    d = r.model_dump()
    d["received_at"] = (r.received_at or local_today()).isoformat()
    return d


async def set_stage(opp_id: str | None, stage: str, by: dict | None, **extra):
    if not opp_id:
        return
    opp = await db.opportunities.find_one({"_id": opp_id})
    if not opp or (opp["stage"] in ("won", "lost") and stage not in ("won", "lost")):
        return
    if STAGE_KEYS.index(stage) < STAGE_KEYS.index(opp["stage"]) and stage != "lost":
        return
    await db.opportunities.update_one({"_id": opp_id}, {"$set": {"stage": stage, "stage_changed_at": now(), **extra}})
    await audit.log(by, "opportunity.stage", "opportunity", opp_id, before={"stage": opp["stage"]}, after={"stage": stage},
                    company_id=opp.get("company_id"))


@router.get("")
async def list_opps(user: dict = Depends(require("sales")), q: str | None = None, stage: str | None = None,
                    customer_code: str | None = None, limit: int = Query(500, le=2000)):
    f = {**scope_filter(user), **search(q, "title", "customer_name", "number")}
    if stage:
        f["stage"] = stage
    if customer_code:
        f["customer_code"] = customer_code
    items = [out(d) async for d in db.opportunities.find(f).sort("created_at", -1).limit(limit)]
    return {"items": items, "total": len(items)}


@router.get("/board")
async def board(user: dict = Depends(require("sales")), mine: bool = False):
    f = {**scope_filter(user), **({"owner.id": user["_id"]} if mine else {})}
    cols = {k: {"key": k, "label": label, "items": [], "count": 0, "value_by_currency": {}} for k, label in STAGES}
    async for d in db.opportunities.find(f).sort("updated_at", -1):
        c = cols.get(d["stage"])
        if not c:
            continue
        c["count"] += 1
        c["value_by_currency"][d["currency"]] = c["value_by_currency"].get(d["currency"], 0) + (d.get("value_minor") or 0)
        if len(c["items"]) < 100:
            c["items"].append(out(d))
    return {"columns": list(cols.values())}


@router.post("")
async def create(body: OppIn, user: dict = Depends(require("sales", "create"))):
    cust = await db.customers.find_one({"code": body.customer_code, **scope_filter(user)})
    if not cust:
        raise HTTPException(404, "Customer not found")
    ensure_company(user, cust["company_id"])
    return out(await new_opportunity(user, cust, title=body.title, value_minor=body.value_minor, currency=body.currency,
                                     expected_close=body.expected_close.isoformat() if body.expected_close else None,
                                     rfq=_rfq(body.rfq), source=body.source))


async def new_opportunity(user: dict, cust: dict, *, title: str, value_minor: int = 0, currency: str = "PHP",
                          expected_close: str | None = None, rfq: dict | None = None, source: str | None = None,
                          owner: dict | None = None, extra: dict | None = None) -> dict:
    """Insert an opportunity (shared by the pipeline form and visit minutes, SAL-09)."""
    t = now()
    doc = {"_id": new_id("opp"), "number": await seq.next_number("OPP", cust["company_id"]), "title": title,
           "customer_code": cust["code"], "customer_name": cust["name"], "company_id": cust["company_id"],
           "stage": "rfq" if rfq else "lead", "value_minor": value_minor, "currency": currency,
           "expected_close": expected_close, "rfq": rfq, "source": source, "owner": owner or actor(user),
           "quotation_ids": [], "sales_order_id": None, "created_at": t, "updated_at": t, "stage_changed_at": t,
           **(extra or {})}
    await db.opportunities.insert_one(doc)
    await audit.log(user, "opportunity.created", "opportunity", doc["_id"], after=doc, company_id=doc["company_id"])
    return doc


@router.get("/{oid}")
async def get_one(oid: str, user: dict = Depends(require("sales"))):
    d = await get_scoped("opportunities", oid, user, "Opportunity")
    quotes = [out(q) async for q in db.quotations.find({"opportunity_id": oid}).sort("created_at", -1)]
    order = await db.sales_orders.find_one({"opportunity_id": oid})
    return {**out(d), "quotations": quotes, "sales_order": out(order)}


@router.patch("/{oid}")
async def update(oid: str, body: OppPatch, user: dict = Depends(require("sales", "edit"))):
    d = await get_scoped("opportunities", oid, user, "Opportunity")
    changes = body.model_dump(exclude_none=True, exclude={"rfq"})
    if body.rfq:
        changes["rfq"] = _rfq(body.rfq)
        if d["stage"] == "lead":
            changes.setdefault("stage", "rfq")
    if "stage" in changes:
        if changes["stage"] not in STAGE_KEYS:
            raise HTTPException(400, f"stage must be one of {STAGE_KEYS}")
        if d["stage"] == "won" and changes["stage"] != "won":
            raise HTTPException(409, "This deal already has the customer's PO; its stage can't change")
        if changes["stage"] == "lost" and not (body.lost_reason or d.get("lost_reason")):
            raise HTTPException(400, "Give a reason when marking an opportunity lost")
        if changes["stage"] == "won" and not d.get("sales_order_id"):
            raise HTTPException(400, "An opportunity is won when the customer's PO is recorded on its quotation")
        changes["stage_changed_at"] = now()
    if "expected_close" in changes:
        changes["expected_close"] = changes["expected_close"].isoformat()
    changes["updated_at"] = now()
    await db.opportunities.update_one({"_id": oid}, {"$set": changes})
    after = await db.opportunities.find_one({"_id": oid})
    await audit.log(user, "opportunity.updated", "opportunity", oid, before=d, after=after, company_id=d["company_id"])
    if changes.get("stage") == "lost" and d["stage"] != "lost":
        from app.modules.sales.quotations import lose_open_for_deal  # late import: quotations imports pipeline
        await lose_open_for_deal(oid, after.get("lost_reason") or "Deal lost", user)
    if changes.get("stage") and changes["stage"] != d["stage"]:
        labels = dict(STAGES)
        await activity.post("opp_stage", user=user, module="sales", company_id=d["company_id"],
                            title=f"{d['title']}: {labels[d['stage']]} to {labels[changes['stage']]}",
                            body=after.get("lost_reason") if changes["stage"] == "lost" else None,
                            customer={"code": d.get("customer_code"), "name": d.get("customer_name")},
                            refs=[{"type": "opportunity", "id": oid, "label": d.get("number") or d["title"],
                                   "link": f"/intel/deals?opp={oid}"}],
                            tags=[activity.activity_tag("lost_order" if changes["stage"] == "lost" else
                                                        "Proposal_Sent" if changes["stage"] == "quoted" else
                                                        f"Stage_{changes['stage']}")])
    return out(after)
