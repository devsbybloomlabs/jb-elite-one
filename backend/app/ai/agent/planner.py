"""Deterministic planner standing in for the model on the mock provider (P14E), so JB AI demos without keys.

`plan(message, last_intent)` turns a question into the route that answers it (intents.py: the period the person named,
a written answer, a plain label), or a change to confirm (clock in or out, a task). It never touches the database.
The live model path (service._run_llm) does its own tool selection; this is only used when chat resolves to mock.
"""

import re

from app.ai.agent import intents as I
from app.ai.agent import plain as P

# only an instruction clocks anyone: "clock me in", "please clock out". A question about clocking ("did I clock in",
# "who hasn't clocked in") is answered from attendance instead (intents clock_me / board).
CLOCK = re.compile(r"^\s*(?:please\s+|pls\s+|can you\s+|could you\s+|jb ai,?\s+)?(?:clock|punch|check)\s+(?:me\s+)?(in|out)\b"
                   r"(?:\s+(?:now|please|for me))*\s*[.!]?\s*$", re.I)
LEAVE = re.compile(r"\b(?:file|request|apply for|book|take)\s+(?:a\s+|an\s+|my\s+)?(?:(vacation|sick)\s+)?(?:leave|day off|days off)"
                   r"(?:\s+request)?\b(.*)$", re.I)
# questions whose records JB AI does not read; say so plainly instead of guessing at a tool
NOT_HERE = [
    (re.compile(r"birthdays?", re.I), "I can't see birthdays: dates of birth are private and are not shared with JB AI. "
                                      "HR can see them on each employee's record in People Hub."),
]
TASK = re.compile(r"(?:create|add|make|new|set up)\s+(?:a\s+|an\s+)?(?:new\s+)?(?:high priority\s+)?task\s*(?:for|to|called|named|:|-)?\s*(.+)", re.I)
REMIND = re.compile(r"remind me to\s+(.+)", re.I)
HOWTO = re.compile(r"\b(how (do|can|should) i|where (do|can) i|help with|what does|how to)\b", re.I)


def plan(message: str, last_intent: str | None = None) -> list[dict]:
    """[{path | tool, method, args, write, intent, label, answer, period}] in order. Empty when nothing matches."""
    text = message.strip()
    low = text.lower()
    for rx, said in NOT_HERE:
        if rx.search(text):
            return [{"say": said, "label": "Nothing to look up"}]
    m = CLOCK.search(text)
    if m:
        action = m.group(1).lower()
        return [{"method": "POST", "path": "/hr/me/clock", "args": {"body": {"action": action, "via": "ace"}}, "write": True,
                 "label": f"Clock you {action}"}]
    m = LEAVE.search(text)
    if m and not re.search(r"\bhow\b", low):
        kind = (m.group(1) or "vacation").lower()
        per = P.parse_period(m.group(2) or "", "future")
        if not per:
            return [{"say": "Which day or days? For example: \"file a vacation leave for next Friday\" or "
                            "\"file leave from 7 to 8 January\".", "label": "Leave dates needed"}]
        start, end = per.start, per.last
        body = {"type": kind, "start": start.isoformat(), "end": end.isoformat(), "reason": None}
        span = P.day(start) + (f" to {P.day(end)}" if end != start else "")
        return [{"method": "POST", "path": "/hr/me/leave", "args": {"body": body}, "write": True,
                 "label": f"File {kind} leave for {span}; it goes to your department head to approve"}]
    m = TASK.search(text) or REMIND.search(text)
    if m:
        title = m.group(1).strip().rstrip(".")[:160]
        who = None
        mm = re.match(r"^(?:for\s+)?([A-Z][a-z]+)\s+to\s+(.+)$", title)
        if mm and TASK.search(text):  # "a task for Paolo to call Cavite" -> Paolo does "call Cavite"
            who, title = mm.group(1), mm.group(2)
        due = None
        dm = re.search(r"\s*\b(today|tomorrow|this (?:week|month)|next (?:week|month))\b\.?$", title, re.I)
        if dm:
            per = P.parse_period(dm.group(1))
            if per:
                due = per.start if per.kind == "day" else per.last
                title = title[:dm.start()].strip()
        title = (title[:1].upper() + title[1:]) if title else title
        body = {"title": title if len(title) >= 2 else "Task from JB AI"}
        if due:
            body["due_at"] = f"{due.isoformat()}T17:00:00+08:00"
        if re.search(r"urgent|high priority|asap", low):
            body["priority"] = "high"
        label = (f"Create the task “{body['title']}”" + (f" for {who}" if who else "")
                 + (f", due {P.day(due)}" if due else ""))
        return [{"method": "POST", "path": "/comms/tasks", "args": {"body": body}, "write": True, "label": label,
                 "assignee": who}]
    if HOWTO.search(text):
        return [{"method": "POST", "path": "/help/ask", "args": {"body": {"question": text[:500]}}, "write": False,
                 "label": "The help guides"}]
    hit = I.match(text, last_intent)
    if hit:
        it, period = hit
        return [{"method": "GET", "path": it.path, "args": {k: v for k, v in it.args(text, period).items() if v is not None},
                 "write": False, "intent": it.key, "label": it.label(period), "period": period,
                 "answer": (lambda data, _it=it, _p=period: _it.answer(data, text, _p)) if it.answer else None,
                 "hint": it.extra.get("hint")}]
    name = I.customer_name(text)
    if name or re.search(r"\b(customers?|clients?|accounts?)\b", low):
        return [{"method": "GET", "path": "/customers", "args": {"q": name, "limit": 10} if name else {"limit": 10},
                 "write": False, "intent": "customers", "label": f"Customers matching “{name}”" if name else "Customers",
                 "answer": lambda data: I.a_customers(data, text, None)}]
    return []


SUGGEST = ("Try asking, for example: which customers are due for preventive maintenance, the revenue forecast for "
           "January, overdue invoices, my open tasks, low stock, or what is waiting for my approval.")


def answer(message: str, steps: list[dict]) -> str:
    """Final reply from the tool outcomes. steps: [{label, summary, ok, error, proposed}]."""
    if not steps:
        return "I am not sure which records answer that. " + SUGGEST
    out = []
    for s in steps:
        if s.get("proposed"):
            out.append(f"I can do this for you: {s['label']}. Confirm below and I will do it as you; nothing changes until you do.")
        elif s["ok"]:
            out.append(s["summary"])
        else:
            out.append(s["error"])
    return "\n\n".join(out)
