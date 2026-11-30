"""P6 seed, part A: engineer positions near their customers, service manuals in the knowledge base, ~15 service
tickets on seeded equipment in every status, and two customers with a false-urgency pattern (several past "high"
tickets fixed within hours) whose newest high ticket waits for a service manager's review. Every row carries
`seed: "p6"`. AI suggestions come from the mock rules, never the model."""

from datetime import timedelta

from app.ai import mock_rules
from app.core import seq
from app.core.ids import new_id, now
from app.modules.service import ai
from app.modules.service.common import sla_due

SEED = "p6"
ENGINEERS = {"JBE-PH": ("usr_fse_ph", "Arnel Torres"), "JBE-TH": ("usr_fse_th", "Kittisak Chai")}
POSITIONS = {  # last known pings (hours ago, lat, lng)
    "usr_fse_ph": [(6, 14.42, 120.94), (3, 14.30, 121.05), (0.5, 14.21, 121.11)],
    "usr_fse_th": [(5, 13.75, 100.52), (1, 13.70, 100.73)],
}
MANUALS = [
    ("TH-9100 jam recovery procedure", "Clear jammed units, inspect the lane and shuttle, check vacuum at the pick "
     "head (spec -60 kPa or lower) and replace SPR-VAC-PAD and SPR-SUCTION when cracked. Re-teach the pick height "
     "after replacing pads."),
    ("TH-5800 thermal chuck calibration", "Soak the chuck 20 minutes at each set point, compare against the reference "
     "probe, adjust controller offsets within 0.5C. Check chiller flow (above 4 L/min) before recalibrating."),
    ("TH-3200 kit changeover checklist", "Power down the input module, swap the change kit, run the alignment "
     "routine and a 500-unit dry run before releasing the line."),
    ("Vision alignment procedure", "Clean the lens and lighting ring, run the camera calibration with the golden "
     "unit and confirm offsets below 15 microns on all sites."),
    ("Handler homing after power loss", "Power up in order (air, main, controller), run the homing routine, check "
     "the home sensors and their cabling if an axis fails to home, and review the UPS log for repeated dips."),
]
# (customer, model key, subject, description, priority, status, days ago, fix note)
TICKETS = [
    ("CUS-0001", "TH-9100", "Jam alarm on lane 2 after kit change", "Units dropping at the pick head since the "
     "kit change this morning; vacuum alarm every few minutes.", "high", "open", 0.3, None),
    ("CUS-0003", "TH-5800", "Thermal chuck overshoots at 125C", "Chuck overshoots by 3C before settling, hot test "
     "lots failing.", "normal", "triaged", 1, None),
    ("CUS-0005", "TH-3200", "Contact yield dropped to 92%", "Open/short failures on site 3 and 4 since last week.",
     "high", "assigned", 0.5, None),
    ("CUS-0006", "TH-5800", "Vision alignment offset on QFN", "Camera reports offsets above 30 microns on QFN "
     "packages.", "normal", "in_progress", 2, None),
    ("CUS-0004", "TH-9100", "Handler will not home after power cut", "Line down. Y axis fails homing after a power "
     "dip overnight.", "critical", "in_progress", 0.6, None),
    ("CUS-0005", "TH-9100", "Belt noise on input shuttle", "Grinding noise from the input shuttle belt, no alarms "
     "yet.", "low", "on_hold", 6, None),
    ("CUS-0001", "TH-3200", "Kit changeover support for new package", "Need help switching to the new SOIC-8 "
     "change kit.", "normal", "resolved", 9, "Changeover done with the customer's team; alignment and 500-unit dry "
     "run passed."),
    ("CUS-0003", "TH-5800", "Chiller flow alarm", "Chiller flow alarm during cold test.", "high", "closed", 20,
     "Coolant low and filter clogged; refilled and replaced the filter, flow back to 5 L/min."),
    ("CUS-0004", "TH-5800", "Tester handshake timeouts", "Intermittent GPIB timeouts between handler and tester.",
     "normal", "reopened", 12, "Reseated the GPIB cable; timeouts returned two days later."),
    ("CUS-0006", "TH-3200", "Duplicate request raised by email", "Same issue as the vision ticket.", "low",
     "cancelled", 4, None),
    ("CUS-0007", "TH-5800", "Thermal soak time too long", "Soak takes 35 minutes instead of 20 at -40C.", "normal",
     "open", 0.1, None),
    ("CUS-0009", "TH-9100", "Pick head vacuum alarm", "Vacuum alarm on the pick head, line running at half speed.",
     "high", "assigned", 1, None),
    ("CUS-0007", "TH-9100", "Vision camera calibration due", "Camera calibration reminder after 6 months.", "normal",
     "resolved", 15, "Cleaned the lens, ran the camera calibration with the golden unit; offsets 8 microns."),
    ("CUS-0010", "TH-9100", "Contactor pins worn", "Visible wear on the pogo pins, yield trending down.", "normal",
     "open", 3, None),
    ("CUS-0011", "TH-5800", "Temperature drift at cold test", "Cold test reads 2C warmer than set point.", "normal",
     "triaged", 2, None),
]
FALSE_URGENCY = ["CUS-0002", "CUS-0008"]  # several "urgent" tickets that turned out minor
FU_SUBJECTS = ["Line down: handler stopped", "URGENT handler alarm", "Machine down, need engineer now",
               "Critical: units jamming"]
