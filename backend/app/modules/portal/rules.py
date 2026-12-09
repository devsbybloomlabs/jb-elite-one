"""P8a portal rule defaults. PLACEHOLDER until JB Elite confirms who at each customer sees what (CSX-03) and how
long invites last. Every value is editable in super admin."""

from app.rules import seed

PORTAL_ROLES = ("purchasing", "management", "engineer", "admin")
DEFAULT_VISIBILITY = {  # CSX-03: section -> portal roles that see it
    "orders": ["purchasing", "management", "engineer", "admin"],  # CSX-04 order status and deliveries
    "pricing": ["purchasing", "management", "admin"],                      # quotations and RFQs
    "machines": ["engineer", "admin"],                                   # machine and technical data
    "tickets": ["engineer", "admin"],                                    # CSX-05 technical queries and service tickets
    "users": ["admin", "management"],                             # approve requests, manage the customer's users
}
DEFAULT_ACCESS = {"invite_hours": 72, "request_hours": 720, "mfa_required": False, "session_hours": 12}


async def seed_rules(db):
    async def put(key, value, label, description):
        await seed(db, key, value, category="portal", label=label, description=description, placeholder=True)

    await put("portal_visibility", DEFAULT_VISIBILITY, "Customer portal visibility",
              "Which portal role at a customer sees which portal section (CSX-03)")
    await put("portal_access", DEFAULT_ACCESS, "Customer portal access",
              "Invite link lifetime, how long access requests stay open, MFA for portal users (CSX-02)")
