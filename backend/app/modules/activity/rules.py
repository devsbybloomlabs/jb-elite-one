"""P11 activity feed rule defaults (Squadzip-style stories, ziptags, report templates). PLACEHOLDER until JB Elite
shares its own Squadzip setup (client input 1): the activity tags, report templates and who sees which post."""

import re

from app.rules import seed, validator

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


# P23 (PLACEHOLDER until JB Elite says whether every stage change needs remarks): off by default so the board's drag
# and drop stays one move; the deal sheet always offers the remarks box.
DEFAULT_PIPELINE_UPDATE = {"remarks_required_on_stage_change": False, "duplicate_similarity": 0.75}


@validator("pipeline_update")
def _validate_pipeline_update(value):
    if not isinstance(value, dict):
        raise ValueError("pipeline_update must be an object")
    if not isinstance(value.get("remarks_required_on_stage_change", False), bool):
        raise ValueError("remarks_required_on_stage_change must be true or false")
    sim = value.get("duplicate_similarity", 0.75)
    if not isinstance(sim, (int, float)) or isinstance(sim, bool) or not 0 <= sim <= 1:
        raise ValueError("duplicate_similarity must be a number from 0 to 1")


FIELD_TYPES = ("text", "checkbox_group", "company", "photo")
KEY = re.compile(r"^[a-z][a-z0-9_]{1,40}$")
TAG = re.compile(r"^[A-Za-z][A-Za-z0-9_]{1,40}$")


@validator("report_templates")
def _validate_templates(value):
    """P23: the Control Room template builder writes this rule; every template and field is checked here."""
    if not isinstance(value, list) or not value:
        raise ValueError("Add at least one template")
    keys = set()
    for t in value:
        if not isinstance(t, dict):
            raise ValueError("Each template must be an object")
        name = t.get("label") or t.get("key") or "a template"
        if not KEY.match(str(t.get("key") or "")):
            raise ValueError(f"{name}: the key must be lower case letters, digits or _ (2 to 41 characters)")
        if t["key"] in keys:
            raise ValueError(f"Two templates use the key {t['key']}")
        keys.add(t["key"])
        if not str(t.get("label") or "").strip():
            raise ValueError(f"{t['key']}: give it a name")
        if not TAG.match(str(t.get("tag") or "")):
            raise ValueError(f"{name}: the ziptag must be letters, digits or _ with no spaces (for example Site_Inspection)")
        roles = t.get("roles", [])
        if not isinstance(roles, list) or not all(isinstance(r, str) for r in roles):
            raise ValueError(f"{name}: roles must be a list of role ids")
        fields = t.get("fields")
        if not isinstance(fields, list) or not fields:
            raise ValueError(f"{name}: add at least one field")
        fkeys = set()
        for f in fields:
            if not isinstance(f, dict) or f.get("type") not in FIELD_TYPES:
                raise ValueError(f"{name}: each field type must be one of {', '.join(FIELD_TYPES)}")
            if not KEY.match(str(f.get("key") or "")) or f["key"] in fkeys:
                raise ValueError(f"{name}: field keys must be unique lower case words")
            fkeys.add(f["key"])
            if not str(f.get("label") or "").strip():
                raise ValueError(f"{name}: every field needs a label")
            if f["type"] == "checkbox_group":
                opts = f.get("options")
                if not isinstance(opts, list) or not opts or not all(isinstance(o, dict) and str(o.get("label") or "").strip()
                                                                     and TAG.match(str(o.get("tag") or "")) for o in opts):
                    raise ValueError(f"{name}: {f['label']} needs options, each with a label and a ziptag")
            if f["type"] == "photo":
                n = f.get("min", 1)
                if not isinstance(n, int) or isinstance(n, bool) or not 1 <= n <= 6:
                    raise ValueError(f"{name}: {f['label']} must ask for 1 to 6 photos")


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
    await seed(db, "pipeline_update", DEFAULT_PIPELINE_UPDATE, category="sales", label="Pipeline updates",
               description="P23 (SOP JBE-ADM-008 step 5): require remarks with every deal stage change (Squadzip's "
                           "Required Remarks), and how alike a new deal's title must be to an open one on the same "
                           "customer to warn about a duplicate (0 to 1).", placeholder=True)
    await db.rules.update_one({"_id": "activity_tags", "updated_by": "seed", "value": {"$ne": DEFAULT_TAGS}},
                              {"$set": {"value": DEFAULT_TAGS}})
    # templates still exactly as seeded (nobody edited them) take the newer defaults
    await db.rules.update_one({"_id": "report_templates", "updated_by": "seed", "value": {"$ne": DEFAULT_TEMPLATES}},
                              {"$set": {"value": DEFAULT_TEMPLATES}})
    await seed(db, "report_templates", DEFAULT_TEMPLATES, category="activity", label="Report templates",
               description="Two-minute report forms per team; ticked options become ziptags (P11)", placeholder=True)
    from app.modules.activity.team import seed_rules as team_rules  # P26F: activity_points
    await team_rules(db)