FU_FIXES = ["Operator had not reset the safety door interlock; reset and running.",
            "Alarm cleared after a reset; no fault found.", "Air supply valve was closed; reopened.",
            "One bent unit in the lane; cleared."]


async def _machine(db, code: str, model_key: str) -> dict | None:
    eq = await db.installed_equipment.find_one({"customer_code": code, "model": {"$regex": model_key}})
    return eq or await db.installed_equipment.find_one({"customer_code": code})


async def _ai_block(db, t: dict) -> dict:
    model = (t.get("machine") or {}).get("model")
    ctx = await ai.context(f"{t['subject']}\n{t['description']}", serial_no=t.get("serial_no"), model=model,
                           company_q={"company_id": t["company_id"]}, exclude_id=t["_id"])
    prompt = ai._prompt([f"Subject: {t['subject']}", f"Model: {model or 'unknown'}"], t["description"], "Problem", ctx)
    data = mock_rules.ticket_triage(prompt)
    return {"at": now(), "likely_causes": data["likely_causes"], "steps": data["steps"], "similar": ctx["similar"],
            "manuals": [{"id": m["id"], "title": m["title"]} for m in ctx["manuals"]], "confidence": data["confidence"],
            "outcome": "auto", "review_id": None, "machine_tickets": 0}


async def _ticket(db, cust: dict, eq: dict | None, subject: str, description: str, priority: str, status: str,
                  created, fix: str | None, ai_block: bool = True) -> dict:
    eng_id, eng_name = ENGINEERS.get(cust["company_id"], (None, None))
    who = {"id": "seed", "name": "Demo seed"}
    t = {"_id": new_id("tkt"), "number": await seq.next_number("TK", cust["company_id"]), "customer_code": cust["code"],
         "customer_name": cust["name"], "contact_id": None, "company_id": cust["company_id"], "subject": subject,
         "description": description, "priority": priority, "status": "open", "source": "staff",
         "serial_no": eq and eq["serial_no"], "machine": {"serial_no": eq["serial_no"], "model": eq.get("model")} if eq else None,
         "contract_id": None, "sla": await sla_due(created, priority, None), "assigned_to": None, "reopen_count": 0,
         "notes": [], "work_order_ids": [], "report_ids": [], "first_time_fix": None, "created_by": who,
         "created_at": created, "events": [{"at": created, "by": who, "type": "created", "source": "staff"}], "seed": SEED}
    if status == "triaged":
        t.update(status="triaged", triaged_at=created + timedelta(minutes=2))
    if status in ("assigned", "in_progress", "on_hold", "resolved", "closed", "reopened") and eng_id:
        t.update(assigned_to={"id": eng_id, "name": eng_name}, assigned_at=created + timedelta(minutes=40),
                 first_response_at=created + timedelta(minutes=40), status="assigned")
        t["events"].append({"at": t["assigned_at"], "by": who, "type": "assigned", "engineer": t["assigned_to"]})
    if status in ("in_progress", "on_hold", "resolved", "closed", "reopened") and eng_id:
        t.update(status=status if status in ("in_progress", "on_hold") else "in_progress",
                 started_at=created + timedelta(hours=2))
    if status in ("resolved", "closed", "reopened") and eng_id:
        hours = 26 if status == "resolved" else 7
        t.update(status="resolved", resolved_at=created + timedelta(hours=hours), first_time_fix=True)
        t["notes"].append({"at": t["resolved_at"], "by": {"id": eng_id, "name": eng_name}, "text": fix})
    if status == "closed":
        t.update(status="closed", closed_at=t["resolved_at"] + timedelta(hours=20))
    if status == "reopened":  # fixed, then failed again: counts against first-time fix
        t.update(status="in_progress", reopen_count=1, first_time_fix=False)
        t.pop("resolved_at", None)
        t["events"].append({"at": created + timedelta(days=2), "by": who, "type": "status", "from": "resolved",
                            "to": "in_progress", "note": "Timeouts are back"})
    if status == "cancelled":
        t.update(status="cancelled", cancelled_at=created + timedelta(hours=3))
    if ai_block:
        t["ai"] = await _ai_block(db, t)
    await db.tickets.insert_one(t)
    return t


