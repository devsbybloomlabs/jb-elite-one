"""P8a portal seed (CSX-01..05). Approves the contact email domains of three demo customers and creates four portal
users on Cavite Test Services (CUS-0003), one per portal role, with SEED_ADMIN_PASSWORD. Rows carry seed: "p8a".
Returns True once seeded (the orchestrator then stops calling it)."""

from datetime import timedelta

from app.core import config
from app.core.ids import new_id, now
from app.core.security import hash_password

CUSTOMERS = ("CUS-0001", "CUS-0002", "CUS-0003")
PORTAL_CUSTOMER = "CUS-0003"
USERS = (  # (local part, name, title, portal_role)
    ("portal.purchasing", "Grace Villanueva", "Purchasing Officer", "purchasing"),
    ("portal.management", "Ricardo Mendoza", "Plant Director", "management"),
    ("portal.engineer", "Jun Bautista", "Equipment Engineer", "engineer"),
    ("portal.admin", "Liza Navarro", "IT Administrator", "admin"),
)


async def seed(db) -> bool:
    custs = {c["code"]: c async for c in db.customers.find({"code": {"$in": list(CUSTOMERS)}})}
    if PORTAL_CUSTOMER not in custs:
        return False  # P1 seed has not run yet; try again on the next start
    for code, cust in custs.items():
        # the seeded contacts use <code>.example; dev test rows on shared domains (example.com) are never approved
        d = f"{code.lower()}.example"
        if not await db.contacts.find_one({"customer_code": code, "email": {"$regex": f"@{d.replace('.', '[.]')}$"}}):
            continue
        if not await db.customers.find_one({"code": {"$ne": code}, "portal_domains": d}, {"_id": 1}):
            await db.customers.update_one({"_id": cust["_id"]}, {"$addToSet": {"portal_domains": d}})
    cust = await db.customers.find_one({"code": PORTAL_CUSTOMER})
    domain = "cus-0003.example"
    if domain not in (cust.get("portal_domains") or []):
        await db.customers.update_one({"_id": cust["_id"]}, {"$addToSet": {"portal_domains": domain}})
    pw = hash_password(config.SEED_ADMIN_PASSWORD)
    t = now()
    for local, name, title, role in USERS:
        email = f"{local}@{domain}"
        await db.users.update_one({"email": email}, {"$setOnInsert": {
            "_id": new_id("cusr"), "email": email, "name": name, "title": title, "kind": "customer",
            "customer_code": PORTAL_CUSTOMER, "company_id": cust["company_id"], "portal_role": role, "role_ids": [],
            "company_ids": [], "active": True, "password_hash": pw, "token_version": 0, "created_at": t,
            "activated_at": t, "seed": "p8a"}}, upsert=True)
    # one open access request so the approval queue has something to show in a demo
    req_email = f"new.buyer@{domain}"
    if not await db.users.find_one({"email": req_email}):
        await db.portal_requests.update_one({"email": req_email, "status": "pending"}, {"$setOnInsert": {
            "_id": new_id("preq"), "email": req_email, "domain": domain, "name": "Carla Reyes", "title": "Buyer",
            "customer_code": PORTAL_CUSTOMER, "company_id": cust["company_id"], "created_at": t,
            "expires_at": t + timedelta(days=30), "seed": "p8a"}}, upsert=True)
    return True
