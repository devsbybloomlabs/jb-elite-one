"""Every AI action passes through here (Sched. B Sec. 4.1, AI-07/08/09).

- AI-07: some actions always need a person; this list is fixed in code and cannot be
  switched to automatic from super admin.
- AI-08: routine actions the AI may do alone, as set in the automation matrix rule.
- AI-09: anything below the confidence threshold, or outside the rulebook, goes to a named
  person with its context attached.
Every decision is written to the audit trail with actor type "ai".
"""

from typing import Any, Awaitable, Callable

from app.core import audit
from app.core.db import db
from app.core.ids import new_id, now
from app.core.notifications import notify
from app.rules import get, validator

ALWAYS_HUMAN = {
    "pricing_exception": "Pricing exception",
    "discount_above_limit": "Discount above limit",
    "new_commercial_commitment": "New commercial commitment",
    "payment": "Payment",
    "journal_adjustment": "Journal adjustment",
}

MODES = ("auto", "human_required")
DEFAULT_THRESHOLD = 0.8

# queue items a person raises for another person to check (no AI involved): worded as a check, not an AI proposal
PERSON_CHECKS = {"offline_review"}

DEFAULT_MATRIX = {
    # AI-08 routine work the AI may do alone when confident
    "send_reminder": {"label": "Routine reminders", "mode": "auto", "route_to_role": "sales_manager"},
    "status_update": {"label": "Customer status updates", "mode": "auto", "route_to_role": "logistics_manager"},
    "categorize_message": {"label": "Categorize incoming email/messages", "mode": "auto", "route_to_role": "sales_manager"},
    "draft_reply": {"label": "Draft replies (sent by a person)", "mode": "auto", "route_to_role": "sales_manager"},
    "draft_quotation": {"label": "Draft quotations", "mode": "auto", "route_to_role": "sales_manager"},
    "data_entry_from_document": {"label": "Data entry from validated documents", "mode": "auto",
                                 "route_to_role": "finance_manager"},
    # P2 comms and Teams support
    "supplier_update_from_email": {"label": "Record supplier commitments from email", "mode": "auto",
                                   "route_to_role": "purchasing_manager"},
    "support_reply": {"label": "Answer clients in Teams", "mode": "auto", "route_to_role": "service_manager"},
    "support_action": {"label": "Client requests needing staff approval", "mode": "human_required",
                       "route_to_role": "service_manager"},
    "escalation": {"label": "Escalations (AI could not resolve)", "mode": "human_required",
                   "route_to_role": "sales_manager"},
    # P4 finance
    "collection_reminder": {"label": "Payment reminders to customers", "mode": "auto", "route_to_role": "accountant"},
    "finance_insights": {"label": "Financial analyst flags", "mode": "auto", "route_to_role": "finance_manager"},
    # P5 expenses
    "receipt_ocr": {"label": "Read receipts (OCR)", "mode": "auto", "route_to_role": "accountant"},
    "receipt_validation": {"label": "Validate receipts and pick the expense category", "mode": "auto",
                           "route_to_role": "finance_manager"},
    # P6 service
    "ticket_triage": {"label": "Triage service tickets and suggest fixes", "mode": "auto",
                      "route_to_role": "service_manager"},
    "false_urgency": {"label": "Flag false urgency on tickets", "mode": "human_required",
                      "route_to_role": "service_manager"},
    "technical_query": {"label": "Answer clients' technical queries", "mode": "auto",
                        "route_to_role": "service_manager"},
    # P7 intelligence
    "forecast_shortfall": {"label": "Shortfall actions from the forecast", "mode": "auto",
                           "route_to_role": "sales_manager"},
    "machine_diagnosis": {"label": "Remote machine diagnosis", "mode": "auto", "route_to_role": "service_manager"},
    "carrier_tracking": {"label": "Shipment scans and ETAs from carrier emails (deliveries always checked by a person)",
                         "mode": "auto", "route_to_role": "logistics_manager"},
    "competitor_extract": {"label": "Record competitor equipment from visit notes", "mode": "auto",
                           "route_to_role": "sales_manager"},
    "market_brief": {"label": "Market research briefs", "mode": "auto", "route_to_role": "sales_manager"},
    "management_advice": {"label": "Management advisor answers", "mode": "auto", "route_to_role": "ceo"},
    # P18C clock-in selfie check: doubtful photos always go to HR, and never block the clock-in
    "clockin_face_check": {"label": "Clock-in photo does not match the profile photo", "mode": "human_required",
                           "route_to_role": "hr_officer"},
    # P20 offline first: a field action sent very late, or that no longer fit, is kept and shown to a reviewer
    "offline_review": {"label": "Something done offline", "mode": "human_required",
                       "route_to_role": "sales_manager"},
    # AI-07 locked
    **{k: {"label": v, "mode": "human_required", "route_to_role": "ceo" if k != "journal_adjustment" else "finance_manager",
           "locked": True} for k, v in ALWAYS_HUMAN.items()},
}