async def seed(db):
    if await db.tickets.find_one({"seed": SEED}, {"_id": 1}):
        return
    n = now()
    if not await db.engineer_positions.find_one({"seed": SEED}, {"_id": 1}):
        rows = []
        for uid, pings in POSITIONS.items():
            u = await db.users.find_one({"_id": uid}, {"name": 1, "company_ids": 1})
            if not u:
                continue
            for hours, lat, lng in pings:
                rows.append({"_id": new_id("epos"), "user_id": uid, "name": u.get("name"),
                             "company_id": (u.get("company_ids") or [None])[0], "lat": lat, "lng": lng,
                             "accuracy_m": 25, "at": n - timedelta(hours=hours), "source": "seed", "seed": SEED})
        if rows:
            await db.engineer_positions.insert_many(rows)
    if not await db.knowledge.find_one({"seed": SEED}, {"_id": 1}):
        await db.knowledge.insert_many([
            {"_id": f"kb_p6_{i}", "title": title, "body": body, "kind": "manual", "approved": True,
             "created_by": {"id": "seed", "name": "Demo seed"}, "created_at": n, "approved_at": n, "seed": SEED}
            for i, (title, body) in enumerate(MANUALS, 1)])

    for code, model_key, subject, desc, priority, status, days, fix in TICKETS:
        cust = await db.customers.find_one({"code": code})
        if not cust:
            continue
        await _ticket(db, cust, await _machine(db, code, model_key), subject, desc, priority, status,
                      n - timedelta(days=days), fix)

    for code in FALSE_URGENCY:
        cust = await db.customers.find_one({"code": code})
        if not cust:
            continue
        eq = await _machine(db, code, "TH")
        for i, (subj, fx) in enumerate(zip(FU_SUBJECTS, FU_FIXES)):
            created = n - timedelta(days=50 - i * 12, hours=3)
            await _ticket(db, cust, eq, subj, f"{subj}. Please send someone immediately.", "high", "closed", created,
                          fx, ai_block=False)
            # fixed within a couple of hours (overrides the generic timings above)
            await db.tickets.update_one({"seed": SEED, "customer_code": code, "subject": subj}, {"$set": {
                "resolved_at": created + timedelta(hours=1, minutes=30 + i * 10),
                "closed_at": created + timedelta(hours=6)}})
        t = await _ticket(db, cust, eq, "EMERGENCY: handler stopped, line down",
                          "Handler stopped with an alarm, the whole line is waiting. Need an engineer today.",
                          "high", "open", n - timedelta(hours=1), None)
        await ai.check_false_urgency(await db.tickets.find_one({"_id": t["_id"]}))
