"""P7 machine AI seed (Agent B): 30 days of synthetic machine logs for six seeded handlers, through the same parsers
and upload path as a real USB upload. Rows carry `seed: "p7"`.

- first TH-9100 (JBE-PH): deteriorating PPJ with belt slip alarms, plus three past SPR-BELT-TH replacements so the
  parts lifecycle blends observed intervals with the rule (MAI-04)
- first TH-5800 (JBE-PH): recurring E-114 pick head vacuum alarm
- the rest healthy or mildly recurring, across companies
Returns None (retry on next start) until the P1 installed base exists."""

from datetime import date, datetime, time, timedelta, timezone

from app.core.dates import local_today
from app.core.ids import new_id, now
from app.integrations.machines import synth
from app.modules.common import AI_USER

SEED = "p7"
PLAN = [  # (model, company preference, profile)
    ("TH-9100", "JBE-PH", "deteriorating"),
    ("TH-5800", "JBE-PH", "recurring"),
    ("TH-3200", "JBE-PH", "healthy"),
    ("TH-5800", "JBE-TH", "healthy"),
    ("TH-9100", "JBE-SG", "healthy"),
    ("TH-3200", "JBE-TH", "recurring"),
]
SKIP = {"TH-5800-0100979"}  # the P6 E2E machine keeps its own state


async def _pick(db, model: str, company: str, taken: set) -> dict | None:
    q = {"serial_no": {"$regex": f"^{model}-", "$nin": list(taken | SKIP)}, "test": {"$ne": True}}
    eq = await db.installed_equipment.find_one({**q, "company_id": company}, sort=[("serial_no", 1)])
    return eq or await db.installed_equipment.find_one(q, sort=[("serial_no", 1)])


async def _part_history(db, eq: dict):
    today = local_today()
    for i, back in enumerate((400, 250, 110)):
        end = datetime.combine(today - timedelta(days=back), time(11, 0), tzinfo=timezone.utc)
        await db.service_reports.update_one({"work_order_id": f"wo_p7_{eq['serial_no']}_{i}"}, {"$setOnInsert": {
            "_id": new_id("rpt"), "number": f"SR-P7-{i + 1:03d}", "type": "repair", "ticket_id": None,
            "engineer": {"id": "usr_fse_ph", "name": "Arnel Torres"}, "customer_code": eq["customer_code"],
            "company_id": eq["company_id"], "serial_no": eq["serial_no"], "model": eq.get("model"),
            "repair_start": end - timedelta(hours=2), "repair_end": end, "duration_minutes": 120,
            "findings": "Input shuttle belt stretched, slipping under load.", "actions": "Replaced the drive belt.",
            "root_cause": "Belt wear", "severity": "major", "fixed": True,
            "parts_used": [{"sku": "SPR-BELT-TH", "qty": 1, "description": "Drive belt, TH series"}],
            "summary": "Replaced the input shuttle drive belt (history, synthetic).",
            "digest_date": end.date().isoformat(), "created_at": end, "seed": SEED}}, upsert=True)


async def seed(db):
    from app.modules.service import machine_ai
    if await db.machine_uploads.find_one({"seed": SEED}, {"_id": 1}):
        return True
    if not await db.installed_equipment.find_one({"serial_no": {"$regex": "^TH-"}}, {"_id": 1}):
        return None
    start = now() - timedelta(days=30)
    taken: set = set()
    for model, company, profile in PLAN:
        eq = await _pick(db, model, company, taken)
        if not eq:
            continue
        taken.add(eq["serial_no"])
        if profile == "deteriorating":
            await _part_history(db, eq)
        data = synth.csv_for(model, start, days=30, profile=profile, seed=eq["serial_no"])
        await machine_ai.ingest(eq, f"{eq['serial_no']}-{start.date().isoformat()}.csv", "text/csv", data, "usb",
                                AI_USER, seed=SEED)
        await machine_ai.refresh_health(eq)
    return bool(taken)
