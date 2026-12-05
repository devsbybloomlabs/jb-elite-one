# Environment variables

Every environment variable name JB Elite One reads, grouped by area, with who reads it and whether it is required. Names only: never put values in this repo or in docs.

Backend vars go in `backend/.env` (template `backend/.env.example`, loaded by `app/core/config.py`). Frontend `REACT_APP_*` vars are baked in at build time from `frontend/.env` (no template file exists). Website `NEXT_PUBLIC_*` vars come from `website/.env.local` (template `website/.env.example`). Mobile uses `mobile/.env.example`. Cross-checked against `os.environ` and `env(` calls in `backend/app` and `process.env` use in the apps on 2026-12-05. "Secret" means treat the value as sensitive.

Required column: "yes" means the app fails without it, "staging" means required outside demo mode, "no" means optional with a code default.

## Core and database

| Name | Used by | Purpose | Required |
|---|---|---|---|
| `MONGO_URL` | backend, backup scripts | MongoDB connection string (secret) | yes |
| `DB_NAME` | backend, backup scripts | Database name | yes |
| `CORS_ORIGINS` | backend | Comma list of allowed browser origins; code default allows all | staging (never `*`) |
| `TIMEZONE` | backend jobs, dates | Company time zone | no |
| `JOBS_ENABLED` | backend | Turn the scheduler on or off | no |
| `FX_SOURCE` | backend | `mock` or `bsp` (bsp is not implemented) | no |

## Auth and security

| Name | Used by | Purpose | Required |
|---|---|---|---|
| `JWT_SECRET` | backend | Signs tokens (secret, 32+ chars outside demo mode) | staging |
| `FIELD_ENCRYPTION_KEY` | backend | Fernet key for MFA secrets, HR ids and bank details (secret); derived from `JWT_SECRET` if unset | staging |
| `MFA_ISSUER` | backend | Name shown in authenticator apps | no |
| `MFA_ENFORCE` | backend | Roles marked "Require MFA" must enrol | staging (true) |
| `ACCESS_TOKEN_HOURS` | backend | Staff token lifetime | no |
| `SEED_ADMIN_PASSWORD` | backend seed, tests | Password for seeded demo users (secret) | no (dev only) |
| `DEMO_LOGIN` | backend | One-click demo sign-in; relaxes the startup guard | no (false on go-live) |

## AI

| Name | Used by | Purpose | Required |
|---|---|---|---|
| `AI_PROVIDER` | backend | `mock` or `claude` | no |
| `ANTHROPIC_API_KEY` | backend | Claude credential (secret) | for `claude` |
| `ANTHROPIC_AUTH_TOKEN`, `ANTHROPIC_PROFILE` | backend | Alternative credentials accepted by `has_credentials()`; not in `.env.example` | no |
| `AI_MODEL`, `AI_MODEL_FAST` | backend | Main and fast model ids | no |
| `AI_FALLBACKS` | backend | Server-side model fallback; `off` disables | no |
| `TRANSCRIBE_PROVIDER` | backend | Visit audio transcription, `mock` until chosen | no |

## Microsoft 365 and Teams

| Name | Used by | Purpose | Required |
|---|---|---|---|
| `M365_MODE` | backend | `mock` or `graph` | no |
| `GRAPH_TENANT_ID`, `GRAPH_CLIENT_ID`, `GRAPH_CLIENT_SECRET` | backend | App-only Graph credentials (secret) | for `graph` |
| `GRAPH_MAILBOX` | backend | Shared mailbox the inbox reads | for `graph` |
| `GRAPH_SUPPORT_USER` | backend | User the Teams agent acts as | for `graph` |
| `TEAMS_CLIENT_STATE` | backend | Shared secret on the Teams webhook (secret, 16+ chars) | staging, any mode |

## Bloom, push, portal, couriers

| Name | Used by | Purpose | Required |
|---|---|---|---|
| `BLOOM_MODE` | backend | `mock` or `live` | no |
| `BLOOM_WEBHOOK_SECRET` | backend | HMAC secret for Bloom webhooks (secret, 16+ chars) | staging, any mode |
| `PUSH_MODE` | backend | `mock` or `expo` | no |
| `EXPO_ACCESS_TOKEN` | backend | Only when Expo push security is on (secret) | no |
| `PORTAL_BASE_URL` | backend | Origin used in portal invite links | staging |
| `COURIER_MODE` | backend | `mock` only; not in `.env.example` | no |

## Backups

| Name | Used by | Purpose | Required |
|---|---|---|---|
| `BACKUP_DIR` | `backup.sh` | Archive folder (default `./backups`) | no |
| `BACKUP_RETENTION_DAYS` | `backup.sh` | Days to keep archives (default 14) | no |

## Frontend (`frontend/.env`, build time)

| Name | Purpose | Required |
|---|---|---|
| `REACT_APP_BACKEND_URL` | API origin, no `/api` | yes |
| `REACT_APP_CONNECT_EMBED_URL` | BloomConnect embed in Marketing | no |
| `REACT_APP_ENGAGE_EMBED_URL` | BloomEngage embed in Marketing | no |
| `REACT_APP_MAP_TILES_URL` | Map tile source, default OpenStreetMap | no |
| `REACT_APP_BUGSMASH_ENABLED` | `true` loads the BugSmash review widget (staff app only) | no, off |
| `REACT_APP_BUGSMASH_PROJECT_ID` | Bloom's BugSmash project; the widget stays off without it | no |
| `REACT_APP_BUGSMASH_VERSION` | BugSmash version (number, label or name); default latest | no |

## Website (`website/`, build time)

| Name | Purpose | Required |
|---|---|---|
| `NEXT_PUBLIC_API_URL` | API origin for the inquiry form | yes for forms |
| `NEXT_PUBLIC_PORTAL_URL` | Portal login link in the header | no |
| `NEXT_PUBLIC_SITE_URL` | Canonical site URL (sitemap, metadata) | no |

## Mobile

| Name | Purpose | Required |
|---|---|---|
| `EXPO_PUBLIC_API_URL` | API origin, no trailing slash or `/api`; default `http://localhost:8011`; set per profile in `mobile/eas.json` | for builds |
| `EAS_PROJECT_ID` | Expo project id, needed for push tokens | for push |

## Tests (not read by the app)

`BACKEND_URL` (API tests), `E2E_API_URL`, `E2E_WEB_URL`, `E2E_SITE_URL`, `E2E_MOBILE_URL`, `E2E_MOBILE_SERVICE_URL`, `E2E_SHOTS_DIR`. See [testing.md](testing.md).

> `DEMO_LOGIN`, `AI_PROVIDER`, `M365_MODE`, `BLOOM_MODE` and `PUSH_MODE` change behaviour a lot. A staging host with demo login off and mock modes still on is the normal state until client inputs arrive ([deploy-and-ops.md](deploy-and-ops.md)).
