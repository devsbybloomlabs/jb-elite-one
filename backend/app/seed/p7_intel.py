"""P7 seed slice (Agent C): 4 competitors, PLACEHOLDER spec sheets for our 3 handlers and 7 competitor models,
competitor equipment at the 12 seeded customers and 8 prospects (with recent installed-base changes), and the mock
market feed's signals. All names, specs and figures are made up. Rows carry `seed: "p7"`. Returns True once seeded;
returns None (retry next start) while the P1 customers don't exist yet."""

from datetime import timedelta

from app.core.ids import new_id, now

SEED_BY = {"id": "seed", "name": "Seed data"}

COMPETITORS = [  # key, name, brands, hq, strengths, weaknesses, pricing, performance
    ("nordtek", "Nordtek Handling", ["Nordtek"], "DE",
     ["Strong tri-temp accuracy", "Large installed base in automotive test"],
     ["Long spare-part lead times in Southeast Asia", "No local field engineers outside Singapore"],
     "List prices about 8-12% above JB Elite on comparable handlers; discounts mostly on multi-unit orders.",
     "Customers report good uptime in the first three years, then rising jam rates on the pick-and-place head."),
    ("meridian", "Meridian Test Automation", ["Meridian", "MTA"], "US",
     ["High-UPH turret handlers", "Bundled tester and handler deals"],
     ["Expensive kit changes", "Slow support response in Thailand and the Philippines"],
     "Premium pricing; often bundled with tester purchases so the handler price is hard to see.",
     "Fast on small packages; kit changes take close to an hour, which hurts high-mix lines."),
    ("sakura", "Sakura Robotics", ["Sakura"], "JP",
     ["Compact footprint", "Very reliable gravity handlers"],
     ["Ambient only on most models", "Limited conversion kits for new packages"],
     "Mid-range pricing, similar to JB Elite on gravity handlers.",
     "Low assist rates, but customers outgrow them when moving to tri-temp."),
    ("deltapac", "Delta Pacific Equipment", ["DeltaPac"], "TW",
     ["Low purchase price", "Short delivery times"],
     ["Lower mean time between assists", "Thin documentation and training"],
     "Typically 15-20% below JB Elite list price.",
     "Higher assist and jam counts reported by customers, especially after the first year."),
]
OURS = [  # model, list price USD, specs
    ("TH-5800", 285000, {"uph": 9500, "index_time_ms": 380, "sites": 8, "temp_range": "-55 to 155 C", "temp_span_c": 210,
                         "mtba_min": 95, "kit_change_min": 20, "footprint_m2": 2.6, "lead_time_weeks": 20,
                         "price_band": "Mid-high"}),
    ("TH-3200", 145000, {"uph": 7000, "index_time_ms": 520, "sites": 4, "temp_range": "Ambient", "temp_span_c": 0,
                         "mtba_min": 120, "kit_change_min": 15, "footprint_m2": 1.4, "lead_time_weeks": 14,
                         "price_band": "Mid"}),
    ("TH-9100", 395000, {"uph": 22000, "index_time_ms": 160, "sites": 16, "temp_range": "-40 to 150 C",
                         "temp_span_c": 190, "mtba_min": 80, "kit_change_min": 30, "footprint_m2": 3.1,
                         "lead_time_weeks": 24, "price_band": "High"}),
]
THEIRS = [  # competitor key, brand, model, counterpart, specs
    ("nordtek", "Nordtek", "NX-700", "TH-5800",
     {"uph": 9000, "index_time_ms": 400, "sites": 8, "temp_range": "-60 to 160 C", "temp_span_c": 220, "mtba_min": 85,
      "kit_change_min": 35, "footprint_m2": 2.9, "lead_time_weeks": 28, "price_band": "High"}),
    ("nordtek", "Nordtek", "NX-400", "TH-3200",
     {"uph": 6500, "index_time_ms": 550, "sites": 4, "temp_range": "Ambient", "temp_span_c": 0, "mtba_min": 100,
      "kit_change_min": 25, "footprint_m2": 1.6, "lead_time_weeks": 22, "price_band": "Mid-high"}),
    ("meridian", "Meridian", "MT-9", "TH-9100",
     {"uph": 24000, "index_time_ms": 150, "sites": 16, "temp_range": "-40 to 150 C", "temp_span_c": 190,
      "mtba_min": 70, "kit_change_min": 55, "footprint_m2": 3.4, "lead_time_weeks": 26, "price_band": "Premium"}),
    ("meridian", "Meridian", "MT-5", "TH-5800",
     {"uph": 10000, "index_time_ms": 360, "sites": 8, "temp_range": "-45 to 150 C", "temp_span_c": 195,
      "mtba_min": 75, "kit_change_min": 50, "footprint_m2": 2.8, "lead_time_weeks": 24, "price_band": "Premium"}),
    ("sakura", "Sakura", "SR-2200", "TH-3200",
     {"uph": 6800, "index_time_ms": 500, "sites": 4, "temp_range": "Ambient", "temp_span_c": 0, "mtba_min": 140,
      "kit_change_min": 20, "footprint_m2": 1.1, "lead_time_weeks": 16, "price_band": "Mid"}),
    ("deltapac", "DeltaPac", "DP-80", "TH-9100",
     {"uph": 18000, "index_time_ms": 190, "sites": 16, "temp_range": "-20 to 125 C", "temp_span_c": 145,
      "mtba_min": 45, "kit_change_min": 30, "footprint_m2": 3.0, "lead_time_weeks": 10, "price_band": "Low"}),
    ("deltapac", "DeltaPac", "DP-50", "TH-3200",
     {"uph": 6000, "index_time_ms": 580, "sites": 4, "temp_range": "Ambient", "temp_span_c": 0, "mtba_min": 60,
      "kit_change_min": 18, "footprint_m2": 1.3, "lead_time_weeks": 8, "price_band": "Low"}),
]
# customer code, competitor key, model, qty, years since first seen, source
CUSTOMER_UNITS = [
    ("CUS-0001", "nordtek", "NX-700", 6, 5.5, "manual"), ("CUS-0001", "deltapac", "DP-50", 2, 1.2, "manual"),
    ("CUS-0002", "meridian", "MT-5", 3, 4.2, "manual"),
    ("CUS-0003", "sakura", "SR-2200", 4, 6.0, "manual"),
    ("CUS-0004", "deltapac", "DP-50", 3, 2.5, "manual"),
    ("CUS-0005", "nordtek", "NX-400", 2, 3.1, "manual"), ("CUS-0005", "meridian", "MT-9", 2, 2.0, "feed"),
    ("CUS-0006", "sakura", "SR-2200", 2, 4.8, "manual"),
    ("CUS-0007", "meridian", "MT-9", 5, 3.6, "manual"), ("CUS-0007", "nordtek", "NX-700", 2, 5.0, "manual"),
    ("CUS-0008", "deltapac", "DP-80", 4, 1.8, "manual"),
    ("CUS-0009", "nordtek", "NX-700", 3, 4.4, "feed"),
    ("CUS-0010", "sakura", "SR-2200", 3, 3.3, "manual"),
    ("CUS-0011", "meridian", "MT-5", 1, 0.9, "manual"),
    ("CUS-0012", "deltapac", "DP-80", 5, 2.7, "manual"), ("CUS-0012", "nordtek", "NX-400", 2, 6.5, "manual"),
]
# prospect name, country, covering company, competitor key, model, qty, years
PROSPECT_UNITS = [
    ("Straits Test Hub", "MY", "JBE-SG", "nordtek", "NX-700", 8, 4.0),
    ("Kulim Test Services", "MY", "JBE-SG", "deltapac", "DP-80", 6, 2.2),
    ("Penang Precision Test", "MY", "JBE-SG", "meridian", "MT-9", 4, 5.1),
    ("Saigon Package Works", "VN", "JBE-SG", "deltapac", "DP-50", 10, 1.5),
    ("Red River Circuits", "VN", "JBE-SG", "sakura", "SR-2200", 2, 0.8),
    ("Luzon Power Semi", "PH", "JBE-PH", "nordtek", "NX-400", 5, 6.2),
    ("Rayong Electronics Group", "TH", "JBE-TH", "meridian", "MT-5", 3, 3.0),
    ("Lion City Silicon", "SG", "JBE-SG", "sakura", "SR-2200", 1, 0.5),
]
# recent changes (days ago): (account, model, kind, new qty or None, reason)
RECENT = [
    ("CUS-0001", "NX-700", "qty_changed", 4, "Two units moved to the customer's Vietnam plant", 6),
    ("CUS-0003", "SR-2200", "removed", None, "Replaced by a JB Elite TH-3200 on line 2", 12),
    ("CUS-0007", "MT-9", "qty_changed", 7, "Two more units added for a new SOIC line", 18),
    ("Saigon Package Works", "DP-50", "qty_changed", 12, "Expansion line commissioned", 9),
]


