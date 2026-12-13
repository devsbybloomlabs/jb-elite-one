"""Org seed: users (roles, companies and departments are added by their own seeds)."""

from app.core import config
from app.core.ids import now
from app.core.security import hash_password

# (id, email, name, role_ids, company_ids, department)
USERS = [
    ("usr_admin", "admin@jbelite.demo", "Bloom Super Admin", ["super_admin"], ["*"], None),
    ("usr_ceo", "ceo@jbelite.demo", "J. Briones Jr.", ["ceo"], ["*"], None),
    ("usr_qa", "qa@jbelite.demo", "QA Tester", ["staff"], ["JBE-PH"], "Sales"),
    ("usr_fin", "finance@jbelite.demo", "Finance Manager", ["finance_manager"], ["*"], "Finance"),
    ("usr_salesmgr", "salesmgr@jbelite.demo", "Sales Manager", ["sales_manager"], ["JBE-PH"], "Sales"),
    # one demo person per remaining role (synthetic names)
    ("usr_acct", "accountant@jbelite.demo", "Lea Reyes", ["accountant"], ["JBE-PH"], "Finance"),
    ("usr_rep_ph", "rep.ph@jbelite.demo", "Paolo Garcia", ["sales_rep"], ["JBE-PH"], "Sales"),
    ("usr_rep_th", "rep.th@jbelite.demo", "Somchai Wongsa", ["sales_rep"], ["JBE-TH"], "Sales"),
    ("usr_rep_sg", "rep.sg@jbelite.demo", "Wei Ling Tan", ["sales_rep"], ["JBE-SG"], "Sales"),
    ("usr_purmgr", "purchasing@jbelite.demo", "Carlo Mendoza", ["purchasing_manager"], ["*"], "Purchasing"),
    ("usr_purofc", "buyer@jbelite.demo", "Ana Villanueva", ["purchasing_officer"], ["JBE-PH"], "Purchasing"),
    ("usr_logmgr", "logistics@jbelite.demo", "Ramon Cruz", ["logistics_manager"], ["*"], "Logistics"),
    ("usr_logofc", "shipping@jbelite.demo", "Joy Bautista", ["logistics_officer"], ["JBE-PH"], "Logistics"),
    ("usr_svcmgr", "service@jbelite.demo", "Miguel Santos", ["service_manager"], ["*"], "Service"),
    ("usr_fse_ph", "fse.ph@jbelite.demo", "Arnel Torres", ["service_engineer"], ["JBE-PH"], "Service"),
    ("usr_fse_th", "fse.th@jbelite.demo", "Kittisak Chai", ["service_engineer"], ["JBE-TH"], "Service"),
    ("usr_hr", "hr@jbelite.demo", "Grace Lim", ["hr_officer"], ["JBE-PH"], None),
]


async def seed_users(db):
    existing = {u["_id"] async for u in db.users.find({}, {"_id": 1})}
    missing = [u for u in USERS if u[0] not in existing]
    if not missing:
        return
    from app.core.startup_checks import InsecureConfig, seed_password_problem
    problem = seed_password_problem(config.SEED_ADMIN_PASSWORD, demo_login=config.DEMO_LOGIN)
    if problem:
        raise InsecureConfig(f"Refusing to seed users: {problem}")
    pw = hash_password(config.SEED_ADMIN_PASSWORD)
    await db.users.insert_many([
        {
            "_id": uid, "email": email, "name": name, "role_ids": roles, "company_ids": companies,
            "countries": ["*"], "department": dept, "active": True, "mfa_enabled": False,
            "password_hash": pw, "token_version": 0, "created_at": now(),
        }
        for uid, email, name, roles, companies, dept in missing
    ])


# Shown as one-click buttons on the login page when DEMO_LOGIN=true (order = button order).
DEMO_ACCOUNTS = [
    "usr_admin", "usr_ceo", "usr_fin", "usr_salesmgr", "usr_rep_ph", "usr_purmgr",
    "usr_logmgr", "usr_svcmgr", "usr_fse_ph", "usr_acct", "usr_hr", "usr_qa", "usr_purofc", "usr_logofc",
]
