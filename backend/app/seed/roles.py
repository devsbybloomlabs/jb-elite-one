"""Seed roles mirroring JB Elite's org (placeholders until the client confirms its hierarchy)."""

from app.core.ids import now
from app.core.rbac import MODULE_KEYS

ALL = ["*"]
VIEW = ["view"]
WORK = ["view", "create", "edit", "export"]
LEAD = ["view", "create", "edit", "approve", "export"]
DASH = ["view", "export"]  # CEO-08: managers who see the CEO dashboard can download its management reports
# PLT-02: the CEO has full rights (view/create/edit/approve/delete/export) in every business module but not
# Super Admin (users, roles, rules, jobs, audit admin). An explicit list, not {"*": ...}: the "*" module
# wildcard also covers "admin".
CEO_PERMS = {m: ALL for m in MODULE_KEYS if m != "admin"}

ROLES = [
    ("super_admin", "Super Admin", {"*": ALL}, True),
    ("ceo", "CEO", CEO_PERMS, True),
    ("finance_manager", "Finance Manager", {"dashboard": DASH, "finance": LEAD, "expenses": LEAD, "hr": LEAD, "kpi": LEAD,
                                            "purchasing": VIEW, "logistics": VIEW, "approvals": LEAD, "ai": WORK,
                                            "comms": WORK}, True),
    ("accountant", "Accountant", {"finance": WORK, "expenses": WORK, "approvals": VIEW, "ai": WORK, "comms": WORK}, False),
    ("sales_manager", "Sales Manager", {"dashboard": DASH, "sales": LEAD, "inventory": VIEW, "logistics": VIEW,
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
P5_GRANTS = {"hr_officer": {"hr": LEAD, "approvals": LEAD}}  # HR decides admin requests and is the second step on leave/overtime after the department head (P21)
P6_GRANTS = {"service_manager": {"kpi": VIEW}}  # the Service head reads engineer KPIs (KPI-06), scoped to Service
P7_GRANTS = {"sales_manager": {"intel": LEAD}, "sales_rep": {"intel": WORK}, "service_manager": {"intel": VIEW},
             "purchasing_manager": {"intel": VIEW}}  # P7 forecasting and market intelligence
P8_GRANTS = {"sales_rep": {"marketing": WORK}}  # P8a marketing tab (sales_manager has LEAD)
# JB AI for everyone (P14 shell: the bottom bar's JB AI tab). It answers as the person, so it only reaches what their
# role already opens; VIEW shows the assistant without the AI review decisions that need ai:create.
AI_GRANTS = {"hr_officer": {"ai": VIEW}, "staff": {"ai": VIEW}}


async def _ceo_without_admin(db):
    """PLT-02 migration: a stored CEO role still on the old {"*": [...]} wildcard gets the explicit module list."""
    role = await db.roles.find_one({"_id": "ceo", "ceo_no_admin": {"$exists": False}})
    if not role:
        return
    perms = role.get("permissions") or {}
    if "*" in perms:
        wild = perms.pop("*")
        perms = {**{m: list(wild) for m in MODULE_KEYS if m != "admin"}, **perms}
        perms.pop("admin", None)
    await db.roles.update_one({"_id": "ceo"}, {"$set": {"permissions": perms, "ceo_no_admin": True}})


async def _ceo_full_access(db):
    """Migration: a stored CEO role that was read-only (view/approve/export) gets full rights on business modules."""
    await db.roles.update_one({"_id": "ceo", "ceo_full": {"$exists": False}},
                              {"$set": {"permissions": CEO_PERMS, "ceo_full": True}})


async def _dashboard_export(db):
    """CEO-08 migration: roles that view the CEO dashboard as managers may also export its reports."""
    for rid in ("finance_manager", "sales_manager"):
        await db.roles.update_one({"_id": rid, "dash_export": {"$exists": False}, "permissions.dashboard": "view"},
                                  {"$addToSet": {"permissions.dashboard": "export"}, "$set": {"dash_export": True}})


async def seed_roles(db):
    if await db.roles.count_documents({}):
        await _ceo_without_admin(db)
        await _ceo_full_access(db)
        await _dashboard_export(db)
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
        for rid, grants in AI_GRANTS.items():
            role = await db.roles.find_one({"_id": rid, "ai_grants": {"$exists": False}})
            if role:
                await db.roles.update_one({"_id": rid}, {"$set": {**{f"permissions.{m}": a for m, a in grants.items()
                                                                     if m not in (role.get("permissions") or {})},
                                                                  "ai_grants": True}})
        return
    await db.roles.insert_many([
        {"_id": rid, "name": name, "permissions": {**AI_GRANTS.get(rid, {}), **perms, **P7_GRANTS.get(rid, {}), **P8_GRANTS.get(rid, {})},
         "mfa_required": mfa, "system": rid == "super_admin", "p7_grants": rid in P7_GRANTS, "p8_grants": rid in P8_GRANTS, "ai_grants": rid in AI_GRANTS,
         "ceo_no_admin": rid == "ceo", "ceo_full": rid == "ceo", "created_at": now()}
        for rid, name, perms, mfa in ROLES
    ])
