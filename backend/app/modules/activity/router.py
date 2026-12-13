"""/api/activity: the Home feed, stories, comments, ziptags and the Home summary (P11, Squadzip reference).

Any staff user can read the feed; what each person sees follows `service.visible_filter` (the post's module, company
and audience). Writing a story needs only a staff login; attachments are served here, checked against the post."""

import json
import re
from datetime import date, datetime, time, timedelta, timezone

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field

from app import rules
from app.core import quota
from app.core import audit, events, files, offline
from app.core.auth import current_user
from app.core.dates import TZ, local_today
from app.core.db import db
from app.core.ids import new_id, now
from app.core.rbac import scope_filter
from app.modules.activity import interpret as finder
from app.modules.activity import service as svc
from app.modules.activity.rules import DEFAULT_TAGS, DEFAULT_TEMPLATES
from app.modules.common import actor, out, search

router = APIRouter(prefix="/activity", tags=["activity"])
MAX_FILES = 6
PEOPLE_KINDS = {"story", "visit_report", "expense"}
REACTIONS = ("like", "celebrate", "noted")
QUICKTAGS = ["Noted", "Follow up", "Approved", "Great job", "Call me", "Needs photo"]


def _post_out(d: dict) -> dict:
    p = out(d)
    p.pop("key", None)
    p["tags"] = svc.with_auto(p.get("tags"))  # SALES-27: older posts' system tags read as words too
    return p


async def _visible_post(pid: str, user: dict) -> dict:
    d = await db.activity.find_one({"_id": pid, **await svc.visible_filter(user)})
    if not d:
        raise HTTPException(404, "Post not found")
    return d


@router.get("/feed")
async def feed(user: dict = Depends(current_user), customer: str | None = None, tag: str | None = None,
               actor_id: str | None = Query(None, alias="actor"), kind: str | None = None,
               before: datetime | None = None, limit: int = Query(20, ge=1, le=100),
               scope: str | None = Query(None, pattern="^(all|department|mine)$"),
               group: str | None = Query(None, pattern="^(people|system)$"),
               date_from: date | None = None, date_to: date | None = None, text: str | None = Query(None, alias="q", max_length=80)):
    """P22 Find in feed adds `date_from`/`date_to` (company calendar days, both included), `q` (words in the post) and
    a comma list in `kind`; `customer` matches posts about that customer or tagged with it."""
    q: dict = {**await svc.visible_filter(user)}
    extra = []
    if scope == "mine":  # my own posts and posts that tag me
        extra.append({"$or": [{"actor.id": user["_id"]}, {"mentions.id": user["_id"]}]})
    elif scope == "department":
        extra.append({"$or": [{"actor.department": user.get("department") or "__none__"}, {"mentions.id": user["_id"]}]})
    if customer:
        extra.append({"$or": [{"customer_code": customer}, {"tags.slug": f"company:{customer}"}]})
    if tag:
        extra.append({"tags.slug": tag})
    if actor_id:
        extra.append({"actor.id": actor_id})
    if kind:
        kinds = [k.strip() for k in kind.split(",") if k.strip()]
        extra.append({"kind": kinds[0]} if len(kinds) == 1 else {"kind": {"$in": kinds}})
    if date_from:
        extra.append({"at": {"$gte": datetime.combine(date_from, time.min, TZ).astimezone(timezone.utc)}})
    if date_to:
        extra.append({"at": {"$lt": datetime.combine(date_to + timedelta(days=1), time.min, TZ).astimezone(timezone.utc)}})
    if text and text.strip():
        for word in text.split()[:6]:  # every word must appear somewhere in the post
            rx = {"$regex": re.escape(word), "$options": "i"}
            extra.append({"$or": [{"title": rx}, {"body": rx}, {"customer_name": rx}, {"tags.label": rx}, {"actor.name": rx},
                                  {"report.fields.value": rx}]})
    if before:
        extra.append({"at": {"$lt": before}})
    if group:  # people's own posts vs automatic ones (visits, deal moves, clock-ins, tasks)
        extra.append({"kind": {"$in" if group == "people" else "$nin": list(PEOPLE_KINDS)}})
    if extra:
        q = {"$and": [q, *extra]}
    items = [_post_out(d) async for d in db.activity.find(q).sort("at", -1).limit(limit + 1)]
    more = len(items) > limit
    items = items[:limit]
    mine = {(r["post_id"], r["type"]) async for r in db.activity_reactions.find(
        {"post_id": {"$in": [i["id"] for i in items]}, "user_id": user["_id"]}, {"post_id": 1, "type": 1})}
    for i in items:
        i["my_reactions"] = [t for t in REACTIONS if (i["id"], t) in mine]
    return {"items": items, "next": items[-1]["at"] if more and items else None}


