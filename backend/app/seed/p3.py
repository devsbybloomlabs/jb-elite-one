"""P3 synthetic field sales data: customer map pins, territories, a visit history behind past POs, recent visits
(one with confirmed minutes, one with a draft), planned visits for today, then visit-to-PO matching.
Runs only when the visits collection is empty. Minutes come from the mock rules, never the model."""

import random
import struct
import zlib
from datetime import date, datetime, time, timedelta, timezone

from motor.motor_asyncio import AsyncIOMotorGridFSBucket

from app.ai import mock_rules, safety
from app.ai.transcribe import mock_transcript
from app.core.dates import local_today
from app.core.ids import new_id, now
from app.modules.common import AI_USER

# code -> (lat, lng) in each customer's industrial zone (synthetic placement)
PINS = {
    "CUS-0001": (14.2960, 121.0630),  # Laguna Technopark, Binan
    "CUS-0002": (14.1950, 121.1240),  # LISP, Calamba
    "CUS-0003": (14.4130, 120.8640),  # Cavite EPZ, Rosario
    "CUS-0004": (10.3080, 123.9800),  # Mactan EPZ, Cebu
    "CUS-0005": (13.9930, 121.1550),  # Lima Technology Center, Batangas
    "CUS-0006": (15.1800, 120.5450),  # Clark Freeport
    "CUS-0007": (13.7230, 100.7470),  # Lat Krabang, Bangkok
    "CUS-0008": (14.3150, 100.6270),  # Rojana, Ayutthaya
    "CUS-0009": (13.4170, 101.0110),  # Amata City, Chonburi
    "CUS-0010": (1.3330, 103.7400),   # Jurong
    "CUS-0011": (1.2830, 103.8600),   # Marina
    "CUS-0012": (1.4370, 103.7860),   # Woodlands
}
TERRITORIES = [  # name, company, rep id, countries, customer codes, colour
    ("South Luzon", "JBE-PH", "usr_rep_ph", ["PH"], ["CUS-0001", "CUS-0002", "CUS-0003", "CUS-0005"], "#1F99DD"),
    ("North Luzon and Visayas", "JBE-PH", "usr_salesmgr", ["PH"], ["CUS-0004", "CUS-0006"], "#7C5CFF"),
    ("Thailand", "JBE-TH", "usr_rep_th", ["TH"], [], "#F5A524"),
    ("Singapore", "JBE-SG", "usr_rep_sg", ["SG"], [], "#17C964"),
]
OWNER_IDS = {"rep.ph@jbelite.demo": "usr_rep_ph", "rep.th@jbelite.demo": "usr_rep_th", "rep.sg@jbelite.demo": "usr_rep_sg"}
PURPOSES = ["Quarterly business review", "Change kit trial follow-up", "Handler uptime review", "New line ramp planning",
            "Contactor yield issue", "Spare parts stocking plan"]


