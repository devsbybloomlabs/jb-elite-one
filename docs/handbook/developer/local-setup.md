# Local setup

Run MongoDB, the API, the web app, the mobile web build and the website on one Mac, and sign in with the demo accounts.

Prerequisites: macOS with Homebrew, Python 3.11, Node with yarn, and (for the E2E suite) installed Google Chrome. The `dev-up` Claude skill starts the stack in one go.

## Ports

| Service | Default | Fallback | Notes |
|---|---|---|---|
| MongoDB | 27017 | none | `mongodb-community` brew service |
| Backend | 8001 | 8011 | routes under `/api`, health at `/api/health` |
| Frontend | 3000 | 3011 | `REACT_APP_BACKEND_URL` must match the backend port |
| Website | 3012 | none | `yarn dev` binds 3012 (`website/package.json`) |
| Mobile web test build | 3015 | none | served from `mobile/dist-service` |

> The sibling project bloom-one also uses :8001 and :3000. When they are taken, run JB Elite on :8011 and :3011. The mobile app defaults to :8011 (`mobile/src/lib/config.ts`).

## MongoDB

```bash
brew services start mongodb-community
```

Env names for the database are `MONGO_URL` and `DB_NAME` in `backend/.env` (template `backend/.env.example`; see [env-vars.md](env-vars.md)).

> **Warning** Local MongoDB has crashed when the disk filled ("Writing to log file failed"). Keep free space and rotate `/opt/homebrew/var/log/mongodb/mongo.log`.

## Backend

```bash
cd backend
python3.11 -m venv .venv && .venv/bin/pip install -r requirements.txt   # first time only
.venv/bin/python -m uvicorn server:app --port 8001 --reload
```

- On startup the app runs the security guard, creates indexes, runs `seed_all` (synthetic data when collections are empty), then starts the job scheduler.
- Set `DEMO_LOGIN=true` for local work (one-click demo sign-in, and the guard only warns about dev secrets).
- Set `JOBS_ENABLED=false` if you do not want background jobs running while you debug.
- The AI is a deterministic mock unless `AI_PROVIDER` is `claude` or `auto` with a key. Tests assume the mock. See [ai.md](ai.md).
- During a phone session, run the backend **without** `--reload`. A reload restarts the process in the middle of a session and drops the live-update stream.
- Live updates (`/api/events/stream`) use an in-process hub, so they work with one uvicorn process only.

> **Warning** The venv hardcodes its path. After moving the repo, recreate it. The venv's script shebangs still point at the old `jb-elite-poc` path, so run tools as `.venv/bin/python -m uvicorn ...` and `.venv/bin/python -m pytest ...`, not `.venv/bin/uvicorn`. The `CLAUDE.md` run line uses `.venv/bin/uvicorn`; the `-m` form is the safe one.

## Frontend

```bash
cd frontend && yarn && yarn start                                       # http://localhost:3000
REACT_APP_BACKEND_URL=http://localhost:8011 PORT=3011 yarn start      # fallback ports
```

Frontend vars are baked in at build time: `REACT_APP_BACKEND_URL`, `REACT_APP_CONNECT_EMBED_URL`, `REACT_APP_ENGAGE_EMBED_URL`, optional `REACT_APP_MAP_TILES_URL`, optional `REACT_APP_BUGSMASH_ENABLED` / `REACT_APP_BUGSMASH_PROJECT_ID` / `REACT_APP_BUGSMASH_VERSION`. There is no `frontend/.env.example`; `frontend/.env` holds the first two names (unconfirmed whether it is meant to be committed).

## Testing on a phone over HTTPS

Camera, location, push and installing the app need a secure origin (https or localhost). A phone on your LAN address is not secure over plain http, so clock-in and install fail. Run the web app behind one HTTPS origin:

