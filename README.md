# JB Elite CEO Dashboard (POC)

Emergent-style stack: FastAPI + MongoDB backend (`:8001`, routes under `/api`), React (CRA + craco, Tailwind) frontend (`:3000`), yarn.
All figures are seeded demo data (`backend/seed.py`).

```bash
# backend
cd backend && python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/uvicorn server:app --port 8001 --reload   # needs mongod running; see backend/.env
# frontend
cd frontend && yarn && yarn start
# tests (backend running)
backend/.venv/bin/pytest tests
```

Brand: JB blue `#1F99DD` on black/white, from the logo in `assets/`.
