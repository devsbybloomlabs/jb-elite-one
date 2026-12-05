"""P1 synthetic data: customers, equipment, suppliers, stock, price lists, and records in every
pipeline stage. All names and figures are made up. Runs only when the customers collection is empty.

Live records (quotes, orders, POs) are created through the module functions themselves, so stock,
reservations and audit entries stay consistent.
"""

import random
from datetime import date, timedelta

from app.core.dates import local_today
from app.core.ids import new_id, now
from app.core.money import to_minor

LOCATIONS = [
    ("MNL-WH1", "Manila main warehouse", "PH", "JBE-PH"),
    ("CEB-WH1", "Cebu warehouse", "PH", "JBE-PH"),
    ("BKK-WH1", "Bangkok warehouse", "TH", "JBE-TH"),
    ("SIN-WH1", "Singapore warehouse", "SG", "JBE-SG"),
]

CUSTOMERS = [  # code, name, company, country, industry, currency, terms
    ("CUS-0001", "Pacific Semicon Assembly", "JBE-PH", "PH", "OSAT", "USD", 60),
    ("CUS-0002", "Laguna Microdevices", "JBE-PH", "PH", "OSAT", "USD", 45),
    ("CUS-0003", "Cavite Test Services", "JBE-PH", "PH", "Test house", "PHP", 30),
    ("CUS-0004", "Visayas Circuit Works", "JBE-PH", "PH", "PCBA", "PHP", 30),
    ("CUS-0005", "Batangas Power Devices", "JBE-PH", "PH", "IDM", "USD", 60),
    ("CUS-0006", "Clark Opto Packaging", "JBE-PH", "PH", "OSAT", "USD", 45),
    ("CUS-0007", "Chao Phraya Semiconductor", "JBE-TH", "TH", "OSAT", "USD", 60),
    ("CUS-0008", "Ayutthaya Electronics", "JBE-TH", "TH", "EMS", "THB", 30),
    ("CUS-0009", "Eastern Seaboard Devices", "JBE-TH", "TH", "IDM", "USD", 45),
    ("CUS-0010", "Jurong Test Labs", "JBE-SG", "SG", "Test house", "SGD", 30),
    ("CUS-0011", "Marina Microsystems", "JBE-SG", "SG", "Fabless", "USD", 45),
    ("CUS-0012", "Woodlands Packaging", "JBE-SG", "SG", "OSAT", "USD", 60),
]

FIRST = ["Maria", "Jose", "Ana", "Mark", "Liza", "Ramon", "Somsak", "Nok", "Wei", "Hui Min", "Arjun", "Carla"]
LAST = ["Santos", "Reyes", "Cruz", "Lim", "Tan", "Garcia", "Srisuk", "Chai", "Ong", "Lee", "Nair", "Flores"]
TITLES = [("Equipment Engineering Manager", True), ("Purchasing Lead", True), ("Test Engineer", False),
          ("Plant Director", True), ("Maintenance Supervisor", False)]

SUPPLIERS = [  # code, name, country, email, lead days, currency
    ("SUP-0001", "Precision Handler Systems", "US", "orders@precisionhandler.example", 150, "USD"),
    ("SUP-0002", "Kinetic Contactors GmbH", "DE", "sales@kineticcontactors.example", 35, "USD"),
    ("SUP-0003", "Pogo Pin Industries", "TW", "quotes@pogopin.example", 21, "USD"),
    ("SUP-0004", "Asia Kitting Solutions", "MY", "orders@asiakitting.example", 28, "USD"),
    ("SUP-0005", "Socket Dynamics", "JP", "export@socketdynamics.example", 42, "USD"),
    ("SUP-0006", "Metro Industrial Supply", "PH", "sales@metroindustrial.example", 7, "PHP"),
]

