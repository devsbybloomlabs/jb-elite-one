"""Sales pipeline (SAL-03): opportunities, customer RFQs, quotations and POs in one place."""

from datetime import date, datetime, timedelta, timezone

import re

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile
from pydantic import BaseModel, Field

from app.core import audit, files, seq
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
    # P23: the new-deal form asks for the duplicate check; "Create anyway" sends false. Other callers (visit minutes,
    # Bloom, imports) are not asked, so they never stop on a warning.
    check_duplicates: bool = False


class OppNote(BaseModel):
    text: str = Field(..., min_length=1, max_length=2000)


class OppPatch(BaseModel):
    title: str | None = None
    stage: str | None = None
    value_minor: int | None = Field(None, ge=0, le=10 ** 13)
    expected_close: date | None = None
    lost_reason: str | None = None
    rfq: RfqIn | None = None
    remarks: str | None = Field(None, max_length=2000)  # P23 SOP step 5: what happened, kept on the feed post
    next_step_at: date | None = None  # P23: the next follow-up date (the SOP's "target dates")


async def pipeline_rule() -> dict:
    from app.modules.activity.rules import DEFAULT_PIPELINE_UPDATE
    return {**DEFAULT_PIPELINE_UPDATE, **(await get("pipeline_update", {}) or {})}


_WORD = re.compile(r"[a-z0-9]+")
_STOP = {"the", "a", "an", "for", "of", "and", "to", "in", "on", "with", "deal", "opportunity", "rfq", "quote", "po"}


def _words(title: str) -> set[str]:
    return {w for w in _WORD.findall((title or "").lower()) if w not in _STOP}


def similarity(a: str, b: str) -> float:
    """How alike two deal titles are (0 to 1): shared words over the smaller set, so "Socket kit for line 2" and
    "Line 2 socket kit trial" count as alike."""
    wa, wb = _words(a), _words(b)
    if not wa or not wb:
        return 1.0 if (a or "").strip().lower() == (b or "").strip().lower() else 0.0
    return len(wa & wb) / min(len(wa), len(wb))


async def possible_duplicates(customer_code: str, title: str, user: dict, exclude: str | None = None) -> list[dict]:
    """Open deals on the same customer whose title is alike (SOP: "avoid duplicate or outdated entries")."""
    cut = float((await pipeline_rule())["duplicate_similarity"])
    q = {"customer_code": customer_code, "stage": {"$in": list(OPEN_STAGES)}, **scope_filter(user)}
    if exclude:
        q["_id"] = {"$ne": exclude}
    res = []
    async for d in db.opportunities.find(q, {"number": 1, "title": 1, "stage": 1, "owner": 1, "updated_at": 1, "value_minor": 1,
                                             "currency": 1}).sort("updated_at", -1).limit(200):
        sim = similarity(title, d["title"])
        if sim >= cut:
            res.append({"id": d["_id"], "number": d.get("number"), "title": d["title"], "stage": d["stage"],
                        "owner": (d.get("owner") or {}).get("name"),
                        "updated_at": d["updated_at"].isoformat() if isinstance(d.get("updated_at"), datetime) else d.get("updated_at"),
                        "value_minor": d.get("value_minor"), "currency": d.get("currency"), "similarity": round(sim, 2)})
    return sorted(res, key=lambda r: -r["similarity"])[:5]


def _rfq(r: RfqIn | None) -> dict | None:
    if not r:
        return None
    d = r.model_dump()
    d["received_at"] = (r.received_at or local_today()).isoformat()
    return d


async def check_open_quotes_for_backward(opp_id: str, current: str, target: str) -> None:
    """FLOW3-14: one stage rule for the board and the code paths. set_stage never goes backwards; a person may drag a
    deal back, but not past Quoted while a quotation on it is still open (the board would then disagree with the quote)."""
    if target in STAGE_KEYS and current in STAGE_KEYS and target != "lost" and current != "lost" \
            and STAGE_KEYS.index(target) < STAGE_KEYS.index(current) and STAGE_KEYS.index(target) < STAGE_KEYS.index("quoted"):
        from app.modules.sales.quotations import REPORT_OPEN
        if await db.quotations.find_one({"opportunity_id": opp_id, "status": {"$in": list(REPORT_OPEN)}}):
            raise HTTPException(409, "This deal has an open quotation; mark it lost or accepted before moving the deal back")


