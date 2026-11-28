"""Org seed: users (roles, companies and departments are added by their own seeds)."""

from app.core import config
from app.core.ids import now
from app.core.security import hash_password

# (id, email, name, role_ids, company_ids, department)
USERS = [
    ("usr_admin", "admin@jbelite.demo", "Bloom Super Admin", ["super_admin"], ["*"], None),
    ("usr_ceo", "ceo@jbelite.demo", "J. Briones Jr.", ["ceo"], ["*"], None),
    ("usr_qa", "qa@jbelite.demo", "QA Tester", ["staff"], ["JBE-PH"], "Sales"),
]


async def seed_users(db):
    if await db.users.count_documents({}):
        return
    pw = hash_password(config.SEED_ADMIN_PASSWORD)
    await db.users.insert_many([
        {
            "_id": uid, "email": email, "name": name, "role_ids": roles, "company_ids": companies,
            "countries": ["*"], "department": dept, "active": True, "mfa_enabled": False,
            "password_hash": pw, "token_version": 0, "created_at": now(),
        }
        for uid, email, name, roles, companies, dept in USERS
    ])