class InterpretIn(BaseModel):
    text: str = Field(..., min_length=1, max_length=300)


@router.post("/feed/interpret")
async def feed_interpret(body: InterpretIn, user: dict = Depends(current_user), _q: dict = Depends(quota.limit("model_ask", 60, model=True))):
    """P22 Find in feed: words to filter fields (customer, person, tag, types, dates, words). Only names that appear in
    posts this person can see come back."""
    return await finder.interpret(user, body.text)


@router.get("/feed/lookup")
async def feed_lookup(field: str = Query(..., pattern="^(customer|person|tag)$"), q: str = Query("", max_length=60),
                      user: dict = Depends(current_user)):
    """The Find in feed pickers: customers, people or tags in posts this person can see."""
    return {"items": await finder.lookup(user, field, q, limit=12)}


@router.get("/feed/kinds")
async def feed_kinds(user: dict = Depends(current_user)):
    return {"items": [{"value": k, "label": v} for k, v in finder.KIND_LABELS.items()]}


@router.get("/templates")
async def templates(user: dict = Depends(current_user)):
    """P23 (SOP step 4, Squadzip "Recently used templates"): each template says whether it is meant for my role
    (`for_me`; a template with no roles is for everyone), templates for my role first, and `recent` holds the keys
    of the reports I filed last."""
    items = [_with_required_company(t) for t in await rules.get("report_templates", DEFAULT_TEMPLATES) or []]
    mine = set(user.get("role_ids") or [])
    for t in items:
        t["for_me"] = not t.get("roles") or bool(mine & set(t["roles"]))
    items.sort(key=lambda t: not t["for_me"])
    recent: list[str] = []
    async for p in db.activity.find({"actor.id": user["_id"], "kind": "story", "report": {"$ne": None}},
                                    {"report.template_key": 1}).sort("at", -1).limit(40):
        k = (p.get("report") or {}).get("template_key")
        if k and k not in recent and any(t["key"] == k for t in items):
            recent.append(k)
        if len(recent) >= 5:
            break
    return {"items": items, "recent": recent}


def _json_list(raw: str | None, name: str) -> list:
    if not raw:
        return []
    try:
        v = json.loads(raw)
    except ValueError:
        raise HTTPException(422, f"{name} must be a JSON list")
    if not isinstance(v, list):
        raise HTTPException(422, f"{name} must be a JSON list")
    return v


# SALES-2: these reports are about a customer, so the company is required even if the stored template predates the flag
COMPANY_REQUIRED = {"sales_activity", "service_activity"}


def _with_required_company(tpl: dict) -> dict:
    if tpl.get("key") not in COMPANY_REQUIRED:
        return tpl
    return {**tpl, "fields": [{**f, "required": True} if f.get("type") == "company" else f for f in tpl.get("fields", [])]}


async def _report(template_key: str, answers_raw: str | None, customer_code: str | None = None,
                  photos: int = 0) -> tuple[dict, list[dict]]:
    """Template answers become a readable report on the post, and every ticked option becomes a ziptag."""
    tpl = next((t for t in await rules.get("report_templates", DEFAULT_TEMPLATES) or [] if t["key"] == template_key), None)
    if not tpl:
        raise HTTPException(422, "Unknown report template")
    try:
        answers = json.loads(answers_raw or "{}")
    except ValueError:
        raise HTTPException(422, "answers must be JSON")
    if not isinstance(answers, dict):
        raise HTTPException(422, "answers must be an object")
    tpl = _with_required_company(tpl)
    tags, fields = [svc.activity_tag(tpl["tag"], auto=True)], []
    for f in tpl["fields"]:
        val = answers.get(f["key"])
        if f["type"] == "checkbox_group":
            wanted = {str(x).lower() for x in (val or [])}
            picked = [o for o in f.get("options", []) if o["tag"].lower() in wanted or o["label"].lower() in wanted]
            tags += [svc.activity_tag(o["tag"], auto=True) for o in picked]
            if picked:
                fields.append({"key": f["key"], "label": f["label"], "value": [o["label"] for o in picked]})
        elif f["type"] == "photo":  # P23: the report's photos are the post's photos; the field asks for at least `min`
            need = int(f.get("min") or 1)
            if f.get("required", True) and photos < need:
                raise HTTPException(422, f"Add {need} photo{'s' if need != 1 else ''} for {f['label']} - this report needs {'them' if need != 1 else 'one'}")
            continue
        elif f["type"] == "company":  # the company is the post's customer, tagged separately
            if f.get("required") and not (customer_code or "").strip():
                raise HTTPException(422, f"Pick a company - {tpl['label']} is about a customer")
            continue
        elif isinstance(val, str) and val.strip():
            fields.append({"key": f["key"], "label": f["label"], "value": val.strip()[:4000]})
        elif f.get("required"):
            raise HTTPException(422, f"Fill in {f['label']} - this report needs it")
    return {"template_key": tpl["key"], "label": tpl["label"], "tag": tpl["tag"], "fields": fields}, tags


