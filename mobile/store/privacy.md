# Privacy declarations (MOB-02): App Store "App Privacy" and Google Play "Data safety"

PLACEHOLDER answers based on what the app does today (`src/features/*`, backend `/api/location`, `/api/devices`).
JB Elite must confirm retention and who sees what (docs/CLIENT-BLOCKERS.md) before submission.

| Data | Collected | Purpose | Linked to user | Shared with third parties | Optional |
|---|---|---|---|---|---|
| Precise location | Yes: at check-in, and in the background during work hours after consent | App functionality (visit/job check-in, dispatch map) | Yes | No | Background sharing is optional (consent) |
| Photos | Yes: check-in, job and receipt photos the user takes | App functionality | Yes | No | Yes |
| Audio | Yes: visit recordings, only when started by the user with the customer's consent | App functionality (transcript and minutes) | Yes | Processed by the speech-to-text provider (PLACEHOLDER, not chosen) | Yes |
| Name, email | Yes (account) | Account management | Yes | No | No |
| Device ID (push token) | Yes | Notifications | Yes | Expo push service relays to Apple/Google | Yes |
| Other user content (notes, reports, expense data) | Yes | App functionality | Yes | AI provider processes some text for summaries/OCR under no-training terms (docs/ai-data-protection.md) | No |

- Tracking (ATT): none. No ads, no analytics SDKs.
- Encryption: HTTPS only (TLS); export compliance: standard encryption exemption (`ITSAppUsesNonExemptEncryption = false`).
- Deletion: staff accounts are deactivated by JB Elite admins; location points expire after the `location_tracking`
  retention (default 30 days).
- Play "Data safety": data encrypted in transit: yes; users can request deletion: through JB Elite HR/admin.
