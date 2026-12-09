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
| `AI_PROVIDER` | backend | `mock`, `claude` or `auto` (route by the `ai_routing` rule) | no |
| `ANTHROPIC_API_KEY` | backend | Claude credential (secret) | for `claude` |
| `ANTHROPIC_AUTH_TOKEN`, `ANTHROPIC_PROFILE` | backend | Alternative credentials accepted by `has_credentials()`; not in `.env.example` | no |
| `AI_MODEL`, `AI_MODEL_FAST` | backend | Main and fast model ids | no |
| `AI_FALLBACKS` | backend | Server-side model fallback; `off` disables | no |
| `TRANSCRIBE_PROVIDER` | backend | Visit audio transcription, `mock` until chosen | no |

| `OPENAI_API_KEY`, `OPENAI_BASE_URL`, `OPENAI_MODEL`, `OPENAI_MODEL_FAST` | backend | OpenAI credential, endpoint and models (secret key) | for `auto` with OpenAI |
| `OPENCODE_API_KEY`, `OPENCODE_BASE_URL`, `OPENCODE_MODEL`, `OPENCODE_MODEL_FAST` | backend | OpenCode (OpenAI-compatible) | for `auto` with OpenCode |
| `OPENROUTER_API_KEY`, `OPENROUTER_MODEL`, `OPENROUTER_MODEL_FAST`, `OPENROUTER_SITE_URL`, `OPENROUTER_APP_NAME` | backend | OpenRouter | for `auto` with OpenRouter |

## Settings saved in the app (P16B)

Every name below, and the AI, Microsoft 365, Bloom and push names in the tables here, can be pasted in Control Room > Integrations. A value saved there is encrypted, shown masked, and wins over the environment variable of the same name within seconds, with no restart ([integrations.md](integrations.md)). The environment file stays the fallback.

| Name | Used by | Purpose | Required |
|---|---|---|---|
| `VAPID_PUBLIC_KEY`, `VAPID_PRIVATE_KEY`, `VAPID_SUBJECT` | backend | Web push signing; the hub card can generate the pair (private key is secret) | for web push |
| `GEOCODE_PROVIDER`, `GEOCODE_GOOGLE_KEY`, `GEOCODE_MAPBOX_TOKEN` | backend | Reverse geocoding: `nominatim` (default, dev only), `google`, `mapbox`, `off` | no (pick a licensed one for go-live) |
| `MAP_TILES_URL` | backend, web | Map tiles, delivered to the web app after sign-in | go-live |
| `EMAIL_MODE`, `SMTP_HOST`, `SMTP_PORT`, `SMTP_SECURITY`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM` | backend | Outbound email | for live email |
| `BLOOM_API_KEY` | backend | Bloom API (with `BLOOM_MODE`) | for `live` |
| `BANK_API_URL`, `BANK_API_KEY`, `COURIER_API_URL`, `COURIER_API_KEY`, `MARKET_FEED_URL`, `MARKET_FEED_KEY`, `PAYROLL_TOOL_URL`, `PAYROLL_TOOL_KEY`, `TRANSCRIBE_API_KEY` | backend | Bank, courier, market feed, payroll tool and speech-to-text credentials | when those go live |
| `APP_ENV` | backend | Only read by `scripts/demo_reset.py`: `staging`, `production` or `live` makes it refuse to wipe | no |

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
