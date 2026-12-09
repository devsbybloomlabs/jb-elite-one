"""Deterministic keyword planner standing in for the model on the mock provider (P14E), so JB AI demos without keys.

`plan(message)` maps common requests to catalog tools: a list of (tool name, args). It never touches the database.
The live model path (loop.py) does its own tool selection; this is only used when the chat route resolves to mock.
"""

import re

# (pattern, tool name, args builder taking the regex match and the whole message)
READS: list[tuple[str, str, callable]] = [
    (r"overdue|past due|who owes|owe us|receivable|unpaid invoice|collections?", "get_finance_invoices",
     lambda m, t: {"overdue": True, "limit": 20}),
    (r"\binvoices?\b", "get_finance_invoices", lambda m, t: {"limit": 20}),
    (r"\bshortfalls?\b", "get_intel_forecast_shortfalls", lambda m, t: {}),
    (r"forecast|projection", "get_intel_forecast", lambda m, t: {}),
    (r"cross.?sell", "get_intel_cross_sell", lambda m, t: {}),
    (r"competitors?", "get_intel_competitors", lambda m, t: {}),
    (r"market (trend|news)|markets?\b", "get_intel_markets", lambda m, t: {}),
    (r"\bbriefs?\b", "get_intel_briefs", lambda m, t: {}),
    (r"ceo|headline|how are we doing|company health|executive", "get_dashboard_ceo", lambda m, t: {}),
    (r"my tasks|open tasks|to.?do|tasks? (list|due)|what.*(on my plate|do i have)", "get_comms_tasks",
     lambda m, t: {"mine": True, "status": "open", "limit": 20}),
    (r"tickets?|service requests?|breakdowns?", "get_service_tickets", lambda m, t: {"open": True, "limit": 20}),
    (r"work orders?", "get_service_work_orders", lambda m, t: {}),
    (r"low stock|stock alerts?|reorder|running out|inventory alerts?", "get_inventory_alerts", lambda m, t: {}),
    (r"inventory|stock level|stock on hand", "get_inventory_summary", lambda m, t: {}),
    (r"pipeline|opportunit|deals?\b", "get_opportunities_summary", lambda m, t: {"mine": bool(re.search(r"\b(my|mine|i have)\b", t.lower()))}),
    (r"quotations?|quotes?\b", "get_quotations", lambda m, t: {"limit": 20}),
    (r"shipments?|deliver(y|ies)", "get_logistics_shipments", lambda m, t: {"limit": 20}),
    (r"sales orders?|\borders?\b", "get_logistics_orders", lambda m, t: {"limit": 20}),
    (r"purchase orders?|\bpos?\b|suppliers?", "get_purchasing_orders", lambda m, t: {}),
    (r"approvals?|waiting for me|need my (ok|approval)", "get_approvals_inbox", lambda m, t: {}),
    (r"ai review|review queue", "get_ai_reviews", lambda m, t: {}),
    (r"leave balance|my leave|vacation|days off", "get_hr_me_leave", lambda m, t: {}),
    (r"payslips?|my pay\b", "get_hr_me_payslips", lambda m, t: {}),
    (r"my attendance|timesheet|clock.?in (history|record)", "get_hr_me_attendance", lambda m, t: {}),
    (r"expense claims?|\bclaims?\b|expenses", "get_expenses_claims", lambda m, t: {"scope": "mine", "limit": 20}),
    (r"commission|my kpi|performance|my targets?", "get_kpi_me", lambda m, t: {}),
    (r"visits?|field sales", "get_field_visits", lambda m, t: {}),
    (r"inbox|emails?|messages?", "get_comms_messages", lambda m, t: {"limit": 20}),
    (r"notifications?|alerts?\b", "get_notifications", lambda m, t: {}),
    (r"customers?|clients?|accounts?\b", "get_customers", lambda m, t: {"q": _name_after(t, r"(?:customers?|clients?|accounts?)"),
                                                                       "limit": 10}),
    (r"\b(how (do|can) i|where (do|can) i|help with|what does)\b", "post_help_ask", lambda m, t: {"body": {"question": t[:500]}}),
]

CLOCK = re.compile(r"clock(?:ed)?\s*(?:me\s*)?(in|out)\b|(?:punch|check)\s*(?:me\s*)?(in|out)\b", re.I)
TASK = re.compile(r"(?:create|add|make|new|set up)\s+(?:a\s+|an\s+)?(?:new\s+)?(?:high priority\s+)?task\s*(?:for|to|called|named|:|-)?\s*(.+)", re.I)
REMIND = re.compile(r"remind me to\s+(.+)", re.I)

STOPWORDS = {"list", "show", "me", "all", "my", "the", "our", "a", "of", "for", "with", "open", "and", "please", "status"}


def _name_after(text: str, noun: str) -> str | None:
    """'show customer Acme' -> 'Acme'. None when the message names no one (lists the first customers)."""
    m = re.search(noun + r"\s+(?:called|named|for|about|:)?\s*([A-Za-z0-9&.' -]{2,60})", text, re.I)
    if not m:
        return None
    words = [w for w in m.group(1).split() if w.lower() not in STOPWORDS]
    return " ".join(words) or None


def plan(message: str) -> list[dict]:
    """[{tool, args, write}] in order. Empty when nothing matches (the caller then searches the catalog)."""
    text = message.strip()
    low = text.lower()
    m = CLOCK.search(text)
    if m:
        action = (m.group(1) or m.group(2)).lower()
        return [{"tool": "post_hr_me_clock", "args": {"body": {"action": action, "via": "ace"}}, "write": True}]
    m = TASK.search(text) or REMIND.search(text)
    if m:
        title = m.group(1).strip().rstrip(".")[:160]
        body = {"title": title if len(title) >= 2 else "Task from JB AI"}
        if re.search(r"urgent|high priority|asap", low):
            body["priority"] = "high"
        return [{"tool": "post_comms_tasks", "args": {"body": body}, "write": True}]
    for rx, tool, build in READS:
        mm = re.search(rx, low)
        if mm:
            return [{"tool": tool, "args": {k: v for k, v in build(mm, text).items() if v is not None}, "write": False}]
    return []


def answer(message: str, steps: list[dict]) -> str:
    """Final reply from the tool outcomes. steps: [{label, summary, ok, error, proposed}]."""
    if not steps:
        return ("I could not match that to something I can look up or do. Try asking about overdue invoices, "
                "the forecast, your tasks, open tickets or stock alerts, or say what you want to create.")
    out = []
    for s in steps:
        if s.get("proposed"):
            out.append(f"I can do this for you: {s['label']}. Confirm below and I will run it as you; nothing changes until you do.")
        elif s["ok"]:
            out.append(s["summary"])
        else:
            out.append(f"I could not get that: {s['error']}")
    return "\n\n".join(out)
