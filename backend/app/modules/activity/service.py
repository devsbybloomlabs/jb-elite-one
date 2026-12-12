"""The activity stream behind Home, customer Stories and tag pages (P11, Squadzip reference).

Every work event becomes a post: a visit check-in or report, a clock-in, a task, a deal moving stage, or a free story
someone writes. Other modules post only through `post()` from their own write points; a post that fails is logged and
dropped, never failing the business write that caused it.

Ziptags are stored on each post as {slug, type, label}. Company, person and product tags come from typed records
(customer code, user id, SKU), so they never drift from the records; activity tags (#phone_call) are free words, with
a suggested list in the `activity_tags` rule."""

import logging
import re

from app import rules
from app.core import events
from app.core.db import db
from app.core.ids import new_id, now
from app.core.rbac import MODULE_KEYS, can
from app.modules.activity.rules import DEFAULT_FEED
from app.modules.common import actor

log = logging.getLogger(__name__)

KINDS = {"story", "visit_checkin", "visit_report", "clock", "task", "opp_stage", "expense", "ticket", "after_work", "task_assigned"}
VISIBILITY = {"everyone", "team", "private"}
HASHTAG = re.compile(r"(?<![\w#])#([A-Za-z][A-Za-z0-9_]{1,40})")


async def feed_rule() -> dict:
    stored = await rules.get("activity_feed", {}) or {}
    # kinds added later keep their default audience when the stored rule predates them
    return {**DEFAULT_FEED, **stored, "visibility": {**DEFAULT_FEED["visibility"], **(stored.get("visibility") or {})}}


# Words the code itself tags posts with. Posts written before tags carried `auto` get it on read from this list.
SYSTEM_TAG_WORDS = {"lost_order", "proposal_sent", "face_to_face", "sales_activity", "expense_report", "attendance"}


def with_auto(tags: list[dict] | None) -> list[dict]:
    """Mark the system's own tags `auto` on posts stored before the flag existed (no data is rewritten)."""
    res = []
    for t in tags or []:
        w = (t.get("label") or "").lower()
        if t.get("type") == "activity" and not t.get("auto") and (w in SYSTEM_TAG_WORDS or w.startswith("stage_")):
            t = {**t, "auto": True}
        res.append(t)
    return res


def activity_tag(word: str, auto: bool = False) -> dict:
    """`auto` marks a tag the system or a report template put on the post (#Proposal_Sent), so the feed can show it
    as words ("#Proposal sent"); a tag a person typed keeps exactly what they typed."""
    word = word.strip().lstrip("#")
    tag = {"slug": f"activity:{word.lower()}", "type": "activity", "label": word}
    return {**tag, "auto": True} if auto else tag


def company_tag(code: str, name: str | None = None) -> dict:
    return {"slug": f"company:{code}", "type": "company", "label": name or code}


def person_tag(uid: str, name: str | None = None) -> dict:
    return {"slug": f"person:{uid}", "type": "person", "label": name or uid}


def product_tag(sku: str, name: str | None = None) -> dict:
    return {"slug": f"product:{sku}", "type": "product", "label": name or sku}


def event_tag(name: str) -> dict:
    """P23 (SOP step 6: "activity, person, event, product, company"): an event ziptag such as a trade show, an
    installation and qualification, or a training. Free words like activity tags, kept as their own type."""
    label = re.sub(r"\s+", " ", name.strip().lstrip("#"))[:60]
    return {"slug": f"event:{re.sub(r'[^a-z0-9]+', '_', label.lower()).strip('_')}", "type": "event", "label": label}


def hashtags(text: str | None) -> list[dict]:
    return [activity_tag(w) for w in HASHTAG.findall(text or "")]


def dedupe(tags: list[dict]) -> list[dict]:
    seen, outl = set(), []
    for t in tags:
        if t and t["slug"] not in seen:
            seen.add(t["slug"])
            outl.append(t)
    return outl