@router.post("/stories")
async def create_story(user: dict = Depends(current_user), body: str | None = Form(None, max_length=8000),
                       template_key: str | None = Form(None), answers: str | None = Form(None),
                       customer_code: str | None = Form(None), mentions: str | None = Form(None),
                       tags: str | None = Form(None), skus: str | None = Form(None), events: str | None = Form(None),
                       visibility: str = Form("everyone"), lat: float | None = Form(None, ge=-90, le=90),
                       lng: float | None = Form(None, ge=-180, le=180), accuracy_m: float | None = Form(None, ge=0),
                       via: str = Form("web"), captured_at: str | None = Form(None), photos: list[UploadFile] = File([])):
    """A free story or a template report, with optional company, people, products, photos and location."""
    if visibility not in svc.VISIBILITY:
        raise HTTPException(422, "visibility must be everyone, team or private")
    n_photos = sum(1 for p in photos if (p.content_type or "").startswith("image/"))
    report, tag_list = (await _report(template_key, answers, customer_code, n_photos)) if template_key else (None, [])
    text = (body or "").strip() or None
    if not text and not (report and report["fields"]) and not photos:
        raise HTTPException(422, "Write something, fill in the report, or add a photo")
    if len(photos) > MAX_FILES:
        raise HTTPException(422, f"Add at most {MAX_FILES} files")
    cust = None
    if customer_code:
        cust = await db.customers.find_one({"code": customer_code, **scope_filter(user)},
                                           {"code": 1, "name": 1, "company_id": 1, "address": 1})
        if not cust:
            raise HTTPException(404, "Customer not found")
    people = []
    for uid in _json_list(mentions, "mentions")[:20]:
        u = await db.users.find_one({"_id": str(uid), "kind": {"$ne": "customer"}, "active": {"$ne": False}}, {"name": 1})
        if u:
            people.append({"id": u["_id"], "name": u.get("name")})
    tag_list += [svc.activity_tag(str(w)) for w in _json_list(tags, "tags")[:20] if svc.HASHTAG.match(f"#{w}")]
    for ev in _json_list(events, "events")[:5]:  # P23 event ziptags
        if isinstance(ev, str) and 2 <= len(ev.strip()) <= 60:
            tag_list.append(svc.event_tag(ev))
    for sku in _json_list(skus, "skus")[:20]:
        item = await db.inventory_items.find_one({"sku": str(sku)}, {"sku": 1, "description": 1})
        if item:
            tag_list.append(svc.product_tag(item["sku"], item.get("description")))
    company_id = (cust or {}).get("company_id") or (user.get("company_ids") or [None])[0]
    if company_id == "*":
        company_id = None
    occ = await offline.when(captured_at, "story")  # P20: a queued story keeps the time it was written
    pid = new_id("act")
    attachments = [await files.save(p, user=user, module="activity", entity="activity", entity_id=pid, kind="story",
                                    company_id=company_id) for p in photos]
    geo = svc.geo_of(lat, lng, accuracy_m)
    if geo:  # where the poster is: office, customer site or street address (never a distance to the office)
        from app.modules.geo import place as places  # late import: geo imports activity
        places.apply(geo, await places.resolve(user, company_id, lat, lng, accuracy_m))
    doc = await svc.post("story", user=user, module="activity", company_id=company_id, body=text,
                         customer={"code": cust["code"], "name": cust["name"]} if cust else None,
                         geo=geo, tags=tag_list, mentions=people,
                         visibility=visibility, attachments=attachments, report=report, via=via, key=f"story:{pid}",
                         at=occ.at)
    if not doc:
        raise HTTPException(500, "The story could not be saved")
    stamp = occ.stamp()
    if stamp:
        doc["offline"], doc["received_at"] = stamp, occ.received_at
        await db.activity.update_one({"_id": doc["_id"]}, {"$set": {"offline": stamp, "received_at": occ.received_at}})
        await offline.review(occ, user, module="activity", entity="activity", entity_id=doc["_id"],
                             summary=f"{user.get('name')}'s {'report' if report else 'story'} was sent offline",
                             link="/home", company_id=company_id)
    await audit.log(user, "activity.story_posted", "activity", doc["_id"], company_id=company_id)
    if geo:
        places.schedule_fill(geo, [("activity", doc["_id"], ["geo"])])
    return _post_out(doc)


