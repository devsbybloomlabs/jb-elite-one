import os
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parents[2]
load_dotenv(BACKEND_DIR / ".env")


def env(name: str, default: str | None = None) -> str:
    value = os.environ.get(name, default)
    if value is None:
        raise RuntimeError(f"Missing required env var {name}")
    return value


MONGO_URL = env("MONGO_URL")
DB_NAME = env("DB_NAME")
CORS_ORIGINS = env("CORS_ORIGINS", "*").split(",")

JWT_SECRET = env("JWT_SECRET", "dev-insecure-change-me")
FIELD_ENCRYPTION_KEY = os.environ.get("FIELD_ENCRYPTION_KEY")  # Fernet key; derived from JWT_SECRET if unset
MFA_ISSUER = env("MFA_ISSUER", "JB Elite One")
# true on staging/prod: users whose role requires MFA must enrol before using the app
MFA_ENFORCE = env("MFA_ENFORCE", "false").lower() == "true"
ACCESS_TOKEN_HOURS = int(env("ACCESS_TOKEN_HOURS", "12"))
SEED_ADMIN_PASSWORD = env("SEED_ADMIN_PASSWORD", "JBElite!2026")
# true only on local/demo environments: shows one-click demo sign-in buttons for seeded users
DEMO_LOGIN = env("DEMO_LOGIN", "false").lower() == "true"
# P25: read X-Forwarded-For only behind a proxy that sets it (Emergent, Vercel). Set false when uvicorn faces the internet.
TRUST_PROXY = env("TRUST_PROXY", "true").lower() == "true"
FX_SOURCE = env("FX_SOURCE", "mock")  # mock | bsp
JOBS_ENABLED = env("JOBS_ENABLED", "true").lower() == "true"
TIMEZONE = env("TIMEZONE", "Asia/Manila")