# sku, description, category, usd list price, unit cost usd, supplier
ITEMS = [
    ("TH-5800", "Pick-and-place test handler, tri-temp", "handler", 285000, 210000, "SUP-0001"),
    ("TH-3200", "Gravity test handler, ambient", "handler", 145000, 104000, "SUP-0001"),
    ("TH-9100", "Turret test handler, high UPH", "handler", 395000, 300000, "SUP-0001"),
]
_parts = [
    ("KIT-CHG-QFN55", "Change kit, QFN 5x5", "kit", 3200, 2100, "SUP-0004"),
    ("KIT-CHG-QFN33", "Change kit, QFN 3x3", "kit", 2950, 1900, "SUP-0004"),
    ("KIT-CHG-SOIC8", "Change kit, SOIC-8", "kit", 2400, 1550, "SUP-0004"),
    ("KIT-CHG-BGA14", "Change kit, BGA 14x14", "kit", 4100, 2800, "SUP-0004"),
    ("KIT-CHG-TSSOP", "Change kit, TSSOP-20", "kit", 2600, 1700, "SUP-0004"),
    ("CON-KLV-0457", "Kelvin contactor, 0.4mm pitch", "part", 1850, 1150, "SUP-0002"),
    ("CON-KLV-0650", "Kelvin contactor, 0.65mm pitch", "part", 1650, 1000, "SUP-0002"),
    ("CON-STD-0800", "Standard contactor, 0.8mm pitch", "part", 1200, 720, "SUP-0002"),
    ("CON-RF-0500", "RF contactor, 0.5mm pitch", "part", 2600, 1700, "SUP-0002"),
    ("PIN-POGO-38", "Pogo pin, 3.8mm, gold (100 pack)", "consumable", 420, 230, "SUP-0003"),
    ("PIN-POGO-27", "Pogo pin, 2.7mm, gold (100 pack)", "consumable", 460, 250, "SUP-0003"),
    ("PIN-POGO-HC", "High-current pogo pin (50 pack)", "consumable", 690, 380, "SUP-0003"),
    ("SKT-BGA-14", "Test socket, BGA 14x14", "part", 980, 610, "SUP-0005"),
    ("SKT-QFN-55", "Test socket, QFN 5x5", "part", 760, 470, "SUP-0005"),
    ("SKT-LGA-20", "Test socket, LGA 20x20", "part", 1350, 860, "SUP-0005"),
    ("SKT-WLCSP", "Test socket, WLCSP", "part", 1120, 700, "SUP-0005"),
    ("SPR-VAC-PAD", "Vacuum pick-up pad set", "part", 180, 90, "SUP-0006"),
    ("SPR-SUCTION", "Suction cup, nitrile (10 pack)", "consumable", 65, 30, "SUP-0006"),
    ("SPR-BELT-TH", "Drive belt, TH series", "part", 240, 130, "SUP-0006"),
    ("SPR-SENS-OPT", "Optical sensor, jam detect", "part", 310, 170, "SUP-0006"),
    ("SPR-HEATER", "Thermal plate heater, 400W", "part", 890, 540, "SUP-0001"),
    ("SPR-CHILLER", "Chiller pump assembly", "part", 2350, 1500, "SUP-0001"),
    ("SPR-PLUNGER", "Plunger assembly, test arm", "part", 560, 330, "SUP-0001"),
    ("SPR-CYL-25", "Pneumatic cylinder, 25mm", "part", 145, 80, "SUP-0006"),
    ("SPR-VALVE-5", "Solenoid valve, 5/2", "part", 120, 65, "SUP-0006"),
    ("SPR-PCB-IO", "I/O controller board", "part", 1450, 900, "SUP-0001"),
    ("SPR-PCB-MTR", "Motor driver board", "part", 1250, 780, "SUP-0001"),
    ("SPR-SERVO", "Servo motor, 400W", "part", 980, 610, "SUP-0001"),
    ("SPR-ENCODER", "Rotary encoder", "part", 330, 190, "SUP-0001"),
    ("SPR-CAM-ALN", "Alignment camera module", "part", 2750, 1800, "SUP-0001"),
    ("CAL-KIT-TT", "Tri-temp calibration kit", "kit", 3900, 2500, "SUP-0001"),
    ("CBL-TIF-2M", "Tester interface cable, 2m", "part", 410, 240, "SUP-0006"),
    ("CBL-GPIB", "GPIB cable, 1m", "part", 95, 45, "SUP-0006"),
    ("DOC-KIT-TRN", "Operator training kit", "consumable", 150, 60, "SUP-0006"),
    ("LBL-ESD-RL", "ESD tape, roll", "consumable", 22, 9, "SUP-0006"),
    ("TRY-JEDEC-QFN", "JEDEC tray, QFN (stack of 10)", "consumable", 85, 40, "SUP-0004"),
    ("TRY-JEDEC-BGA", "JEDEC tray, BGA (stack of 10)", "consumable", 95, 45, "SUP-0004"),
]
ITEMS += _parts

