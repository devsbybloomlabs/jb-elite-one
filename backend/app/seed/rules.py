from app.ai.gateway import DEFAULT_MATRIX as AI_MATRIX, DEFAULT_THRESHOLD
from app.ai.router import DEFAULT_ROUTING
from app.core.notifications import DEFAULT_CHANNELS
from app.modules.support.matrix import DEFAULT_SUPPORT_MATRIX
from app.modules.comms.routing import DEFAULT_ROUTING
from app.modules.field.common import (DEFAULT_COMMISSION, DEFAULT_MATCH_WINDOW_DAYS, DEFAULT_MISSED, DEFAULT_RADIUS_M,
                                      DEFAULT_TARGETS)
from app.modules.finance.common import (DEFAULT_BANK_MATCH, DEFAULT_FINANCE_ALERTS, DEFAULT_MILESTONES,
                                        DEFAULT_REMINDERS)
from app.modules.sales.terms import DEFAULT_QUOTATION_TERMS
from app.rules import seed
from app.rules.authority import DEFAULT_DEPT_HEADS, DEFAULT_MATRIX, DOC_TYPES


FEATURE_FLAGS_DESCRIPTION = ("Switch a module off in this environment by setting it to false: its tab is hidden and "
                             "its API, exports and files are closed too (admin stays on).")
OLD_FEATURE_FLAGS_DESCRIPTIONS = {"Hide a module tab in this environment by setting it to false."}

P21_OLD_LEAVE_CHAIN = [{"up_to": None, "approver_role": "dept_manager"}]
# an early P21 dev build stored this form (two open tiers), which the matrix validator rejects; move it too
P21_DEV_LEAVE_CHAIN = [{"up_to": None, "approver_role": "dept_manager"}, {"up_to": None, "approver_role": "hr_officer"}]


