# P20 offline first: end-to-end test, 2026-12-10

Branches: `p20-offline-backend` and `p20-offline-web`, both rebased on `main` (fdac251) and merged into `p20-offline-integration` for the test. Local run: backend on :8011, web on :3011, database `jb_elite_dev_p20`, AI mock, `DEMO_LOGIN=true`, Chrome for Testing (Google Chrome is not installed on this Mac; `playwright.config.js` now falls back to it).

## How the offline gap is made

The server counts a write as offline when it arrives more than 120 s after it was done (`core/offline.py`, `OFFLINE_AFTER_S`). Each e2e test installs Playwright's clock, winds the browser clock back five minutes, cuts the network, does the action, then puts the clock back and reconnects. That is exactly "done five minutes ago, sent now", without waiting.

## What was tested

| Item | Feature | Checked | Result |
|---|---|---|---|
| Feed post (desktop) | MOB-05 | shows at once as "Waiting to send", one card after delivery, `post.at` and `offline` stamp keep the offline time, card reads "Sent offline, delivered h:mm" | pass |
| Phone post | MOB-05 | same on a phone, with location from the phone's last GPS fix | pass |
| Comment on a post | MOB-05 | queued under its post, delivered with its own time and note | pass |
| Task ticked done from Home | MOB-05 | ticks at once, `done_at` keeps the offline time | pass |
| Visit check-in and check-out | SAL-07 | both keep their times; Visit card shows "Check-in sent offline" and "Check-out sent offline", each "Delivered h:mm" | pass |
| Visit page while offline | SAL-07 | the page keeps the visit and shows the waiting check-in and Check out | pass |
| Clock-out from Home | HR-03 | clock flips to "Done for today" at once, `time_out` keeps the offline time, My work > Attendance shows the note on the Out time | pass |
| Work order check-in and after-work report | SVC-05, SVC-06 | check-in, repair start, report and repair end keep their times; the job and report both say when they were delivered | pass |
| Work order page while offline | SVC-05 | the page keeps the job and the report form can be reached offline | pass |
| Expense claim with receipt photo, saved as draft | EXP-01 | receipt uploads first, then the claim with its own time | pass |
| Expense claim submitted offline | EXP-01 | receipt, claim, then submit, in that order; arrives submitted | pass |
| Post settings on the phone composer | MOB-05 | opens above the composer, so location can be switched off | pass |

Spec: `e2e/tests/p20-offline.spec.js`, 12 tests, passed three runs in a row (36 of 36) on desktop and phone.

API: `tests/test_offline.py` (17 tests, including 4 security tests) plus the full suite: 738 passed, 0 failed.

Existing specs around the changed screens: see "Regression run" below.

## What failed, and the fixes

### Security (backend)

Found by a security review of the P20 changes. Both let an employee change their own pay by sending a clock time "from offline".

1. **An offline clock-in could replace an earlier recorded clock-in, or fill a past day.** Sending a clock-in with an earlier `captured_at` overwrote `time_in`, which wiped lateness; a clock-in for yesterday turned an absent day into a present one. Fixed in `hr/me.py`: an earlier clock-in never overwrites the recorded one, and a clock-in or clock-out for a past day is never written. Both are kept as a conflict for HR with the reason in plain words, and the employee's outbox says HR will check it. The `/api/sync/batch` route follows the same rules.
2. **An offline clock-in could dodge lateness.** A clock-in that reached the server late, carrying a `captured_at` just inside the start time, was recorded as on time. Fixed: the time is still kept (the device may be right), but the day is flagged `offline_on_time` and goes to HR's review queue, with "Done at" and "Reached the server" side by side in Manila time.

Checked and clean: the batch route applies the same module access and ownership checks as the single routes (someone else's task, visit or work order is refused; a kind needs its module).

### Web

| # | Bug | Fix |
|---|---|---|
| 1 | After an offline check-in, the visit and work order pages turned into "Can't reach the server" (a failed reload dropped the loaded record), so the report form could not be reached offline | `useApi` keeps the last data, marked stale, when a reload fails on the network |
| 2 | Visit, work order and attendance never showed "Sent offline" (pages read `offline`; the API returns `checkin_offline`, `checkout_offline`, `clock_in_offline`, `clock_out_offline`). Attendance only ever noted the In time | pages read the right fields; In and Out each get their note |
| 3 | A claim submitted offline could send its submit before the claim existed, so it was refused and stayed a draft (same `captured_at`, random order) | the outbox keeps the order things were made in, and a child waits until its parent is delivered |
| 4 | Post settings on the phone composer opened behind the composer | popover sits above it |
| 5 | The "Receipt saved on this device" toast covered Save draft on a laptop | toast removed; the receipt shows as queued in the form |

### UX and UI review

A walk-through at 1440 px and 375 px in light and dark mode found 21 items. Fixed:
- One wording everywhere: "Waiting to send", "Sent offline, delivered 2:15 AM", refusals in plain words, never an error code.
- The outbox chip and sheet stack on phones and no longer overflow; a conflict has "Got it" instead of Retry.
- Waiting posts look like the card they become (same layout, label and snippet); an empty tag row is no longer drawn.
- Claims waiting in My claims show the same note as delivered ones.
- HR's attendance board flags held or skewed clock times (amber flag, red "Held clock-in 1:09 AM"), with a link to the offline checks.
- Offline checks in the review queue read as a person's check, not an AI proposal: "What needs a look", "Details", "Why it is here", "Record", no confidence score, local times, a link to the record. The queue opens filtered from HR's link, with "Show the whole queue".
- Clock times in messages read "1:09 AM" (with the date when it is not today).
- Morning brief list keys no longer collide.

Open, outside P20 (carried to P21):
- The review queue still shows the raw kind "expense_claim" in one row.
- Home's "Done for today" card truncates the times on narrow phones.
- HR attendance cards truncate long place names.
- The flagged banner on a work order has an amber outline, which breaks the no-outline rule in dark mode.

## Regression run

The existing specs for the screens P20 touches (home, hr, field, service, expenses, ai, p13, p14-clock-maps, staff-wording, a11y, p20-offline), desktop and phone: 194 passed, 6 failed. Each failure was rerun against `main`'s web build on the same backend to tell P20 regressions from older problems.

| Test | Cause | Action |
|---|---|---|
| home MOB-05 offline post | P20: the spec expected the old outbox wording "1 item is waiting"; the bar now says "1 waiting to send" | spec updated, passes |
| service SVC-03 dispatch | the spec's text match also hit the "Assigned to" toast. Flaky on `main` (1 of 3 failed); P20's reload lands sooner, so it failed every time | spec matches the ticket's own line; 3 of 3 pass on both builds |
| home SAL-03 drag a deal between stages | fails on `main` too: the mouse drag does not move the card | open, not P20 |
| hr HR-08 clock and payslip on a phone | fails on `main` too: the phone shows payslips as cards with Open, the spec looks for a `2026-11` table cell | open, not P20 (spec is out of date) |
| expenses EXP-03 petty cash custodian, hr HR-03 seeded payroll run | test data: both look for the employee "Dana Ramos", who only exists in a database built by `scripts.demo_reset`; this test database was seeded by a normal start | not a code problem; run them on a `demo_reset` database |

## Not tested here

- The Expo mobile app (P20 changes the contract it follows, but its outbox is a separate change).
- A real phone over the LAN; the browser's offline mode and clock stand in for it.
- Days longer than the 72-hour `offline_sync` limit end to end (covered by the API test `test_p20_old_write_is_kept_but_flagged_late_and_queued_for_review`).
