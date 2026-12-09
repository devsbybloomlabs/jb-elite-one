---
title: Integrations, keys and connection health
summary: Where to paste the keys for Microsoft 365, Bloom, AI providers, push, maps and the other connections, press Save and Test, and watch whether each one is healthy, with history and alerts.
roles: super_admin
primary: super_admin
---
**Control Room > Integrations** is where you connect JB Elite One to the outside services it uses, and the one page that tells you whether they work. Open it to paste a key, when something stops arriving (emails, Teams messages, leads, notifications), or before go-live.

Two words used on this page:
- A **connection** (integration) is anything the app talks to outside itself, such as Microsoft 365, an AI provider or the map provider.
- **Mock** means the app uses a built-in stand-in instead of the real service. Nothing leaves the system. **Live** means the real service is used.

## What you see
- **The summary** at the top counts connections by state, for example "13 mock, 4 healthy, 1 failing". Use **Search integrations** and the area pills to find one card.
- **One card per connection**, grouped by area (AI, Microsoft, Messaging, Money, Logistics, Maps, Data, Monitoring, Core). Each card shows its state, its mode, **Uptime 24h**, **Uptime 7d**, **Avg latency**, a small chart of recent check times and **Last check**.
- **Webhook cards** (Microsoft 365 Teams, Bloom) also show when the last event arrived and how many came in the last 24 hours.

## How to connect a service
1. Open the card, then **How to set it up**. It lists the steps and links to the provider's own instructions.
2. Paste each value into its field. Keys and secrets are shown masked after saving (only the first and last few characters), and are stored encrypted. The page never shows a full secret again.
3. Press **Save**. You see "Saved. Press Test to check it." The new value takes effect within a few seconds, with no restart.
4. Press **Test** to check the connection. A message shows the result and how long it took. The check only reads; it never sends emails, creates records or changes data. Each manual test is written to the audit trail.
5. To remove a saved value, press **Clear saved value**. The app then falls back to the value in the server's environment file, if there is one.

A value saved here wins over the same setting in the environment file. Settings marked as read only are set on the server and are shown only as set or unset.

## Which connections are there
- **AI**: Anthropic, OpenAI, OpenCode and OpenRouter, plus the **AI mode** setting. Mock uses built-in matching only; **claude** uses Anthropic; **auto** sends each kind of task to the first provider in the **AI provider routing** rule that has a key, and falls back to the next one if it fails.
- **Microsoft 365** mail and Teams, **Bloom** Connect and Engage, **email** sending, **Expo push** and **Web push** (phones and installed apps), maps (tiles and **place names from coordinates**), banks, couriers, payroll tools, the market feed, machine exports, FX rates and the speech-to-text provider.

Two notes:
- **Web push**: the card has a **Generate keys** button that makes the key pair for you. Do it once; people subscribe when they install the app and allow notifications. Generating new keys later stops existing subscriptions from working.
- **Place names**: the free OpenStreetMap lookup is for testing and demos only. Pick **google** or **mapbox** before go-live. The coordinates of clock-ins leave the system for the provider you choose, and the card says so.

## States
- **Healthy** (green): live and the last check passed.
- **Mock** (blue): the stand-in works. A green mock check proves our code works, not that the real service does.
- **Check failed** (amber): the last check failed once.
- **Failing** (red): several checks in a row failed. Super admins get a notification.
- **Not set up**: the connection is switched off or its settings are missing. It is not counted as a failure.

## Monitoring, history and alerts
Open **Monitoring** on a card for its latest checks with result, time, speed, mode and whether a person or the schedule ran it. History is kept for 30 days. Use **Refresh** to reload.

The app checks every connection by itself, about every 15 minutes. If a **live** connection fails twice in a row, every super admin gets one notification (and an email in live mode). When it passes again you get a second notification saying it is back. You change the interval and the number of failures in **Rules & approvals**, rule **Integration monitoring**. These values are placeholders until JB Elite says what it prefers.

## How to fix a failing connection
1. Open **Monitoring** and read the error on the newest failed check.
2. Check the fields on the card: anything empty for a live connection needs a value.
3. Fix the value, press **Save**, then press **Test** again.

## FAQ

### Why is everything green but the real service is not working?
Those cards are in mock mode. A mock check only proves the app's own code works. Switch the connection to live and enter its keys to test the real service.

### Why does a card say Not set up?
The connection is switched off or its settings are empty. This is normal for services JB Elite has not connected yet, and it does not raise an alert.

### Can the page show my keys or passwords?
No. Saved secrets come back masked, never in full. If you lose a key, paste a new one.

### I saved a key but nothing changed.
Press **Test**. If the test passes but the app still behaves as before, check the mode field on the card (for example the AI mode is still mock).

## Who to ask
- Microsoft 365 permissions and consent: JB Elite's Microsoft 365 administrator.
- Bloom connections and webhook secrets: Bloom DevLabs support.
- Anything else on this page: Bloom DevLabs support.
