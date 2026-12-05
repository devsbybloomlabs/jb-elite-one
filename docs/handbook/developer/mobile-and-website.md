# Mobile and website

The two apps that sit beside the Emergent-deployed backend and frontend: the Expo field app in `mobile/` and the static Next.js site in `website/`.

Emergent ignores both folders. Source notes: `mobile/README.md`, `website/README.md`, `docs/runbook.md` sections 3 and 4.

## Mobile app (P9)

Expo SDK 58, expo-router (tabs from `expo-router/js-tabs`), TypeScript, React Native 0.88. Bundle id `com.bloomdevlabs.jbelite`, scheme `jbelite`. App name, ids and store listing are PLACEHOLDER until JB Elite confirms them (`mobile/app.config.ts`).

| Path | Holds |
|---|---|
| `src/app/(tabs)/` | Today, Visits, Jobs, Approvals, Expenses, Alerts; tabs show by permission (`can("field")`, `can("service")`, `can("expenses")`) |
| `src/app/settings.tsx`, `sync.tsx`, `login.tsx` | Settings (consent, alerts, work hours), pending sync, sign-in |
| `src/features/` | `field`, `jobs`, `expenses`, `approvals`, `location`, `push`, `boot.tsx` |
| `src/lib/` | `api.ts`, `auth.tsx`, `outbox.ts`, `sync.ts`, `cache.ts`, `storage.ts`, `secure.ts`, `rbac.ts`, `links.ts`, `config.ts` |
| `__tests__/` | Jest unit tests (outbox, cache, rbac, push, location, jobs, expenses, visits) |
| `store/` | Store listing and privacy text |

### Offline outbox (MOB-05)

Every write goes through `submit()` in `lib/outbox.ts`: stored first (SQLite key-value via `expo-sqlite`), sent in order when online, each item carrying a client UUID as the `Idempotency-Key`. The API middleware (`core/idempotency.py`) stores the first 2xx answer per user and key for 7 days, so a lost response never double-applies.

- Outcomes: `sent`, `waiting` (offline, expired session or 5xx, retried with backoff), `parked` (4xx, 8 failures, or the photo is gone; stays on the Sync screen).
- A step can depend on an earlier one (`after`, with `{id}` in its path), so an offline "create claim" then "submit" works.
- A 401 pauses sending and loses nothing; the same user signs in again to resume. A different user must discard unsent items first.

> **Never** remove the Idempotency-Key header from app writes or the middleware from the API.

### Push and location

- Push: after sign-in the app explains and asks permission, registers its Expo token at `/api/devices`, and removes it on sign-out. Taps route through `lib/links.ts`. Needs `EAS_PROJECT_ID` (`extra.eas.projectId`) or Settings reports "Push not set up on this build". Server side: [integrations.md](integrations.md).
- Location (MOB-06): consent text and version come from `GET /api/location/consent`. Points are sent only after consent, while clocked in, in batches to `/api/location/pings`. The background task is defined in `index.ts` before `expo-router/entry`. The session token is stored readable after first unlock (`secure.ts`) so the task can send while locked.
- Expo 58 APIs differ from older SDKs (`expo-file-system` File and Directory classes); read the versioned docs.

### Run, build, test

```bash
cd mobile && npx expo start
npx jest && npx tsc --noEmit && npx expo-doctor
# web test build used by E2E
EXPO_PUBLIC_API_URL=http://localhost:8011 npx expo export -p web --output-dir dist-service
npx -y serve dist-service -l 3015 -s
```

- `EXPO_PUBLIC_API_URL` defaults to `http://localhost:8011` (`lib/config.ts`). Builds: `eas build --profile development|preview|production`; each profile in `eas.json` sets its API origin and the `preview` and `production` profiles set update channels.
- The web build disables async routes so offline tests never need a lazy chunk. It is a test harness only.
- Push and background location cannot be verified on web. Use a development build (not Expo Go) and the device checklist in `mobile/README.md`.
- Store submission needs Bloom's Expo, Apple and Google accounts; `eas.json` holds placeholders for `ascAppId` and `appleTeamId`, and `google-service-account.json` stays out of git.

## Website (P8b)

Next.js 14 static export (`output: "export"` in `next.config.mjs`), React 18, Tailwind. Pages in `website/app/`: Home, About, Products (test handlers, equipment, spare parts), Services, Contact, plus `sitemap.ts` and `robots.ts`. Copy lives in `website/content/*.ts` and is PLACEHOLDER until JB Elite sends content (WEB-03).

| Command | Result |
|---|---|
| `yarn dev` | dev server on :3012 |
| `yarn build` | static site in `website/out/` |
| `yarn serve` | serve `out/` on :3012 |
| `yarn typecheck`, `yarn lint` | checks |

- Env (public, no secrets): `NEXT_PUBLIC_API_URL`, `NEXT_PUBLIC_PORTAL_URL`, `NEXT_PUBLIC_SITE_URL`. They are baked in at build time.
- The contact and RFQ form (`components/InquiryForm.tsx`, `lib/inquiry.ts`) posts to `POST /api/public/inquiry`. The endpoint answers every accepted body with 202, drops honeypot hits and anything over the `website_inquiry` caps (10 per IP and 5 per email per hour), and passes the inquiry to marketing with source `website`.
- A known customer (exact contact email) gets an activity and, without an open deal, a lead-stage opportunity. A domain or phone match waits in Marketing > Leads as a "possible match" for staff to attach.
- Staging is a Vercel preview with root dir `website`; add its origin to `CORS_ORIGINS`. The client domain comes with WEB-04.

> **Warning** The IP cap keys on the right-most `X-Forwarded-For` entry (added by the nearest proxy). Tests send a unique one, otherwise repeated local runs are silently dropped.
