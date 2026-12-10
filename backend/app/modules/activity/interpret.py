"""P22 "Find in feed": a sentence becomes the Home feed's filter fields.

"find me anything about /Marina from %last week", "visits by @Ana since 1 Dec", "#follow_up expenses in November".
Markers are optional shortcuts: `/` a customer, `@` a person, `#` a tag, `%` a date range; plain words work too
("about Marina", "by Ana", "last 7 days"). Rules run first and always; when a model is set up (not the mock) and words
are left over, the model may fill only the fields the rules left empty. Every customer, person and tag is looked up in
the posts this person can already see, so nothing they could not open is ever named back to them, and the model never
invents one."""

import re
from datetime import date, timedelta

from app.ai import llm
from app.ai import router as ai_router
from app.ai.agent import plain as P
from app.core.dates import local_today
from app.core.db import db
from app.modules.activity import service as svc

KINDS = {  # kind -> label shown in the Type field; words people use for it
    "story": ("People's posts", r"stor(?:y|ies)|people'?s posts|updates? from people"),
    "visit_report": ("Visit reports", r"visit reports?|reports?|minutes"),
    "visit_checkin": ("Visit check-ins", r"visits?|check-?ins?|site visits?"),
    "expense": ("Expenses", r"expenses?|receipts?|claims?|spend(?:ing)?"),
    "clock": ("Clock-ins", r"clock(?:-|\s)?(?:ins?|outs?)|clocking|attendance"),
    "opp_stage": ("Deal updates", r"deal (?:updates?|moves?|changes?)|deals?|opportunit(?:y|ies)|pipeline|stage(?: changes?)?"),
    "task": ("Tasks", r"tasks?|to-?dos?"),
    "task_assigned": ("Task assignments", r"assign(?:ed|ments?)"),
}
KIND_LABELS = {k: v[0] for k, v in KINDS.items()}
# "visit reports" must win over "visits"; "task assignments" over "tasks"
KIND_ORDER = ["visit_report", "task_assigned", "visit_checkin", "task", "expense", "clock", "opp_stage", "story"]

STOP = set("""find me show give get see look search for anything everything all any stuff things posts post feed about
regarding related to on of the a an from since in during between and until till by with at please can you i want
what happened that this those these my our is are was were did do there here up""".split())
DATE_WORDS = re.compile(r"\b(today|yesterday|tomorrow|this|last|past|previous|next|coming|week|weeks|month|months|quarter|"
                        r"year|years|day|days|q[1-4]|20\d\d|\d{1,2}(?:st|nd|rd|th)?|monday|tuesday|wednesday|thursday|"
                        r"friday|saturday|sunday|" + P.MONTH_RX + r"|to|until|till|since|between|and|from|of|-|–)\b", re.I)
MARK = re.compile(r"""(?P<m>[/@#%])(?:"(?P<q>[^"]+)"|(?P<w>[^\s/@#%"]+(?:\s+(?!(?:from|since|between|in|during|on|by|with|about|and|for|last|this|past|next|today|yesterday|tomorrow)\b)[^\s/@#%"]+)*))""", re.I)
ISO = r"(20\d\d-\d{2}-\d{2})"


def _d(s: str) -> date | None:
    try:
        return date.fromisoformat(s)
    except ValueError:
        return None


