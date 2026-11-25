# JB Elite One Connected System (started as CEO Dashboard POC)

## Project facts

- **What:** JB Elite's full ERP + AI platform (scope: `JB_Elite_Final_Scope_of_Work - For Angelo.pdf`, ~190 Annex B-1 feature IDs; go-live ~Dec 21, 2026). Grew out of the CEO dashboard POC. All figures are synthetic demo data until client exports arrive.
- **Plan:** `docs/plan/README.md` (phases + feature-ID checklists), `docs/CLIENT-BLOCKERS.md` (client inputs → what they unblock), `docs/architecture.md`. Tick checklist items as features land.
- **Stack:** FastAPI + Motor/MongoDB backend; React (CRA + craco) + Tailwind frontend; yarn.
- **Run:**
  - MongoDB: local `mongodb-community` brew service on `:27017`
  - Backend: `cd backend && .venv/bin/uvicorn server:app --port 8001 --reload` → http://localhost:8001 (routes under `/api`, health at `/api/health`). Seeds the DB on startup if it's empty.
  - Frontend: `cd frontend && yarn start` → http://localhost:3000
- **Tests:** `backend/.venv/bin/pytest tests` (needs the backend running)
- **Env var names:** `backend/.env`: `MONGO_URL`, `DB_NAME`, `CORS_ORIGINS`; `frontend/.env`: `REACT_APP_BACKEND_URL`, `REACT_APP_CONNECT_EMBED_URL`
- **Deploy target:** Emergent (staging and app). Keep `backend/` + `frontend/` Emergent-compatible (uvicorn `server:app` :8001 `/api`, CRA+yarn :3000, MongoDB). `mobile/` (Expo) and `website/` sit beside them and are ignored by Emergent. Ship with the `emergent-update` skill.
- **Traps:** no separate worker processes on Emergent, so jobs run in-process (APScheduler + Mongo leader lock). Money in integer minor units; journal entries immutable and balanced.
- **Git remote:** none configured (no `origin`)
- **Brand:** JB blue `#1F99DD` on black/white; logo in `assets/`
