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
DRAFT = re.compile(r"^\s*(?:please\s+|can you\s+|could you\s+|help me\s+)?(?:draft|write|compose|prepare|email|message)\b\s*"
                   r"(?:me\s+)?(?:an?\s+|the\s+)?(?:(follow.?up|reply|email|message|note|letter|thank.?you)\s*(?:email|message|note)?\s*)?"
                   r"(?:to|for)?\s*(.+?)(?:\s+(?:about|on|regarding|re)\s+(.+?))?\s*[.?!]?$", re.I)
VAGUE = re.compile(r"^\s*(show me |open |what about |and )?(the )?(biggest|largest|smallest|top|first|last|that|this) ?(one)?\s*\??\s*$", re.I)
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
        # P22: a clock needs the person's own passkey or password, so the assistant points to the button instead
        return [{"say": f"Clocking {action} needs your passkey or password, so I can't do it for you. Tap Clock {action} at the "
                        "top of the screen, or open Home (/home?clock=in starts it).", "label": f"Clock {action} yourself"}]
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
    m = DRAFT.search(text)
    if m and m.group(2) and not re.search(r"\b(task|leave)\b", low):
        return [{"say": _draft(m.group(1), m.group(2), m.group(3)), "label": "A draft for you to copy"}]
    if VAGUE.search(text):
        return [{"say": "Which list do you mean? Ask it in full, for example \"biggest customer this year\", \"biggest open deal\" "
                        "or \"largest overdue invoice\".", "label": "Which one?"}]
    if HOWTO.search(text):
        return [{"method": "POST", "path": "/help/ask", "args": {"body": {"question": text[:500]}}, "write": False,
                 "label": "The help guides"}]
    hit = I.match(text, last_intent)
    if hit:
        it, period = hit
        return [{"method": "GET", "path": it.path, "args": {k: v for k, v in it.args(text, period).items() if v is not None},
                 "write": False, "intent": it.key, "label": it.label(period), "period": period,
                 "answer": (lambda data, also=None, _it=it, _p=period: _it.answer(data, text, _p, also) if "also" in _it.extra
                            else _it.answer(data, text, _p)) if it.answer else None,
                 "hint": it.extra.get("hint"), "also": it.extra.get("also")}]
    name = I.customer_name(text)
    if name:  # one customer: open the record (contacts, deals, quotes, orders), the code is looked up as the person
        return [{"method": "GET", "path": "/customers/{code}", "args": {}, "write": False, "intent": "customer",
                 "customer": name, "label": f"Customer record for “{name}”",
                 "answer": lambda data: I.a_customer_one(data, text, None)}]
    if re.search(r"\b(customers?|clients?|accounts?)\b", low):
        office = I._office(text)
        args = {"limit": 50, **({"country": office[0][-2:]} if office else {})}
        return [{"method": "GET", "path": "/customers", "args": args, "write": False, "intent": "customers",
                 "label": "Customers" + (f" in {office[1]}" if office else ""),
                 "answer": lambda data: I.a_customers(data, text, None)}]
    return []


def _draft(kind: str | None, who: str, topic: str | None) -> str:
    """A plain message the person copies into The Desk or their mail; JB AI never sends email itself."""
    who = re.sub(r"^(the\s+)", "", who.strip()).strip(" .?!")
    topic = (topic or "").strip(" .?!")
    topic = re.sub(r"\b(their|his|her)\b", "your", topic)
    me = (P.ME.get() or {}).get("name") or "JB Elite"
    kind = (kind or "follow-up").lower()
    if kind.startswith("thank"):
        subject, body = "Thank you", (f"Thank you for {topic}." if topic else "Thank you for your time and for working with us.")
    else:
        subject = f"Following up on {topic}" if topic else "Following up"
        body = (f"I hope you are well. I am following up on {topic}. " if topic else
                "I hope you are well. I am following up on our last conversation. ") + \
               "Please let me know if you have any questions, or if there is anything you need from us to move forward."
    return ("Here is a draft you can copy. I don't send emails myself, so send it from The Desk or your mail and it goes out "
            f"under your name.\n\nSubject: {subject}\n\nDear {who} team,\n\n{body}\n\nBest regards,\n{me}\nJB Elite")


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