async def loss_fields(text: str | None) -> dict:
    """FLOW3-1: the stored shape of a loss reason. `lost_reason` is "Reason" or "Reason: note" with Reason one of the
    company's reasons; anything else (free text from an API caller) is filed as "Other: <text>". `lost_reason_code`
    is the reason the loss report groups on. Rows without a code (older ones) read "Not recorded"."""
    known = await get("loss_reasons", DEFAULT_LOSS_REASONS) or DEFAULT_LOSS_REASONS
    t = (text or "").strip()
    low = t.lower()
    for k in known:
        if low == k.lower() or low.startswith(k.lower() + ":"):
            return {"lost_reason": t, "lost_reason_code": k}
    return {"lost_reason": f"Other: {t}" if t else "Other", "lost_reason_code": "Other"}


async def set_stage(opp_id: str | None, stage: str, by: dict | None, **extra):
    if not opp_id:
        return
    if "lost_reason" in extra:
        extra.update(await loss_fields(extra["lost_reason"]))
    opp = await db.opportunities.find_one({"_id": opp_id})
    if not opp or (opp["stage"] in ("won", "lost") and stage not in ("won", "lost")):
        return
    if STAGE_KEYS.index(stage) < STAGE_KEYS.index(opp["stage"]) and stage != "lost":
        return
    await db.opportunities.update_one({"_id": opp_id}, {"$set": {"stage": stage, "stage_changed_at": now(), **extra}})
    await audit.log(by, "opportunity.stage", "opportunity", opp_id, before={"stage": opp["stage"]}, after={"stage": stage},
                    company_id=opp.get("company_id"))
    from app.modules.connect.sync import schedule_mirror  # P26B: JB is the source of truth, Connect's deal follows (FLOW3-16: in the background)
    schedule_mirror(opp_id)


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


