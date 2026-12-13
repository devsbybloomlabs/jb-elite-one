"""P8b public website rule defaults. PLACEHOLDER until JB Elite confirms who answers website inquiries and the
limits it wants on the public form (WEB-05). Every value is editable in super admin."""

from app.rules import seed

DEFAULT_INQUIRY = {
    "window_minutes": 60,      # abuse window for the public form
    "max_per_ip": 10,          # inquiries per IP address per window; more are dropped silently
    "max_per_email": 5,        # inquiries per sender email per window
    "max_total": 200,          # inquiries from everyone together per window (P24)
    "notify_roles": ["sales_manager"],
    "ack_email": True,         # send the sender a "we got your message" email
}


async def seed_rules(db):
    await seed(db, "website_inquiry", DEFAULT_INQUIRY, category="website", label="Website inquiries",
               description="Limits on the public contact/RFQ form and who is told about new inquiries (WEB-05)",
               placeholder=True)
