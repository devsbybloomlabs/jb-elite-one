"""Dev/demo only: rebuild the database as a clean, believable demo. Drops the whole database, reseeds every phase, then
adds what a demo needs on top: realistic names and profile photos, office geofences, a week of clock-ins with photos at
those offices, and a week of feed activity (stories, reports, comments, reactions). Dates are relative to today, there are
no test leftovers, and the demo super admin gets an employee record so clock-in works for them too.

    cd backend && .venv/bin/python -m scripts.demo_reset            # asks before wiping
    cd backend && .venv/bin/python -m scripts.demo_reset --yes      # no prompt (scripts, no terminal)
    cd backend && .venv/bin/python -m scripts.demo_reset --i-know-this-wipes <db>   # for a DB name without dev/demo

It refuses to run when DB_NAME has no "dev" or "demo" in it (unless the flag above repeats the exact name), when
APP_ENV, a host name, the Mongo URL or the public URLs look like staging or production, or when DEMO_LOGIN is off. Stop a
running backend that uses the same database first. Needs Pillow (already in the dev venv) for the generated pictures.
"""

import asyncio
import os
import random
import socket
import sys
from datetime import datetime, time, timedelta

BAD_WORDS = ("staging", "stage.", "prod", "emergent", "mongodb.net", "preview", "azure", "amazonaws")
RENAMES = {  # generic seeded names become people (ids stay, so logins and tests keep working)
    "usr_admin": "Alex Rivera", "usr_qa": "Dana Ramos", "usr_fin": "Elena Cortez", "usr_salesmgr": "Marco Dela Cruz",
}

OFFICES = {  # company -> (name, lat, lng, radius m)
    "JBE-PH": ("JB Elite Philippines office, Rosario, Cavite", 14.4150, 120.8620, 160),
    "JBE-TH": ("JB Elite Thailand office, Bang Na, Bangkok", 13.6677, 100.6043, 160),
    "JBE-SG": ("JB Elite Singapore office, Jurong East", 1.3331, 103.7436, 140),
    "JBE-US": ("JB Elite USA office, San Jose", 37.3688, -121.9230, 160),
}


def refuse(why: str):
    print(f"Refusing to wipe: {why}")
    sys.exit(2)


def guard(argv: list[str]):
    """Checked before anything connects. The flag only unlocks the database-name rule, never the staging/production ones."""
    from app.core import config
    name = config.DB_NAME or ""
    flag = argv[argv.index("--i-know-this-wipes") + 1] if "--i-know-this-wipes" in argv and argv.index("--i-know-this-wipes") + 1 < len(argv) else None
    if not any(w in name.lower() for w in ("dev", "demo")) and flag != name:
        refuse(f'DB_NAME "{name}" has no "dev" or "demo" in it. Repeat the name with --i-know-this-wipes {name} to allow it.')
    app_env = os.environ.get("APP_ENV", "").lower()
    if app_env in ("staging", "stage", "production", "prod", "live"):
        refuse(f"APP_ENV is {app_env}")
    seen = " ".join([socket.gethostname(), config.MONGO_URL, os.environ.get("CORS_ORIGINS", ""),
                     os.environ.get("PORTAL_BASE_URL", ""), os.environ.get("REACT_APP_BACKEND_URL", "")]).lower()
    for w in BAD_WORDS:
        if w in seen:
            refuse(f'a host name or URL contains "{w}", which looks like staging or production')
    if not config.DEMO_LOGIN:
        refuse("DEMO_LOGIN is off; demo environments run with it on, staging and production must not")
    if "--yes" not in argv:
        if not sys.stdin.isatty():
            refuse("no terminal to ask on; add --yes")
        if input(f'This DROPS the database "{name}" and rebuilds the demo. Type the name to continue: ').strip() != name:
            refuse("name not confirmed")
    return name


def at(day, hhmm: str, tz, cap: datetime | None = None) -> datetime:
    h, m = (int(x) for x in hhmm.split(":"))
    t = datetime.combine(day, time(h, m), tz)
    return min(t, cap) if cap else t


