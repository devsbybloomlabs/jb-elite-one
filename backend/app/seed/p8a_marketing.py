"""P8a marketing seed (MKT-01..05). Rows carry seed: "p8a". Return True once seeded.

Demo data: about 75 days of Bloom credit use (roughly a third of the monthly allowance, so no warning fires on a
fresh seed), a few replies per campaign, and three unmatched leads waiting in the queue. Dates are relative to the
seeding day."""

from datetime import timedelta

from app.core.ids import new_id, now
from app.modules.marketing import credits

QUEUE = [
    ("Joanna Lim", "Penang Probe Solutions", "Operations Director", "SG", "bloomengage", "linkedin",
     "cmp_engage_li_ph", "LinkedIn: PH test engineering managers", "joanna.lim@penangprobe.example",
     "We are reviewing test handler vendors for 2027. Can we set a call?"),
    ("Arthit Chaiyo", "Ayutthaya Semicon Services", "Purchasing Manager", "TH", "bloomengage", "linkedin",
     "cmp_engage_li_th", "LinkedIn: TH OSAT procurement heads", "arthit@ayutthayasemi.example",
     "Please share pricing for spring probes, 5,000 pcs."),
    ("Mark Villareal", "Batangas Electronics Test", "Test Engineer", "PH", "bloomconnect", "whatsapp",
     "cmp_connect_wa", "WhatsApp: website and expo inbound", None,
     "Hello, do you service Cohu handlers in Batangas?"),
]


async def seed(db) -> bool:
    if await db.bloom_credit_ledger.find_one({"seed": "p8a"}, {"_id": 1}):
        return True
    t = now()
    # Credit use: about 110 a day across products, spread over 75 days.
    for day in range(75, 0, -1):
        at = t - timedelta(days=day, hours=3)
        await credits.record("used", 80 + (day * 7) % 40, product="bloomengage",
                             campaign_id="cmp_engage_li_ph" if day % 2 else "cmp_engage_li_th", at=at, seed="p8a")
        if day % 3 == 0:
            await credits.record("used", 25, product="bloomconnect", campaign_id="cmp_connect_wa", at=at, seed="p8a")
    for i, cid in enumerate(("cmp_engage_li_ph", "cmp_engage_li_th", "cmp_engage_li_ph", "cmp_connect_wa",
                             "cmp_connect_form", "cmp_engage_mail_sg")):
        await db.bloom_events.insert_one({"_id": new_id("bev"), "event_id": f"seed-p8a-reply-{i}", "type": "reply.received",
                                          "at": t - timedelta(days=i * 4 + 1), "received_at": t - timedelta(days=i * 4 + 1),
                                          "campaign_id": cid, "status": "processed", "seed": "p8a"})
    for i, (name, company, title, country, source, channel, cid, cname, email, msg) in enumerate(QUEUE):
        at = t - timedelta(days=i + 1, hours=2)
        await db.marketing_leads.update_one({"external_id": f"{source}:seed-p8a-{i}"}, {"$setOnInsert": {
            "_id": new_id("mkl"), "source": source, "channel": channel, "campaign_id": cid, "campaign_name": cname,
            "name": name, "email": email, "phone": "+63 917 555 01%02d" % i if channel == "whatsapp" else None,
            "company": company, "title": title, "country": country, "message": msg,
            "company_id": {"PH": "JBE-PH", "TH": "JBE-TH", "SG": "JBE-SG"}[country], "status": "pending",
            "customer_code": None, "customer_name": None, "matched_by": None, "event_ids": [f"seed-p8a-lead-{i}"],
            "replies": [], "created_at": at, "updated_at": at, "seed": "p8a"}}, upsert=True)
    return True
