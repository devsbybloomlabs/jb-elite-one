# P24: Audit fixes (security, flows, UI/UX)

Started 2026-12-13. Four read-only audits (backend security, client security, user flows, UI/UX) found the issues below.
IDs: SEC-B (backend security), SEC-C (client security), FLOW (user flows), UX (UI/UX). Tick each item as it lands.

## Phase A: UI quick wins (done 2026-12-13)

- [x] UX-28 portal sign-out on any `/portal/me` failure: only 401/403 drops the session; other errors show "Try again"
- [x] UX-10 unknown portal path showed the home page silently: now a portal not-found page
- [x] UX-1, UX-2, UX-29, UX-30, UX-31 native `window.prompt/confirm` and unconfirmed deletes (EWT entry, commission adjustment,
      geofence, saved view, task file, JB AI chat with no error handling, custom field, web push keys, devices, sessions):
      `useConfirm` (hold for irreversible), BIR reopen reason is a dialog, phone composer asks inline
- [x] UX-9 nested routers without a catch-all (Cash receipts/payments, Attendance, Help, portal Orders/Machines)
- [x] UX-13 dead `/m/:key` placeholder route and page; UX-3 Integrations tab pill uses `tabClass`; UX-32 FX convert busy; UX-36 button types

## Phase B: security, high (done 2026-12-13)

- [x] SEC-B-1 seeded users share `SEED_ADMIN_PASSWORD` (empty in `.env.example`, no minimum length): refuse to start outside dev/demo
      when it is empty, short or the default; never seed an empty password
- [x] SEC-B-2 `DEMO_LOGIN=true` turns off every startup guard and opens passwordless super-admin login: demo login refused when
      `APP_ENV` is staging/production; guards stay on for JWT secret strength whenever the host is not local
- [x] SEC-B-3 `approvals.decide` loads by id with no company scope: scope it like `get_one`
- [x] SEC-B-4 machine-data upload trusts the client content type, served inline: fixed text/plain, files served as attachment unless
      an allowlisted image/PDF
- [x] SEC-B-5 `POST /ai/decide` open to every staff role with caller-chosen payload: restrict to admins/AI module approvers, and
      mark caller-made items as human-submitted
- [x] SEC-B-6 `/api/files/{id}` checks module view only: owner/record check for expense receipts, visit recordings, task files
- [x] SEC-B-7 `GET /approvals/{id}` visible to anyone in scope: requester, step roles, approvers of the module only
- [x] SEC-B-25 `POST /approvals` accepts any company: `ensure_company`

## Phase C: sessions and tokens (done 2026-12-13)

- [x] SEC-B-10 / SEC-C-1 full access token in `?token=`: short-lived (5 min), path-bound download tokens; `?token=` accepts only those
      (`POST /auth/media-token`, 30 min, bound to the device session; the SSE stream uses it too)
- [x] SEC-C-2 sign-out is client-only: `POST /auth/logout` ends the server session; web and mobile call it
- [x] SEC-C-3 web sign-out leaves the outbox and `jb_last:*` caches: wipe them on sign-out and on 401
- [x] SEC-C-4 `sw.js` caches same-origin `/api` GETs and token URLs: never cache `/api/` or `token=` URLs; clear caches on sign-out
- [x] SEC-B-11 MFA can be re-enrolled with only a session: require the current code (or password) when MFA is on; reject a reused code
- [x] SEC-B-13 lockout per email only, account existence by timing: per-IP throttle (30 failures / 15 min; loopback exempt on
      DEMO_LOGIN hosts), dummy bcrypt for unknown emails, one `core/auth.client_ip`
- [x] SEC-B-19 (part) with `CORS_ORIGINS=*` passkeys trust only localhost origins
- [x] SEC-B-15 `must_change_password` never enforced: temporary passwords expire after 72 h, the flag clears on change, and a
      banner links to Settings until then (a hard 403 would have blocked the pages a new user needs)
- [x] SEC-B-16 `admin:edit` can grant super_admin or wildcard roles: super admin only
- [x] SEC-B-20 idempotency store keeps `/auth/*` bodies with tokens: skip storing them
- [x] SEC-C-7 login `next` unvalidated: same-site paths only

## Phase D: hardening (done 2026-12-13)

- [x] SEC-B-8 JB AI DENY gaps (accounting money routes, lock date, credit/debit notes, depreciation, BIR file, accept-variance, PO
      cancel, expense verify, employee writes)
- [x] SEC-B-9 web push endpoint any https URL (SSRF): allow only known push-service hosts
- [x] SEC-B-12 uploads read whole body before size check: bounded read helper
- [x] SEC-B-17 unescaped `$regex` in admin audit and user search
- [x] SEC-B-18 avatar SVG check case-sensitive; unescaped filenames in Content-Disposition
- [x] SEC-B-19 startup checks ignore `CORS_ORIGINS=*`, `MFA_ENFORCE`, `FIELD_ENCRYPTION_KEY` outside dev
- [x] SEC-B-22 Teams `clientState` constant-time compare and body type checks
- [x] SEC-B-23 `/meta/companies` unscoped
- [x] SEC-B-24 admin-set URLs fetched with redirects to private ranges
- [x] SEC-C-5 / SEC-B-14 public inquiry ack goes to any address with attacker text: ack carries no caller text; global hourly cap
      (CAPTCHA such as Turnstile is a client decision: logged in CLIENT-BLOCKERS)
