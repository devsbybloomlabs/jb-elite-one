# Go-live runbook (P10)

Go-live is on or about **Dec 21, 2026**, followed by the parallel run (SUP-05) until JB Elite confirms Full Transition
in writing (no later than Jun 21, 2027). This runbook lists every step to take the platform from the local build to
staging and production. Nothing in it has been run against a live host yet. Each step names the account or client
input it needs.

Related: [architecture](architecture.md), [security](security.md), [capacity report](capacity-report.md),
[AI data protection](ai-data-protection.md), [client blockers](CLIENT-BLOCKERS.md), [training plan](training-plan.md).

## 1. What ships where

| Part | Folder | Host | How |
|---|---|---|---|
| API | `backend/` | Emergent (staging, then production) | `emergent-update` skill; uvicorn `server:app` on :8001 |
| Staff app + customer portal | `frontend/` | Emergent | same deploy as the API |
| Public website | `website/` | Vercel preview (staging), then JB Elite's domain (WEB-04) | static export, root dir `website` |
| Mobile apps | `mobile/` | EAS → TestFlight / Play internal → stores | `eas build`, `eas submit` |
| Database | MongoDB | Emergent-managed MongoDB (or Atlas) | backups in section 5 |

The code repo has no git remote yet. Create the GitHub repo under Bloom DevLabs first (Emergent and Vercel both pull
from GitHub). Run the `deploy-check` skill before every deploy.

## 2. Environment settings per environment

The variable names are listed in `backend/.env.example`, `website/.env.example` and `mobile/.env.example`. Values live
only in the host's secret settings, never in git.

| Setting | Local dev | Staging | Production |
|---|---|---|---|
| `JWT_SECRET` | dev default | random, 48+ chars | random, 48+ chars, different from staging |
| `FIELD_ENCRYPTION_KEY` | dev key | own key | own key, kept in Bloom's password vault (needed to restore backups) |
| `DEMO_LOGIN` | `true` | `true` only for demos, then `false` | `false` |
| `MFA_ENFORCE` | `false` | `true` | `true` |
| `CORS_ORIGINS` | `*` | app and website staging origins | app and website production origins |
| `JOBS_ENABLED` | `true` | `true` | `true` |
| `AI_PROVIDER` / `ANTHROPIC_API_KEY` | `mock` | `claude` + Bloom key | `claude` + JB Elite's own key (AI-10) |
| `M365_MODE` + `GRAPH_*` | `mock` | `graph` on Bloom's dev tenant | `graph` on JB Elite's tenant after admin consent |
| `TEAMS_CLIENT_STATE` | unset (dev default, warned) | random, 32+ chars, required even in mock mode | random, 32+ chars |
| `BLOOM_MODE` | `mock` | `live` when the Bloom workspace exists | `live` |
| `BLOOM_WEBHOOK_SECRET` | unset (dev default, warned) | random, 32+ chars, required even in mock mode | the secret shared with Bloom |
| `PUSH_MODE` / `EXPO_ACCESS_TOKEN` | `mock` | `expo` | `expo` |
| `PORTAL_BASE_URL` | unset | staging app origin | production app origin |
| `TRANSCRIBE_PROVIDER` | `mock` | `mock` until a provider is chosen | chosen provider |
| `REACT_APP_BACKEND_URL` | `http://localhost:8001` | staging API origin | production API origin |
| `NEXT_PUBLIC_API_URL` / `_PORTAL_URL` / `_SITE_URL` | localhost | staging | production domain |
| `EXPO_PUBLIC_API_URL` (`mobile/eas.json`) | localhost | `preview` profile | `production` profile |

When `DEMO_LOGIN` is `false`, the API refuses to start with a weak or default `JWT_SECRET`, `TEAMS_CLIENT_STATE` or
`BLOOM_WEBHOOK_SECRET` (any mode), and the webhooks reject the public dev secrets (see security.md).

## 3. Staging deploy (Emergent + Vercel)