USD_PHP = 58.5


async def seed_master(db, rng: random.Random):
    t = now()
    await db.locations.insert_many([{"_id": i, "name": n, "country": c, "company_id": co, "active": True, "created_at": t}
                                    for i, n, c, co in LOCATIONS])
    await db.suppliers.insert_many([
        {"_id": new_id("sup"), "code": c, "name": n, "country": ct, "email": e, "lead_time_days": lt, "currency": cur,
         "company_id": "JBE-PH", "placeholder": True, "created_at": t} for c, n, ct, e, lt, cur in SUPPLIERS])
    customers, contacts, equipment = [], [], []
    for i, (code, name, co, ct, ind, cur, terms) in enumerate(CUSTOMERS):
        owner = {"JBE-PH": "rep.ph@jbelite.demo", "JBE-TH": "rep.th@jbelite.demo", "JBE-SG": "rep.sg@jbelite.demo"}[co]
        customers.append({"_id": new_id("cus"), "code": code, "name": name, "company_id": co, "country": ct, "industry": ind,
                          "address": f"{rng.randint(1, 99)} Industrial Park Rd, {ct}", "payment_terms_days": terms,
                          "credit_limit": to_minor(rng.choice([2_000_000, 5_000_000, 10_000_000]), "PHP"), "currency": cur,
                          "account_owner_email": owner, "active": True, "created_at": t})
        for j in range(rng.randint(2, 3)):
            title, dm = TITLES[(i + j) % len(TITLES)]
            first, last = FIRST[(i + j * 5) % len(FIRST)], LAST[(i * 3 + j) % len(LAST)]
            contacts.append({"_id": new_id("con"), "customer_code": code, "company_id": co, "name": f"{first} {last}",
                             "email": f"{first.lower().replace(' ', '')}.{last.lower()}@{code.lower()}.example",
                             "phone": f"+{rng.randint(60, 66)} {rng.randint(900, 999)} {rng.randint(100, 999)} {rng.randint(1000, 9999)}",
                             "title": title, "is_primary": j == 0, "decision_maker": dm, "created_at": t})
        for k in range(rng.randint(1, 4)):
            model = rng.choice(["TH-5800", "TH-3200", "TH-9100"])
            inst = local_today() - timedelta(days=rng.randint(200, 2600))
            equipment.append({"_id": new_id("eqp"), "serial_no": f"{model}-{i:02d}{k:02d}{rng.randint(100, 999)}",
                              "customer_code": code, "company_id": co, "model": f"Test handler {model}",
                              "manufacturer": "Precision Handler Systems", "install_date": inst.isoformat(),
                              "installer": rng.choice(["Arnel Torres", "Kittisak Chai", "JB Elite field team"]),
                              "site": f"Building {rng.randint(1, 4)}, Line {rng.randint(1, 8)}",
                              "warranty_end": (inst + timedelta(days=730)).isoformat(),
                              "replacement_date": (inst + timedelta(days=rng.choice([1825, 2190, 2555]))).isoformat(),
                              "upgrade_note": rng.choice([None, "Tri-temp upgrade offered", "Vision upgrade candidate"]),
                              "created_at": t})
    await db.customers.insert_many(customers)
    await db.contacts.insert_many(contacts)
    await db.installed_equipment.insert_many(equipment)

    inv, prices = [], []
    for sku, desc, cat, usd, cost, sup in ITEMS:
        for loc, _, ct, co in LOCATIONS:
            if cat == "handler" and loc != "MNL-WH1":
                continue
            if rng.random() < 0.25 and loc not in ("MNL-WH1",):
                continue
            hi = 2 if cat == "handler" else (40 if cat == "consumable" else 14)
            on_hand = rng.randint(0, hi)
            rp = 0 if cat == "handler" else max(2, hi // 4)
            inv.append({"_id": new_id("itm"), "sku": sku, "description": desc, "category": cat, "location": loc, "country": ct,
                        "company_id": co, "qty_on_hand": on_hand, "qty_reserved": 0, "reorder_point": rp,
                        "safety_stock": rp // 2, "unit_cost": to_minor(cost, "USD"), "currency": "USD", "created_at": t})
        prices.append({"_id": new_id("prc"), "sku": sku, "unit_price": to_minor(usd, "USD"), "currency": "USD",
                       "company_id": "JBE-US", "valid_from": "2026-01-01", "supplier_code": sup, "placeholder": True})
        prices.append({"_id": new_id("prc"), "sku": sku, "unit_price": to_minor(round(usd * USD_PHP, -1), "PHP"),
                       "currency": "PHP", "company_id": "JBE-PH", "valid_from": "2026-01-01", "supplier_code": sup,
                       "placeholder": True})
    # a few deliberately low so reorder alerts show
    for r in inv[:60:7]:
        r["qty_on_hand"] = 0 if r["category"] != "handler" else r["qty_on_hand"]
    await db.inventory_items.insert_many(inv)
    await db.price_list_items.insert_many(prices)


async def seed_history(db, rng: random.Random):
    """Closed records from earlier months: delivered orders with payments, received POs with lead-time history."""
    t = now()
    sos, pays, pos = [], [], []
    for n in range(36):
        days_ago = rng.randint(2, 330)
        created = t - timedelta(days=days_ago)
        code, name, co, *_rest = CUSTOMERS[rng.randrange(len(CUSTOMERS))]
        lines = []
        for sku, desc, cat, usd, cost, sup in rng.sample(_parts, rng.randint(1, 4)):
            qty = rng.randint(1, 10)
            lines.append({"sku": sku, "description": desc, "category": cat, "qty": qty, "unit_price_minor": to_minor(usd, "USD"),
                          "line_total_minor": to_minor(usd, "USD") * qty, "reserved_qty": 0, "shortfall": 0, "shipped_qty": qty})
        if rng.random() < 0.15:
            sku, desc, cat, usd, *_x = ITEMS[rng.randrange(3)]
            lines.append({"sku": sku, "description": desc, "category": cat, "qty": 1, "unit_price_minor": to_minor(usd, "USD"),
                          "line_total_minor": to_minor(usd, "USD"), "reserved_qty": 0, "shortfall": 0, "shipped_qty": 1})
        total = sum(ln["line_total_minor"] for ln in lines)
        committed = (created + timedelta(days=rng.randint(10, 40))).date()
        delivered = committed + timedelta(days=rng.choice([-3, -1, 0, 0, 1, 2, 5, 9]))
        if delivered > local_today():
            delivered = local_today()
        so_id = new_id("so")
        sos.append({"_id": so_id, "number": f"SO-{co.split('-')[1]}-{created.year}-H{n:03d}", "company_id": co, "customer_code": code,
                    "customer_name": name, "contact": None, "quotation_id": None, "quotation_number": None, "opportunity_id": None,
                    "customer_po": f"PO-{rng.randint(10000, 99999)}", "po_date": created.date().isoformat(), "currency": "USD",
                    "lines": lines, "total_minor": total, "reservation_ref": so_id, "committed_date": committed.isoformat(),
                    "original_committed_date": committed.isoformat(), "status": "delivered", "delivered_date": delivered.isoformat(),
                    "events": [{"at": created, "type": "created", "text": "Imported history (synthetic)", "by": {"id": "system", "name": "System"}}],
                    "purchase_request_ids": [], "shipment_ids": [], "payment_ids": [], "delayed": False, "history": True,
                    "last_customer_update_at": created, "last_status_change_at": created, "created_at": created, "updated_at": created})
        if rng.random() < 0.8:
            pays.append({"_id": new_id("pay"), "so_id": so_id, "so_number": sos[-1]["number"], "company_id": co, "customer_code": code,
                         "customer_name": name, "invoice_no": f"INV-{rng.randint(1000, 9999)}", "method": "usd_wire", "currency": "USD",
                         "amount_minor": total, "bank_reference": f"FT{rng.randint(10**9, 10**10)}",
                         "received_date": (delivered + timedelta(days=rng.randint(10, 60))).isoformat(),
                         "php_equivalent_minor": int(total * USD_PHP), "fx_rate": str(USD_PHP), "proof": None, "history": True,
                         "created_at": created})
    for n in range(24):
        created = t - timedelta(days=rng.randint(20, 300))
        sup = SUPPLIERS[rng.randrange(5)]
        items = [i for i in ITEMS if i[5] == sup[0]] or _parts
        lines = []
        for sku, desc, cat, usd, cost, _s in rng.sample(items, min(len(items), rng.randint(1, 3))):
            qty = rng.randint(2, 20) if cat != "handler" else 1
            lt = sup[4]
            committed = (created + timedelta(days=lt)).date()
            late = rng.choice([0, 0, 0, 2, 4, 7, 12, 20]) if sup[0] != "SUP-0003" else rng.choice([0, 0, 1])
            actual = min(committed + timedelta(days=late), local_today())
            lines.append({"sku": sku, "description": desc, "qty": qty, "unit_price_minor": to_minor(cost, "USD"),
                          "line_total_minor": to_minor(cost, "USD") * qty, "received_qty": qty, "location": "MNL-WH1",
                          "lead_time_days": lt, "committed_date": committed.isoformat(), "actual_date": actual.isoformat(),
                          "days_late": (actual - committed).days})
        cd = max(ln["committed_date"] for ln in lines)
        rd = max(ln["actual_date"] for ln in lines)
        pos.append({"_id": new_id("po"), "number": f"PO-PH-{created.year}-H{n:03d}", "company_id": "JBE-PH", "supplier_code": sup[0],
                    "supplier_name": sup[1], "supplier_email": sup[3], "currency": "USD", "lines": lines,
                    "total_minor": sum(ln["line_total_minor"] for ln in lines), "committed_date": cd, "original_committed_date": cd,
                    "status": "received", "approval_id": None, "purchase_request_id": None, "rfq_id": None, "sales_order_ids": [],
                    "supplier_updates": [], "receipt_ids": [], "invoice_ids": [], "received_date": rd,
                    "days_late": (date.fromisoformat(rd) - date.fromisoformat(cd)).days, "history": True,
                    "created_by": {"id": "system", "name": "System"}, "created_at": created, "updated_at": created})
    await db.sales_orders.insert_many(sos)
    if pays:
        await db.payments.insert_many(pays)
    await db.purchase_orders.insert_many(pos)


async def seed_live(db):
    """Open work in every stage, created through the real module functions."""
    from app.modules.logistics.router import ShipmentIn, StatusIn, dispatch, shipping_status
    from app.modules.purchasing.router import RfqIn, SupplierQuoteIn, QuoteLine, create_rfq, record_quote
    from app.modules.sales.pipeline import OppIn, RfqIn as CustRfq, RfqItem, create as create_opp
    from app.modules.sales.quotations import AcceptIn, LineIn, QuoteIn, accept_quote, create_quote, request_approval, send_quote

    rep = await db.users.find_one({"_id": "usr_rep_ph"})
    mgr = await db.users.find_one({"_id": "usr_salesmgr"})
    buyer = await db.users.find_one({"_id": "usr_purmgr"})
    ship = await db.users.find_one({"_id": "usr_logmgr"})
    if not (rep and mgr and buyer and ship):
        return

    async def stocked(n: int, cat: str = None):
        rows = [r async for r in db.inventory_items.find({"company_id": "JBE-PH", "qty_on_hand": {"$gte": 4},
                                                          **({"category": cat} if cat else {"category": {"$ne": "handler"}})})]
        seen, out = set(), []
        for r in rows:
            if r["sku"] not in seen:
                seen.add(r["sku"])
                out.append(r["sku"])
        return out[:n]

    skus = await stocked(10)
    await create_opp(OppIn(customer_code="CUS-0004", title="Spare parts framework 2027", value_minor=to_minor(1_200_000, "PHP")), rep)
    await create_opp(OppIn(customer_code="CUS-0006", title="Line 5 expansion handlers", value_minor=to_minor(570_000, "USD"),
                           currency="USD"), rep)
    o3 = await create_opp(OppIn(customer_code="CUS-0003", title="Contactor refresh Q1", currency="PHP",
                                rfq=CustRfq(reference="RFQ-CTS-2211", items=[RfqItem(sku=skus[0], qty=2), RfqItem(sku=skus[1], qty=1)])), rep)

    o4 = await create_opp(OppIn(customer_code="CUS-0001", title="QFN change kits, Line 2", currency="USD",
                                rfq=CustRfq(reference="PSA-77812", items=[RfqItem(sku=skus[2], qty=2)])), rep)
    q4 = await create_quote(QuoteIn(customer_code="CUS-0001", opportunity_id=o4["id"],
                                    lines=[LineIn(sku=skus[2], qty=2), LineIn(sku=skus[3], qty=1)]), rep)
    await send_quote(q4["id"], rep)

    o5 = await create_opp(OppIn(customer_code="CUS-0002", title="Socket upgrade with volume discount", currency="USD"), rep)
    q5 = await create_quote(QuoteIn(customer_code="CUS-0002", opportunity_id=o5["id"],
                                    lines=[LineIn(sku=skus[4], qty=3, discount_pct=8), LineIn(sku=skus[5], qty=2)]), rep)
    await request_approval(q5["id"], rep)

    await create_quote(QuoteIn(customer_code="CUS-0005", lines=[LineIn(sku=skus[6], qty=1)], notes="Draft for site visit"), rep)

    # an order that is fully in stock, shipped and in transit
    o6 = await create_opp(OppIn(customer_code="CUS-0003", title="Pogo pin restock", currency="PHP"), rep)
    q6 = await create_quote(QuoteIn(customer_code="CUS-0003", opportunity_id=o6["id"], lines=[LineIn(sku=skus[7], qty=2)]), rep)
    await send_quote(q6["id"], rep)
    r6 = await accept_quote(q6["id"], AcceptIn(customer_po="CTS-PO-55120"), rep)
    s6 = await dispatch(r6["sales_order"]["id"], ShipmentIn(carrier="LBC Express", mode="courier", tracking_no="LBC889120"), ship)
    await shipping_status(s6["id"], StatusIn(status="out_for_delivery", note="With rider"), ship)

    # an order ready to ship
    q7 = await create_quote(QuoteIn(customer_code="CUS-0001", lines=[LineIn(sku=skus[8], qty=1)]), rep)
    await send_quote(q7["id"], rep)
    await accept_quote(q7["id"], AcceptIn(customer_po="PSA-PO-90211"), rep)

    # an order short of stock: handler -> purchase request -> supplier RFQ with two quotes
    handler = "TH-5800"
    q8 = await create_quote(QuoteIn(customer_code="CUS-0005", lines=[LineIn(sku=handler, qty=3)]), rep)
    await send_quote(q8["id"], rep)
    r8 = await accept_quote(q8["id"], AcceptIn(customer_po="BPD-PO-3301"), rep)
    so8 = await db.sales_orders.find_one({"_id": r8["sales_order"]["id"]})
    if so8["purchase_request_ids"]:
        pr_id = so8["purchase_request_ids"][0]
        await db.purchase_requests.update_one({"_id": pr_id}, {"$set": {"status": "approved"}})
        pr = await db.purchase_requests.find_one({"_id": pr_id})
        qty = pr["lines"][0]["qty"]
        rfq = await create_rfq(RfqIn(purchase_request_id=pr_id, supplier_codes=["SUP-0001", "SUP-0004"]), buyer)
        await record_quote(rfq["id"], "SUP-0001", SupplierQuoteIn(currency="USD", lines=[
            QuoteLine(sku=handler, unit_price_minor=to_minor(208000, "USD"), lead_time_days=150)]), buyer)
        await record_quote(rfq["id"], "SUP-0004", SupplierQuoteIn(currency="USD", lines=[
            QuoteLine(sku=handler, unit_price_minor=to_minor(214500, "USD"), lead_time_days=120)]), buyer)
        _ = qty
    _ = (o3, mgr)


async def seed_p1(db):
    if await db.customers.count_documents({}):
        return
    rng = random.Random(20261128)
    await seed_master(db, rng)
    await seed_history(db, rng)
    await seed_live(db)
