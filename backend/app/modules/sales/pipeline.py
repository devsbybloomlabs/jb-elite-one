"""Sales pipeline (SAL-03): opportunities, customer RFQs, quotations and POs in one place."""

from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field

from app.core import audit, seq
from app.core.dates import TZ, local_today
from app.core.db import db
from app.core.export import Dataset, register, to_csv, to_xlsx
from app.core.ids import new_id, now
from app.core.rbac import require, scope_filter
from app.modules.activity import service as activity
from app.modules.common import actor, ensure_company, get_scoped, out, pct, search
from app.rules import get

STAGES = [("lead", "Lead"), ("rfq", "RFQ received"), ("quoted", "Quoted"), ("won", "PO received"), ("lost", "Lost")]
STAGE_KEYS = [s for s, _ in STAGES]
# P21: one definition of an open deal (still being worked); every count of "open deals" reads this
CLOSED_STAGES = ("won", "lost")
OPEN_STAGES = tuple(k for k in STAGE_KEYS if k not in CLOSED_STAGES)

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


class OppNote(BaseModel):
    text: str = Field(..., min_length=1, max_length=2000)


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
                    customer_code: str | None = None, mine: bool = False, open: bool | None = None,
                    limit: int = Query(500, le=2000)):
    f = {**scope_filter(user), **search(q, "title", "customer_name", "number")}
    if stage:
        f["stage"] = {"$in": stage.split(",")}
    elif open is not None:
        f["stage"] = {"$in" if open else "$nin": list(OPEN_STAGES)}
    if mine:
        f["owner.id"] = user["_id"]
    if customer_code:
        f["customer_code"] = customer_code
    items = [out(d) async for d in db.opportunities.find(f).sort("created_at", -1).limit(limit)]
    return {"items": items, "total": len(items)}


async def _labels() -> dict:
    """Stage names as staff know them (P11: configurable per the client's Squadzip setup; keys never change)."""
    return {**dict(STAGES), **(await get("pipeline_stage_labels", {}) or {})}


async def _stale_days() -> int:
    return int((await get("activity_feed", {}) or {}).get("stale_deal_days") or 14)


def _aware(d):
    return d if d is None or d.tzinfo else d.replace(tzinfo=timezone.utc)


@router.get("/board")
async def board(user: dict = Depends(require("sales")), mine: bool = False):
    f = {**scope_filter(user), **({"owner.id": user["_id"]} if mine else {})}
    labels = await _labels()
    stale_before = now() - timedelta(days=await _stale_days())
    cols = {k: {"key": k, "label": labels[k], "items": [], "count": 0, "stale": 0, "value_by_currency": {}} for k, _ in STAGES}
    async for d in db.opportunities.find(f).sort("updated_at", -1):
        c = cols.get(d["stage"])
        if not c:
            continue
        c["count"] += 1
        c["value_by_currency"][d["currency"]] = c["value_by_currency"].get(d["currency"], 0) + (d.get("value_minor") or 0)
        stale = d["stage"] in OPEN_STAGES and (_aware(d.get("updated_at")) or stale_before) < stale_before
        c["stale"] += stale
        if len(c["items"]) < 100:
            c["items"].append({**out(d), "stale": stale})
    return {"columns": list(cols.values()), "stale_days": await _stale_days()}


def _reached(d: dict) -> int:
    """How far down lead > rfq > quoted > won a deal got. A lost deal counts the furthest step its records show."""
    order = {"lead": 0, "rfq": 1, "quoted": 2, "won": 3}
    if d["stage"] in order:
        return order[d["stage"]]
    return 2 if d.get("quotation_ids") else 1 if d.get("rfq") else 0


def _range_filter(user: dict, start: date | None, end: date | None, mine: bool, owner: str | None) -> tuple[dict, date, date]:
    """Deals created between start and end (local days, default the last 90) and, optionally, one owner's."""
    end = end or local_today()
    start = start or (end - timedelta(days=90))
    if start > end:
        raise HTTPException(422, "The start date is after the end date")
    f = {**scope_filter(user), "created_at": {"$gte": datetime.combine(start, datetime.min.time(), TZ),
                                              "$lt": datetime.combine(end + timedelta(days=1), datetime.min.time(), TZ)}}
    if owner:
        f["owner.id"] = owner
    elif mine:
        f["owner.id"] = user["_id"]
    return f, start, end


EXPORT_COLUMNS = [("number", "No."), ("title", "Title"), ("customer_name", "Customer"), ("stage", "Stage"),
                  ("value_minor", "Value", "money"), ("currency", "Currency"), ("owner", "Owner"),
                  ("expected_close", "Expected close"), ("created", "Created")]