@router.get("/files/{pid}/{fid}")
async def attachment(pid: str, fid: str, user: dict = Depends(current_user)):
    d = await _visible_post(pid, user)
    ref = next((a for a in d.get("attachments") or [] if a["id"] == fid), None)
    if not ref:
        raise HTTPException(404, "File not found")
    media, headers = files.serve_headers(ref.get("name"), ref.get("content_type"))
    return Response(await files.read(fid), media_type=media, headers=headers)


class CommentIn(BaseModel):
    body: str = Field("", max_length=4000)
    quicktag: str | None = Field(None, max_length=40)
    captured_at: datetime | None = None  # P20: when it was written, if it waited offline


@router.get("/posts/{pid}")
async def get_post(pid: str, user: dict = Depends(current_user)):
    return _post_out(await _visible_post(pid, user))


@router.get("/posts/{pid}/comments")
async def comments(pid: str, user: dict = Depends(current_user)):
    await _visible_post(pid, user)
    return {"items": [out(c) async for c in db.activity_comments.find({"post_id": pid}).sort("at", 1).limit(500)]}


@router.post("/posts/{pid}/comments")
async def add_comment(pid: str, body: CommentIn, user: dict = Depends(current_user)):
    d = await _visible_post(pid, user)
    if body.quicktag and body.quicktag not in QUICKTAGS:
        raise HTTPException(422, "Unknown quick reply")
    if not body.body.strip() and not body.quicktag:
        raise HTTPException(422, "Write a comment or pick a quick reply")
    occ = await offline.when(body.captured_at, "comment")
    c = {"_id": new_id("acm"), "post_id": pid, "author": actor(user), "body": body.body.strip(), "at": occ.at,
         "tags": svc.hashtags(body.body), "quicktag": body.quicktag}
    if occ.stamp():
        c.update(offline=occ.stamp(), received_at=occ.received_at)
    await db.activity_comments.insert_one(c)
    await db.activity.update_one({"_id": pid}, {"$inc": {"comment_count": 1}})
    await audit.log(user, "activity.commented", "activity", pid, company_id=d.get("company_id"))
    svc.announce("comment", pid, actor_id=user["_id"])
    await offline.review(occ, user, module="activity", entity="activity_comment", entity_id=c["_id"],
                         summary=f"{user.get('name')}'s comment was sent offline", link="/home",
                         company_id=d.get("company_id"))
    return out(c)


@router.get("/quicktags")
async def quicktags(user: dict = Depends(current_user)):
    return {"items": QUICKTAGS}


class ReactionIn(BaseModel):
    type: str = Field("like", pattern="^(like|celebrate|noted)$")
    on: bool | None = None  # P20: set the state the person saw (a queued tap is not a blind toggle); absent toggles
    captured_at: datetime | None = None


@router.post("/posts/{pid}/reactions")
async def react(pid: str, body: ReactionIn, user: dict = Depends(current_user)):
    """Toggle my reaction on a post (P13a). One of each type per person; counts kept on the post."""
    await _visible_post(pid, user)
    occ = await offline.when(body.captured_at, "reaction")
    q = {"post_id": pid, "user_id": user["_id"], "type": body.type}
    exists = bool(await db.activity_reactions.find_one(q, {"_id": 1}))
    on = body.on if body.on is not None else not exists
    if on and not exists:
        try:
            await db.activity_reactions.insert_one({**q, "_id": new_id("rct"), "at": occ.at,
                                                    **({"offline": occ.stamp(), "received_at": occ.received_at} if occ.stamp() else {})})
        except Exception:  # a double tap raced us: already on
            pass
    elif not on and exists:
        await db.activity_reactions.delete_one(q)
    counts = {r["_id"]: r["n"] async for r in db.activity_reactions.aggregate([
        {"$match": {"post_id": pid}}, {"$group": {"_id": "$type", "n": {"$sum": 1}}}])}
    await db.activity.update_one({"_id": pid}, {"$set": {"reactions": counts}})
    svc.announce("reaction", pid, actor_id=user["_id"], reactions=counts)
    return {"on": on, "reactions": counts, **({"offline": occ.stamp()} if occ.stamp() else {})}


