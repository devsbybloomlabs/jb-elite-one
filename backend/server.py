"""Emergent entry point: `uvicorn server:app --port 8001`. All routes live under /api."""

from app.main import create_app

app = create_app()
