"""P8a marketing rule defaults (BloomEngage / BloomConnect). PLACEHOLDER until the credit amounts, reload price and
licence wording are confirmed (MKT-05, MKT-06). Every value is editable in super admin."""

from app.rules import seed

DEFAULT_CREDITS = {  # MKT-05 / MKT-06
    "starting_credits": 60_000,      # about 6 months at the expected 10,000 a month
    "months_covered": 6,
    "reload_pack_credits": 10_000,
    "reload_price_minor": 2_500_000,  # PHP 25,000.00 per pack, paid by JB Elite after the starting credits
    "currency": "PHP",
    "warn_pct": 80,
    "lifetime_license": True,
    "license_note": "BloomConnect and BloomEngage are licensed to JB Elite for life. No recurring subscription.",
}
DEFAULT_SYNC = {"default_owner_role": "sales_manager", "create_opportunity": True,
                "opportunity_title": "{source} lead: {name}"}  # MKT-04


async def seed_rules(db):
    async def put(key, value, label, description):
        await seed(db, key, value, category="marketing", label=label, description=description, placeholder=True)

    await put("bloom_credits", DEFAULT_CREDITS, "Bloom credits and licence",
              "Starting credits, reload pack and price, warning level and licence terms (MKT-05, MKT-06)")
    await put("bloom_sync", DEFAULT_SYNC, "Bloom CRM sync",
              "Who owns leads from BloomEngage and BloomConnect and whether they open an opportunity (MKT-04)")
