"""Mock Bloom API (BLOOM_MODE=mock). Campaigns are fixed demo rows; their lead and reply counts and every credit
figure come from what the webhook actually stored, so the numbers move when the demo button posts an event."""

from datetime import datetime, timedelta

from app.core.db import db
from app.core.ids import now
from app.integrations.bloom.base import verify_signature

CAMPAIGNS = [
    {"id": "cmp_engage_li_ph", "product": "bloomengage", "name": "LinkedIn: PH test engineering managers",
     "channel": "linkedin", "status": "active", "days_ago": 75, "sent": 1840, "delivered": 1712},
    {"id": "cmp_engage_li_th", "product": "bloomengage", "name": "LinkedIn: TH OSAT procurement heads",
     "channel": "linkedin", "status": "active", "days_ago": 40, "sent": 960, "delivered": 901},
    {"id": "cmp_engage_mail_sg", "product": "bloomengage", "name": "Email: SG probe card upgrade offer",
     "channel": "email", "status": "paused", "days_ago": 120, "sent": 620, "delivered": 588},
    {"id": "cmp_connect_wa", "product": "bloomconnect", "name": "WhatsApp: website and expo inbound",
     "channel": "whatsapp", "status": "active", "days_ago": 150, "sent": 0, "delivered": 0},
    {"id": "cmp_connect_form", "product": "bloomconnect", "name": "Web form: request a demo",
     "channel": "web_form", "status": "active", "days_ago": 150, "sent": 0, "delivered": 0},
]


class MockBloom:
    mode = "mock"

    async def list_campaigns(self) -> list[dict]:
        t = now()
        return [{k: v for k, v in c.items() if k not in {"days_ago", "sent", "delivered"}}
                | {"started_at": t - timedelta(days=c["days_ago"])} for c in CAMPAIGNS]

    async def campaign_stats(self, campaign_id: str) -> dict:
        c = next((c for c in CAMPAIGNS if c["id"] == campaign_id), None)
        if not c:
            raise KeyError(campaign_id)
        leads = await db.marketing_leads.count_documents({"campaign_id": campaign_id})
        replies = await db.bloom_events.count_documents({"type": "reply.received", "campaign_id": campaign_id})
        used = await db.bloom_credit_ledger.aggregate([
            {"$match": {"kind": "used", "campaign_id": campaign_id}},
            {"$group": {"_id": None, "n": {"$sum": "$credits"}}}]).to_list(1)
        return {"sent": c["sent"], "delivered": c["delivered"], "replies": replies, "leads": leads,
                "credits_used": used[0]["n"] if used else 0}

    async def credit_usage(self, since: datetime | None = None) -> dict:
        match = {"kind": "used", **({"at": {"$gte": since}} if since else {})}
        rows = await db.bloom_credit_ledger.aggregate([
            {"$match": match}, {"$group": {"_id": "$product", "n": {"$sum": "$credits"}}}]).to_list(10)
        by = {r["_id"] or "other": r["n"] for r in rows}
        return {"used": sum(by.values()), "by_product": by}

    def verify_signature(self, body: bytes, header: str | None) -> bool:
        return verify_signature(body, header)
