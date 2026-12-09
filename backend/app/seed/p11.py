"""P11 activity feed backfill: turns recent visits, confirmed minutes, clock-ins, deal stage changes and done tasks
into feed posts, so Home is not empty on the first day. Each post has a key, so a rerun adds nothing; the slice is
marked done in `seed_runs {_id: "p11_activity"}`. `scripts/reset_p11.py` removes the marker and the posts.

Works on real data too: after an import, delete the marker and restart to backfill once more."""

from datetime import timedelta

from app.core.ids import now
from app.modules.activity import service as activity
from app.modules.activity.service import activity_tag

DAYS = 45
STAGE_LABELS = {"lead": "Lead", "rfq": "RFQ received", "quoted": "Quoted", "won": "PO received", "lost": "Lost"}


async def _user(db, cache: dict, uid: str | None) -> dict | None:
    if not uid:
        return None
    if uid not in cache:
        cache[uid] = await db.users.find_one({"_id": uid}, {"name": 1, "role_ids": 1, "department": 1, "company_ids": 1})
    return cache[uid]


async def backfill(db) -> int:
    since = now() - timedelta(days=DAYS)
    users: dict = {}
    n = 0
    addr = {}
    async for v in db.visits.find({"checkin.at": {"$gte": since}}).sort("checkin.at", 1).limit(3000):
        u = await _user(db, users, v["rep"]["id"])
        if not u:
            continue
        code = v["customer_code"]
        if code not in addr:
            addr[code] = ((await db.customers.find_one({"code": code}, {"address": 1})) or {}).get("address")
        ci = v["checkin"]
        cust = {"code": code, "name": v["customer_name"]}
        ref = [{"type": "visit", "id": v["_id"], "label": v["number"], "link": f"/field/visits/{v['_id']}"}]
        if await activity.post("visit_checkin", user=u, module="field", company_id=v["company_id"],
                               title=f"Checked in at {v['customer_name']}", body=v.get("purpose"), customer=cust,
                               geo=activity.geo_of(ci.get("lat"), ci.get("lng"), ci.get("accuracy_m"), addr[code] or v["customer_name"]),
                               refs=ref, tags=[activity_tag("Face_to_face")],
                               attachments=[ci["photo"]] if ci.get("photo") else [], key=f"visit_checkin:{v['_id']}",
                               at=ci["at"]):
            n += 1
        m = v.get("minutes") or {}
        if v.get("minutes_status") == "confirmed" and m.get("summary"):
            fields = [{"key": "discussed", "label": "Discussed", "value": m.get("discussed") or []},
                      {"key": "decisions", "label": "Decisions", "value": m.get("decisions") or []},
                      {"key": "actions", "label": "Action items", "value": [a["text"] for a in m.get("action_items") or []]}]
            if await activity.post("visit_report", user=u, module="field", company_id=v["company_id"],
                                   title=f"Visit report: {v['customer_name']}", body=m["summary"], customer=cust, refs=ref,
                                   tags=[activity_tag("Sales_Activity")],
                                   report={"template_key": "visit_minutes", "label": "Minutes of meeting",
                                           "tag": "Sales_Activity", "fields": [f for f in fields if f["value"]]},
                                   key=f"visit_report:{v['_id']}", at=m.get("confirmed_at") or v.get("checkout_at") or ci["at"]):
                n += 1
    async for o in db.opportunities.find({"stage_changed_at": {"$gte": since}, "stage": {"$in": ["quoted", "won", "lost"]}}).limit(2000):
        u = await _user(db, users, (o.get("owner") or {}).get("id"))
        if not u:
            continue
        stage = o["stage"]
        if await activity.post("opp_stage", user=u, module="sales", company_id=o["company_id"],
                               title=f"{o['title']}: moved to {STAGE_LABELS[stage]}",
                               body=o.get("lost_reason") if stage == "lost" else None,
                               customer={"code": o.get("customer_code"), "name": o.get("customer_name")},
                               refs=[{"type": "opportunity", "id": o["_id"], "label": o.get("number") or o["title"],
                                      "link": f"/intel/deals?opp={o['_id']}"}],
                               tags=[activity_tag({"quoted": "Proposal_Sent", "lost": "lost_order"}.get(stage, "Stage_won"))],
                               key=f"opp_stage:{o['_id']}:{stage}", at=o["stage_changed_at"]):
            n += 1
    async for a in db.attendance.find({"time_in": {"$gte": now() - timedelta(days=7)}, "user_id": {"$ne": None}}).limit(2000):
        u = await _user(db, users, a.get("user_id"))
        if u and await activity.post("clock", user=u, module="hr", company_id=a.get("company_id"), title="Clocked in",
                                     geo=a.get("clock_in_geo"), tags=[activity_tag("Attendance")],
                                     attachments=[a["clock_in_photo"]] if (a.get("clock_in_photo") or {}).get("id") else [],
                                     key=f"clock:{a['_id']}:in", at=a["time_in"]):
            n += 1
    async for t in db.tasks.find({"status": "done", "done_at": {"$gte": since}, "done_by": {"$ne": None}}).limit(2000):
        u = await _user(db, users, (t.get("done_by") or {}).get("id"))
        if not u:
            continue
        cust = await db.customers.find_one({"code": t["customer_code"]}, {"code": 1, "name": 1}) if t.get("customer_code") else None
        if await activity.post("task", user=u, module="comms", company_id=t.get("company_id"), title=f"Completed: {t['title']}",
                               customer=cust, refs=[{"type": "task", "id": t["_id"], "label": t["title"], "link": "/comms/tasks"}],
                               key=f"task_done:{t['_id']}", at=t["done_at"]):
            n += 1
    return n


async def seed_p11(db):
    if await db.seed_runs.find_one({"_id": "p11_activity"}):
        return
    n = await backfill(db)
    await db.seed_runs.update_one({"_id": "p11_activity"}, {"$set": {"at": now(), "posts": n}}, upsert=True)
