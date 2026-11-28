from app.core.notifications import DEFAULT_CHANNELS
from app.rules import seed
from app.rules.authority import DEFAULT_DEPT_HEADS, DEFAULT_MATRIX


async def seed_rules(db):
    await seed(db, "authority_matrix", DEFAULT_MATRIX, category="approvals", label="Authority matrix",
               description="Approval limits (PHP) per document type, plus reminder and escalation timing.",
               placeholder=True)
    await seed(db, "department_heads", DEFAULT_DEPT_HEADS, category="approvals", label="Department heads",
               description="Role that approves as 'department manager' for each department.", placeholder=True)
    await seed(db, "notification_channels", DEFAULT_CHANNELS, category="notifications", label="Notification channels",
               description="Which channels each notification tier uses.", placeholder=False)