async def save_image(db, data: bytes, name: str, *, entity: str, entity_id: str, kind: str, company_id, when, who):
    from app.core.files import bucket
    meta = {"module": "demo", "entity": entity, "entity_id": entity_id, "kind": kind, "company_id": company_id,
            "content_type": "image/jpeg", "uploaded_by": who, "uploaded_at": when}
    fid = await bucket.upload_from_stream(name, data, metadata=meta)
    return {"id": str(fid), "name": name, "kind": kind, "size": len(data), "content_type": "image/jpeg",
            "uploaded_at": when, "uploaded_by": who}


async def add_admin_employee(db) -> bool:
    from app.modules.hr.employees import create_employee, ensure_departments
    if await db.employees.find_one({"user_id": "usr_admin"}):
        return False
    u = await db.users.find_one({"_id": "usr_admin"})
    await ensure_departments("JBE-PH")
    ceo = await db.employees.find_one({"user_id": "usr_ceo"}, {"_id": 1})
    await create_employee({"name": u["name"], "email": u["email"], "company_id": "JBE-PH", "department": "Management",
                           "position": "Systems Administrator", "hire_date": "2022-03-14", "employment_type": "regular",
                           "status": "active", "user_id": "usr_admin", "manager_id": (ceo or {}).get("_id"),
                           "pay": {"basis": "monthly", "base_minor": 9_000_000, "allowances": []}}, None, seed="demo")
    return True


async def add_geofences(db):
    from app.core.ids import new_id, now
    for cid, (name, lat, lng, radius) in OFFICES.items():
        await db.geofences.insert_one({"_id": new_id("gf"), "name": name, "type": "office", "company_id": cid, "lat": lat,
                                       "lng": lng, "radius_m": radius, "polygon": None, "roles": [], "customer_code": None,
                                       "active": True, "created_by": {"id": "usr_hr", "name": "Grace Lim"}, "created_at": now()})


async def free_today_for_demo_buttons(db) -> int:
    """The one-click demo accounts start today not clocked in, so a presenter can show clock-in (Angelo, 2026-12-09).
    Their earlier days and everyone else's today stay, so Who's in still looks alive."""
    from app.core.dates import local_today
    from app.seed.org import DEMO_ACCOUNTS
    today = local_today().isoformat()
    rows = [a async for a in db.attendance.find({"user_id": {"$in": DEMO_ACCOUNTS}, "date": today}, {"_id": 1})]
    for a in rows:
        await db.activity.delete_many({"kind": "clock", "key": {"$regex": f"^clock:{a['_id']}:"}})
    if rows:
        await db.attendance.delete_many({"_id": {"$in": [a["_id"] for a in rows]}})
    return len(rows)


async def add_profile_photos(db, media) -> int:
    import base64
    n = 0
    async for u in db.users.find({"kind": {"$ne": "customer"}}, {"_id": 1}):
        url = "data:image/jpeg;base64," + base64.b64encode(media.avatar(u["_id"])).decode()
        await db.users.update_one({"_id": u["_id"]}, {"$set": {"photo": url}})
        n += 1
    return n