def p21_leave_chain_updates(matrix: dict) -> dict:
    """The $set that moves leave and overtime to department head then HR, for chains still on the old single
    department-head tier. A chain an admin edited is left alone."""
    return {f"value.{t}": DEFAULT_MATRIX[t] for t in ("leave", "overtime")
            if matrix.get(t) in (P21_OLD_LEAVE_CHAIN, P21_DEV_LEAVE_CHAIN)}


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
               description=FEATURE_FLAGS_DESCRIPTION, placeholder=False)
    await seed(db, "branding", {"app_name": "JB Elite One", "primary_color": "#1F99DD", "logo_url": "/jb-logo.png",
                                "powered_by": "Powered by Bloom DevLabs", "powered_by_modules": ["marketing"]},
               category="platform", label="Branding",
               description="JB Elite branding; BloomConnect and BloomEngage show 'Powered by Bloom DevLabs'.",
               placeholder=False)
    # P1 RFQ-to-Delivery (values are placeholders until the client rulebook, input 3, arrives)
    await seed(db, "lead_time_defaults", {"part": 14, "consumable": 14, "kit": 30, "handler": 180},
               category="sales", label="Standard lead times (days)",
               description="Quoted lead time by item category when stock is short (SAL-04).", placeholder=True)
    await seed(db, "quotation_validity_days", 30, category="sales", label="Quotation validity (days)",
               description="How long a quotation stays valid after it is sent.", placeholder=True)
    await seed(db, "quotation_terms", DEFAULT_QUOTATION_TERMS, category="sales", label="Quotation terms",
               description=("What the printed quotation says (SALES-4): terms and conditions, payment terms ({days} = the "
                            "customer's payment days), VAT rate (empty = the company's VAT rate) and whether prices include "
                            "VAT, plus the address, TIN and contact lines printed under each company's name. A draft "
                            "quotation can override them; validity comes from 'Quotation validity (days)'."),
               placeholder=True)
    await seed(db, "quote_discount_free_pct", 0, category="sales", label="Discount allowed without approval (%)",
               description="Discounts above this, or prices below list, go to an approver before sending (SAL-05).",
               placeholder=True)
    await seed(db, "quote_follow_up_days", [3, 7, 14], category="sales", label="Quotation follow-ups (days after sending)",
               description="When customers get reminders about open quotations (SAL-06).", placeholder=True)
    await seed(db, "reservation_hold_days", 14, category="inventory", label="Reservation hold (days)",
               description="Stock reserved for a draft or sent quotation is released after this many days (INV-03).",
               placeholder=True)
    await seed(db, "purchasing_steps", {"request_approval": "manual", "rfq_required_above_php": 100_000,
                                        "po_approval": "manual", "send_po": "manual"},
               category="purchasing", label="Purchasing steps",
               description="Each purchasing step set to automatic or manual (PUR-05).", placeholder=True)
    await seed(db, "three_way_match_tolerance", {"qty": 0, "price_pct": 1.0}, category="purchasing",
               label="Three-way match tolerance",
               description="Allowed difference between PO, receipt and supplier invoice before it is flagged (PUR-06).",
               placeholder=True)
    await seed(db, "customer_update_interval_days", 5, category="logistics", label="Customer update interval (days)",
               description="Customers get an order update this often, and on every status change (LOG-04).",
               placeholder=True)
    # P2 AI comms + Teams support (placeholders until the client confirms routing and the Teams scope)
    await seed(db, "comms_routing", DEFAULT_ROUTING, category="ai", label="Email routing",
               description="Department and role that receives each email category (COM-05).", placeholder=True)
    await seed(db, "support_matrix", DEFAULT_SUPPORT_MATRIX, category="ai", label="Teams support automation matrix",
               description="What the Teams agent does alone (auto), asks the client to confirm (confirm), sends to "
                           "staff (staff_approval), or refuses (TMS-06).", placeholder=True)
    await seed(db, "ai_redaction", {"enabled": True}, category="ai", label="AI data protection: redaction",
               description="Mask government ids, bank account and card numbers, and passwords/tokens in text before "
                           "it is sent to the AI provider (AI-11). Turn off only to troubleshoot.", placeholder=False)
    await seed(db, "ai_routing", DEFAULT_ROUTING, category="ai", label="AI provider routing",
               description="Which AI provider handles each kind of task, in the order to try them (claude, openai, "
                           "opencode, openrouter; add ':fast' for the quick model). A provider without a key is skipped and a "
                           "failing one falls back to the next. Used when AI_PROVIDER=auto.", placeholder=True)
    # P16: routing stored before OpenRouter existed gets it appended at the end of each route (never reordered)
    stored_routing = await db.rules.find_one({"_id": "ai_routing"}, {"value": 1})
    routes = ((stored_routing or {}).get("value") or {}).get("routes") or {}
    from app.ai.router import DEFAULT_ROUTING as AI_ROUTING_DEFAULT
    patch = {}
    for cat, providers in routes.items():
        if isinstance(providers, list) and not any(str(p).startswith("openrouter") for p in providers):
            extra = [p for p in AI_ROUTING_DEFAULT["routes"].get(cat, []) if p.startswith("openrouter")]
            if extra:
                patch[f"value.routes.{cat}"] = providers + extra
    if patch:
        await db.rules.update_one({"_id": "ai_routing"}, {"$set": patch})
    await seed(db, "support_sla_seconds", 180, category="ai", label="Teams first-reply target (seconds)",
               description="First-reply time target for Teams support conversations (TMS-11).", placeholder=False)
    # P3 field sales (placeholders until the client rulebook, input 3)
    await seed(db, "visit_checkin_radius_m", DEFAULT_RADIUS_M, category="sales", label="Visit check-in radius (m)",
               description="A check-in farther than this from the customer's map pin is flagged (SAL-07).",
               placeholder=True)
    await seed(db, "visit_match_window_days", DEFAULT_MATCH_WINDOW_DAYS, category="sales",
               label="Visit-to-PO match window (days)",
               description="A PO with a visit or forecast for that customer this many days before it is a worked "
                           "deal; otherwise windfall (SAL-10).", placeholder=True)
    await seed(db, "missed_opportunity_rules", DEFAULT_MISSED, category="sales", label="Missed-opportunity flags",
               description="When the heat map flags an account: top customer or open quote without a recent visit, "
                           "equipment due without an opportunity, lapsed orders (SAL-11).", placeholder=True)
    await seed(db, "sales_targets", DEFAULT_TARGETS, category="sales", label="Sales targets (PHP minor units)",
               description="Monthly target per rep; by_user overrides by user id (SAL-12).", placeholder=True)
    await seed(db, "commission_plan", DEFAULT_COMMISSION, category="sales", label="Commission plan",
               description="Commission % on POs, windfall multiplier and pipeline stage weights for the forecast "
                           "(SAL-12, KPI-04/05).", placeholder=True)
    # P4 finance (placeholders until the client's finance data, input 2, and rulebook, input 3)
    await seed(db, "billing_milestones", DEFAULT_MILESTONES, category="finance", label="Billing milestones",
               description="How a sales order is invoiced: project items (handlers, kits) in milestones, other items on "
                           "delivery. auto_issue posts invoices without a person issuing them (FIN-01).", placeholder=True)
    await seed(db, "collection_reminders", DEFAULT_REMINDERS, category="finance", label="Collection reminders",
               description="Days from the due date when customers get a payment reminder (negative = before), and when "
                           "an overdue invoice is escalated (FIN-03).", placeholder=True)
    await seed(db, "bank_match_tolerance", DEFAULT_BANK_MATCH, category="finance", label="Bank matching tolerance",
               description="Amount difference (minor units) and days either side allowed when suggesting bank matches "
                           "(FIN-04).", placeholder=True)
    await seed(db, "finance_alerts", DEFAULT_FINANCE_ALERTS, category="finance", label="Financial analyst thresholds",
               description="Budget variance %, cash floor (PHP minor units) and days overdue that the financial analyst "
                           "flags (AI-05).", placeholder=True)
    # authority matrix stored before P4 lacks the journal chain
    # P5 module rules (each module seeds its own, PLACEHOLDER until the rulebook, input 3)
    from app.modules.hr.rules import seed_rules as hr_rules
    from app.modules.expenses.rules import seed_rules as expense_rules
    from app.modules.kpi.rules import seed_rules as kpi_rules
    from app.modules.service.rules import seed_rules as service_rules
    from app.modules.intel.rules import seed_rules as intel_rules
    from app.modules.portal.rules import seed_rules as portal_rules
    from app.modules.marketing.rules import seed_rules as marketing_rules
    from app.modules.public.rules import seed_rules as website_rules
    from app.modules.devices.rules import seed_rules as mobile_rules
    from app.modules.activity.rules import seed_rules as activity_rules
    from app.modules.hr.statutory_reports import seed_rules as statutory_rules
    from app.modules.finance.books import seed_rules as books_rules
    from app.modules.hr.privacy import seed_rules as privacy_rules
    from app.modules.hr.face_check import seed_rules as face_rules
    from app.modules.admin.rules import seed_rules as admin_rules
    from app.modules.geo.place import seed_rules as place_rules
    from app.core.offline import seed_rules as offline_rules
    from app.modules.today.studio import seed_rules as lead_digest_rules
    from app.modules.itinerary.rules import seed_rules as sop_day_rules
    from app.modules.m365.rules import seed_rules as teams_rules
    for fn in (place_rules, admin_rules, hr_rules, expense_rules, kpi_rules, service_rules, intel_rules, portal_rules, marketing_rules,
               website_rules, mobile_rules, activity_rules, statutory_rules, books_rules, privacy_rules, face_rules, offline_rules, lead_digest_rules,
               sop_day_rules, teams_rules):
        await fn(db)
    # authority matrix stored before P4/P5 lacks the newer doc types; add them without touching edited ones
    auth = await db.rules.find_one({"_id": "authority_matrix"}, {"value": 1})
    if auth:
        for doc_type in DOC_TYPES:
            if doc_type not in auth["value"]:
                await db.rules.update_one({"_id": "authority_matrix"},
                                          {"$set": {f"value.{doc_type}": DEFAULT_MATRIX[doc_type]}})
        # FIN-18: admin requests moved from the department head to HR; only a chain nobody edited is moved
        if auth["value"].get("admin_request") == [{"up_to": None, "approver_role": "dept_manager"}]:
            await db.rules.update_one({"_id": "authority_matrix"},
                                      {"$set": {"value.admin_request": DEFAULT_MATRIX["admin_request"]}})
    # P21: leave and overtime gain HR after the department head; only chains nobody edited are moved
    if auth and (moves := p21_leave_chain_updates(auth["value"])):
        await db.rules.update_one({"_id": "authority_matrix"}, {"$set": moves})
    heads = await db.rules.find_one({"_id": "department_heads"}, {"value": 1})
    if heads and "HR" not in heads["value"]:
        await db.rules.update_one({"_id": "department_heads"}, {"$set": {"value.HR": DEFAULT_DEPT_HEADS["HR"]}})
    if heads and "Management" not in heads["value"]:  # P28 (FLOW4-18)
        await db.rules.update_one({"_id": "department_heads"}, {"$set": {"value.Management": DEFAULT_DEPT_HEADS["Management"]}})
    # Teams support matrix stored before P6 lacks technical_query; add new tools without touching edited ones
    sup = await db.rules.find_one({"_id": "support_matrix"}, {"value": 1})
    if sup:
        for key, cfg in DEFAULT_SUPPORT_MATRIX.items():
            if key not in (sup.get("value") or {}):
                await db.rules.update_one({"_id": "support_matrix"}, {"$set": {f"value.{key}": cfg}})
    # PLT-03: feature flags close the module in the API too; refresh the stored description unless someone edited it
    await db.rules.update_one({"_id": "feature_flags", "description": {"$in": list(OLD_FEATURE_FLAGS_DESCRIPTIONS)}},
                              {"$set": {"description": FEATURE_FLAGS_DESCRIPTION}})
    # automation matrix stored before P2 lacks the new actions; add them without touching edited ones
    stored = await db.rules.find_one({"_id": "automation_matrix"}, {"value": 1})
    if stored:
        for key, cfg in AI_MATRIX.items():
            if key not in stored["value"]:
                await db.rules.update_one({"_id": "automation_matrix"}, {"$set": {f"value.{key}": cfg}})
