from app.ai.gateway import DEFAULT_MATRIX as AI_MATRIX, DEFAULT_THRESHOLD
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
    await seed(db, "automation_matrix", AI_MATRIX, category="ai", label="Automation matrix",
               description="What the AI may do alone and who reviews the rest. Always-human actions are locked.",
               placeholder=True)
    await seed(db, "ai_confidence_threshold", DEFAULT_THRESHOLD, category="ai", label="AI confidence threshold",
               description="Below this confidence an AI action goes to a named person.", placeholder=True)
    await seed(db, "escalation_contacts", {}, category="ai", label="Escalation contacts",
               description="Named person (user id) per role for AI reviews. Empty = first active user in the role.",
               placeholder=True)
    await seed(db, "feature_flags", {}, category="platform", label="Feature flags",
               description="Hide a module tab in this environment by setting it to false.", placeholder=False)
    await seed(db, "branding", {"app_name": "JB Elite One", "primary_color": "#1F99DD", "logo_url": "/jb-logo.png",
                                "powered_by": "Powered by Bloom DevLabs", "powered_by_modules": ["marketing"]},
               category="platform", label="Branding",
               description="JB Elite branding; BloomConnect and BloomEngage show 'Powered by Bloom DevLabs'.",
               placeholder=False)