def parse_range(text: str) -> tuple[date, date, str] | None:
    """(first day, last day, label) for a date phrase, or None. Past-leaning: a bare month means the last one."""
    t = (text or "").strip().lower()
    if not t:
        return None
    today = local_today()
    m = re.search(ISO + r"\s*(?:\.\.|to|until|till|-|–)\s*" + ISO, t)
    if m and _d(m.group(1)) and _d(m.group(2)):
        a, b = sorted([_d(m.group(1)), _d(m.group(2))])
        return a, b, f"{P.day(a)} to {P.day(b)}"
    m = re.search(r"\b(?:last|past|previous)\s+(\d{1,3})\s+(day|week|month)s?\b", t)
    if m:
        n, unit = int(m.group(1)), m.group(2)
        days = n * {"day": 1, "week": 7, "month": 30}[unit]
        return today - timedelta(days=days - 1), today, f"the last {n} {unit}{'s' if n != 1 else ''}"
    m = re.search(r"\bsince\s+(.+)$", t)
    if m:
        start = _d(m.group(1).strip()[:10]) or ((r := P.parse_period(m.group(1), "past")) and r.start)
        if start:
            return start, today, f"since {P.day(start)}"
    m = re.search(r"\b(?:from|between)\s+(.+?)\s+(?:to|until|till|and)\s+(.+)$", t)
    if m:
        a = _d(m.group(1)[:10]) or ((r := P.parse_period(m.group(1), "past")) and r.start)
        b = _d(m.group(2)[:10]) or ((r := P.parse_period(m.group(2), "past")) and r.last)
        if a and b and a <= b:
            return a, b, f"{P.day(a)} to {P.day(b)}"
    m = re.search(ISO, t)
    if m and _d(m.group(1)):
        d = _d(m.group(1))
        return d, d, P.day(d)
    m = re.search(r"^(.+?)\s+(?:to|until|till|-|–)\s+(.+)$", t)  # "Dec 1 to Dec 8", "last Monday to Friday"
    if m:
        a, b = P.parse_period(m.group(1), "past"), P.parse_period(m.group(2), "past")
        if a and b and a.start <= b.last:
            return a.start, b.last, f"{P.day(a.start)} to {P.day(b.last)}"
    per = P.parse_period(t, "past")
    if per:
        first, last = per.start, per.last
        if first > today and per.kind == "day" and not re.search(r"\b20\d\d\b", t):  # "1 to 5 Dec" seen in early Dec
            first, last = first.replace(year=first.year - 1), last.replace(year=last.year - 1)
        return first, last, per.label
    return None


def _kinds(text: str) -> list[str]:
    found, rest = [], text.lower()
    for k in KIND_ORDER:
        rx = re.compile(r"\b(?:" + KINDS[k][1] + r")\b", re.I)
        if rx.search(rest):
            found.append(k)
            rest = rx.sub(" ", rest)
    if "visit_checkin" in found and "visit_report" not in found and re.search(r"\bvisits?\b", text, re.I):
        found.insert(found.index("visit_checkin") + 1, "visit_report")  # "visits" means the check-ins and their reports
    return found


def _strip_kinds(text: str) -> str:
    for k in KIND_ORDER:
        text = re.sub(r"\b(?:" + KINDS[k][1] + r")\b", " ", text, flags=re.I)
    return text


def _grams(words: list[str], n_max: int = 4) -> list[str]:
    out = []
    for n in range(min(n_max, len(words)), 0, -1):
        for i in range(len(words) - n + 1):
            g = " ".join(words[i:i + n])
            if len(g) >= 3:
                out.append(g)
    return out


async def lookup(user: dict, field: str, q: str, limit: int = 10) -> list[dict]:
    """Customers, people or tags that appear in posts this person can see, matching `q` (empty: the most recent)."""
    vis = await svc.visible_filter(user)
    rx = {"$regex": re.escape(q.strip()), "$options": "i"} if (q or "").strip() else None
    if field == "customer":
        match = {"customer_code": {"$ne": None}, **({"$or": [{"customer_name": rx}, {"customer_code": rx}]} if rx else {})}
        pipe = [{"$match": {"$and": [vis, match]}}, {"$sort": {"at": -1}},
                {"$group": {"_id": "$customer_code", "name": {"$first": "$customer_name"}, "at": {"$first": "$at"}}},
                {"$sort": {"at": -1}}, {"$limit": limit}]
        return [{"code": r["_id"], "name": r.get("name") or r["_id"]} async for r in db.activity.aggregate(pipe)]
    if field == "person":
        match = {"actor.id": {"$ne": None}, **({"actor.name": rx} if rx else {})}
        pipe = [{"$match": {"$and": [vis, match]}}, {"$sort": {"at": -1}},
                {"$group": {"_id": "$actor.id", "name": {"$first": "$actor.name"}, "at": {"$first": "$at"}}},
                {"$sort": {"at": -1}}, {"$limit": limit}]
        return [{"id": r["_id"], "name": r.get("name") or "Someone"} async for r in db.activity.aggregate(pipe)]
    if field == "tag":
        pipe = [{"$match": vis}, {"$sort": {"at": -1}}, {"$limit": 2000}, {"$unwind": "$tags"},
                {"$match": {"tags.type": {"$ne": "company"}, **({"$or": [{"tags.label": rx}, {"tags.slug": rx}]} if rx else {})}},
                {"$group": {"_id": "$tags.slug", "label": {"$first": "$tags.label"}, "n": {"$sum": 1}}},
                {"$sort": {"n": -1}}, {"$limit": limit}]
        return [{"slug": r["_id"], "label": (r.get("label") or r["_id"].split(":", 1)[-1]).replace("_", " ")}
                async for r in db.activity.aggregate(pipe)]
    return []


