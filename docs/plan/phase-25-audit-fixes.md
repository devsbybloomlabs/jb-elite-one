# P25: Second audit (security, flows, UI/UX)

Started 2026-12-13, right after P24. Three read-only audits looked for what P24 missed and for regressions in its fixes.
IDs: SEC-B2 (backend security), SEC-C2 (client security), FLOW2 (user flows), UX2 (UI/UX). Tick each item as it lands.

## Phase A: UI and client security (done 2026-12-13)

- [x] UX2-1 dates and greetings in the browser zone: `fmtDate` (timestamps), new `fmtWeekday`, `greeting` in the company zone
- [x] UX2-3 five copies of the breakpoint hook: one `lib/useMedia.js`
- [x] UX2-4 portal Pricing and Tickets routers had no not-found route
- [x] UX2-5 checkboxes without `accent-jb`; UX2-7 "open job(s)"
- [x] UX2-6 bare "Loading..." text (read like an empty state): `SkeletonRows`
- [x] UX2-10 clickable table rows: `role="button"`, Space opens too
- [x] SEC-C2-2 MFA QR injected as HTML: served as a data URI image (`qr_data_uri`)
- [x] SEC-C2-3, SEC-C2-4 guide and setup links without a scheme check
- UX2-2 reviewed: the `hhmm = fmtTime` aliases are harmless; Itinerary's `hhmm` formats "HH:MM" plan times, not timestamps. No change.
- UX2-8, UX2-9 reviewed: white QR/paper surfaces and the two opacity-0 native selects are deliberate. No change.
- SEC-C2-1 (tokens in localStorage) stays with CSP (SEC-C-10), needs a staging pass.

## Phase B: security, high (done 2026-12-13)

- [x] SEC-B2-1 hosted deploy with `APP_ENV` unset and `DEMO_LOGIN=true` runs with no guard and the public dev JWT secret:
      staff and portal tokens must name a live server session (`auth_sessions`), so a forged token is useless; startup
      warns when `APP_ENV` is unset with DEMO_LOGIN on. Still set `APP_ENV` and a real `JWT_SECRET` on every hosted server.
- [x] SEC-B2-2 an old `captured_at` skips "Confirm it's you": only a truly offline clock (older than `OFFLINE_AFTER_S`) skips it,
      kept `not_verified` for HR as before
- [x] SEC-B2-3 `admin:edit` can reset a super admin's password/MFA or edit them; rule edits: super admin only for those targets

## Phase C: security, medium (done 2026-12-13)

- [x] SEC-B2-4 `/api/files/{id}` ignores story visibility and task assignees
- [x] SEC-B2-5 media token opens bulk exports for 30 min: exports download with the header (`downloadExport`), `/api/export/`
      no longer takes a URL token
- [x] SEC-B2-6 Bloom embed check follows redirects (SSRF)
- [x] SEC-B2-7 presence `ids=`, presence photo and Day check not company-scoped
- [x] SEC-B2-8 AI-review `edited` payload can change recipient, tool, PO or shipment
- [x] SEC-B2-9 portal access-request cap lets anyone block real requests
- [x] SEC-B2-11 approvals export ignores the involved-parties rule

## Phase D: security, low (done 2026-12-13)

- [x] SEC-B2-12 password change has no lockout; SEC-B2-13 `mfa_verify` skips the active check
- [x] SEC-B2-14 idempotency store keeps portal tokens
- [x] SEC-B2-15 web-push allowlist `*.googleapis.com`; SEC-B2-16 batch create types and company scope
- [x] SEC-B2-18 `/docs` and `/openapi.json` public; SEC-B2-19 `X-Forwarded-For` trusted with no proxy setting (`TRUST_PROXY`)
- [x] SEC-B2-20 free-standing approvals of any doc type (flagged `free_standing`, no decision handler); SEC-B2-21 step-up
      token race (claimed before the clock write, released on refusal)
- SEC-B2-22 checked: `service/engineers._engineers` already limits non-managers to their own row. No change.
- SEC-B2-17 (website inquiry attach on email, mail-bomb): needs CAPTCHA, already a client blocker; see CLIENT-BLOCKERS

## Phase E: user flows (done 2026-12-13)

- [x] FLOW2-1 employee record can't be linked to a login (clock-in, leave, payslips fail)
- [x] FLOW2-2 sales order can't be cancelled
- [x] FLOW2-3 purchase request stuck after PO cancel; RFQ can't be cancelled
- [x] FLOW2-4 rejected expense claim is a dead end: Edit and resubmit (a rejected cash advance is quick to file again; no change)
- [x] FLOW2-5 approved leave can't be cancelled: employee before it starts, HR any time (approved overtime stays: it may
      already be in a payroll run)
- [x] FLOW2-6, FLOW2-7, FLOW2-10 notification and approval links to pages the recipient can't open
- [x] FLOW2-8 itinerary entries and field visits drift
- [x] FLOW2-9 tasks and EOD rows for roles without `comms`
- [x] FLOW2-11 portal ticket has no reply
- [x] FLOW2-12 Day check ignores the `department_heads` rule

## Phase F: verify (done 2026-12-13)

- [x] API tests `tests/test_p25_security.py`, `tests/test_p25_flows.py`; affected suites rerun on a second backend
      (:8011). Failures seen are the known dev-DB ones from P24 (real AI providers saved, test geofences, seeded budgets,
      throwaway engineers), the same with and without these changes.
- [x] Browser pass (HR): Leave and overtime Cancel column, export buttons, employee Link to login dialog; no console errors
- Found while testing: the Day check read at most 500 users before keeping employees, so on a busy DB people fell off;
  it now starts from employee records (FLOW2-8 commit).
- Deploy note: the running :8001 backend needs a restart to pick these up (MFA setup now reads `qr_data_uri`).
