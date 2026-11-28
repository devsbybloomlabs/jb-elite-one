# JB Elite One Connected System (started as CEO Dashboard POC)

## Project facts

- **What:** JB Elite's full ERP + AI platform (scope: `JB_Elite_Final_Scope_of_Work - For Angelo.pdf`, ~190 Annex B-1 feature IDs; go-live ~Dec 21, 2026). Grew out of the CEO dashboard POC. All figures are synthetic demo data until client exports arrive.
- **Plan:** `docs/plan/README.md` (phases + feature-ID checklists), `docs/CLIENT-BLOCKERS.md` (client inputs → what they unblock), `docs/architecture.md`. Tick checklist items as features land.
- **Stack:** FastAPI + Motor/MongoDB backend; React (CRA + craco) + Tailwind frontend; yarn.
- **Run:**
  - MongoDB: local `mongodb-community` brew service on `:27017`
  - Backend: `cd backend && .venv/bin/uvicorn server:app --port 8001 --reload` → http://localhost:8001 (routes under `/api`, health at `/api/health`). Seeds the DB on startup if it's empty.
  - Frontend: `cd frontend && yarn start` → http://localhost:3000
- **Tests:** API: `backend/.venv/bin/pytest tests`. E2E: `cd e2e && npx playwright test` (Playwright on installed Chrome; 34 tests covering every P0 feature, feature IDs in test names; needs both servers and `DEMO_LOGIN=true`; `E2E_WEB_URL`/`E2E_API_URL` override ports). Both suites need the servers running.
- **QA agent:** `.claude/agents/qa-tester.md`. Ask for "qa-tester on P1" or on feature IDs; it runs the matching specs, explores the rest in Chrome and reports bugs (it does not fix). Add specs for each new phase in `e2e/tests/` with feature IDs in titles.
- **UI components:** shadcn/ui (Radix) in `frontend/src/components/ui/shadcn/` (`components.json`, CLI `npx shadcn@2.3.0 add <name>` for Tailwind v3). Pages import the wrappers in `components/ui/index.jsx` (Button, Input, Select, Alert, Badge); toasts via `sonner`.
- **Env var names:** `backend/.env` (see `backend/.env.example`): `MONGO_URL`, `DB_NAME`, `CORS_ORIGINS`, `JWT_SECRET`, `FIELD_ENCRYPTION_KEY`, `MFA_ISSUER`, `MFA_ENFORCE`, `ACCESS_TOKEN_HOURS`, `SEED_ADMIN_PASSWORD`, `DEMO_LOGIN`, `FX_SOURCE`, `JOBS_ENABLED`, `TIMEZONE`; `frontend/.env`: `REACT_APP_BACKEND_URL`, `REACT_APP_CONNECT_EMBED_URL`
- **Demo logins:** seeded users `*@jbelite.demo` (one per role, see `backend/app/seed/org.py`), password from `SEED_ADMIN_PASSWORD`. With `DEMO_LOGIN=true` the login page shows one-click buttons for 12 of them (list in `DEMO_ACCOUNTS`); keep it off for go-live. Tests sign in as `admin@`, `qa@`, `finance@`, `salesmgr@`.
- **Backend layout:** `app/core` (auth deps, rbac, audit, money/fx, jobs, notifications, approvals, export), `app/rules` (rules engine + authority matrix), `app/ai/gateway.py`, `app/modules/<name>/router.py`, `app/importers`, `app/seed`. New module = router in `app/modules`, `require(module, action)` on routes, `audit.log` on writes, `export.register` for lists, `approvals.request` for sign-off.
- **Deploy target:** Emergent (staging and app). Keep `backend/` + `frontend/` Emergent-compatible (uvicorn `server:app` :8001 `/api`, CRA+yarn :3000, MongoDB). `mobile/` (Expo) and `website/` sit beside them and are ignored by Emergent. Ship with the `emergent-update` skill.
- **Traps:** the venv hardcodes its path, so after moving the repo recreate it (`python3.11 -m venv .venv && .venv/bin/pip install -r requirements.txt`). Tests run against the live backend and leave rows in the dev DB. Set `MFA_ENFORCE=true` and a real `JWT_SECRET` on staging. No separate worker processes on Emergent, so jobs run in-process (APScheduler + Mongo leader lock). Money in integer minor units; journal entries immutable and balanced.
- **Git remote:** none configured (no `origin`)
- **Brand:** JB blue `#1F99DD` on black/white; logo in `assets/`