class _Names:
    """The customers, people and tags in posts this person can see, loaded once per search and matched in memory."""

    def __init__(self, user: dict):
        self.user, self._cache = user, {}

    async def get(self, field: str) -> list[dict]:
        if field not in self._cache:
            self._cache[field] = await lookup(self.user, field, "", limit=5000)
        return self._cache[field]

    async def best(self, field: str, phrases: list[str], anywhere: bool = True) -> tuple[dict | None, str | None]:
        """The first phrase (longest first) that names exactly one of them: an exact name or code, else a single name
        that has a word starting with the phrase (`anywhere=False`, for words typed without a marker: only a name that
        starts with it, so "pump repair" doesn't pick "Zephyr Pumps")."""
        rows = await self.get(field)
        key = "label" if field == "tag" else "name"
        for ph in phrases:
            low = ph.lower().strip()
            if len(low) < 2:
                continue
            exact = [r for r in rows if (r.get(key) or "").lower() == low or (field == "customer" and r["code"].lower() == low)
                     or (field == "tag" and r["slug"].split(":", 1)[-1].lower() == low.replace(" ", "_"))]
            if exact:
                return exact[0], ph
            rx = re.compile((r"\b" if anywhere else r"^") + re.escape(low), re.I)
            starts = [r for r in rows if rx.search(r.get(key) or "")]
            if len(starts) == 1:
                return starts[0], ph
        return None, None

    async def prefix(self, field: str, val: str) -> tuple[dict | None, str]:
        """For a marker (/Marina visits): the longest leading run of words that names one; the rest goes back."""
        toks = val.split()
        for n in range(len(toks), 0, -1):
            hit, _ = await self.best(field, [" ".join(toks[:n])])
            if hit:
                return hit, " ".join(toks[n:])
        return None, val


AI_SYSTEM = ("You turn a request to search a company's activity feed into filters. Reply with JSON only. Use null for "
             "anything not asked. Dates are ISO (YYYY-MM-DD); today is given. Never invent names: copy them from the request.")
AI_SCHEMA = {"type": "object", "properties": {
    "customer_name": {"type": ["string", "null"]}, "person_name": {"type": ["string", "null"]},
    "tag": {"type": ["string", "null"]}, "kinds": {"type": "array", "items": {"type": "string", "enum": list(KINDS)}},
    "date_from": {"type": ["string", "null"]}, "date_to": {"type": ["string", "null"]},
    "keywords": {"type": ["string", "null"]}}, "required": ["kinds"]}


