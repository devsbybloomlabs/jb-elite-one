"""PLT-08 startup guard: a non-demo deployment refuses to start on development secrets.

Local dev and demos run with DEMO_LOGIN=true and are never blocked. Anything else (staging, production) must set a
real JWT_SECRET (also the key FIELD_ENCRYPTION_KEY is derived from when that is unset) and, when a live integration
is switched on, its own webhook secret instead of the public development default.
"""

import logging
import os

from app.core import config

log = logging.getLogger(__name__)

DEV_JWT_SECRETS = {"", "dev-insecure-change-me", "change-me", "changeme", "secret"}
MIN_SECRET_LEN = 32


class InsecureConfig(RuntimeError):
    pass


def problems(*, jwt_secret: str | None, demo_login: bool, env: dict | None = None) -> list[str]:
    """What blocks a start with these settings (empty when it may start)."""
    if demo_login:
        return []
    env = os.environ if env is None else env
    out = []
    s = (jwt_secret or "").strip()
    if s in DEV_JWT_SECRETS or len(s) < MIN_SECRET_LEN:
        out.append(f"JWT_SECRET is empty, the development default or shorter than {MIN_SECRET_LEN} characters")
    if env.get("M365_MODE", "mock") == "graph" and len(env.get("TEAMS_CLIENT_STATE", "")) < 16:
        out.append("M365_MODE=graph needs TEAMS_CLIENT_STATE (16+ characters); the default is public")
    if env.get("BLOOM_MODE", "mock") == "live" and len(env.get("BLOOM_WEBHOOK_SECRET", "")) < 16:
        out.append("BLOOM_MODE=live needs BLOOM_WEBHOOK_SECRET (16+ characters); the default is public")
    return out


def enforce():
    found = problems(jwt_secret=config.JWT_SECRET, demo_login=config.DEMO_LOGIN)
    if found:
        for p in found:
            log.critical("Refusing to start: %s", p)
        raise InsecureConfig("Refusing to start with insecure settings: " + "; ".join(found))