async def add_clockins(db, media) -> int:
    """Photos, places and the privacy acceptance for the last week of clock-ins; today's row for most people."""
    from app.core.dates import TZ, local_today
    from app.core.ids import new_id, now
    from app.modules.geo import router as geofence
    from app.modules.hr.face_check import rule as face_rule
    face = await face_rule()
    today, t_now = local_today(), now().astimezone(TZ)
    n = 0
    users = {u["_id"]: u async for u in db.users.find({"kind": {"$ne": "customer"}})}
    async for e in db.employees.find({"user_id": {"$nin": [None, ""]}}):
        u = users.get(e["user_id"])
        if not u:
            continue
        await db.users.update_one({"_id": u["_id"]}, {"$set": {"privacy": {"version": "2026-12-09", "accepted_at": now() - timedelta(days=30)}}})
        rng = random.Random(f"clock:{e['_id']}")
        name, cid = e["name"], e["company_id"]
        field = bool(set(u.get("role_ids") or []) & set(face["roles"]))
        for back in range(7, -1, -1):
            day = today - timedelta(days=back)
            att = await db.attendance.find_one({"employee_id": e["_id"], "date": day.isoformat()})
            if back == 0:
                if att or today.weekday() >= 5 or t_now.hour < 8 or rng.random() < 0.12:
                    continue  # nobody in before 8, and a few people are not in yet
                t_in = min(datetime.combine(today, time(8, 0), TZ) + timedelta(minutes=rng.randint(0, 40)), t_now - timedelta(minutes=4))
                late = max(0, int((t_in - datetime.combine(today, time(8, 30), TZ)).total_seconds() // 60))
                att = {"_id": new_id("att"), "company_id": cid, "employee_id": e["_id"], "user_id": u["_id"],
                       "employee_no": e.get("employee_no"), "employee_name": name, "department": e.get("department"),
                       "date": day.isoformat(), "time_in": t_in, "time_out": None, "hours": 0.0,
                       "late_minutes": late if late > 10 else 0, "status": "late" if late > 10 else "present",
                       "source": "self", "updated_at": now(), "seed": "demo"}
                await db.attendance.insert_one(att)
            if not att or att.get("status") not in ("present", "late") or not att.get("time_in"):
                continue
            fence = (await db.geofences.find_one({"company_id": cid, "active": True})) or {}
            outside = u["_id"] == "usr_rep_ph" and back == 2  # one visit morning that starts at the customer
            d = 0.00075 if not outside else 0.045
            lat = round(fence["lat"] + rng.uniform(-d, d), 6)
            lng = round(fence["lng"] + rng.uniform(-d, d), 6)
            acc = rng.choice([6, 8, 11, 14, 18, 25, 40])
            t_in = att["time_in"].astimezone(TZ)
            place = await geofence.describe(u, cid, lat, lng, acc) or {}
            geo = {"lat": lat, "lng": lng, "accuracy_m": acc, "at": att["time_in"], "exact": True, "approx": None,
                   "permission": "full", "source": "gps", "low_accuracy": False, "near": place.get("name"),
                   "near_inside": place.get("inside"), "near_m": place.get("distance_m"), "fence": place.get("fence")}
            jpg = media.selfie(u["_id"], back, [name, t_in.strftime("%d %b %Y, %I:%M %p"), f"{lat:.5f}, {lng:.5f} / accuracy {acc} m"])
            ref = await save_image(db, jpg, "clock-in.jpg", entity="attendance", entity_id=att["_id"], kind="clock_in_photo",
                                   company_id=cid, when=att["time_in"], who={"id": u["_id"], "name": name})
            sets = {"clock_in_photo": ref, "clock_in_geo": geo, "clock_geo": geo, "geofence": None if outside else {"id": fence.get("_id"), "name": fence.get("name")},
                    "inside_fence": not outside, "clock_in_flags": ["outside_fence"] if outside else [],
                    "clock_in_status": "flagged" if outside else "ok", "source": "self",
                    "out_of_fence_reason": "Starting the day at Cavite Test Services, then in to the office" if outside else None}
            if field:
                sets["face_check"] = {"status": "match", "confidence": round(rng.uniform(0.9, 0.98), 2), "at": att["time_in"]}
            await db.attendance.update_one({"_id": att["_id"]}, {"$set": sets})
            n += 1
    return n


async def build_feed(db, media) -> dict:
    """Wipe the backfilled feed and write the week: clock-ins (with their photos), visits and deals from the seeds, plus
    stories, template reports, comments and reactions from named people."""
    from app.core.dates import TZ, local_today
    from app.core.ids import new_id, now
    from app.modules.activity import service as svc
    from app.modules.common import actor
    from app.seed.p11 import seed_p11
    for c in ("activity", "activity_comments", "activity_reactions"):
        await db[c].delete_many({})
    await db.seed_runs.delete_one({"_id": "p11_activity"})
    await seed_p11(db)  # visits, minutes, deals, tasks and the clock-ins (now with photo and place)

    today, t_now = local_today(), now().astimezone(TZ)
    users = {u["_id"]: u async for u in db.users.find({"kind": {"$ne": "customer"}})}
    cust = {}
    async for c in db.customers.find({}, {"code": 1, "name": 1, "company_id": 1}).sort("code", 1):
        cust.setdefault(c["company_id"], []).append({"code": c["code"], "name": c["name"], "company_id": c["company_id"]})
    ph, th, sg = cust.get("JBE-PH", []), cust.get("JBE-TH", []), cust.get("JBE-SG", [])
    c_ph = lambda i: ph[i % len(ph)] if ph else None  # noqa: E731
    c_th = lambda i: th[i % len(th)] if th else None  # noqa: E731
    c_sg = lambda i: sg[i % len(sg)] if sg else None  # noqa: E731
    name_of = lambda c: (c or {}).get("name", "the customer")  # noqa: E731

    def report(key, label, tag, fields):
        return {"template_key": key, "label": label, "tag": tag, "fields": [{"key": k, "label": lb, "value": v} for k, lb, v in fields]}

    A = svc.activity_tag
    # (days back, time, user, body, customer, scene photo, tags, report)
    stories = [
        (6, "09:20", "usr_svcmgr", "Reminder: PM visits for next week are on the Service board. Please confirm your slots by Friday so I can plan the parts.", None, None, [], None),
        (6, "10:45", "usr_rep_ph", f"Good meeting with {name_of(c_ph(0))} today. They want a quote for two more handlers before month end. Draft goes out tomorrow.", c_ph(0), None, [A("Sales_Activity")], None),
        (6, "15:10", "usr_purmgr", "Supplier confirmed the socket order ships Thursday, a week earlier than promised. Logistics, please plan receiving.", None, "sockets", [], None),
        (5, "08:55", "usr_fse_ph", f"Finished the contactor swap at {name_of(c_ph(1))}. Yield is back above 98% after the recalibration. New pad set fitted.", c_ph(1), "handler", [A("Service_Activity_Report")], None),
        (5, "11:30", "usr_logmgr", "Shipment cleared at Manila port this morning. Trucking is booked for tomorrow, customers will get their updates today.", None, "parcels", [], None),
        (5, "16:05", "usr_hr", "Please read and accept the clock-in privacy notice in My Space before your next clock-in. It takes one minute.", None, None, [], None),
        (4, "09:40", "usr_rep_sg", f"Demo at {name_of(c_sg(0))} went well. They liked the new socket line and asked for pricing by Monday.", c_sg(0), "sockets", [A("Sales_Activity")], None),
        (4, "13:15", "usr_acct", "Month-end close is on track. Please submit remaining expense claims by Friday noon so they make this cycle.", None, None, [], None),
        (4, "17:00", "usr_fin", "Two overdue invoices were paid this morning. Thank you Lea for the steady follow up.", None, None, [], None),
        (3, "10:05", "usr_rep_th", f"Site walk in Bangkok with {name_of(c_th(0))} and their engineers. They need a spare nozzle kit, quote to follow.", c_th(0), "meeting", [A("Face_to_face")], None),
        (3, "14:25", "usr_qa", f"Customer asked for an updated delivery date on their order. Checked with logistics and sent them the new date by email.", c_ph(2), None, [A("Customer_Support")], None),
        (2, "08:50", "usr_ceo", "Strong week so far, team. Thank you for the extra effort on the quarter-end deliveries.", None, None, [], None),
        (2, "11:10", "usr_fse_th", f"Calibration done on two handlers at {name_of(c_th(1))}. Both pass the tri-temp check.", c_th(1), "handler", [A("Service_Activity_Report")], None),
        (1, "09:15", "usr_salesmgr", "Pipeline review at 3 pm today. Please update your deals before then, especially anything quoted more than two weeks ago.", None, None, [], None),
        (1, "15:40", "usr_purofc", "Received the pogo pin restock. Counted and shelved, stock levels are updated in Inventory.", None, "parcels", [], None),
        (0, "08:45", "usr_logofc", "Two customer deliveries out this morning, proof of delivery will be uploaded by noon.", None, "parcels", [], None),
    ]
    reports = [
        (5, "17:20", "usr_rep_ph", None, c_ph(0), report("daily_activity", "Daily activity report", "Daily_Activity_Report", [
            ("classification", "Account", ["Key account"]),
            ("remarks", "What happened today", f"Met the purchasing team at {name_of(c_ph(0))}. Agreed on handler specs, quote to follow. Dropped samples at the receiving desk.")]),
         [A("Daily_Activity_Report"), A("Key_account")]),
        (3, "17:35", "usr_rep_th", None, c_th(0), report("sales_activity", "Sales activity", "Sales_Activity", [
            ("touchpoint", "Touchpoint", ["Face to face"]), ("contacts", "Contact person(s)", "Khun Narin, Engineering"),
            ("progress", "Progress", ["Moved forward"]), ("remarks", "Remarks", "Nozzle kit quote requested. Next step is a price list on Monday.")]),
         [A("Sales_Activity"), A("Face_to_face"), A("Moved_forward")]),
        (2, "16:50", "usr_salesmgr", None, None, report("internal_meeting", "Internal meeting", "Internal_Meeting", [
            ("medium", "Medium", ["In person"]), ("agenda", "Agenda", "Q1 handler forecast and spare parts stock"),
            ("remarks", "Topics and action items", "Forecast looks healthy for handlers. Purchasing to confirm the lead time on cylinders. Service to share the PM calendar.")]),
         [A("Internal_Meeting")]),
        (1, "17:10", "usr_fse_ph", None, c_ph(1), report("service_activity", "Service activity", "Service_Activity_Report", [
            ("touchpoint", "Touchpoint", ["Face to face"]), ("remarks", "Work done", "Replaced the vacuum pad set on head 2 and recalibrated pick height. Customer signed off.")]),
         [A("Service_Activity_Report"), A("Face_to_face")]),
    ]
    comments = [  # (post index in stories, user, text, quicktag)
        (1, "usr_salesmgr", "Nice. Send me the draft before it goes out.", None), (1, "usr_rep_ph", "Will do, tomorrow morning.", None),
        (2, "usr_logmgr", "Great, I will book the receiving slot.", None), (2, "usr_logofc", "", "Noted"),
        (3, "usr_svcmgr", "", "Great job"), (3, "usr_salesmgr", "Good to hear. Can we use this as a reference at the next review?", None),
        (4, "usr_ceo", "", "Noted"), (6, "usr_salesmgr", "Please send it to me too, I will check the margin.", None),
        (6, "usr_rep_sg", "Yes, will send it tonight.", None), (8, "usr_ceo", "", "Great job"), (8, "usr_acct", "Happy to help.", None),
        (9, "usr_salesmgr", "Good. Let us get the quote out this week.", None), (11, "usr_fin", "", "Great job"),
        (11, "usr_logmgr", "Thank you all.", None), (12, "usr_svcmgr", "", "Great job"), (13, "usr_rep_ph", "On it.", None),
        (14, "usr_purmgr", "", "Noted"), (15, "usr_logmgr", "Thanks Joy.", None),
    ]
    reacts = {1: ("like", ["usr_salesmgr", "usr_ceo"]), 3: ("celebrate", ["usr_svcmgr", "usr_salesmgr", "usr_ceo"]),
              4: ("like", ["usr_ceo", "usr_rep_ph"]), 7: ("like", ["usr_fin"]), 8: ("celebrate", ["usr_ceo", "usr_acct", "usr_salesmgr"]),
              11: ("celebrate", ["usr_fin", "usr_svcmgr", "usr_salesmgr", "usr_rep_ph", "usr_fse_ph", "usr_hr"]),
              12: ("like", ["usr_svcmgr"]), 13: ("noted", ["usr_rep_ph", "usr_rep_th"])}

    posted = []

    async def write(days_back, hhmm, uid, body, customer, scene, tags, rep, key):
        u = users.get(uid)
        if not u:
            return None
        day = today - timedelta(days=days_back)
        when = at(day, hhmm, TZ, t_now - timedelta(minutes=7))
        company = (customer or {}).get("company_id") or next((c for c in u.get("company_ids", []) if c != "*"), "JBE-PH")
        files = []
        if scene:
            files.append(await save_image(db, media.scene(scene), f"{scene}.jpg", entity="activity", entity_id=key, kind="story",
                                          company_id=company, when=when, who={"id": u["_id"], "name": u["name"]}))
        doc = await svc.post("story", user=u, module="activity", company_id=company, body=body, customer=customer, tags=tags,
                             attachments=files, report=rep, key=f"demo:{key}", at=when)
        posted.append(doc)
        return doc

    for i, s in enumerate(stories):
        await write(*s, key=f"story{i}")
    for i, (db_, hm, uid, body, customer, rep, tags) in enumerate(reports):
        await write(db_, hm, uid, body, customer, None, tags, rep, key=f"report{i}")

    nc = nr = 0
    for idx, uid, text, quick in comments:
        post = posted[idx] if idx < len(posted) else None
        u = users.get(uid)
        if not post or not u:
            continue
        when = post["at"] + timedelta(minutes=random.Random(f"{idx}{uid}").randint(8, 150))
        if when > t_now:
            when = t_now - timedelta(minutes=2)
        await db.activity_comments.insert_one({"_id": new_id("acm"), "post_id": post["_id"], "author": actor(u), "body": text,
                                               "at": when, "tags": svc.hashtags(text), "quicktag": quick})
        await db.activity.update_one({"_id": post["_id"]}, {"$inc": {"comment_count": 1}})
        nc += 1
    for idx, (typ, who) in reacts.items():
        post = posted[idx] if idx < len(posted) else None
        if not post:
            continue
        for uid in who:
            await db.activity_reactions.insert_one({"_id": new_id("rct"), "post_id": post["_id"], "user_id": uid, "type": typ,
                                                    "at": post["at"] + timedelta(minutes=20)})
            nr += 1
        await db.activity.update_one({"_id": post["_id"]}, {"$set": {"reactions": {typ: len(who)}}})
    return {"posts": await db.activity.count_documents({}), "stories": len([p for p in posted if p]), "comments": nc, "reactions": nr}


async def main(argv: list[str]):
    name = guard(argv)
    from app.core.db import client, db, ensure_indexes
    from app.seed import org, seed_all
    import scripts.demo_media as media

    for i, row in enumerate(org.USERS):  # names are set before seeding so every employee, approval and post carries them
        if row[0] in RENAMES:
            org.USERS[i] = (row[0], row[1], RENAMES[row[0]], *row[3:])
    await client.drop_database(name)
    print(f"dropped {name}; seeding every phase")
    await ensure_indexes()
    await seed_all(db)
    admin = await add_admin_employee(db)
    await add_geofences(db)
    # No generated profile pictures: avatars show initials until a person uploads a real photo (Angelo, 2026-12-09)
    clocks = await add_clockins(db, media)
    feed = await build_feed(db, media)
    freed = await free_today_for_demo_buttons(db)
    from app.rules import clear_cache
    clear_cache()
    print("\nDemo database ready")
    print(f"  demo buttons      {freed} cleared for today, so clock-in can be shown")
    print(f"  database          {name}")
    print(f"  users / employees {await db.users.count_documents({})} / {await db.employees.count_documents({})}"
          f" (admin has an employee record: {'yes' if admin or await db.employees.find_one({'user_id': 'usr_admin'}) else 'no'})")
    print(f"  geofences         {await db.geofences.count_documents({})} offices")
    print(f"  clock-ins         {clocks} with photo and place in the last week")
    print(f"  feed              {feed['posts']} posts ({feed['stories']} stories and reports), {feed['comments']} comments, {feed['reactions']} reactions")
    print(f"  customers         {await db.customers.count_documents({})}, tickets {await db.tickets.count_documents({})}, "
          f"orders {await db.sales_orders.count_documents({})}, invoices {await db.invoices.count_documents({})}")
    print("  sign in           any *@jbelite.demo account with SEED_ADMIN_PASSWORD, or the one-click buttons (DEMO_LOGIN)")
    client.close()


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1:]))