@router.get("/tags")
async def tags_search(user: dict = Depends(current_user), q: str | None = None, type: str | None = None,
                      limit: int = Query(10, ge=1, le=30)):
    """Composer autocomplete: activity tags, companies, people and products (searched on the server)."""
    words = await rules.get("activity_tags", DEFAULT_TAGS) or []
    needle = (q or "").strip().lstrip("#").lower()
    res: list[dict] = []
    if type in (None, "activity"):
        used = await db.activity.distinct("tags.label", {"$and": [await svc.visible_filter(user), {"tags.type": "activity"}]})
        pool = list(dict.fromkeys([*words, *used]))
        res += [svc.activity_tag(w) for w in pool if needle in w.lower()][:limit]
    if needle and type in (None, "company"):
        res += [svc.company_tag(c["code"], c["name"]) async for c in db.customers.find(
            {**search(needle, "name", "code"), **scope_filter(user), "active": {"$ne": False}}, {"code": 1, "name": 1}).limit(limit)]
    if needle and type in (None, "person"):
        res += [svc.person_tag(u["_id"], u.get("name")) async for u in db.users.find(
            {**search(needle, "name", "email"), "kind": {"$ne": "customer"}, "active": {"$ne": False}}, {"name": 1}).limit(limit)]
    if type in (None, "event"):  # P23: events already used in posts this person can see
        used = await db.activity.distinct("tags.label", {"$and": [await svc.visible_filter(user), {"tags.type": "event"}]})
        res += [svc.event_tag(w) for w in used if needle in w.lower()][:limit]
    if needle and type in (None, "product"):
        seen = set()
        async for i in db.inventory_items.find(search(needle, "sku", "description"), {"sku": 1, "description": 1}).limit(limit * 3):
            if i["sku"] not in seen:
                seen.add(i["sku"])
                res.append(svc.product_tag(i["sku"], i.get("description")))
            if len(seen) >= limit:
                break
    return {"items": res}


@router.get("/tags/{slug}")
async def tag_page(slug: str, user: dict = Depends(current_user)):
    """A ziptag's own page: counts, who uses it (User Dash), and the first time it was used."""
    q = {"$and": [await svc.visible_filter(user), {"tags.slug": slug}]}
    first = await db.activity.find_one(q, sort=[("at", 1)])
    label = next((t["label"] for t in (first or {}).get("tags", []) if t["slug"] == slug), slug.split(":", 1)[-1])
    posts = await db.activity.count_documents(q)
    users = [{"id": r["_id"]["id"], "name": r["_id"]["name"], "posts": r["n"]} async for r in db.activity.aggregate([
        {"$match": q}, {"$group": {"_id": {"id": "$actor.id", "name": "$actor.name"}, "n": {"$sum": 1}}},
        {"$sort": {"n": -1}}, {"$limit": 25}])]
    comments_n = sum([r["n"] async for r in db.activity.aggregate([
        {"$match": q}, {"$group": {"_id": None, "n": {"$sum": "$comment_count"}}}])] or [0])
    return {"slug": slug, "type": slug.split(":", 1)[0], "label": label, "posts": posts, "comments": comments_n,
            "first_at": (first or {}).get("at"), "first_by": (first or {}).get("actor"), "users": users}


