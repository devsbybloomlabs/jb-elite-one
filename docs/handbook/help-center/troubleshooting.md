# Troubleshooting

Common problems and fixes for JB Elite staff and the super admins who support them, with the code or guide to check when the quick fix fails. For quick answers, see the [FAQ](faq.md).

## Locked out after failed sign-ins

Message: "Too many failed attempts. Try again in 15 minutes." (HTTP 429). Source: `backend/app/core/auth.py` (`MAX_FAILURES = 5`, `LOCK_MINUTES = 15`).
- **Cause:** five failed sign-ins for the same email within 15 minutes. It also applies to emails with no account. The right password is refused while the lock holds.
- **Fix:** wait 15 minutes. Portal sign-in uses the same rules.
- If a user keeps locking out, a super admin can check `auth.login_failed` rows in Super Admin, Audit trail, and reset the password.

## Authenticator code rejected

Message: "Wrong code". Source: `backend/app/modules/auth/router.py` (`_totp_ok`).
- **Cause:** the phone clock is off. The server accepts the current 30-second code plus one step either side.
- **Fix:** turn on automatic date and time on the phone, wait for the next code and try again. Check that you are using the entry for JB Elite One.
- The code step after the password lasts 5 minutes. If it expired, enter your password again.
- If the phone is lost, a super admin uses **Reset MFA** on the user (see the [admin guide](../admin-guide/README.md)).

## Stuck on "Set up multi-factor sign-in"

- **Cause:** your role is flagged "Require MFA" (Super Admin, CEO and Finance Manager by default) and `MFA_ENFORCE` is on for the host, so you cannot continue until you enrol.
- **Fix:** scan the QR code in an authenticator app, enter the 6-digit code and click **Turn on**. If the QR code will not scan, type the key by hand.
- Super admins can untick **Require MFA** on a role only if the role is not a locked system role.

## "You don't have ... access to ..." (403)

Source: `backend/app/core/rbac.py` (`require`).
- **Cause:** your role lacks that action (view, create, edit, approve, delete or export) in that module. The message names both.
- **Fix:** ask your super admin to check your roles and companies in Super Admin, Users, or the role grid in Roles. A change applies on the next page load, and the user is signed out when roles change.
- The message "This part of the system is switched off" means a feature flag hides that module on this host. Super admins turn it on in Rules & approvals, Feature flags.
- Missing tab with no error: the role has no **view** on that module.

## Approval is stuck or you can't approve

Source: `backend/app/core/approvals.py`.
- **"This step needs <role>"** (403): the current step belongs to another role. Wait for that approver.
- **"You can't approve your own request"** (403): the chain skips your tier, so ask the next approver.
- **"Give a reason when rejecting"** (400): fill **Comment (required to reject)**.
- **"Already approved/rejected"** or **"This step was already decided"** (409): someone else acted first. Refresh.
- **Nobody acts:** a reminder goes after 24 hours and escalation to the CEO after 48 hours. The `approval_sweep` job runs every 30 minutes, so allow that long. If it is not running, check Super Admin, Jobs and that `JOBS_ENABLED` is true.
- **Chain looks wrong:** super admin edits the authority matrix in Rules & approvals. Amounts and roles are placeholders `(unconfirmed)`.

## Stock was not reserved, or is short

Source: `backend/app/modules/inventory/stock.py`.
- **Cause:** a quotation reserves only stock that is free (on hand minus reserved) in the company's own locations. If there is less than you asked for, it reserves what exists and the line shows how many are short.
- **Fix:** check **Inventory** for free stock and what is reserved for what. Raise a purchase request, or save the quotation again when stock arrives. Goods receipts reserve for waiting orders, oldest first.
- **Reservation disappeared:** quotation reservations expire after the hold period (14 days by default `(unconfirmed)`) if no PO is recorded. Saving again reserves again if units are free.
- **"Only N of SKU free at LOCATION"** (409) on adjust or transfer: you can move only free stock. Release the reservation first.

