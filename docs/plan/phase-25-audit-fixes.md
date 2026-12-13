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

## Phase B: security, high

- [ ] SEC-B2-1 hosted deploy with `APP_ENV` unset and `DEMO_LOGIN=true` runs with no guard and the public dev JWT secret:
      access tokens must name a live device session (`sid`), so a forged token is useless; startup warns loudly
- [ ] SEC-B2-2 an old `captured_at` skips "Confirm it's you": only outbox/sync replays (Idempotency-Key or batch) may skip it
- [ ] SEC-B2-3 `admin:edit` can reset a super admin's password/MFA or edit them; rule edits: super admin only for those targets

## Phase C: security, medium

- [ ] SEC-B2-4 `/api/files/{id}` ignores story visibility and task assignees
- [ ] SEC-B2-5 media token opens bulk exports for 30 min: exports need a path-bound token
- [ ] SEC-B2-6 Bloom embed check follows redirects (SSRF)
- [ ] SEC-B2-7 presence `ids=`, presence photo and Day check not company-scoped
- [ ] SEC-B2-8 AI-review `edited` payload can change recipient, tool, PO or shipment
- [ ] SEC-B2-9 portal access-request cap lets anyone block real requests
- [ ] SEC-B2-11 approvals export ignores the involved-parties rule

## Phase D: security, low

- [ ] SEC-B2-12 password change has no lockout; SEC-B2-13 `mfa_verify` skips the active check
- [ ] SEC-B2-14 idempotency store keeps portal tokens
- [ ] SEC-B2-15 web-push allowlist `*.googleapis.com`; SEC-B2-16 batch create types and company scope
- [ ] SEC-B2-18 `/docs` and `/openapi.json` public; SEC-B2-19 `X-Forwarded-For` trusted with no proxy setting
- [ ] SEC-B2-20 free-standing approvals of any doc type; SEC-B2-21 step-up token race; SEC-B2-22 engineers see every engineer's GPS
- SEC-B2-17 (website inquiry attach on email, mail-bomb): needs CAPTCHA, already a client blocker; see CLIENT-BLOCKERS

## Phase E: user flows

- [ ] FLOW2-1 employee record can't be linked to a login (clock-in, leave, payslips fail)
- [ ] FLOW2-2 sales order can't be cancelled
- [ ] FLOW2-3 purchase request stuck after PO cancel; RFQ can't be cancelled
- [ ] FLOW2-4 rejected expense claim / advance is a dead end
- [ ] FLOW2-5 approved leave/overtime can't be cancelled
- [ ] FLOW2-6, FLOW2-7, FLOW2-10 notification and approval links to pages the recipient can't open
- [ ] FLOW2-8 itinerary entries and field visits drift
- [ ] FLOW2-9 tasks and EOD rows for roles without `comms`
- [ ] FLOW2-11 portal ticket has no reply
- [ ] FLOW2-12 Day check ignores the `department_heads` rule

## Phase F: verify

- [ ] API tests for every change (`tests/test_p25_*.py`), affected suites, a browser pass on the touched pages, project facts
