"""Seed roles mirroring JB Elite's org (placeholders until the client confirms its hierarchy)."""

from app.core.ids import now

ALL = ["*"]
VIEW = ["view"]
WORK = ["view", "create", "edit", "export"]
LEAD = ["view", "create", "edit", "approve", "export"]

ROLES = [
    ("super_admin", "Super Admin", {"*": ALL}, True),
    ("ceo", "CEO", {"*": ["view", "approve", "export"]}, True),
    ("finance_manager", "Finance Manager", {"dashboard": VIEW, "finance": LEAD, "expenses": LEAD, "hr": LEAD, "kpi": LEAD,
                                            "purchasing": VIEW, "logistics": VIEW, "approvals": LEAD, "ai": WORK,
                                            "comms": WORK}, True),
    ("accountant", "Accountant", {"finance": WORK, "expenses": WORK, "approvals": VIEW, "ai": WORK, "comms": WORK}, False),
    ("sales_manager", "Sales Manager", {"dashboard": VIEW, "sales": LEAD, "inventory": VIEW, "logistics": VIEW,
                                        "marketing": LEAD, "kpi": VIEW, "field": LEAD, "expenses": WORK, "approvals": LEAD, "ai": WORK,
                                        "comms": LEAD, "support": LEAD}, False),
    ("sales_rep", "Sales Representative", {"sales": WORK, "field": WORK, "inventory": VIEW, "logistics": VIEW, "expenses": WORK, "ai": WORK,
                                           "comms": WORK, "support": WORK}, False),
    ("purchasing_manager", "Purchasing Manager", {"purchasing": LEAD, "inventory": LEAD, "logistics": VIEW,
                                                  "expenses": WORK, "approvals": LEAD, "ai": WORK, "comms": LEAD}, False),
    ("purchasing_officer", "Purchasing Officer", {"purchasing": WORK, "inventory": WORK, "expenses": WORK, "ai": WORK,
                                                  "comms": WORK}, False),
    ("logistics_manager", "Logistics Manager", {"logistics": LEAD, "inventory": VIEW, "purchasing": VIEW,
                                                "expenses": WORK, "approvals": LEAD, "ai": WORK, "comms": LEAD,
                                                "support": LEAD}, False),
    ("logistics_officer", "Logistics Officer", {"logistics": WORK, "inventory": VIEW, "expenses": WORK, "ai": WORK,
                                                "comms": WORK, "support": WORK}, False),
    ("service_manager", "Service Manager", {"service": LEAD, "kpi": VIEW, "inventory": VIEW, "expenses": WORK, "approvals": LEAD, "ai": WORK,
                                            "comms": LEAD, "support": LEAD}, False),
    ("service_engineer", "Field Service Engineer", {"service": WORK, "inventory": VIEW, "expenses": WORK, "ai": WORK,
                                                  "comms": WORK, "support": WORK}, False),
    ("hr_officer", "HR Officer", {"hr": LEAD, "kpi": VIEW, "expenses": WORK, "approvals": LEAD}, False),
    ("staff", "Staff", {"expenses": WORK}, False),
]


NEW_MODULES = ("comms", "support", "field")  # added in P2/P3; granted to existing seeded roles that lack them
P5_GRANTS = {"hr_officer": {"hr": LEAD, "approvals": LEAD}}  # HR approves leave/overtime/admin requests (HR dept head)
P6_GRANTS = {"service_manager": {"kpi": VIEW}}  # the Service head reads engineer KPIs (KPI-06), scoped to Service
P7_GRANTS = {"sales_manager": {"intel": LEAD}, "sales_rep": {"intel": WORK}, "service_manager": {"intel": VIEW},
             "purchasing_manager": {"intel": VIEW}}  # P7 forecasting and market intelligence
P8_GRANTS = {"sales_rep": {"marketing": WORK}, "ceo": {"marketing": VIEW}}  # P8a marketing tab (sales_manager has LEAD)


async def seed_roles(db):
    if await db.roles.count_documents({}):
        for rid, _name, perms, _mfa in ROLES:
            add = {f"permissions.{m}": perms[m] for m in NEW_MODULES if m in perms}
            for key, val in add.items():
                await db.roles.update_one({"_id": rid, key: {"$exists": False}}, {"$set": {key: val}})
        for rid, grants in P5_GRANTS.items():
            role = await db.roles.find_one({"_id": rid, "p5_grants": {"$exists": False}})
            if role:
                await db.roles.update_one({"_id": rid}, {"$set": {**{f"permissions.{m}": a for m, a in grants.items()},
                                                                  "p5_grants": True}})
        for rid, grants in P6_GRANTS.items():
            role = await db.roles.find_one({"_id": rid, "p6_grants": {"$exists": False}})
            if role:
                await db.roles.update_one({"_id": rid}, {"$set": {**{f"permissions.{m}": a for m, a in grants.items()},
                                                                  "p6_grants": True}})
        for rid, grants in P7_GRANTS.items():
            role = await db.roles.find_one({"_id": rid, "p7_grants": {"$exists": False}})
            if role:
                await db.roles.update_one({"_id": rid}, {"$set": {**{f"permissions.{m}": a for m, a in grants.items()},
                                                                  "p7_grants": True}})
        for rid, grants in P8_GRANTS.items():
            role = await db.roles.find_one({"_id": rid, "p8_grants": {"$exists": False}})
            if role:
                await db.roles.update_one({"_id": rid}, {"$set": {**{f"permissions.{m}": a for m, a in grants.items()},
                                                                  "p8_grants": True}})
        return
    await db.roles.insert_many([
        {"_id": rid, "name": name, "permissions": {**perms, **P7_GRANTS.get(rid, {}), **P8_GRANTS.get(rid, {})},
         "mfa_required": mfa, "system": rid == "super_admin", "p7_grants": rid in P7_GRANTS, "p8_grants": rid in P8_GRANTS,
         "created_at": now()}
        for rid, name, perms, mfa in ROLES
    ])
