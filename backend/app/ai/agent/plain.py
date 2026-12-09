"""Plain words for JB AI answers: money with its currency, friendly dates, periods read from a question, and labels
without internal codes. Shared by the keyword planner (intents.py), the result digests (executor.py) and the step cards.

Staff never see feature IDs (FCT-01), API paths, field names or raw ISO timestamps (PLT-01).
"""

import re
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from app.core.dates import TZ, local_today

# who is asking, set by the agent service for the length of one answer ({"id", "name"}), so "my" answers can filter
ME: ContextVar[dict] = ContextVar("jb_ai_me", default={})

# ---------- money ----------

def money(minor, currency: str | None = "PHP") -> str:
    """Integer minor units -> 'PHP 34.94M', 'PHP 389,592', 'USD 550.00'. Always with the currency."""
    if minor is None:
        return "not set"
    cur = (currency or "PHP").upper()
    v = minor / 100
    a = abs(v)
    if a >= 1_000_000_000:
        return f"{cur} {v / 1_000_000_000:,.2f}B"
    if a >= 1_000_000:
        return f"{cur} {v / 1_000_000:,.2f}M"
    if a >= 1_000 or float(v).is_integer():
        return f"{cur} {v:,.0f}"
    return f"{cur} {v:,.2f}"


def pct(v, digits: int = 0) -> str:
    return "n/a" if v is None else f"{v:,.{digits}f}%"


# ---------- dates ----------

def _as_date(v) -> date | None:
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    if isinstance(v, str) and re.match(r"^\d{4}-\d{2}-\d{2}", v):
        try:
            if len(v) > 10:
                return datetime.fromisoformat(v.replace("Z", "+00:00")).astimezone(TZ).date()
            return date.fromisoformat(v[:10])
        except ValueError:
            return None
    return None


def day(v) -> str:
    """'Thu 10 Dec' this year, '10 Jan 2027' otherwise."""
    d = _as_date(v)
    if not d:
        return str(v or "")
    if d.year == local_today().year:
        return f"{d.strftime('%a')} {d.day} {d.strftime('%b')}"
    return f"{d.day} {d.strftime('%b %Y')}"


def clock(value) -> str:
    """'2026-12-09T17:58:59+00:00' -> '1:58 AM' in local time ('' when unreadable)."""
    try:
        d = value if isinstance(value, datetime) else datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return ""
    if d.tzinfo:
        d = d.astimezone(TZ)
    return d.strftime("%I:%M %p").lstrip("0")


def relative(v) -> str:
    """'today', 'tomorrow', 'in 5 days', '3 days ago'."""
    d = _as_date(v)
    if not d:
        return ""
    n = (d - local_today()).days
    if n == 0:
        return "today"
    if n == 1:
        return "tomorrow"
    if n == -1:
        return "yesterday"
    return f"in {n} days" if n > 0 else f"{-n} days ago"


def when(v) -> str:
    """'Thu 10 Dec (today)'."""
    d = _as_date(v)
    if not d:
        return str(v or "")
    rel = relative(d)
    return f"{day(d)} ({rel})" if rel else day(d)


# ---------- words ----------

FEATURE_ID = re.compile(r"\b[A-Z]{2,5}-\d{2}[A-Z]?(?:/\d{2}[A-Z]?)*\b")


def strip_codes(text: str) -> str:
    """Drop feature IDs and the '(GET /api/...)' tail from a route description."""
    t = re.sub(r"\s*\((?:GET|POST|PUT|PATCH|DELETE) /api[^)]*\)\s*$", "", text or "")
    t = re.sub(r"^(?:P\d+[A-Z]?\b[:,]?\s*)+", "", t)  # 'P18B: ...'
    t = re.sub(r"^\s*(?:" + FEATURE_ID.pattern + r"[\s,/&]*)+:\s*", "", t)  # 'FCT-01/02/04, SAL-13: ...'
    t = FEATURE_ID.sub("", t)
    t = re.sub(r"\(\s*\)|\s{2,}", " ", t).strip(" ,;:-")
    return t[:1].upper() + t[1:] if t else t


def words(value) -> str:
    """'in_progress' -> 'in progress', 'pending_approval' -> 'waiting for approval'."""
    s = str(value or "")
    special = {"pending_approval": "waiting for approval", "on_site": "on site", "rfq": "RFQ received", "po": "PO received",
               "at_risk": "at risk", "in_transit": "in transit"}
    return special.get(s, s.replace("_", " "))


def plural(n: int, one: str, many: str | None = None) -> str:
    return f"{n} {one if n == 1 else (many or one + 's')}"


# ---------- periods ----------

MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
          "november", "december"]
MONTH_RX = r"(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"


@dataclass
class Period:
    kind: str  # day | week | month | quarter | year
    start: date
    end: date  # exclusive
    label: str

    @property
    def last(self) -> date:
        return self.end - timedelta(days=1)

    def month_key(self) -> str:
        """For routes that take '2026-11' / '2026-Q4' / '2026'."""
        if self.kind == "quarter":
            return f"{self.start.year}-Q{(self.start.month - 1) // 3 + 1}"
        if self.kind == "year":
            return str(self.start.year)
        return f"{self.start.year}-{self.start.month:02d}"

    def forecast_args(self) -> dict:
        kind = self.kind if self.kind in ("week", "month", "quarter", "year") else "month"
        return {"period": kind, "start": self.start.isoformat()}