def _range_filter(user: dict, start: date | None, end: date | None, mine: bool, owner: str | None,
                  field: str = "created_at") -> tuple[dict, date, date]:
    """Deals created (or, with `field`, changed stage) between start and end (local days, default the last 90) and,
    optionally, one owner's."""
    end = end or local_today()
    start = start or (end - timedelta(days=90))
    if start > end:
        raise HTTPException(422, "The start date is after the end date")
    f = {**scope_filter(user), field: {"$gte": datetime.combine(start, datetime.min.time(), TZ),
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


# P26F (Squadzip "reason for loss" and loss report). PLACEHOLDER until JB Elite names its own reasons.
DEFAULT_LOSS_REASONS = ["Price", "Chose a competitor", "No budget", "Bad timing", "No response", "Specification not met", "Other"]


@router.get("/loss-reasons")
async def loss_reasons(user: dict = Depends(require("sales"))):
    return {"items": await get("loss_reasons", DEFAULT_LOSS_REASONS) or DEFAULT_LOSS_REASONS}


NOT_RECORDED = "Not recorded"


def _reason_key(d: dict, known: list[str]) -> str:
    """The reason a lost deal is filed under: its stored code, else a known reason at the start of the old free text
    ("Price: too high"), else "Not recorded" (rows from before the picker never said why)."""
    code = d.get("lost_reason_code")
    if code:
        return code
    t = (d.get("lost_reason") or "").strip().lower()
    for k in known:
        if t == k.lower() or t.startswith(k.lower() + ":"):
            return k
    return NOT_RECORDED


@router.get("/loss-report")
async def loss_report(user: dict = Depends(require("sales")), mine: bool = False, start: date | None = None,
                      end: date | None = None, owner: str | None = None):
    """Lost deals in the range by reason and by owner (Squadzip's loss report, by team or person)."""
    f, start, end = _range_filter(user, start, end, mine, owner, field="stage_changed_at")  # FLOW3-9: lost in the period
    known = await get("loss_reasons", DEFAULT_LOSS_REASONS) or DEFAULT_LOSS_REASONS
    reasons: dict[str, dict] = {}
    owners: dict[str, dict] = {}
    total_value = 0
    async for d in db.opportunities.find({**f, "stage": "lost"}, {"lost_reason": 1, "lost_reason_code": 1, "owner": 1, "value_minor": 1}):
        k = _reason_key(d, known)
        r = reasons.setdefault(k, {"reason": k, "count": 0, "value_minor": 0})
        r["count"] += 1
        r["value_minor"] += d.get("value_minor") or 0
        o = owners.setdefault((d.get("owner") or {}).get("id") or "-", {"id": (d.get("owner") or {}).get("id"),
                                                                       "name": (d.get("owner") or {}).get("name") or "Unassigned", "count": 0, "reasons": {}})
        o["count"] += 1
        o["reasons"][k] = o["reasons"].get(k, 0) + 1
        total_value += d.get("value_minor") or 0
    n = sum(r["count"] for r in reasons.values())
    rows = sorted(reasons.values(), key=lambda r: -r["count"])
    for r in rows:
        r["pct"] = pct(r["count"], n)
    return {"start": start.isoformat(), "end": end.isoformat(), "lost": n, "value_minor": total_value, "reasons": rows,
            "owners": sorted(owners.values(), key=lambda o: -o["count"])}


@router.post("")
async def create(body: OppIn, user: dict = Depends(require("sales", "create"))):
    cust = await db.customers.find_one({"code": body.customer_code, **scope_filter(user)})
    if not cust:
        raise HTTPException(404, "Customer not found")
    ensure_company(user, cust["company_id"])
    if body.check_duplicates:
        dupes = await possible_duplicates(cust["code"], body.title, user)
        if dupes:
            raise HTTPException(409, {"code": "possible_duplicate", "matches": dupes,
                                      "message": f"{cust['name']} already has {'an open deal' if len(dupes) == 1 else f'{len(dupes)} open deals'} like this. "
                                                 "Update it instead, or create this one anyway."})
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


@router.get("/duplicates/check")
async def check_duplicates(customer_code: str, title: str = Query(..., min_length=3, max_length=200),
                           user: dict = Depends(require("sales"))):
    """P23: the new-deal form asks while the title is typed, before Create."""
    return {"items": await possible_duplicates(customer_code, title, user)}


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
    changes = body.model_dump(exclude_none=True, exclude={"rfq", "remarks"})
    remarks = (body.remarks or "").strip() or None
    if "next_step_at" in changes:
        changes["next_step_at"] = changes["next_step_at"].isoformat()
    if body.rfq:
        changes["rfq"] = _rfq(body.rfq)
        if d["stage"] == "lead":
            changes.setdefault("stage", "rfq")
    if "stage" in changes:
        if changes["stage"] not in STAGE_KEYS:
            raise HTTPException(400, f"stage must be one of {STAGE_KEYS}")
        if d["stage"] == "won" and changes["stage"] != "won":
            raise HTTPException(409, "This deal already has the customer's PO; its stage can't change")
        if changes["stage"] == "lost" and d["stage"] != "lost" and not body.lost_reason:
            raise HTTPException(400, "Give a reason when marking an opportunity lost")  # FLOW3-13: never reuse an old reason
        await check_open_quotes_for_backward(oid, d["stage"], changes["stage"])
        if changes["stage"] == "won" and not d.get("sales_order_id"):
            raise HTTPException(400, "An opportunity is won when the customer's PO is recorded on its quotation")
        if changes["stage"] != d["stage"] and not remarks and changes["stage"] != "lost" \
                and (await pipeline_rule())["remarks_required_on_stage_change"]:
            raise HTTPException(422, "Add remarks: say what happened that moves this deal")
        changes["stage_changed_at"] = now()
    if "expected_close" in changes:
        changes["expected_close"] = changes["expected_close"].isoformat()
    changes["updated_at"] = now()
    unset = {}
    if changes.get("stage") == "lost" and d["stage"] != "lost":
        changes.update(await loss_fields(body.lost_reason))
    elif "lost_reason" in changes:
        changes.update(await loss_fields(changes["lost_reason"]))
    if d["stage"] == "lost" and changes.get("stage") not in (None, "lost"):
        unset = {"lost_reason": "", "lost_reason_code": ""}  # FLOW3-13: a reopened deal forgets why it was lost
        changes.pop("lost_reason", None)
        changes.pop("lost_reason_code", None)
    await db.opportunities.update_one({"_id": oid}, {"$set": changes, **({"$unset": unset} if unset else {})})
    after = await db.opportunities.find_one({"_id": oid})
    await audit.log(user, "opportunity.updated", "opportunity", oid, before=d, after=after, company_id=d["company_id"])
    if changes.get("stage") or "title" in changes or "value_minor" in changes:
        from app.modules.connect.sync import schedule_mirror  # P26B (FLOW3-16: in the background)
        schedule_mirror(oid)
    if changes.get("stage") == "lost" and d["stage"] != "lost":
        from app.modules.sales.quotations import lose_open_for_deal  # late import: quotations imports pipeline
        await lose_open_for_deal(oid, after.get("lost_reason") or "Deal lost", user)
    if changes.get("stage") and changes["stage"] != d["stage"]:
        labels = dict(STAGES)
        await activity.post("opp_stage", user=user, module="sales", company_id=d["company_id"],
                            title=f"{d['title']}: {labels[d['stage']]} to {labels[changes['stage']]}",
                            body="\n\n".join(x for x in (after.get("lost_reason") if changes["stage"] == "lost" else None, remarks) if x) or None,
                            customer={"code": d.get("customer_code"), "name": d.get("customer_name")},
                            refs=[{"type": "opportunity", "id": oid, "label": d.get("number") or d["title"],
                                   "link": f"/intel/deals?opp={oid}"}],
                            tags=[activity.activity_tag("lost_order" if changes["stage"] == "lost" else
                                                        "Proposal_Sent" if changes["stage"] == "quoted" else
                                                        f"Stage_{changes['stage']}", auto=True)])
    elif remarks:  # P23: an update with remarks but no stage move is a note on the deal
        await activity.post("story", user=user, module="sales", company_id=d["company_id"], body=remarks,
                            title=f"Update on {d['title']}",
                            customer={"code": d.get("customer_code"), "name": d.get("customer_name")},
                            refs=[{"type": "opportunity", "id": oid, "label": d.get("number") or d["title"],
                                   "link": f"/intel/deals?opp={oid}"}])
    return out(after)


@router.post("/{oid}/files")
async def add_files(oid: str, text: str | None = Form(None, max_length=2000), files_in: list[UploadFile] = File(..., alias="files"),
                    user: dict = Depends(require("sales", "edit"))):
    """P23 SOP step 5 ("attach supporting documents when necessary"): photos and PDFs on a deal. They post to the
    feed as a note on the deal, and the deal keeps the list so its sheet shows them."""
    d = await get_scoped("opportunities", oid, user, "Opportunity")
    if not files_in or len(files_in) > 6:
        raise HTTPException(422, "Attach 1 to 6 files at a time")
    pid = new_id("act")
    refs = [await files.save(f, user=user, module="activity", entity="activity", entity_id=pid, kind="deal_file",
                             company_id=d["company_id"]) for f in files_in]
    post = await activity.post("story", user=user, module="sales", company_id=d["company_id"],
                               body=(text or "").strip() or None, title=f"Files on {d['title']}", attachments=refs,
                               customer={"code": d.get("customer_code"), "name": d.get("customer_name")},
                               refs=[{"type": "opportunity", "id": oid, "label": d.get("number") or d["title"],
                                      "link": f"/intel/deals?opp={oid}"}])
    if not post:
        raise HTTPException(500, "The files could not be saved")
    kept = [{**r, "post_id": post["_id"], "by": actor(user), "at": now()} for r in refs]
    await db.opportunities.update_one({"_id": oid}, {"$push": {"files": {"$each": kept}}, "$set": {"updated_at": now()}})
    await audit.log(user, "opportunity.files_added", "opportunity", oid, company_id=d["company_id"], after={"n": len(kept)})
    return out(await db.opportunities.find_one({"_id": oid}))