1. Make a local certificate for your LAN address or host name (for example with `mkcert`) and install its root certificate on the phone. Unconfirmed: exact `mkcert` steps per phone OS.
2. Start the frontend with the certificate and the API proxy, with an empty backend address so the app calls its own origin:
   ```bash
   cd frontend
   HTTPS=true SSL_CRT_FILE=<cert.pem> SSL_KEY_FILE=<key.pem> DEV_API_PROXY=http://localhost:8001 REACT_APP_BACKEND_URL= yarn start
   ```
   `frontend/src/setupProxy.js` forwards `/api` to `DEV_API_PROXY` only when that variable is set, so other setups are unchanged. One origin means one certificate and no CORS.
3. Run the backend without `--reload`, then open `https://<your-address>:3000` on the phone.

`frontend/craco.config.js` hides the red dev overlay for the opaque cross-origin "Script error." that iOS adds when you open the app from the Home Screen, and for ResizeObserver noise. Real app errors still show.

## Mobile

```bash
cd mobile && npx expo start                     # Expo Go for most screens
npx jest                                        # unit tests
npx tsc --noEmit && npx expo-doctor             # checks
```

Push and background location need a development build, not Expo Go. The web build used by the E2E suite is in [mobile-and-website.md](mobile-and-website.md). Env: `EXPO_PUBLIC_API_URL`, `EAS_PROJECT_ID`.

## Website

```bash
cd website && yarn dev                          # http://localhost:3012
yarn build && yarn serve                        # static export from out/
```

Env: `NEXT_PUBLIC_API_URL`, `NEXT_PUBLIC_PORTAL_URL`, `NEXT_PUBLIC_SITE_URL` (copy `website/.env.example` to `website/.env.local`).

## Demo logins

- Seeded staff users are `*@jbelite.demo`, one per role (`backend/app/seed/org.py`). The password is the value of `SEED_ADMIN_PASSWORD` (the code has a dev default; read it from your `.env`, do not copy it into docs).
- With `DEMO_LOGIN=true` the login page shows one-click buttons for the 14 accounts in `DEMO_ACCOUNTS` (`GET /api/auth/demo-users`, `POST /api/auth/demo-login`). Keep it off for go-live.
- Seeded portal users are `portal.purchasing@`, `portal.management@`, `portal.engineer@` and `portal.admin@` on `cus-0003.example`, same password. `POST /api/portal/demo-login` works with `DEMO_LOGIN=true`.
- Tests sign in as `admin@`, `qa@`, `finance@`, `salesmgr@`, plus `rep.ph@`, `purchasing@`, `buyer@`, `logistics@`, `shipping@`, `ceo@`.

## Demo inbound (mock endpoints)

The UI has no simulate buttons (removed 2026-12-14). With `M365_MODE=mock`, `POST /api/comms/mock/inbound` drops a message into the inbox and `POST /api/support/mock/inbound` a Teams message; with `BLOOM_MODE=mock`, `POST /api/marketing/mock/event` makes a lead or reply. Tests call them through the API. Seeded verified Teams senders are `aad-demo-0001` and `aad-demo-0003`. Portal invite links come from the mock outbox (`GET /api/portal/admin/mock/invite-mail?email=`).

## Resetting data

Seeds run only for empty collections, so to reseed drop the database or use a reset script (`reset_finance`, `reset_p5` to `reset_p8a`). See [testing.md](testing.md).

For a clean, believable demo database in one step use the demo reset: `cd backend && .venv/bin/python -m scripts.demo_reset` (asks first; `--yes` skips the prompt). It drops the whole database, reseeds every phase, then adds realistic names, office geofences, a week of clock-ins with photos and a week of feed activity, dated relative to today. It never generates profile photos, so avatars show initials. Stop the backend first. It refuses to run unless `DB_NAME` contains `dev` or `demo` (or `--i-know-this-wipes <db>` repeats the exact name), `DEMO_LOGIN` is on, `APP_ENV` is not staging or production, and no host name, Mongo URL or public URL looks like staging or production. Needs Pillow (in the dev venv).

> Several agents sharing one Chrome profile swap each other's login token. Give parallel agents separate origins (`localhost:3011` vs `127.0.0.1:3011`).