def _month(y: int, m: int) -> Period:
    s = date(y, m, 1)
    e = date(y + (m // 12), m % 12 + 1, 1)
    return Period("month", s, e, s.strftime("%B %Y"))


def _quarter(y: int, q: int) -> Period:
    s = date(y, 3 * (q - 1) + 1, 1)
    m = s.month + 2
    e = date(y + (m // 12), m % 12 + 1, 1)
    return Period("quarter", s, e, f"Q{q} {y}")


def _week(d: date) -> Period:
    s = d - timedelta(days=d.weekday())
    return Period("week", s, s + timedelta(days=7), f"the week of {day(s)}")


WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


def parse_period(text: str, prefer: str = "future") -> Period | None:
    """A period named in the question, or None. `prefer` decides a bare month or quarter that already passed this
    year: 'future' (forecasts, things coming due) means next year's, 'past' (spend, sales) this year's."""
    t = (text or "").lower()
    today = local_today()
    year_m = re.search(r"\b(20\d\d)\b", t)
    year = int(year_m.group(1)) if year_m else None

    if re.search(r"\btoday\b", t):
        return Period("day", today, today + timedelta(days=1), "today")
    if re.search(r"\btomorrow\b", t):
        d = today + timedelta(days=1)
        return Period("day", d, d + timedelta(days=1), "tomorrow")
    if re.search(r"\byesterday\b", t):
        d = today - timedelta(days=1)
        return Period("day", d, d + timedelta(days=1), "yesterday")

    m = re.search(r"\b(?:(this|next|coming)\s+)?(monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b", t)
    if m:
        wd = WEEKDAYS.index(m.group(2))
        if m.group(1) == "next":  # the one in next week: on Thursday, "next Friday" is 8 days away
            d = today - timedelta(days=today.weekday()) + timedelta(days=7 + wd)
        else:
            d = today + timedelta(days=(wd - today.weekday()) % 7)
        return Period("day", d, d + timedelta(days=1), day(d))

    m = (re.search(r"\b(\d{1,2})(?:st|nd|rd|th)?(?:\s*(?:to|-|–|until|and)\s*(\d{1,2})(?:st|nd|rd|th)?)?\s+(?:of\s+)?"
                   + MONTH_RX + r"\b", t)
         or re.search(r"\b" + MONTH_RX + r"\s+(\d{1,2})(?:st|nd|rd|th)?(?:\s*(?:to|-|–|until|and)\s*(\d{1,2})(?:st|nd|rd|th)?)?\b", t))
    if m:
        g = m.groups()
        name = next(x for x in g if x and not x.isdigit())
        nums = [int(x) for x in g if x and x.isdigit()]
        mon = next(i for i, n in enumerate(MONTHS, 1) if n.startswith(name[:3]))
        y = year or today.year
        try:
            d1 = date(y, mon, nums[0])
            if not year and prefer == "future" and d1 < today:
                y += 1
                d1 = date(y, mon, nums[0])
            d2 = date(y, mon, nums[1]) if len(nums) > 1 else d1
        except ValueError:
            d1 = d2 = None
        if d1 and d2 >= d1:
            return Period("day", d1, d2 + timedelta(days=1), day(d1) + (f" to {day(d2)}" if d2 != d1 else ""))

    m = re.search(r"\b(this|next|last|previous|coming)\s+(week|month|quarter|year)\b", t)
    if m:
        step = {"this": 0, "coming": 1, "next": 1, "last": -1, "previous": -1}[m.group(1)]
        unit = m.group(2)
        if unit == "week":
            p = _week(today + timedelta(days=7 * step))
            p.label = {0: "this week", 1: "next week", -1: "last week"}[step]
            return p
        if unit == "month":
            mm = today.month - 1 + step
            return _month(today.year + mm // 12, mm % 12 + 1)
        if unit == "quarter":
            q = (today.month - 1) // 3 + step
            return _quarter(today.year + q // 4, q % 4 + 1)
        y = today.year + step
        return Period("year", date(y, 1, 1), date(y + 1, 1, 1), str(y))

    m = re.search(r"\bq([1-4])\b", t)
    if m:
        q = int(m.group(1))
        y = year or today.year
        if not year and prefer == "future" and 3 * q < today.month:
            y += 1
        return _quarter(y, q)

    m = re.search(r"\b" + MONTH_RX + r"\b", t)
    if m and not re.search(r"\bmay (i|we|you)\b", t):
        mon = next(i for i, name in enumerate(MONTHS, 1) if name.startswith(m.group(1)[:3]))
        y = year or today.year
        if not year:
            if prefer == "future" and mon < today.month:
                y += 1
            elif prefer == "past" and mon > today.month:
                y -= 1
        return _month(y, mon)

    if year:
        return Period("year", date(year, 1, 1), date(year + 1, 1, 1), str(year))
    m = re.search(r"\b(?:next|within|in the next|coming)\s+(\d{1,3})\s+(day|week|month)s?\b", t)
    if m:
        n, unit = int(m.group(1)), m.group(2)
        days = n * {"day": 1, "week": 7, "month": 30}[unit]
        return Period("day", today, today + timedelta(days=days + 1), f"the next {n} {unit}{'s' if n != 1 else ''}")
    return None