- [x] SEC-C-9 market feed URLs rendered as links without a scheme check
- SEC-C-12 push token re-registration moves the token to the latest sign-in: by design (a phone follows who signed in), unguessable tokens; no change
- SEC-B-21 backdated `captured_at`: by design (P20); an earlier-day clock is not written and goes to HR review, late ones are flagged; no change
- Not doing now: CSP (SEC-C-10) needs a staging pass; tokens in localStorage stay until CSP is in.

## Phase E: user flows (done 2026-12-13)

- [x] FLOW-1 CEO lands on /home, saved "first screen" views ignored at sign-in: CEO lands on Command Deck; a saved first view wins
- [x] FLOW-2 quote marked Lost / PO cancelled leaves its approval pending: `approvals.withdraw` and call it
- [x] FLOW-3 purchase request Approve shown to roles the step refuses: use the server's `can_decide`
- [x] FLOW-4 Day check unreachable for non-HR managers, listed in search for everyone
- [x] FLOW-5 task tick posts done blindly on tasks with requirements: open the task sheet instead
- [x] FLOW-6 submitted expense claim cannot be withdrawn
- [x] FLOW-7 forgot password for staff (`/forgot-password`, `/reset-password`) and portal (`/portal/forgot`); portal Password page; portal customers send their PO number on a sent quote (`POST /portal/quotes/{id}/po`), the rep records it prefilled
- [x] FLOW-9 service manager check differs UI vs backend
- [x] FLOW-10, FLOW-11 copied status lists replaced by the shared definitions (backend CLOSED_STAGES, AP_UNPAID, new PO_OPEN; open quotations via `?open=1`; frontend `isClosedStage` and one stage label set). Kept on purpose: work-order transition lists (they are transitions, not "open"), and the frontend mirrors of task/service statuses, which name their backend source
- [x] FLOW-12 roles `hr_manager`, `field_rep` used but never seeded
- [x] FLOW-16 Sign-off Desk fetches `/approvals/all` once; FLOW-17 messages can be handed to a colleague (the duplicate check on new deals was already wired through create)
- [x] FLOW-18 search lists `/purchasing/lead-times`, which only redirects
- FLOW-8 (manual milestone invoice UI), FLOW-13, FLOW-14, FLOW-15: noted, low; revisit with the client

## Phase F: UI consistency (done 2026-12-13)

- [x] UX-33, UX-34, UX-35 pages with no loading/error state and swallowed errors (privacy notice load blocks clock-in silently)
- [x] UX-17, UX-18 dates follow the browser zone and mixed locales: one formatter in company `TIMEZONE`
- UX-19 reviewed: the remaining hand-rolled sites are print/export layouts and form-input conversions (`fromMinor`), and the Command Deck compact figure is deliberate; no change
- [x] UX-26 plain module names in visible copy where brand names are the rule
- [x] UX-4, UX-5 hex accent checkboxes, `bg-white` surfaces
- [x] UX-11 unlabelled inputs (UX-12 file inputs already sit inside labelled labels)
- [x] UX-15 unused `openMyDay`/`openAccount` aliases
- [x] UX-14 `CeoView.jsx` renamed `deckParts.jsx` (it only holds shared Command Deck pieces)
- [x] UX-24 Service Bay `Stat` tiles show their glossary tip; "(s)" plurals replaced with `plural()`
- UX-21 reviewed: the feed avatar's neutral initials circle is a deliberate look beside the blue identity avatar; both
  already share `initialsOf` and the photo map. No change.
- UX-22 reviewed: `kpi/common.Loading` also shows the error and MyWork's `Empty` carries an action; kept.
- UX-20 reviewed: the portal keeps its own shell and primitives by design (separate app for customers); its date format
  gives the same output as the staff one. No change.
- Deferred, needs a visual pass with Angelo first (memory: iterate visuals before lock-in): UX-16 shared composer state
  and template fields for Composer and PhoneComposer; UX-23 one central status-to-tone table (changes colours on ~12
  pages).
- UX-25: the `<Moved>` aliases stay until 90 days after go-live (about 2027-03-21), then they go in one change.

## Not fixed here (environment, noted for the next pass)

- The dev database has real AI providers and keys saved in Control Room > Integrations (`AI_PROVIDER` and keys in
  `integration_settings`), so API tests that assume the keyword mock fail locally: JB AI agent, receipt OCR, visit
  minutes, machine diagnosis, Teams agent, Lead studio planner, CEO Ask. Clear the saved AI settings (or use a fresh dev
  DB) before a full test run.
- Accumulated test geofences make offline clock-in tests fail with "outside your office"; `scripts.demo_reset` clears them.
- `test_managers_own_request_skips_their_own_step` expects the CEO step first, but the seeded budgets sit below actuals, so
  the claim is over budget and the finance manager is added before the CEO.
- The QA demo user's name was changed to Dana in this database; `p21-arrival.spec.js` expects "QA".
