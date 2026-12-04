# Store listing (MOB-02) — PLACEHOLDER until JB Elite approves the wording

Published under Bloom DevLabs' Apple and Google developer accounts (Schedule A 7.3); the listings can be transferred to
JB Elite's own accounts on request. The app is for JB Elite staff only: there is no public sign-up, so both stores
need a demo account for review (see "Review notes").

| Field | Value |
|---|---|
| App name | JB Elite One |
| Subtitle (iOS, 30 chars) | Field work for JB Elite staff |
| Short description (Play, 80 chars) | Visits, service jobs, approvals and expenses for JB Elite field staff. |
| Category | Business |
| Bundle id / package | `com.bloomdevlabs.jbelite` (PLACEHOLDER) |
| Support URL | PLACEHOLDER (JB Elite website contact page) |
| Privacy policy URL | PLACEHOLDER (must be live before submission) |
| Age rating | 4+ / Everyone (no user-generated public content) |
| Price | Free, no in-app purchases |

## Full description

JB Elite One is the field app for JB Elite's sales and service teams.

- Customer visits: check in on site with GPS and a photo, write notes, record the meeting when the customer agrees,
  and check out.
- Service jobs: see the work orders assigned to you, go en route, check in, and file the after-work report with parts
  used, photos and the customer's sign-off.
- Approvals on the go: approve or reject requests waiting for you.
- Expenses: photograph a receipt, let the app read it, and submit the claim.
- Works without signal: everything you do offline is saved on the phone and sent when you are back online.
- Alerts for approvals, new assignments, delays and visit reminders.
- Location sharing during work hours, only after you agree, so dispatch can see where field staff are.

Sign-in requires a JB Elite account.

## Review notes (both stores)

- Demo account: create a dedicated reviewer user (sales rep + service engineer roles) on the production or a review
  environment before submitting; put the email/password in App Store Connect "Sign-in required" and Play "App access".
  Never reuse a real employee account.
- Background location: used only for JB Elite staff during their working hours, after an in-app consent screen;
  explain this in the App Store review notes and the Play "Location permissions" declaration (needs a short video of
  the consent screen and the feature in use).

## Screenshots

Generate from the web build at phone sizes with `node store/screenshots.mjs` (needs the API and web build running, see
README). Replace with device captures before the final submission if the store requires native chrome.