@router.get("/stats")
async def stats(user: dict = Depends(current_user), days: int = Query(30, ge=1, le=366), type: str | None = None):
    """Posts and comments per day, and the most used ziptags (Squadzip's activity dashboards)."""
    since = now() - timedelta(days=days)
    q = {"$and": [await svc.visible_filter(user), {"at": {"$gte": since}}]}
    tz = str(TZ)
    per_day = {r["_id"]: {"date": r["_id"], "posts": r["n"], "comments": r["c"]} async for r in db.activity.aggregate([
        {"$match": q}, {"$group": {"_id": {"$dateToString": {"format": "%Y-%m-%d", "date": "$at", "timezone": tz}},
                                   "n": {"$sum": 1}, "c": {"$sum": "$comment_count"}}}])}
    start = local_today() - timedelta(days=days - 1)
    series = [per_day.get(d, {"date": d, "posts": 0, "comments": 0})
              for d in ((start + timedelta(days=i)).isoformat() for i in range(days))]
    match_tag = {"tags.type": type} if type else {}
    # one row per tag: the same tag can be spelled with different capitals, and the chart keys on the slug
    top = [{"slug": r["_id"], "label": r["label"], "type": r["type"], "count": r["n"]}
           async for r in db.activity.aggregate([
               {"$match": q}, {"$unwind": "$tags"}, *([{"$match": match_tag}] if match_tag else []),
               {"$group": {"_id": "$tags.slug", "label": {"$first": "$tags.label"}, "type": {"$first": "$tags.type"}, "n": {"$sum": 1}}},
               {"$sort": {"n": -1}}, {"$limit": 15}])]
    return {"days": days, "per_day": series, "top_tags": top}


async def _approvals_waiting(user: dict) -> tuple[int, int]:
    """(all approvals waiting on me, of which expense claims). P21: the one "waiting on me" test, core/approvals."""
    from app.core.approvals import waiting_on
    rows = await waiting_on(user, scope_filter(user))
    return len(rows), sum(d.get("doc_type") in ("expense", "cash_advance") for d in rows)  # claims are stored as "expense"


async def _privacy_state(user: dict) -> dict:
    from app.modules.hr import privacy  # late import: hr imports activity
    n = await privacy.notice()
    return {"version": n["version"], "text": n["text"], "accepted": await privacy.accepted(user["_id"])}


@router.get("/home")
async def home(user: dict = Depends(current_user)):
    """Everything above the feed on Home: clock, today's itinerary and the tiles."""
    me = user["_id"]
    today = local_today()
    cfg = await svc.feed_rule()
    stale_before = now() - timedelta(days=int(cfg.get("stale_deal_days") or 14))

    emp = await db.employees.find_one({"user_id": me}, {"_id": 1})
    att = await db.attendance.find_one({"employee_id": emp["_id"], "date": today.isoformat()}) if emp else None
    last = await db.attendance.find_one({"employee_id": emp["_id"], "time_out": {"$ne": None}},
                                        sort=[("date", -1)]) if emp else None
    from app.modules.hr.rules import capture_rule  # late import: hr imports activity
    cap = await capture_rule()
    clock = {"has_employee": bool(emp), "time_in": (att or {}).get("time_in"), "time_out": (att or {}).get("time_out"),
             "photo_required": bool(set(user.get("role_ids") or []) & set(cap["photo_required_roles"])),
             "privacy": await _privacy_state(user),
             "status": (att or {}).get("status"), "geo": (att or {}).get("clock_geo"),
             "last_time_out": (last or {}).get("time_out")}

    # P23: the day's plan is the itinerary (own entries, planned visits, tasks due), one source for Home and /itinerary
    from app.modules.itinerary import service as plan  # late import: itinerary reads activity
    itinerary = []
    for i in await plan.day_items(me, today):
        if i["status"] in ("cancelled", "skipped"):
            continue
        at = datetime.combine(today, time.fromisoformat(i["start"]), TZ) if i.get("start") else None
        typ = "task" if i["source"] == "task" else "visit" if i["kind"] == "visit" and i["source"] == "visit" else "entry"
        itinerary.append({"type": typ, "id": i["id"], "title": i["title"], "at": at, "done": i["done"],
                          "status": i.get("task_status") or i["status"], "kind": i["kind"], "kind_label": i["kind_label"],
                          "link": i.get("link") or ("/comms/tasks" if typ == "task" else "/itinerary"),
                          "needs_more": bool(i.get("needs_more"))})
    day = await plan.day_doc(me, today)

    from app.modules.comms.tasks import ACTIVE  # late imports: P21 one definition of an open task and an open deal
    from app.modules.sales.pipeline import OPEN_STAGES
    open_tasks = await db.tasks.count_documents({"assigned_to.id": me, "status": {"$in": ACTIVE}})
    deals_q = {"owner.id": me, "stage": {"$in": list(OPEN_STAGES)}}
    deals = await db.opportunities.count_documents(deals_q)
    stale = await db.opportunities.count_documents({**deals_q, "updated_at": {"$lt": stale_before}})
    approvals_n, expenses_n = await _approvals_waiting(user)
    return {"date": today.isoformat(), "clock": clock, "itinerary": itinerary,
            "plan": {"submitted_at": (day or {}).get("submitted_at"), "items": len(itinerary)},
            "itinerary_done": sum(1 for i in itinerary if i["done"]),
            "tiles": {"open_tasks": open_tasks, "deals": deals, "stale_deals": stale,
                      "stale_deal_days": int(cfg.get("stale_deal_days") or 14),
                      "approvals": approvals_n, "expense_approvals": expenses_n}}