async def seed(db):
    customers = {c["code"]: c async for c in db.customers.find({"code": {"$in": [u[0] for u in CUSTOMER_UNITS]}})}
    if len(customers) < 6:
        return None
    from app.integrations.market.mock import MockPublicSource
    from app.modules.intel.competitors import add_equipment, log_event
    if await db.competitors.count_documents({"seed": "p7"}):
        return True  # already seeded (marker lost); never duplicate
    t = now()
    comps = {}
    for key, name, brands, hq, st, wk, price, perf in COMPETITORS:
        doc = {"_id": new_id("cmp"), "name": name, "brands": brands, "hq_country": hq, "strengths": st,
               "weaknesses": wk, "pricing_notes": price, "performance_notes": perf, "website": None,
               "placeholder": True, "seed": "p7", "created_by": SEED_BY, "created_at": t, "updated_at": t}
        await db.competitors.insert_one(doc)
        comps[key] = doc
    specs = [{"_id": new_id("spc"), "model": m, "brand": "JB Elite", "ours": True, "competitor_id": None,
              "category": "handler", "counterpart": None, "list_price_usd": usd, "specs": sp, "placeholder": True,
              "seed": "p7", "created_at": t} for m, usd, sp in OURS]
    specs += [{"_id": new_id("spc"), "model": m, "brand": b, "ours": False, "competitor_id": comps[k]["_id"],
               "category": "handler", "counterpart": cp, "list_price_usd": None, "specs": sp, "placeholder": True,
               "seed": "p7", "created_at": t} for k, b, m, cp, sp in THEIRS]
    await db.product_specs.insert_many(specs)
    rows = {}
    for code, key, model, qty, years, source in CUSTOMER_UNITS:
        c = customers.get(code)
        if not c:
            continue
        comp = comps[key]
        eq = await add_equipment(
            account={"customer_code": code, "customer_name": c["name"], "company_id": c["company_id"],
                     "country": c.get("country") or "", "prospect": False},
            competitor=comp, brand=comp["brands"][0], model=model, qty=qty, who=SEED_BY, source=source,
            at=t - timedelta(days=int(years * 365)), seed="p7")
        rows[(code, model)] = eq
    for name, country, company, key, model, qty, years in PROSPECT_UNITS:
        comp = comps[key]
        eq = await add_equipment(
            account={"customer_code": None, "customer_name": name, "company_id": company, "country": country,
                     "prospect": True},
            competitor=comp, brand=comp["brands"][0], model=model, qty=qty, who=SEED_BY, source="feed",
            at=t - timedelta(days=int(years * 365)), seed="p7")
        rows[(name, model)] = eq
    for acct, model, kind, qty, reason, days in RECENT:
        eq = rows.get((acct, model))
        if not eq:
            continue
        at = t - timedelta(days=days)
        if kind == "removed":
            await db.competitor_equipment.update_one({"_id": eq["_id"]}, {"$set": {
                "status": "removed", "removed_at": at, "removed_reason": reason, "replaced_by": "TH-3200",
                "last_seen": at, "updated_at": at}})
            await log_event(eq, "removed", SEED_BY, eq["qty"], 0, reason=reason, at=at)
        else:
            await db.competitor_equipment.update_one({"_id": eq["_id"]}, {"$set": {"qty": qty, "last_seen": at,
                                                                                    "updated_at": at}})
            await log_event(eq, "qty_changed", SEED_BY, eq["qty"], qty, reason=reason, at=at)
    for r in await MockPublicSource().fetch():
        await db.market_signals.update_one(
            {"source": r["source"], "external_id": r["external_id"]},
            {"$setOnInsert": {"_id": new_id("msg"), **r, "licensed": False, "seed": "p7", "created_at": t,
                              "updated_at": t}}, upsert=True)
    return True