@validator("automation_matrix")
def _validate(value):
    if not isinstance(value, dict):
        raise ValueError("automation_matrix must be an object")
    for key, cfg in value.items():
        if cfg.get("mode") not in MODES:
            raise ValueError(f"{key}: mode must be one of {MODES}")
        if key in ALWAYS_HUMAN and cfg["mode"] != "human_required":
            raise ValueError(f"{key} always needs a person (Sched. B Sec. 4.1) and cannot be automated")
        t = cfg.get("threshold")
        if t is not None and not (0 < t <= 1):
            raise ValueError(f"{key}: threshold must be between 0 and 1")
        if not cfg.get("route_to_role"):
            raise ValueError(f"{key}: route_to_role is required")
    missing = set(ALWAYS_HUMAN) - set(value)
    if missing:
        raise ValueError(f"Always-human actions can't be removed: {', '.join(sorted(missing))}")


@validator("ai_confidence_threshold")
def _validate_threshold(value):
    if not isinstance(value, (int, float)) or not (0 < value <= 1):
        raise ValueError("Threshold must be between 0 and 1")


async def _named_person(role: str, company_id: str | None = None) -> str | None:
    """Escalation contact for the role, else the first active user in the role who covers the company."""
    contacts = await get("escalation_contacts", {}) or {}
    if contacts.get(role):
        return contacts[role]
    q = {"role_ids": role, "active": True}
    if company_id:
        u = await db.users.find_one({**q, "company_ids": {"$in": [company_id, "*"]}}, {"_id": 1}, sort=[("created_at", 1)])
        if u:
            return u["_id"]
    u = await db.users.find_one(q, {"_id": 1}, sort=[("created_at", 1)])
    return u["_id"] if u else None


# Handlers run when a person resolves a review for that action: fn(review, approved, final, user)
ON_RESOLVED: dict[str, Callable[..., Awaitable[Any]]] = {}


def on_resolved(action: str):
    def wrap(fn):
        ON_RESOLVED[action] = fn
        return fn

    return wrap


async def run_resolved(review: dict, approved: bool, final: Any, user: dict) -> Any:
    fn = ON_RESOLVED.get(review["action"])
    return await fn(review, approved, final, user) if fn else None


async def decide(action: str, *, confidence: float | None, proposed: Any, context: dict | None = None,
                 within_rulebook: bool = True, summary: str = "", company_id: str | None = None,
                 require_review: str | None = None, route_to_role: str | None = None,
                 reasons: list[str] | None = None, sources: list[dict] | None = None) -> dict:
    """Return {"outcome": "auto"|"review", ...}. On "review" a queue item is created for a named person.
    require_review forces a person (with that reason), e.g. a sensitive reply or a suspected injection."""
    matrix = await get("automation_matrix", DEFAULT_MATRIX)
    cfg = matrix.get(action) or DEFAULT_MATRIX.get(action) or {"mode": "human_required", "route_to_role": "ceo",
                                                                 "label": action}
    if route_to_role:
        cfg = {**cfg, "route_to_role": route_to_role}
    threshold = cfg.get("threshold") or await get("ai_confidence_threshold", DEFAULT_THRESHOLD)

    kind = None
    if require_review:
        outcome, reason, kind = "review", require_review, "flagged"
    elif action in ALWAYS_HUMAN or cfg["mode"] == "human_required":
        outcome, reason = "review", "Always needs a person" if action in ALWAYS_HUMAN else "Set to human review"
        kind = "always_human" if action in ALWAYS_HUMAN else "setting"
    elif not within_rulebook:
        outcome, reason, kind = "review", "Outside the rulebook", "rulebook"
    elif confidence is None or confidence < threshold:
        outcome, reason = "review", f"Confidence {confidence if confidence is not None else 'unknown'} below {threshold}"
        kind = "confidence"
    else:
        outcome, reason = "auto", f"Routine action, confidence {confidence} >= {threshold}"

    ai_actor = {"type": "ai", "id": "ai-gateway", "name": "JB Elite AI"}
    result = {"outcome": outcome, "reason": reason, "action": action, "threshold": threshold, "confidence": confidence}
    if outcome == "review":
        role = cfg["route_to_role"]
        person = await _named_person(role, company_id)
        item = {
            "_id": new_id("air"), "action": action, "label": cfg.get("label", action), "summary": summary,
            "proposed": proposed, "context": context or {}, "confidence": confidence, "reason": reason,
            "reason_kind": kind, "threshold": threshold, "reasons": reasons or [], "sources": sources or [],
            "route_to_role": role, "assigned_to": person, "status": "open", "company_id": company_id,
            "created_at": now(),
        }
        await db.ai_reviews.insert_one(item)
        head = "Needs a look" if action in PERSON_CHECKS else "AI needs your review"
        await notify(title=f"{head}: {cfg.get('label', action)}", body=f"{summary}\n{reason}".strip(),
                     tier="urgent" if action in ALWAYS_HUMAN else "standard",
                     user_ids=[person] if person else None, roles=None if person else [role],
                     link=f"/ai/reviews/{item['_id']}", entity="ai_review", entity_id=item["_id"])
        result["review_id"] = item["_id"]
        result["assigned_to"] = person
    await audit.log(ai_actor, f"ai.{outcome}", "ai_action", result.get("review_id"), reason=reason,
                    after={"action": action, "proposed": proposed, "confidence": confidence}, company_id=company_id)
    return result