@router.get("/brief")
async def morning_brief(refresh: bool = False, user: dict = Depends(current_user)):
    """P18B: today's short note for me (cached per day; `refresh=true` rebuilds it)."""
    from app.modules.activity import brief  # late import: it reads the Home summary built above
    if refresh:
        await quota.hit(user, "brief_refresh", 10, model=True)
    cfg = await svc.feed_rule()
    return await brief.get_or_build(user, await home(user), int(cfg.get("stale_deal_days") or 14), refresh)


# ---------- P11.1 presence: online and clocked in ----------
ONLINE_S = 180


class PresenceIn(BaseModel):
    via: str = Field("web", pattern="^(web|android|ios)$")


@router.post("/presence")
async def heartbeat(body: PresenceIn, user: dict = Depends(current_user)):
    """Sent every minute by a visible web tab or the foregrounded app."""
    seen = user.get("last_seen_at")
    await db.users.update_one({"_id": user["_id"]}, {"$set": {"last_seen_at": now(), "last_seen_via": body.via}})
    if not seen or (now() - seen.replace(tzinfo=timezone.utc)).total_seconds() > ONLINE_S:  # came back online
        events.publish("presence", {"user_id": user["_id"], "state": "online"}, check=events.company_check(user.get("company_ids")))
    return {"ok": True}


async def _detail_departments(user: dict) -> list[str] | None:
    """P28 (SEC4-9): whose clock-in times, GPS and photo this person sees: None = everyone in their companies (HR), else
    only the departments they head (the Day check scope). Empty = nobody's."""
    from app.modules.itinerary.router import day_check_departments  # late import: the one definition of "who checks whom"
    return await day_check_departments(user)


@router.get("/presence")
async def presence(user: dict = Depends(current_user), ids: str | None = None, department: str | None = None):
    """Who is online and who is clocked in today. Everyone sees the state; HR and managers also see clock-in times,
    location accuracy and the photo (the same audience as the clock-in itself)."""
    q: dict = {"kind": {"$ne": "customer"}, "active": {"$ne": False}}
    companies = [c for c in user.get("company_ids") or [] if c != "*"]
    if companies and "*" not in (user.get("company_ids") or []):
        q["company_ids"] = {"$in": companies}  # P25 (SEC-B2-7): ids= stays inside the caller's companies too
    if ids:
        q["_id"] = {"$in": [i for i in ids.split(",") if i][:200]}
    else:
        dept = department or user.get("department")
        # FIN-19: HR looks after everyone, so HR's "Who's in today" is the whole company, not the HR department
        # (often just the HR officer: "0 of 1 clocked in" while the attendance board had 113 present)
        if not department and (dept == "HR" or "hr_officer" in (user.get("role_ids") or [])):
            dept = None
        if dept:
            q["department"] = dept
    proj = {"name": 1, "department": 1, "last_seen_at": 1, "last_seen_via": 1, "role_ids": 1}
    people = await db.users.find(q, proj).sort("last_seen_at", -1).to_list(300)  # most recently active first
    if not ids and not any(p["_id"] == user["_id"] for p in people):
        me = await db.users.find_one({"_id": user["_id"]}, proj)
        if me:
            people.insert(0, me)
    day = local_today().isoformat()
    emps = {e["user_id"]: e["_id"] async for e in db.employees.find({"user_id": {"$in": [p["_id"] for p in people]}}, {"user_id": 1})}
    atts = {a["employee_id"]: a async for a in db.attendance.find({"employee_id": {"$in": list(emps.values())}, "date": day})}
    deps = await _detail_departments(user)
    details = deps is None or bool(deps)
    t = now()
    items = []
    for p in people:
        seen = p.get("last_seen_at")
        if seen is not None and seen.tzinfo is None:
            seen = seen.replace(tzinfo=t.tzinfo)
        a = atts.get(emps.get(p["_id"])) or {}
        clocked = bool(a.get("time_in") and not a.get("time_out"))
        online = bool(seen and (t - seen).total_seconds() <= ONLINE_S)
        seen_today = bool(seen and seen.astimezone(TZ).date().isoformat() == day)
        state = "online" if online else "clocked_in" if clocked else "away" if seen_today else "offline"
        row = {"id": p["_id"], "name": p.get("name"), "department": p.get("department"), "state": state,
               "online": online, "clocked_in": clocked, "clocked_out": bool(a.get("time_out"))}
        if p["_id"] == user["_id"] or (details and (deps is None or p.get("department") in deps)):
            geo = a.get("clock_in_geo") or {}
            row.update(time_in=a.get("time_in"), time_out=a.get("time_out"), last_seen_at=seen, via=p.get("last_seen_via"),
                       accuracy_m=geo.get("accuracy_m"), photo=(a.get("clock_in_photo") or {}).get("id"),
                       geo={k: geo.get(k) for k in ("lat", "lng", "accuracy_m", "place", "place_kind", "place_ref", "near", "near_inside", "near_m", "fence")} if geo.get("lat") is not None else None)
        items.append(row)
    order = {"online": 0, "clocked_in": 1, "away": 2, "offline": 3}
    items.sort(key=lambda r: (r["id"] != user["_id"], order[r["state"]], (r["name"] or "").lower()))  # me first
    return {"items": items, "details": details, "scope": "department" if q.get("department") else "company", "counts": {
        "people": len(items), "online": sum(r["online"] for r in items), "clocked_in": sum(r["clocked_in"] for r in items)}}


