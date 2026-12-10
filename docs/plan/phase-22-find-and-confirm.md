# P22 Find in feed and "Confirm it's you" to clock (2026-12-10)

Two client requests:

1. "An intelligent feed filtering button where if the user types 'find me anything about /[client] from %[date range]' or something similar, the feed can populate the right fields. So far this is for the Home Base page."
2. "Clocking in and out needs to require a passkey or password to complete."

Branch `p22-feed-find-clock-reauth`. No new Annex B-1 IDs (HR-02 and the P11 Home feed in a safer, easier form).

## Decisions (asked 2026-12-10)

| Question | Answer |
|---|---|
| A clock sent offline, when the passkey or password can't be checked | Save it with its time, mark it `not_verified`, send it to HR review (recommended option) |
| The phone app and JB AI | Web first. JB AI can't clock anyone (it points to the clock button). Expo app sessions are exempt for now; the app gets Face ID or fingerprint later (follow-up below) |

## A. Find in feed (Home Base)

- [x] **Find** button beside the feed filters on desktop and phone Home (`components/feed/FeedFinder.jsx`; `FindToggle` reads **Filtered** while a filter is on).
- [x] One line takes a sentence; markers are optional: `/` customer, `@` person, `#` tag, `%` dates. Plain words work too ("visits by Paolo this month", "pump repair 2026-12-01..2026-12-05").
- [x] `POST /api/activity/feed/interpret` (`activity/interpret.py`) turns it into the form's fields: customer, person, tag, from, to, words and post types, plus a summary line and anything it could not match. Rules first (dates reuse `ai/agent/plain.parse_period`, plus "X to Y" ranges and ISO ranges); the AI task `feed_filter` (category extract) runs only when the words left over need it and a real provider is set. Names are only matched against posts the person can see (`svc.visible_filter`), so a search can't reveal a customer name.
- [x] Unmarked words only match a name they start ("pump" doesn't pick "Zephyr Pumps"); after a marker any word of the name matches. An unknown `/name` or `@name` is reported, never searched as words; date words after it still count.
- [x] Every field stays editable: pickers over `GET /api/activity/feed/lookup?field=customer|person|tag`, dates, words, post types from `GET /api/activity/feed/kinds`.
- [x] Feed API gains `date_from`/`date_to` (calendar days in the company time zone, both included), `q` (every word must appear in the title, body, customer, tag, person or report answers; up to 6 words) and a comma list in `kind`. `customer` also matches posts tagged with that company.

## B. Confirm it's you before clocking

- [x] Rule `clock_reauth` (PLACEHOLDER): `enabled` true, `methods` passkey and password, `token_minutes` 5, `app_sessions_exempt` true.
- [x] Step-up (`core/stepup.py`): after a passkey or the password is checked the browser gets a short-lived, single-use token for one person and one purpose (`clock` or `passkey`), sent as `X-Step-Up` (or the `step_up` form field from the offline outbox) and spent only when the clock went through. Refusals are 403 (never 401, which signs the web app out); a missing check is 428 `reauth_required`.
- [x] Routes in `modules/auth/passkeys.py`: `POST /auth/step-up` (password; wrong tries count toward the sign-in lockout), `POST /auth/step-up/passkey/options` and `/auth/step-up/passkey`, `GET/POST/DELETE /auth/passkeys`, `POST /auth/passkeys/options` (needs a password step-up first, so a borrowed unlocked device can't add its own passkey). WebAuthn via py_webauthn 2.8 and `@simplewebauthn/browser` 13; user verification required; collections `passkeys`, `webauthn_challenges` (TTL), `stepup_used` (TTL).
- [x] Passkeys belong to the address they were made on: the relying party id is the host name of the request's Origin, which must be listed in `WEBAUTHN_ORIGINS` (else `CORS_ORIGINS`); https except localhost; no bare IP addresses.
- [x] `POST /hr/me/clock` records `clock_in_verified` / `clock_out_verified`: `passkey`, `password`, `app_session` or `not_verified`. A clock captured 30 s or more before it arrived (from the outbox) with no valid check is kept, flagged `not_verified` and sent to the HR review queue with a note; a live tap without a check gets 428.
- [x] Web: one sheet for every clock (`lib/stepup.jsx` `StepUpHost`, mounted in AppShell; `confirmItsYou()`), opened by `lib/clock.jsx` before the clock dialog. Offers **Use passkey** when the person has one, else the password; offline it explains and offers **Go on without checking**. Cancel leaves the clock as it was.
- [x] Settings > Sign-in and security > **Passkeys**: add (password first, then the device's own prompt), list with last used, remove (hold to confirm).
- [x] JB AI: `/hr/me/clock` is in the agent's `DENY` list; asking it to clock in answers with where the button is.
- [x] Guides: `home-feed.md` (how to find posts, why the app asks, passkeys, FAQ) and `hr-payroll.md` (HR's "not verified").

## Tests

- API: `tests/test_p22_feed_find.py` (filters, interpreter, unknown names, lookups scoped to visible posts) and `tests/test_p22_clock_reauth.py` (428, wrong password, single use, other person, wrong purpose, queued clock flagged and sent to HR, outbox token honoured, Expo session exempt, passkey register and sign with a software authenticator, bad signature, remove). Every older clock test now confirms first through `conftest.reauth(headers)`.
- E2E: `e2e/tests/p22-find-reauth.spec.js` (sentence fills the fields and narrows the feed; unknown name reported; wrong password refused without signing out, cancel, password in and out; passkey added in Settings and used to clock in, on Chrome's virtual authenticator). Older clock specs use `confirmItsYou(page, password)` from `e2e/support/helpers.js` (`null` takes the offline way out).

## Things to know

- E2E demo logins have no password in the tests: specs that clock through the UI create a fresh user and use its temporary password, or go offline.
- A passkey made on `localhost:3011` doesn't work on `127.0.0.1:3011` or the staging address; people add one per device and address.
- The Expo web build (mobile e2e) is not exempt; only sessions signed in from the native app (its user agent) are.
- `sw.js` cache `jb-shell-v9`.

## Follow-ups

- Phone app: Face ID / fingerprint before clocking (expo-local-authentication), then drop `app_sessions_exempt`.
- Staging: set `WEBAUTHN_ORIGINS` to the app's https address before anyone adds a passkey there.
- HR may want a "not verified" filter on the attendance board (today they arrive in the review queue).
