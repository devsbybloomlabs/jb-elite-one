# P20: offline first for the field day (2026-12-09)

Ask (Angelo): clocking out, posting and any field activity apply on screen at once when offline, queue, and send later carrying the time they were done, not the time they reached the server.

Decisions (2026-12-09):
- **Scope, the field-day set:** clock in/out, posts and reports (photos included), comments, reactions, ticking off tasks and itinerary items, visit check-in and check-out, service work order check-in and after-work report (photos included), expense claim with receipt photo. Not approvals or money movement (they need live server state).
- **Shown time:** the time it happened, plus a small "Sent offline, delivered 11:40 AM" note. Feeds and lists sort by when it happened.
- **Age limit:** one rule `offline_sync` (PLACEHOLDER) `{max_age_hours: 72, max_future_skew_min: 10}`. Up to 72 h keeps its time automatically. Older still goes through with its time, is flagged `offline_late`, and goes to a reviewer (attendance: HR; everything else: the record's module approvers via the AI review / Sign-off style queue that already exists, whichever is simplest), never rejected. A time ahead of the server by more than the skew is clamped to the receive time and flagged `clock_skew`.
- **Conflicts:** applied in the order they happened. A write that no longer fits (clock-out after HR closed the day, task already done by someone else, visit already checked out) is kept as a flagged record for HR or the owner, and the sender's outbox shows why. Nothing is silently lost.

## Contract (backend, web and mobile all follow this)

Request (every field-day write, JSON or multipart):
- Header `Idempotency-Key: <client_uuid>` (already honoured by `core/idempotency.py`).
- Field `captured_at`: ISO 8601 with offset, the device time the person did it. Optional: absent means "now".

Server (one helper, `backend/app/core/offline.py`):
- `when(captured_at, kind) -> Occurred{at, received_at, offline: bool, age_s, flags: [..]}`: `offline` is true when the age is over 120 s. Applies the `offline_sync` rule as above. Never raises for age; only bad input raises 422.
- Records store the business time in their normal time field (`at` / `created_at` / `checked_in_at` / `time_in` / `time_out` / `done_at` ...) = `Occurred.at`, plus `received_at` and `offline: {captured_at, received_at, age_s, flags}` when offline. Feed posts set `at` (sort key) to the occurred time.
- `offline_late` or a conflict: the write still lands, with `offline.flags` and a review item (`offline_review` kind) linking the record; HR for attendance, the module's approvers otherwise. Conflict response is 200 with `{"conflict": "<plain reason>", ...}` so the client shows it in the outbox, not a 4xx that drops it.
- `/api/sync/batch` items already carry `captured_at`; extend its kinds to the JSON members of the set: `reaction`, `task_done`, `visit_check_in`, `visit_check_out`, `wo_check_in`. Files keep their own endpoints.

Client display:
- A record with `offline` shows "Sent offline, delivered <time>" under its time.
- Pending items (still in the outbox) show in place at once with a "Waiting to send" chip; failed or conflicted ones show the reason and Retry / Remove.

## Status (2026-12-10)

Built and tested end to end on the web: see [the test write-up](../qa/p20-offline-test-2026-12-10.md). Two PRs: `p20-offline-backend` (merge first) and `p20-offline-web`.

- [x] Contract: `captured_at`, `core/offline.py` `when()`, rule `offline_sync`, `offline_review` queue item
- [x] Clock in and out, posts and reports, comments, reactions, tasks and itinerary items, visit check-in and check-out, work order check-in and after-work report, expense claim with receipt photo
- [x] `/api/sync/batch` kinds `reaction`, `task_done`, `visit_check_in`, `visit_check_out`, `wo_check_in`
- [x] Web: shown at once with "Waiting to send", "Sent offline, delivered" once it arrives, outbox sheet, refusals in plain words
- [ ] Mobile (Expo) outbox follows the same contract (next mobile release)

Change from the contract above, for pay safety: attendance does not "still land" in two cases. An offline clock-in earlier than the recorded one never replaces it, and a clock-in or clock-out for an earlier day is never written. Both are kept as a conflict for HR, who adds the time by hand if it is right. A clock-in that is only on time because of its offline time is written but flagged `offline_on_time` for HR.