@router.get("/presence/photo/{uid}")
async def presence_photo(uid: str, user: dict = Depends(current_user)):
    """Today's clock-in photo, for the person, HR and managers (the "Who's in" card)."""
    deps = await _detail_departments(user)
    if uid != user["_id"] and deps is not None and not deps:
        raise HTTPException(404, "Photo not found")
    if uid != user["_id"] and deps is not None:
        target = await db.users.find_one({"_id": uid}, {"department": 1}) or {}
        if target.get("department") not in deps:
            raise HTTPException(404, "Photo not found")  # P28 (SEC4-9): only the departments this person heads
    if uid != user["_id"] and "*" not in (user.get("company_ids") or []):
        other = await db.users.find_one({"_id": uid}, {"company_ids": 1}) or {}
        if not set(other.get("company_ids") or []) & set(user.get("company_ids") or []):
            raise HTTPException(404, "Photo not found")  # P25 (SEC-B2-7): only people in the caller's companies
    emp = await db.employees.find_one({"user_id": uid}, {"_id": 1})
    a = await db.attendance.find_one({"employee_id": (emp or {}).get("_id"), "date": local_today().isoformat()}) if emp else None
    ref = (a or {}).get("clock_in_photo")
    if not ref:
        raise HTTPException(404, "Photo not found")
    return Response(await files.read(ref["id"]), media_type=ref.get("content_type") or "image/jpeg",
                    headers={"Cache-Control": "private, max-age=300"})


@router.get("/avatars")
async def avatars(user: dict = Depends(current_user)):
    """Who has a profile photo: {user id: version}. The pictures load one by one from /avatars/{id}, cached by version."""
    import hashlib
    rows = db.users.find({"photo": {"$nin": [None, ""]}, "kind": {"$ne": "customer"}}, {"photo": 1})
    return {"items": {r["_id"]: hashlib.md5(r["photo"].encode()).hexdigest()[:10] async for r in rows}}


@router.get("/avatars/{uid}")
async def avatar(uid: str, user: dict = Depends(current_user)):
    import base64
    u = await db.users.find_one({"_id": uid, "kind": {"$ne": "customer"}}, {"photo": 1})
    photo = (u or {}).get("photo") or ""
    head, _, data = photo.partition(",")
    if not head.startswith("data:image/") or not data:
        raise HTTPException(404, "No photo")
    media = head[5:].split(";")[0].strip().lower()
    if media not in {"image/png", "image/jpeg", "image/webp", "image/gif"}:  # never serve scripts (SVG) from an upload
        raise HTTPException(404, "No photo")
    try:
        raw = base64.b64decode(data)
    except Exception:
        raise HTTPException(404, "No photo")
    return Response(raw, media_type=media, headers={"Cache-Control": "private, max-age=86400"})


ensure_indexes = svc.ensure_indexes