async def interpret(user: dict, text: str) -> dict:
    text = (text or "").strip()[:300]
    f = {"customer": None, "actor": None, "tag": None, "kinds": [], "date_from": None, "date_to": None, "q": None}
    unmatched: list[str] = []
    rest = text
    date_text = None
    names = _Names(user)
    for m in list(MARK.finditer(text)):
        val = (m.group("q") or m.group("w") or "").strip()
        mark = m.group("m")
        if mark == "%":
            date_text = val
            rest = rest.replace(m.group(0), " ", 1)
            continue
        field, slot = {"/": ("customer", "customer"), "@": ("person", "actor"), "#": ("tag", "tag")}[mark]
        if mark == "#":  # a tag is one word (#follow_up); what follows is the rest of the sentence
            word, _, after = val.partition(" ")
            hit, left = (await names.best("tag", [word.replace("_", " "), word]))[0], after
            val = word
        else:
            hit, left = await names.prefix(field, val)
        if not hit and mark != "#":
            left = ""  # an unknown name is reported back, not searched for as words
        rest = rest.replace(m.group(0), f" {left} ", 1)
        if hit and not f[slot]:
            f[slot] = hit
        elif not hit:
            unmatched.append(f"{mark}{val}")
    rng = parse_range(date_text) if date_text else None
    if date_text and not rng:
        unmatched.append(f"%{date_text}")
    if not date_text:
        rng = parse_range(rest)
    if rng:
        f["date_from"], f["date_to"] = rng[0].isoformat(), rng[1].isoformat()
        rest = DATE_WORDS.sub(" ", re.sub(ISO + r"|\.\.", " ", rest))
    f["kinds"] = _kinds(rest)
    rest = _strip_kinds(rest)
    # people after "by"/"from", customers after "about"/"for"/"with"/"at"; otherwise whatever matches
    words = [w for w in re.findall(r"[\w&.'-]+", rest) if w.lower() not in STOP]
    if words and not f["actor"]:
        m = re.search(r"\b(?:by|from)\s+([\w.'-]+(?:\s+[\w.'-]+)?)", rest, re.I)
        if m:
            cand = [w for w in m.group(1).split() if w.lower() not in STOP]
            hit, used = await names.best("person", _grams(cand, 2))
            if hit:
                f["actor"] = hit
                words = [w for w in words if w.lower() not in used.lower().split()]
    if words and not f["customer"]:
        hit, used = await names.best("customer", _grams(words), anywhere=False)
        if hit:
            f["customer"] = hit
            words = [w for w in words if w.lower() not in used.lower().split()]
    if words and not f["actor"]:
        hit, used = await names.best("person", _grams(words, 2), anywhere=False)
        if hit:
            f["actor"] = hit
            words = [w for w in words if w.lower() not in used.lower().split()]
    planner = "rules"
    if words and not await ai_router.chat_is_mock():
        res = await llm.structured("feed_filter", AI_SYSTEM, f"Today: {local_today().isoformat()}\nRequest: {text}", AI_SCHEMA,
                                   fast=True, ref=f"feed:{user['_id']}")
        if isinstance(res, dict):
            planner = "ai"
            if not f["customer"] and res.get("customer_name"):
                f["customer"], _ = await names.best("customer", [res["customer_name"]])
            if not f["actor"] and res.get("person_name"):
                f["actor"], _ = await names.best("person", [res["person_name"]])
            if not f["tag"] and res.get("tag"):
                f["tag"], _ = await names.best("tag", [str(res["tag"]).lstrip("#")])
            if not f["kinds"]:
                f["kinds"] = [k for k in res.get("kinds") or [] if k in KINDS]
            a, b = _d(str(res.get("date_from") or "")), _d(str(res.get("date_to") or ""))
            if not f["date_from"] and (a or b):
                f["date_from"], f["date_to"] = (a or b).isoformat(), (b or local_today()).isoformat()
            used = " ".join(str(x) for x in (res.get("customer_name"), res.get("person_name"), res.get("tag")) if x).lower()
            words = [w for w in (res.get("keywords") or "").split() if w.lower() not in STOP and w.lower() not in used] or \
                    [w for w in words if w.lower() not in used]
    f["q"] = " ".join(words)[:80] or None
    return {"filters": f, "summary": summary(f), "unmatched": unmatched, "planner": planner}


def summary(f: dict) -> str:
    """'Visit reports about Marina Microsystems by Ana, 1 Dec to 7 Dec, mentioning "pump"'."""
    what = " and ".join(KIND_LABELS[k].lower() for k in f.get("kinds") or [] if k in KIND_LABELS) or "posts"
    parts = [what[0].upper() + what[1:]]
    if f.get("customer"):
        parts.append(f"about {f['customer']['name']}")
    if f.get("actor"):
        parts.append(f"by {f['actor']['name']}")
    if f.get("tag"):
        parts.append(f"tagged #{f['tag']['label']}")
    s = " ".join(parts)
    a, b = f.get("date_from"), f.get("date_to")
    if a or b:
        s += ", " + (P.day(a) if a == b else f"{P.day(a) if a else 'the start'} to {P.day(b) if b else 'today'}")
    if f.get("q"):
        s += f', mentioning "{f["q"]}"'
    return s