async def post(kind: str, *, user: dict, module: str, company_id: str | None, body: str | None = None,
               title: str | None = None, customer: dict | None = None, geo: dict | None = None,
               refs: list[dict] | None = None, tags: list[dict] | None = None, mentions: list[dict] | None = None,
               visibility: str | None = None, attachments: list[dict] | None = None, report: dict | None = None,
               via: str = "web", key: str | None = None, at=None, offline: dict | None = None) -> dict | None:
    """Write one post. `key` makes it idempotent (a hook or backfill run twice posts once). Never raises."""
    try:
        if kind not in KINDS:
            raise ValueError(f"unknown kind {kind}")
        if key and await db.activity.find_one({"key": key}, {"_id": 1}):
            return None
        vis = visibility or (await feed_rule())["visibility"].get(kind, "everyone")
        all_tags = list(tags or [])
        if customer and customer.get("code"):
            all_tags.insert(0, company_tag(customer["code"], customer.get("name")))
        all_tags += [person_tag(m["id"], m.get("name")) for m in mentions or []]
        all_tags += hashtags(body)
        role = await db.roles.find_one({"_id": (user.get("role_ids") or [None])[0]}, {"name": 1})
        doc = {"_id": new_id("act"), "kind": kind, "module": module, "company_id": company_id,
               "actor": {**actor(user), "role": (role or {}).get("name"), "department": user.get("department")},
               "at": at or now(), "title": title, "body": body, "geo": geo, "visibility": vis if vis in VISIBILITY else "everyone",
               "customer_code": (customer or {}).get("code"), "customer_name": (customer or {}).get("name"),
               "refs": refs or [], "tags": dedupe(all_tags), "mentions": mentions or [], "attachments": attachments or [],
               "report": report, "via": via if via in {"web", "android", "ios"} else "web", "comment_count": 0}
        if key:
            doc["key"] = key
        if offline:  # P20: done offline; the feed says "Sent offline, delivered ..."
            doc["offline"] = offline
        await db.activity.insert_one(doc)
        announce("post", doc["_id"], actor_id=doc["actor"]["id"], kind=kind)
        return doc
    except Exception:  # the feed is a view; it must never break the write that caused it
        log.exception("activity post failed: %s", kind)
        return None


async def visible_filter(user: dict) -> dict:
    """Mongo filter for the posts this user may see (see DEFAULT_FEED for the three audiences)."""
    viewable = ["activity"] + [m for m in MODULE_KEYS if await can(user, m, "view")]
    approvers = [m for m in viewable if m != "activity" and await can(user, m, "approve")]
    companies = user.get("company_ids") or []
    scope = {} if "*" in companies else {"company_id": {"$in": companies + [None]}}
    audiences = [{"visibility": "everyone", "module": {"$in": viewable}},
                 {"visibility": "team", "module": {"$in": approvers}}]
    if user.get("department"):  # a free story shared with "team" reaches the poster's department
        audiences.append({"visibility": "team", "module": "activity", "actor.department": user["department"]})
    shared = {"$or": audiences}
    return {"$or": [{"actor.id": user["_id"]}, {"mentions.id": user["_id"]},
                    {"$and": [scope, shared]} if scope else shared]}


def announce(event: str, pid: str, **data):
    """Tell every open live stream whose person may see this post (the same test the feed uses)."""
    async def may_see(user: dict) -> bool:
        return bool(await db.activity.find_one({"_id": pid, **await visible_filter(user)}, {"_id": 1}))
    events.publish(event, {"post_id": pid, **data}, check=may_see)


def geo_of(lat=None, lng=None, accuracy_m=None, near: str | None = None) -> dict | None:
    if lat is None or lng is None:
        return None
    return {"lat": lat, "lng": lng, "accuracy_m": accuracy_m, "near": near}


async def ensure_indexes():
    await db.activity.create_index([("at", -1)])
    await db.activity.create_index([("customer_code", 1), ("at", -1)])
    await db.activity.create_index([("tags.slug", 1), ("at", -1)])
    await db.activity.create_index([("actor.id", 1), ("at", -1)])
    await db.activity.create_index("key", unique=True, partialFilterExpression={"key": {"$type": "string"}})
    await db.activity_comments.create_index([("post_id", 1), ("at", 1)])
    await db.activity_reactions.create_index([("post_id", 1), ("user_id", 1), ("type", 1)], unique=True)
    await db.outbox_receipts.create_index("client_uuid", unique=True)
    await db.geofences.create_index([("company_id", 1), ("active", 1)])