def placeholder_photo(rgb: tuple[int, int, int], w: int = 160, h: int = 120) -> bytes:
    """A small PNG (vertical gradient) standing in for an arrival photo."""
    rows = b"".join(b"\x00" + bytes([max(0, c - y // 3) for c in rgb]) * w for y in range(h))

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows, 9)) + chunk(b"IEND", b""))


def _jitter(rng: random.Random, lat: float, lng: float, metres: float) -> tuple[float, float]:
    d = metres / 111_000
    return round(lat + rng.uniform(-d, d), 6), round(lng + rng.uniform(-d, d), 6)


async def _photo(db, bucket, company_id: str, vid: str, rgb, t) -> dict:
    data = placeholder_photo(rgb)
    meta = {"module": "field", "entity": "visit", "entity_id": vid, "kind": "arrival_photo", "company_id": company_id,
            "content_type": "image/png", "uploaded_by": {"id": "system", "name": "System"}, "uploaded_at": t}
    fid = await bucket.upload_from_stream("arrival.png", data, metadata=meta)
    return {"id": str(fid), "name": "arrival.png", "kind": "arrival_photo", "size": len(data),
            "content_type": "image/png", "uploaded_at": t, "uploaded_by": meta["uploaded_by"]}


async def seed_p3(db):
    if await db.visits.count_documents({}) or not await db.customers.count_documents({}):
        return
    rng = random.Random(33)
    t0 = now()
    bucket = AsyncIOMotorGridFSBucket(db, bucket_name="files")
    for code, (lat, lng) in PINS.items():
        await db.customers.update_one({"code": code, "lat": None}, {"$set": {"lat": lat, "lng": lng, "pin_source": "seed"}})
    users = {u["_id"]: {"id": u["_id"], "name": u["name"]} async for u in db.users.find({}, {"name": 1})}
    if not await db.territories.count_documents({}):
        await db.territories.insert_many([
            {"_id": new_id("ter"), "name": n, "company_id": co, "rep": users.get(rep), "countries": ct,
             "customer_codes": codes, "color": col, "placeholder": True, "created_at": t0, "updated_at": t0}
            for n, co, rep, ct, codes, col in TERRITORIES])
    customers = {c["code"]: c async for c in db.customers.find({"code": {"$in": list(PINS)}})}
    counters: dict[str, int] = {}

    def number(company_id: str, year: int) -> str:
        counters[company_id] = counters.get(company_id, 0) + 1
        return f"VIS-{company_id.split('-')[1]}-{year}-S{counters[company_id]:03d}"

    photos = {"JBE-PH": (31, 153, 221), "JBE-TH": (245, 165, 36), "JBE-SG": (23, 201, 100)}
    visits = []

    async def visit(cust: dict, at: datetime, *, status="completed", off_site=False, purpose=None, rep=None) -> dict:
        rep = rep or users.get(OWNER_IDS.get(cust.get("account_owner_email"), "usr_salesmgr"))
        vid = new_id("vis")
        lat, lng = cust.get("lat") or PINS[cust["code"]][0], cust.get("lng") or PINS[cust["code"]][1]
        checkin = None
        if status != "planned":
            clat, clng = _jitter(rng, lat, lng, 2500 if off_site else 120)
            from app.modules.field.common import distance_m
            dist = round(distance_m(clat, clng, lat, lng))
            checkin = {"at": at, "lat": clat, "lng": clng, "accuracy_m": rng.choice([8, 12, 20, 35]), "distance_m": dist,
                       "in_radius": dist <= 500, "radius_m": 500, "pin_set": False,
                       "photo": await _photo(db, bucket, cust["company_id"], vid, photos[cust["company_id"]], at)}
        doc = {"_id": vid, "number": number(cust["company_id"], at.year), "company_id": cust["company_id"],
               "customer_code": cust["code"], "customer_name": cust["name"], "country": cust.get("country"), "rep": rep,
               "purpose": purpose or rng.choice(PURPOSES), "planned_at": at, "status": status, "checkin": checkin,
               "checkout_at": at + timedelta(minutes=rng.randint(40, 120)) if status == "completed" else None,
               "recording": None, "transcript": None, "notes": None, "minutes": None, "minutes_status": "none",
               "created_items": {}, "created_by": rep, "created_at": at - timedelta(days=2), "updated_at": at,
               "seed": True}
        visits.append(doc)
        return doc

    # field work behind most past POs (the rest stay windfall)
    async for so in db.sales_orders.find({"history": True}, {"customer_code": 1, "po_date": 1}):
        cust = customers.get(so["customer_code"])
        if not cust or rng.random() > 0.62:
            continue
        po = datetime.combine(date.fromisoformat(so["po_date"]), time(9), tzinfo=timezone.utc)
        await visit(cust, po - timedelta(days=rng.randint(5, 45), hours=rng.randint(0, 6)))
    # recent visits, one off-site
    for i, code in enumerate(["CUS-0001", "CUS-0003", "CUS-0007", "CUS-0010", "CUS-0002", "CUS-0008", "CUS-0011"]):
        await visit(customers[code], t0 - timedelta(days=3 + i * 6, hours=2), off_site=(i == 4))
    # demo minutes: one confirmed (opportunity, tasks, forecast created), one draft waiting for the rep
    confirmed = await visit(customers["CUS-0005"], t0 - timedelta(days=1, hours=3), purpose="New line ramp planning")
    draft = await visit(customers["CUS-0006"], t0 - timedelta(hours=5), status="checked_in",
                        purpose="Handler uptime review")
    # planned for today and tomorrow so the check-in flow can be shown
    today9 = datetime.combine(local_today(), time(1), tzinfo=timezone.utc)  # 09:00 Manila
    await visit(customers["CUS-0002"], today9, status="planned", purpose="Change kit trial follow-up")
    await visit(customers["CUS-0003"], today9 + timedelta(days=1), status="planned", purpose="Contactor yield issue")
    await visit(customers["CUS-0009"], today9 + timedelta(days=1), status="planned", purpose="Quarterly business review")
    await db.visits.insert_many(visits)

    from app.modules.field.visits import MinutesIn, _create_items
    for v, hint in ((confirmed, "We agreed to run a trial of the new contactor on line 2."), (draft, None)):
        text = mock_transcript(v["customer_name"], hint)
        data = mock_rules.visit_minutes("Equipment due: none\n" + safety.untrusted(text, "visit transcript"))
        minutes = MinutesIn.model_validate(data).model_dump() | {"confidence": data["confidence"], "drafted_at": t0}
        await db.visits.update_one({"_id": v["_id"]}, {"$set": {
            "transcript": text, "minutes": minutes, "minutes_status": "draft"}})
    made = await _create_items(confirmed, (await db.visits.find_one({"_id": confirmed["_id"]}))["minutes"],
                               AI_USER, t0)
    await db.visits.update_one({"_id": confirmed["_id"]}, {"$set": {
        "minutes_status": "confirmed", "created_items": made, "minutes.confirmed_at": t0,
        "minutes.confirmed_by": confirmed["rep"]}})

    from app.modules.field.matching import run_all
    await run_all(full=True)
