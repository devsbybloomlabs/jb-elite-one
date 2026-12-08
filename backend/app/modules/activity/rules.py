"""P11 activity feed rule defaults (Squadzip-style stories, ziptags, report templates). PLACEHOLDER until JB Elite
shares its own Squadzip setup (client input 1): the activity tags, report templates and who sees which post."""

from app.rules import seed

# Who sees each kind of post. everyone: staff in the company who can view the post's module; team: the poster plus
# the module's approvers (managers), or for a free story the poster's department; private: the poster and the people
# tagged in it.
DEFAULT_FEED = {
    "visibility": {"story": "everyone", "visit_checkin": "everyone", "visit_report": "everyone", "clock": "team",
                   "task": "team", "task_assigned": "team", "opp_stage": "everyone", "expense": "team", "ticket": "everyone",
                   "after_work": "everyone"},
    "stale_deal_days": 14,  # a deal with no update for this long is "not updated" on Home and the pipeline
}

DEFAULT_TAGS = ["Sales_Activity", "Daily_Activity_Report", "Service_Activity_Report", "Internal_Meeting",
                "Customer_Support", "Phone_call", "Viber_call", "Video_call", "Email", "SMS", "Face_to_face", "Meeting",
                "New_lead", "Lost", "Proposal_sent", "Remote_work", "Key_account", "Moved_forward", "Continuing"]

# each option's tag is its label, so the tag people see under a post matches the button they tapped
TOUCHPOINTS = [("Face to face", "Face_to_face"), ("Phone call", "Phone_call"), ("Video call", "Video_call"),
               ("Email", "Email"), ("SMS", "SMS")]


def _opts(pairs):
    return [{"label": label, "tag": tag} for label, tag in pairs]


DEFAULT_TEMPLATES = [
    {"key": "sales_activity", "label": "Sales activity", "tag": "Sales_Activity", "fields": [
        {"key": "touchpoint", "type": "checkbox_group", "label": "Touchpoint", "options": _opts(TOUCHPOINTS)},
        {"key": "company", "type": "company", "label": "Company"},
        {"key": "contacts", "type": "text", "label": "Contact person(s)"},
        {"key": "progress", "type": "checkbox_group", "label": "Progress",
         "options": _opts([("Moved forward", "Moved_forward"), ("Continuing", "Continuing"), ("Lost", "Lost")])},
        {"key": "remarks", "type": "text", "label": "Remarks", "long": True}]},
    {"key": "daily_activity", "label": "Daily activity report", "tag": "Daily_Activity_Report", "fields": [
        {"key": "company", "type": "company", "label": "Company"},
        {"key": "classification", "type": "checkbox_group", "label": "Account",
         "options": _opts([("Key account", "Key_account"), ("New lead", "New_lead")])},
        {"key": "remarks", "type": "text", "label": "What happened today", "long": True, "required": True}]},
    {"key": "internal_meeting", "label": "Internal meeting", "tag": "Internal_Meeting", "fields": [
        {"key": "medium", "type": "checkbox_group", "label": "Medium",
         "options": _opts([("In person", "In_person"), ("Video call", "Video_call")])},
        {"key": "agenda", "type": "text", "label": "Agenda"},
        {"key": "remarks", "type": "text", "label": "Topics and action items", "long": True}]},
    {"key": "service_activity", "label": "Service activity", "tag": "Service_Activity_Report", "fields": [
        {"key": "company", "type": "company", "label": "Company"},
        {"key": "touchpoint", "type": "checkbox_group", "label": "Touchpoint", "options": _opts(TOUCHPOINTS)},
        {"key": "remarks", "type": "text", "label": "Work done", "long": True}]},
]


async def seed_rules(db):
    await seed(db, "activity_feed", DEFAULT_FEED, category="activity", label="Activity feed",
               description="Who sees each kind of post on Home, and when a deal counts as not updated (P11)",
               placeholder=True)
    await seed(db, "activity_tags", DEFAULT_TAGS, category="activity", label="Activity ziptags",
               description="Activity tags offered in the composer; people can also add new ones with # (P11)",
               placeholder=True)
    await seed(db, "pipeline_stage_labels", {}, category="sales", label="Pipeline stage names",
               description="Display names for the pipeline stages (lead, rfq, quoted, won, lost), e.g. the client's Squadzip "
                           "stage names; empty keeps the defaults (P11)", placeholder=True)
    await db.rules.update_one({"_id": "activity_tags", "updated_by": "seed", "value": {"$ne": DEFAULT_TAGS}},
                              {"$set": {"value": DEFAULT_TAGS}})
    # templates still exactly as seeded (nobody edited them) take the newer defaults
    await db.rules.update_one({"_id": "report_templates", "updated_by": "seed", "value": {"$ne": DEFAULT_TEMPLATES}},
                              {"$set": {"value": DEFAULT_TEMPLATES}})
    await seed(db, "report_templates", DEFAULT_TEMPLATES, category="activity", label="Report templates",
               description="Two-minute report forms per team; ticked options become ziptags (P11)", placeholder=True)
