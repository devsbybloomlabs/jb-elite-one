"""Calendar helpers. The business runs on the company timezone (config.TIMEZONE), not the server's: "today",
month ends and document-number years all follow Manila time even when the server clock is UTC."""

import re
from datetime import date, datetime, time, timezone
from zoneinfo import ZoneInfo

from app.core import config

TZ = ZoneInfo(config.TIMEZONE)


def local_now() -> datetime:
    return datetime.now(TZ)


def local_today() -> date:
    return local_now().date()


def day_label(d: date | str) -> str:
    """A calendar day for people: "Dec 17, 2026" (titles, notifications; never an ISO date)."""
    day = date.fromisoformat(d[:10]) if isinstance(d, str) else d
    return f"{day.strftime('%b')} {day.day}, {day.year}"


def utc_midnight(d: date | str) -> datetime:
    """Midnight UTC at the start of `d` (for comparing date-only fields with stored UTC datetimes)."""
    day = date.fromisoformat(d) if isinstance(d, str) else d
    return datetime.combine(day, time.min, tzinfo=timezone.utc)


def local_midnight(d: date | str) -> datetime:
    """Midnight of `d` in the company timezone, as a UTC datetime (counting events on local days)."""
    day = date.fromisoformat(d) if isinstance(d, str) else d
    return datetime.combine(day, time.min, tzinfo=TZ).astimezone(timezone.utc)


def month_start(d: date, back: int = 0) -> date:
    """First day of the month `back` months before `d`'s month."""
    y, m = d.year, d.month - back
    while m <= 0:
        m += 12
        y -= 1
    return date(y, m, 1)


def period_range(period: str | None) -> tuple[str, str, int, str]:
    """'2026-11' (month), '2026-Q4' (quarter) or '2026' (year) -> (start, end_exclusive, months, label)."""
    today = local_today()
    p = (period or f"{today.year}-{today.month:02d}").strip().upper()
    if not re.fullmatch(r"\d{4}(-(0[1-9]|1[0-2])|-Q[1-4])?", p):
        raise ValueError("period must look like 2026-11, 2026-Q4 or 2026")
    try:
        if "-Q" in p:
            y, q = int(p[:4]), int(p[-1])
            if not 1 <= q <= 4:
                raise ValueError
            start, months = date(y, 3 * (q - 1) + 1, 1), 3
        elif len(p) == 4:
            start, months = date(int(p), 1, 1), 12
        else:
            y, m = int(p[:4]), int(p[5:7])
            start, months = date(y, m, 1), 1
    except (ValueError, IndexError):
        raise ValueError("period must look like 2026-11, 2026-Q4 or 2026")
    m_end = start.month - 1 + months
    end = date(start.year + m_end // 12, m_end % 12 + 1, 1)
    return start.isoformat(), end.isoformat(), months, p


def day_words(v) -> str:
    """A date or ISO date string in words, the way the app shows dates: "2026-12-15" -> "Dec 15, 2026". Unknown text is
    returned as it is."""
    if v is None or v == "":
        return ""
    if isinstance(v, datetime):
        v = v.date()
    if isinstance(v, str):
        try:
            v = date.fromisoformat(v[:10])
        except ValueError:
            return v
    return f"{v.strftime('%b')} {v.day}, {v.year}"


def plural(n: int, word: str, many: str | None = None) -> str:
    """ "1 deal", "3 deals"; `many` for irregular plurals ("1 machine", "2 machines")."""
    return f"{n} {word if n == 1 else (many or word + 's')}"