1. Create the GitHub repo, push `main`, and add the Emergent deploy key (`emergent-update` skill, "set up a new
   Emergent app from a GitHub repo").
2. Set the staging settings from section 2 in Emergent.
3. Deploy with the `emergent-update` skill. Check that `GET /api/health` returns `{"status":"ok","release": ...}` and
   that the release label matches `backend/version.py`.
4. Seed: the first start seeds synthetic demo data into an empty database. For a clean go-live database, import the
   client's exports instead (PLT-10, client input 2) using the importer templates in `templates/import/`.
5. Website: create a Vercel project with root dir `website`, set the `NEXT_PUBLIC_*` values, and deploy a preview.
   Add the preview origin to the API's `CORS_ORIGINS`.
6. Smoke test on staging: sign in with MFA, the CEO dashboard, an RFQ to quotation, a portal sign-in, a website
   inquiry reaching Marketing > Leads, and `/help`.
7. Run the E2E suite against staging (`E2E_API_URL`, `E2E_WEB_URL`, `E2E_SITE_URL`) with `DEMO_LOGIN=true` on
   staging only for the run.

## 4. Mobile builds (MOB-02, MOB-07)

Needs: an Expo account (Bloom), an Apple Developer Program team (Bloom), a Google Play Console account (Bloom), app
name and icon approved by JB Elite, and a privacy policy URL.

```bash
cd mobile
npx eas-cli@latest login
npx eas-cli@latest init                  # creates the EAS project; put its id in EAS_PROJECT_ID / app.config.ts
npx eas-cli@latest credentials           # iOS certs + push key (APNs), Android keystore + FCM v1 key
# set the real API origins in eas.json (preview = staging, production = production)
npx eas-cli@latest build --profile preview --platform all      # internal testers
npx eas-cli@latest submit --profile preview --platform ios     # TestFlight (needs ascAppId, appleTeamId in eas.json)
npx eas-cli@latest submit --profile preview --platform android # Play internal track (google-service-account.json, not in git)
```

Then run the device checklist in `mobile/README.md` on one iPhone and one Android phone. Push and background location
can only be verified on devices. Store listing text, privacy answers and the screenshot script are in `mobile/store/`.
App review time is outside the build schedule (Schedule B section 3).

## 5. Backups and restore (PLT-08)

- `backend/scripts/backup.sh`: gzip archive of the database, named by UTC timestamp, with old archives removed after
  the retention period. Schedule it daily (host cron or the managed MongoDB snapshot feature, whichever the host
  offers). Keep at least one copy off the host.
- `backend/scripts/restore.sh` + `backend/scripts/verify_restore.py`: restore an archive into a named database and
  compare document counts. The script refuses to overwrite the live database without `--force`.
- A restore needs the same `FIELD_ENCRYPTION_KEY`, otherwise encrypted fields (government ids, bank details, secrets)
  cannot be read. Store that key separately from the backups.
- Drill result: see `docs/security.md` (backups section). Repeat the drill on staging before go-live and monthly
  during the parallel run.

## 6. Go-live day (Dec 21)

1. Freeze: no feature merges from Dec 19. Only fixes go in, with the full API and E2E suites green.
2. Final production settings (section 2). Confirm `DEMO_LOGIN=false`, `MFA_ENFORCE=true` and real secrets.
3. Import the client data (PLT-10), then run the importer's validation report and get sign-off from the process
   champions.
4. Create the real users and roles (super admin > Users) and remove or deactivate demo users.
5. Turn on the integrations whose inputs have arrived (M365, Bloom, push, AI key). Leave the others on mock and say so
   in the release notes.
6. Take a backup right before opening access, and keep the archive.
7. Open access and hold a hypercare channel with JB Elite (Teams) for the first week.
8. Framing (P27, SEC3-16): the API sends `frame-ancestors 'none'`, but the web host that serves the app pages must send its
   own header or any site can frame the whole app. Set `Content-Security-Policy: frame-ancestors 'self'` on every page
   response. Once the Teams tab is rolled out, widen it to `frame-ancestors 'self' https://teams.microsoft.com
   https://*.office.com https://*.microsoft365.com` (add the Teams desktop hosts Microsoft lists for tabs).

## 7. Rollback

- App: redeploy the previous release through Emergent (each release is labelled in `/api/health`).
- Data: restore the pre-release archive into a new database, check it, then switch `DB_NAME`. Never restore over the
  live database without `--force` and a fresh backup.
- Website: promote the previous Vercel deployment.
- Mobile: with EAS Update, publish the previous update to the channel. For a native change, pull the release in the
  store consoles.

## 8. Parallel run (SUP-05, Dec 21 to Full Transition)

- The current systems remain the record. JB Elite One runs on the same transactions.
- Weekly reconciliation per department: invoices and receipts (finance statements against the current books), payroll
  (parallel run report in HR), stock on hand, open orders and quotations, and service tickets. Discrepancies are
  logged as tickets for Bloom with the record links.
- Monthly: backup restore drill, a security headers and dependency check, the capacity report re-run if usage grows,
  and the AI usage summary (AI-10) shared with JB Elite.
- Exit: JB Elite's written confirmation of Full Transition.

## 9. Still waiting on client inputs or accounts

These are tracked in `docs/CLIENT-BLOCKERS.md`, which holds the full list with what each one unblocks:

- M365 admin consent (COM-01, TMS-01, TMS-07, INT-01)
- messaging business accounts (COM-07, INT-02)
- current-system access and exports (PLT-10, INT-03)
- speech-to-text provider (SAL-08)
- BSP rate feed confirmation (PLT-05)
- website content and domain (WEB-03, WEB-04)
- the AI provider account in JB Elite's name (AI-10)
- store accounts and listing approval (MOB-02, MOB-07)
- the placeholder business rules (rulebook, input 3)