@router.get("/export")
async def export_pipeline(user: dict = Depends(require("sales", "export")), mine: bool = False,
                          start: date | None = None, end: date | None = None, owner: str | None = None,
                          format: str = Query("xlsx", pattern="^(csv|xlsx)$")):
    """SALES-22: the pipeline as the summary shows it (same range and My deals), with stage names and local days."""
    f, start, end = _range_filter(user, start, end, mine, owner)
    labels = await _labels()
    rows = []
    async for d in db.opportunities.find(f).sort("created_at", -1).limit(20000):
        created = _aware(d.get("created_at"))
        close = d.get("expected_close")
        if isinstance(close, str):
            try:
                close = date.fromisoformat(close[:10])
            except ValueError:
                pass
        rows.append({"number": d.get("number"), "title": d.get("title"), "customer_name": d.get("customer_name"),
                     "stage": labels.get(d.get("stage"), d.get("stage")), "value_minor": d.get("value_minor") or 0,
                     "currency": d.get("currency"), "owner": (d.get("owner") or {}).get("name"),
                     "expected_close": close, "created": created.astimezone(TZ).date() if created else None})
    await audit.log(user, "data.exported", "export", "opportunities",
                    meta={"format": format, "rows": len(rows), "mine": mine, "start": start.isoformat(), "end": end.isoformat()})
    fname = f"jbelite-pipeline-{start.isoformat()}-to-{end.isoformat()}.{format}"
    if format == "csv":
        body, mime = to_csv(rows, EXPORT_COLUMNS), "text/csv; charset=utf-8"
    else:
        body, mime = to_xlsx(rows, EXPORT_COLUMNS, "Sales pipeline"), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    return Response(body, media_type=mime, headers={"Content-Disposition": f'attachment; filename="{fname}"'})


@router.get("/summary")
async def summary(user: dict = Depends(require("sales")), mine: bool = False, start: date | None = None,
                  end: date | None = None, owner: str | None = None):
    """Won / Lost / Active and the pass-through rate per stage for deals created in the range (Squadzip pipeline)."""
    f, start, end = _range_filter(user, start, end, mine, owner)
    labels = await _labels()
    stale_before = now() - timedelta(days=await _stale_days())
    reached = [0, 0, 0, 0]
    won = lost = active = stale = 0
    async for d in db.opportunities.find(f, {"stage": 1, "rfq": 1, "quotation_ids": 1, "updated_at": 1}):
        r = _reached(d)
        for i in range(r + 1):
            reached[i] += 1
        if d["stage"] == "won":
            won += 1
        elif d["stage"] == "lost":
            lost += 1
        else:
            active += 1
            stale += (_aware(d.get("updated_at")) or stale_before) < stale_before
    total = reached[0]
    keys = ["lead", "rfq", "quoted", "won"]
    steps = [{"key": k, "label": labels[k], "reached": reached[i],
              "rate": pct(reached[i], reached[i - 1]) if i else None} for i, k in enumerate(keys)]
    return {"start": start.isoformat(), "end": end.isoformat(), "total": total, "won": won, "lost": lost,
            "active": active, "stale": stale, "stale_days": await _stale_days(), "pass_through": pct(won, total),
            "steps": steps}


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


@router.post("/{oid}/notes")
async def add_note(oid: str, body: OppNote, user: dict = Depends(require("sales", "edit"))):
    """SALES-6: a one-line note on a deal. It lands in the feed with a ref to the deal (the deal sheet's Activity list)."""
    d = await get_scoped("opportunities", oid, user, "Opportunity")
    text = body.text.strip()
    if not text:
        raise HTTPException(422, "Write a note first")
    post = await activity.post("story", user=user, module="sales", company_id=d["company_id"], body=text,
                               title=f"Note on {d['title']}",
                               customer={"code": d.get("customer_code"), "name": d.get("customer_name")},
                               refs=[{"type": "opportunity", "id": oid, "label": d.get("number") or d["title"],
                                      "link": f"/intel/deals?opp={oid}"}])
    if not post:
        raise HTTPException(500, "The note could not be saved")
    await db.opportunities.update_one({"_id": oid}, {"$set": {"updated_at": now()}})
    await audit.log(user, "opportunity.note", "opportunity", oid, company_id=d["company_id"])
    return {"ok": True, "post": {"id": post["_id"], "title": post["title"], "body": text, "at": post["at"],
                                 "actor": post["actor"]}}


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
                                                        f"Stage_{changes['stage']}", auto=True)])
    return out(after)