## AI review or action is still pending

- **Cause:** the action always needs a person (prices, discounts, payments, journals), the AI was below its confidence threshold, or it is outside the rulebook. The review waits in **AI Assistant**.
- **Fix:** the assigned person or role opens **AI Assistant**, reads the reason, then **Approve**, **Reject** or **Edit** then **Approve edited**. You see only reviews for you or your role and company; a super admin sees all.
- **Nothing in the queue but work is stuck:** check the notification bell for an urgent item, and check that the person's company matches the record.
- **AI answers look generic or keyword based:** the host is on the mock AI (`AI_PROVIDER=mock`). This is expected until JB Elite's AI account is set up (input 7 in [client blockers](../product/client-blockers.md)).

## Export shows an apostrophe before some text

- **Cause:** text that starts with `=`, `+`, `-`, `@`, a tab or a return gets a leading apostrophe so Excel and CSV readers cannot run it as a formula (`backend/app/core/export.py`).
- **Fix:** none needed. It is a deliberate safety measure. Remove the apostrophe in the spreadsheet only if you are sure the text is not a formula.

## Export is missing rows or a button

- **Cause:** exports honour your role, company and scope, and some lists (for example engineers' jobs) filter further. A missing **CSV** or **Excel** button means the list has no export, or your role lacks **export**.
- **Fix:** clear filters, then ask your super admin to check the role's export action.

## Portal user cannot sign in or see a section

Source: `backend/app/modules/portal/access.py`, guide [customer portal](customer-portal.md).
- **No email after requesting access:** the page answers the same for every domain. The domain is probably not in the customer's **Approved email domains**, or the request waits for approval. Staff check the customer's **Portal access** tab.
- **"Link not valid" or "already used or expired":** invites last 72 hours (placeholder `(unconfirmed)`) and work once. Staff click **Resend invite** under **Portal users**.
- **Cannot see Orders, Quotes, Machines, Tickets or Users:** each portal role sees only its sections in the `portal_visibility` rule. Change the person's role, or ask the super admin about the rule.
- **Can no longer sign in at all:** staff removed the domain, which signs out everyone at that domain at once. Add it back to restore access.
- **"This email already has portal access for another customer"** (409): a domain or user belongs to one customer only.
- **Staff cannot add a domain:** JB Elite's own staff domains and free-mail domains are refused.

## Website inquiry did not attach to the customer

- **Cause:** website senders are unverified. Only an exact contact email attaches on its own. A domain or phone match waits in **Marketing** as a "possible match".
- **Fix:** a sales rep or manager clicks **Attach** (or **Convert** or **Discard**) on the lead.
- **Inquiry never showed up:** the public form caps 10 per IP and 5 per email per hour and silently drops extras and honeypot hits. A repeat test from one office IP can hit the cap `(rule website_inquiry, unconfirmed)`.

## Mobile app: change is stuck in the outbox

Source: guide [mobile app](mobile-app.md), `mobile/src/lib/outbox.ts`.
- **"Saved offline, will sync":** normal. It sends in order when there is signal. Keep the app signed in until the count at the top clears.
- **"needs attention" / "1 to fix":** the server refused the change (for example the job was reassigned). Open **Settings**, **Pending sync**, read the reason, then **Retry** after fixing it, or **Remove**.
- **Duplicate worry:** every write carries an `Idempotency-Key` stored for 7 days, so a retry after a dropped connection never applies twice (`backend/app/core/idempotency.py`). A 409 "still being processed" means wait a moment and retry.
- **Part search fails offline:** type the SKU into the part line instead.
- **Lists look old:** they show the last sync with an "Offline" banner.

## Check-in is refused or flagged

Sources: `backend/app/modules/field/visits.py`, `backend/app/modules/service/workorders.py`.
- **Button greyed or "location or camera is off":** check-in needs the device's GPS position and an arrival photo. Allow location and camera for JB Elite in the browser or phone settings.
- **"Flagged for review" or "off site":** you were outside the radius (500 m by default `(unconfirmed)`, plus a small allowance for GPS error). The check-in is still saved and the manager sees the distance. This is not an error.
- **"This visit is already checked in" or "Visit is cancelled/completed"** (409): only a planned visit can be checked in.
- **"Only <name> can update this visit"** (403): only the owning rep (or a manager for cancelling) can act on it. Service work orders are the same: only the assigned engineer.
- **Distance shows "pin set":** the customer had no map location, so your check-in set it.

## Location is not being recorded

Source: `backend/app/modules/location/router.py`.
- **Cause:** points are kept only for field roles, after you agree in **Settings**, and only while clocked in (clock-out plus a short grace). There is no fallback to shift hours.
- **Fix:** tap **Read and agree**, choose "Always" (iPhone) or "Allow all the time" (Android), then **Clock in**. If the consent text changed, you must read and agree again ("The consent text changed").
- Signing out removes the consent from that phone. Background location works only in the phone app, not in a browser.

## Push alerts are not arriving

Source: `backend/app/integrations/push/`, `backend/app/core/notifications.py`.
- **Phone side:** **Settings** says "Alerts are blocked" if notifications were declined. Turn them on for JB Elite in the phone's Settings, then tap **Turn on alerts**. Sign in once on the phone so it registers its token.
- **Host side (super admin):** `PUSH_MODE=mock` only records pushes in the outbox and sends none. Real delivery needs `PUSH_MODE=expo` and Bloom's EAS push credentials, which are not set up yet (input in [client blockers](../product/client-blockers.md)). Tokens Expo reports as `DeviceNotRegistered` are dropped, so sign in again.
- Only urgent items and events in the `mobile_push` rule reach the phone. Standard notifications stay in the app.

## Teams agent does not answer a client

Guide: [client support](client-support.md).
- **Cause:** the Teams sender is not linked to a verified client contact, so the agent ignores it.
- **Fix:** a manager verifies the sender in **Client Support**. "Contact is already linked to another Teams account": a contact holds one Teams link, so a super admin unlinks the old one first.
- **Agent paused:** someone clicked **Take over**. Click **Resume AI**.
- On staging without Microsoft 365 consent the agent runs on a mock; real Teams messages do not arrive yet (inputs in [client blockers](../product/client-blockers.md)).

## Payslip, leave or clock-in problems

Guide: [HR & payroll](hr-payroll.md).
- **"No employee record linked to my account":** HR must link your login to an employee record.
- **Payslip missing:** payslips show only after the payroll run is approved.
- **Cannot clock in:** you already clocked in today, or you have approved leave that day.
- **Leave refused with "Not enough":** the days exceed your balance. File the extra as leave without pay or ask HR.

## Help center search or Ask how to is out of date

Source: `backend/app/modules/help/guides/`.
- **Cause:** guides are read once when the backend starts.
- **Fix (super admin):** restart the backend after editing a guide, then run `tests/test_help.py`. Keep headings unique, because each heading is a search section and an anchor.

## Backend will not start on staging

Source: `backend/app/core/startup_checks.py`, `docs/security.md`.
- **Cause:** with `DEMO_LOGIN` off, startup refuses an empty, default or short `JWT_SECRET` (under 32 characters) and unset, short (under 16) or default `TEAMS_CLIENT_STATE` and `BLOOM_WEBHOOK_SECRET`, in every mode.
- **Fix:** set real values in the host's secret settings (names only here, never values in tickets or docs). See `docs/runbook.md` section 2.

> **Warning** Never rotate `JWT_SECRET` while `FIELD_ENCRYPTION_KEY` is unset: the derived key would change and encrypted fields (MFA secrets, government ids, bank details) become unreadable. Restores also need the same `FIELD_ENCRYPTION_KEY`.
