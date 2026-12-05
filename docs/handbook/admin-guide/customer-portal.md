# Admin guide: Customer portal, staff side (no sidebar item)

How JB Elite staff give, manage and remove a customer's access to the customer portal. Customers use the portal at `/portal/*` with their own shell and token; staff manage it from the customer page.

Roles: staff routes under `/api/portal/admin/...` need `sales` (view for reads, edit for changes), within the staff member's company scope. In the seeded roles that means Sales Manager and Sales Representative can change access; the CEO (view only on `sales`) can read. The Help Center page lists Service Manager, but the seeded Service Manager role has no `sales` permission, so it cannot open the portal tab (see [README](README.md#roles-overview)).

How-to for users and customers: [Customer portal guide](../help-center/customer-portal.md).

## Portal access card (on the customer page)
- **Route:** `/sales/customers/:code` (tab "Portal access").
- **Roles:** Sales Manager, Sales Representative.
- **Module:** `sales`
- **Code:** `backend/app/modules/portal/access.py` and `router.py` (`/api/portal/admin/customers/{code}`, `.../domains`, `.../invite`), `frontend/src/pages/sales/PortalAccessCard.jsx`
- **What:** the customer's approved email domains, its portal users, pending access requests, and invite actions.
- **Workflow:** 1) approve the customer's company domain(s); 2) a customer person requests access at the portal, or staff send an invite; 3) staff approve the request (`/admin/requests/{rid}/approve|reject`) or the customer's own portal admin does; 4) the person sets a password from the invite email (link valid `invite_hours`, default 72) and signs in; 5) staff can resend an invite or deactivate a user (`/admin/users/{uid}`).
> **Warning** Removing a domain revokes portal access for every user on that domain at once (the domain is re-checked on every request). Free-mail domains (gmail and similar) can never be approved as a company domain.

## What customers can see
- **Route:** `/portal/*` (orders, quotes and RFQs, machines, tickets, users).
- **Module:** none (portal tokens carry `typ: "portal"`; only `portal_user` accepts them, staff routes reject them).
- **Code:** `backend/app/modules/portal/views.py`, `frontend/src/pages/portal/`
- **What:** every portal query filters by `customer_code`. Sections follow the `portal_visibility` rule, by portal role: orders for purchasing, management, engineer and admin; pricing (quotations and RFQs) for purchasing and management; machines and tickets for engineer; users for admin and management.
- **Rules (PLACEHOLDER):** `portal_visibility`, `portal_access` (`invite_hours` 72, `request_hours` 720, `mfa_required` false, `session_hours` 12). Edit in [system.md](system.md#rules-engine).

## Where portal requests go for staff
- A portal **RFQ** (`POST /api/portal/rfq`) enters the pipeline and Inbox flow ([sales.md](sales.md), [inbox-and-tasks.md](inbox-and-tasks.md)).
- A portal **ticket** (`POST /api/portal/tickets`) becomes a service ticket ([service.md](service.md)).
- Portal users are `users` rows with `kind: "customer"`, `customer_code` and `portal_role`; they do not appear in Super Admin > Users.

## Operations notes
- Invite links go by email. In mock mode read them from the mock outbox: `GET /api/portal/admin/mock/invite-mail?email=` (demo only).
- With `DEMO_LOGIN=true` the portal sign-in shows one-click buttons for the seeded `portal.*@cus-0003.example` users. Keep it off for go-live.
- Reset the seeded portal and marketing data with `cd backend && .venv/bin/python -m scripts.reset_p8a` (dev only).
- `PORTAL_BASE_URL` must be set to the app origin so invite links point at the right host.

## Checks before go-live
- Confirm `portal_visibility` and `portal_access` with JB Elite (both PLACEHOLDER). Decide whether `mfa_required` should be on for portal users.
- Approve each customer's real company domains before inviting anyone; a domain or email that is not approved gets no hint whether it is known.
- Staff changes are audited (domains, invites, approvals, deactivations) and show in [system.md](system.md#audit-log).
- Test with two customers' users: one must never see the other's orders (covered by `tests/test_security.py` and `tests/test_portal.py`).
