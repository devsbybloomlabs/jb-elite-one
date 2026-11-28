"""Demo data for the JB Elite CEO dashboard. All figures are placeholders."""

DASHBOARD_DOC = {
    "_id": "ceo-dashboard",
    "kpis": [
        {"key": "revenue", "label": "Revenue (MTD)", "value": 284500, "format": "currency",
         "delta": 12.4, "spark": [180, 196, 188, 214, 230, 226, 251, 268, 284]},
        {"key": "members", "label": "New members", "value": 1432, "format": "number",
         "delta": 8.1, "spark": [90, 120, 104, 130, 128, 151, 149, 168, 172]},
        {"key": "active", "label": "Active clients", "value": 8300, "format": "number",
         "delta": -1.8, "spark": [8.6, 8.5, 8.7, 8.4, 8.5, 8.3, 8.4, 8.2, 8.3]},
    ],
    "income_sources": {
        "total": 324800,
        "headline_pct": 68,
        "items": [
            {"name": "Memberships", "amount": 220900, "pct": 68},
            {"name": "Private coaching", "amount": 64960, "pct": 20},
            {"name": "Events & camps", "amount": 38940, "pct": 12},
        ],
    },
    "weekly_revenue": [
        {"day": "Sun", "value": 31000}, {"day": "Mon", "value": 47000},
        {"day": "Tue", "value": 23000}, {"day": "Wed", "value": 48000},
        {"day": "Thu", "value": 36000}, {"day": "Fri", "value": 29000},
        {"day": "Sat", "value": 55000},
    ],
    "highlight_day": "Wed",
    "transactions": [
        {"company": "Northside Athletics", "amount": 24000, "when": "2h ago", "trend": "up"},
        {"company": "Elite Youth Academy", "amount": 35880, "when": "Today", "trend": "down"},
        {"company": "Summit Performance Group", "amount": 12500, "when": "Yesterday", "trend": "down"},
    ],
    "team_activity": [
        {"name": "Coach Rivera", "task": "Reviewed the spring camp roster", "when": "5m ago", "status": "In progress"},
        {"name": "Dana Whitfield", "task": "Created invoice #342", "when": "45m ago", "status": "Completed"},
        {"name": "Marcus Bell", "task": "Commented on the Q4 report", "when": "2h ago", "status": "Pending"},
    ],
    "goals": [
        {"label": "Revenue $1.2M", "progress": 78},
        {"label": "New members 5,000", "progress": 68},
        {"label": "Retention 95%", "progress": 92},
    ],
    "reports_pending": 2,
    "ceo": {"name": "J. Brooks", "role": "CEO"},
}


async def seed_dashboard(db):
    if await db.dashboard.count_documents({}) == 0:
        await db.dashboard.insert_one(DASHBOARD_DOC)
