# JB Elite CEO Dashboard (POC)

## Project facts

- **What:** CEO dashboard POC for JB Elite; all figures are seeded demo data (`backend/seed.py`). Embeds Bloom Connect in a modal.
- **Stack:** FastAPI + Motor/MongoDB backend; React (CRA + craco) + Tailwind frontend; yarn.
- **Run:**
  - MongoDB: local `mongodb-community` brew service on `:27017`
  - Backend: `cd backend && .venv/bin/uvicorn server:app --port 8001 --reload` → http://localhost:8001 (routes under `/api`, health at `/api/health`). Seeds the DB on startup if it's empty.
  - Frontend: `cd frontend && yarn start` → http://localhost:3000
- **Tests:** `backend/.venv/bin/pytest tests` (needs the backend running)
- **Env var names:** `backend/.env`: `MONGO_URL`, `DB_NAME`, `CORS_ORIGINS`; `frontend/.env`: `REACT_APP_BACKEND_URL`, `REACT_APP_CONNECT_EMBED_URL`
- **Deploy target:** unconfirmed (Emergent-style stack)
- **Git remote:** none configured (no `origin`)
- **Brand:** JB blue `#1F99DD` on black/white; logo in `assets/`
