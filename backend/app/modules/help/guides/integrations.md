---
title: Integrations and connection health
summary: Where to see whether Microsoft 365, Bloom, AI, push, maps, banks and the other connections are working - modes, which settings are present, Test now, history, uptime and alerts.
roles: super_admin
---
**Admin > Integrations** is the one page that tells you whether the app's outside connections work. Open it when something stops arriving (emails, Teams messages, leads, notifications) or before go-live.

Two words used on this page:
- A **connection** (integration) is anything the app talks to outside itself, such as Microsoft 365 or the map provider.
- **Mock** means the app uses a built-in stand-in instead of the real service. Nothing leaves the system. **Live** means the real service is used.

## What you see
- **The summary** at the top counts connections by state, for example "13 mock, 4 healthy, 1 failing".
- **One card per connection**, grouped by area. Each card shows its state, its mode, uptime over 24 hours and 7 days, average speed, a small chart of recent check times and when it was last checked.
- **The settings checklist** lists the settings the connection needs by name, with **set** or **unset** and the file to put them in (`backend/.env` or `frontend/.env`). The page never shows the values, only whether they are present.
- **Webhook cards** (Microsoft 365 Teams, Bloom) also show when the last event arrived and how many came in the last 24 hours.

## States
- **Healthy** (green): live and the last check passed.
- **Mock** (blue): the stand-in works. A green mock check proves our code works, not that the real service does.
- **Check failed** (amber): the last check failed once.
- **Failing** (red): several checks in a row failed. Super admins get a notification.
- **Not set up**: the connection is switched off or its settings are missing. It is not counted as a failure.

## Test now
Click **Test now** on a card. A message shows the result and how long it took. The check only reads; it never sends emails, creates records or changes data. Each manual test is written to the audit trail.

## History and setup
Click **History and setup** for the setup guide (what to set and where to get it) and the last checks with result, time, speed, mode and whether a person or the schedule ran it. History is kept for 30 days.

## Automatic checks and alerts
The app checks every connection by itself, about every 15 minutes. If a **live** connection fails twice in a row, every super admin gets one notification (and an email in live mode). When it passes again you get a second notification saying it is back. You change the interval and the number of failures in **Rules & approvals**, rule **Integration monitoring**. These values are placeholders until JB Elite says what it prefers.

## How to fix a failing connection
1. Click **History and setup** and read the error on the newest failed check.
2. Check the settings list: anything marked unset for a live connection needs a value.
3. Fix the value in the environment file, restart the app, then click **Test now** again.

## FAQ

### Why is everything green but the real service is not working?
Those cards are in mock mode. A mock check only proves the app's own code works. Switch the connection to live in the environment file to test the real service.

### Why does a card say Not set up?
The connection is switched off or its settings are unset. This is normal for services JB Elite has not connected yet, and it does not raise an alert.

### Can the page show my keys or passwords?
No. It only shows whether each setting is set, never its value.

## Who to ask
- Microsoft 365 permissions and consent: JB Elite's Microsoft 365 administrator.
- Bloom connections and webhook secrets: Bloom DevLabs support.
- Anything else on this page: your super admin or Bloom DevLabs support.
