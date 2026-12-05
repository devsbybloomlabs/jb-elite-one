"""Mock public-news source (INT-09). Deterministic: a fixed set of signals plus one rotating item per ISO week,
so the daily sweep shows something new each week without duplicating. All companies and figures are made up."""

from datetime import datetime, time, timedelta, timezone

from app.core.dates import local_today

# external_id, kind, title, company, country, est. value USD (or None), days ago, summary
SIGNALS = [
    ("mock-001", "expansion", "Penang OSAT adds a second test floor", "Straits Test Hub", "MY", 18_000_000, 6,
     "Second test floor for QFN and BGA packages, 40 handler positions planned over 18 months."),
    ("mock-002", "investment", "Vietnam assembly plant secures new funding round", "Saigon Package Works", "VN",
     25_000_000, 11, "Funding earmarked for final test capacity and automation."),
    ("mock-003", "technology", "Tri-temp test demand rises with automotive power devices", "Industry report", "PH",
     None, 15, "Automotive qualification pushes OSATs toward tri-temp handlers and Kelvin contacting."),
    ("mock-004", "prospect", "New fabless design centre opens in Singapore", "Lion City Silicon", "SG", 4_000_000, 19,
     "Design centre will outsource test to local test houses; engineering lab buys small-volume handlers."),
    ("mock-005", "expansion", "Thai EMS group expands Eastern Seaboard campus", "Rayong Electronics Group", "TH",
     12_000_000, 23, "New building for SiC power module assembly and test."),
    ("mock-006", "investment", "Philippine IDM announces Batangas line upgrade", "Luzon Power Semi", "PH", 9_000_000, 27,
     "Upgrade of two final test lines; handler replacement tender expected next quarter."),
    ("mock-007", "technology", "High-UPH turret handlers gain share in small packages", "Industry report", "TH", None, 31,
     "Turret handlers win small-outline volume where UPH matters more than flexibility."),
    ("mock-008", "prospect", "Malaysian test house looking for second handler supplier", "Kulim Test Services", "MY",
     3_500_000, 35, "Procurement wants a second source after long lead times from its current vendor."),
    ("mock-009", "expansion", "Indonesian electronics park attracts first OSAT", "Batam Semicon Assembly", "ID",
     15_000_000, 40, "Greenfield OSAT in Batam; equipment selection starts next year."),
    ("mock-010", "investment", "Singapore grants support advanced packaging pilot line", "Marina Advanced Packaging",
     "SG", 7_000_000, 44, "Pilot line for chiplet test; tri-temp and fine-pitch contacting required."),
    ("mock-011", "technology", "Vision-based jam detection cuts handler downtime", "Industry report", "SG", None, 52,
     "Retrofits with vision jam detection report double-digit PPJ gains."),
    ("mock-012", "prospect", "Hanoi PCBA maker starts in-house component test", "Red River Circuits", "VN", 2_000_000,
     58, "Small test cell for incoming component screening, ambient gravity handlers."),
]
WEEKLY = [  # rotates by ISO week number
    ("expansion", "Cebu assembly site plans a third production line", "Mactan Microelectronics", "PH", 6_000_000),
    ("prospect", "Ho Chi Minh City OSAT shortlists handler vendors", "Mekong Test Assembly", "VN", 5_000_000),
    ("investment", "Johor industrial park adds a semiconductor cluster", "Johor Semicon Park", "MY", 20_000_000),
    ("technology", "Kelvin contacting becomes standard for power QFN", "Industry report", "TH", None),
]


def _at(days_ago: int) -> datetime:
    return datetime.combine(local_today() - timedelta(days=days_ago), time(1, 0), tzinfo=timezone.utc)


def _row(ext, kind, title, company, country, usd, days_ago, summary):
    slug = ext.replace("mock-", "")
    return {"external_id": ext, "kind": kind, "title": title, "company": company, "country": country,
            "est_value_minor": usd * 100 if usd else None, "currency": "USD", "source": "mock_public",
            "url": f"https://news.example/market/{slug}", "at": _at(days_ago), "summary": summary}


class MockPublicSource:
    key = "mock_public"
    label = "Public news (mock)"

    async def fetch(self, since: datetime | None = None) -> list[dict]:
        rows = [_row(*s) for s in SIGNALS]
        y, wk, _ = local_today().isocalendar()
        kind, title, company, country, usd = WEEKLY[wk % len(WEEKLY)]
        rows.append(_row(f"mock-w{y}{wk:02d}", kind, title, company, country, usd, 0,
                         f"Weekly public news item ({y} week {wk})."))
        return [r for r in rows if since is None or r["at"] >= since]
