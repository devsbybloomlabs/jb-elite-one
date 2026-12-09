"""P17C: gives the office demo users something to see under My Space (assets, skills, trainings, a certification).
The P5 seed only fills the field and service staff. Safe to rerun: every row is looked up before it is added, and the
marker `seed_runs {_id: "p17c_myspace"}` stops it after the first full pass."""

from datetime import timedelta

from app.core import seq
from app.core.dates import local_today
from app.core.ids import new_id, now
from app.seed.p5_hr import _digits

SEED = "p17c"
ASSETS = {"usr_qa": [("Dell Latitude 5440", "laptop")], "usr_salesmgr": [("Lenovo ThinkPad T14", "laptop"), ("iPhone 15", "phone")],
          "usr_fin": [("Dell Latitude 5440", "laptop")], "usr_acct": [("Dell Latitude 5440", "laptop")],
          "usr_hr": [("Lenovo ThinkPad E14", "laptop")], "usr_ceo": [("iPhone 15 Pro", "phone")]}
SKILLS = {"usr_qa": {"Negotiation": 2, "Product demo": 3}, "usr_fin": {"Month-end close": 5, "Bank reconciliation": 4, "Payroll review": 3},
          "usr_acct": {"Month-end close": 3, "Bank reconciliation": 4}, "usr_hr": {"Recruitment": 4, "Labor law": 4},
          "usr_ceo": {"Negotiation": 5}}
CERTS = {"usr_qa": ("Product knowledge certification", "JB Elite Academy", -150, 215),
         "usr_salesmgr": ("Sales leadership program", "Asian Institute of Management", -400, 330),
         "usr_fin": ("Certified Public Accountant", "PRC", -3000, None),
         "usr_hr": ("Occupational safety and health", "DOLE", -500, 45)}
PRIVACY = ("Data privacy and clock-in notice", "JB Elite HR", 1, ["usr_qa", "usr_salesmgr", "usr_fin", "usr_acct", "usr_hr"])


def _ref(e: dict) -> dict:
    return {"id": e["_id"], "name": e["name"], "employee_no": e.get("employee_no")}


async def seed(db):
    if await db.seed_runs.find_one({"_id": "p17c_myspace"}):
        return
    today = local_today()
    emps = {e["user_id"]: e async for e in db.employees.find({"user_id": {"$in": list({*ASSETS, *SKILLS, *CERTS})}})}
    if not emps:
        return  # P5 people are not seeded yet: try again next start
    for uid, items in ASSETS.items():
        e = emps.get(uid)
        for name, cat in items if e else []:
            if await db.company_assets.find_one({"assigned_to.id": e["_id"], "name": name}):
                continue
            await db.company_assets.insert_one({
                "_id": new_id("ast"), "tag": await seq.next_number("AST", e["company_id"]), "company_id": e["company_id"],
                "name": name, "category": cat, "serial_no": f"SN{_digits(name + uid, 8)}", "status": "assigned",
                "assigned_to": _ref(e), "history": [{"event": "registered", "at": now(), "by": "Seed"},
                                                    {"event": "assigned", "to": _ref(e), "at": now(), "by": "Grace Lim"}],
                "created_at": now(), "seed": SEED})
    for uid, skills in SKILLS.items():
        e = emps.get(uid)
        for skill, lvl in skills.items() if e else []:
            await db.employee_skills.update_one({"employee_id": e["_id"], "skill": skill}, {"$setOnInsert": {
                "_id": new_id("skl"), "level": lvl, "company_id": e["company_id"], "updated_at": now(), "seed": SEED}}, upsert=True)
    for uid, (name, issuer, a, b) in CERTS.items():
        e = emps.get(uid)
        if not e or await db.certifications.find_one({"employee_id": e["_id"], "name": name}):
            continue
        await db.certifications.insert_one({
            "_id": new_id("crt"), "employee_id": e["_id"], "employee": _ref(e), "user_id": uid, "company_id": e["company_id"],
            "name": name, "issuer": issuer, "issued_on": (today + timedelta(days=a)).isoformat(),
            "expires_on": (today + timedelta(days=b)).isoformat() if b is not None else None,
            "alerted_at": None, "created_at": now(), "seed": SEED})
    title, provider, hours, who = PRIVACY
    if not await db.trainings.find_one({"title": title}):
        await db.trainings.insert_one({
            "_id": new_id("trn"), "title": title, "company_id": "JBE-PH", "provider": provider,
            "date": (today - timedelta(days=21)).isoformat(), "hours": hours, "skill": None, "skill_level": 1,
            "attendees": [{**_ref(emps[u]), "status": "completed"} for u in who if u in emps], "created_at": now(), "seed": SEED})
    await db.seed_runs.update_one({"_id": "p17c_myspace"}, {"$set": {"at": now()}}, upsert=True)
