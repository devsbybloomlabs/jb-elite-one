"""PLT-08 startup guard: a non-demo deployment refuses to start on development secrets.

Local dev and demos run with DEMO_LOGIN=true and are never blocked (only warned). Anything else (staging,
production) must set a real JWT_SECRET (also the key FIELD_ENCRYPTION_KEY is derived from when that is unset) and its
own BLOOM_WEBHOOK_SECRET and TEAMS_CLIENT_STATE in every mode, mock included: the webhooks are public routes, so the
public development defaults would let anyone forge Bloom events or Teams notifications.
"""

import logging
import os

from app.core import config
from app.core.settings_store import get_setting

log = logging.getLogger(__name__)

DEV_JWT_SECRETS = {"", "dev-insecure-change-me", "change-me", "changeme", "secret"}
DEV_SEED_PASSWORD = "JBElite!2026"
MIN_PASSWORD_LEN = 10
HOSTED_ENVS = {"staging", "production", "prod"}
MIN_SECRET_LEN = 32


class InsecureConfig(RuntimeError):
    pass


DEV_TEAMS_CLIENT_STATE = "jb-dev-client-state"
DEV_BLOOM_SECRET = "jb-dev-bloom-secret"
MIN_WEBHOOK_SECRET_LEN = 16


def weak_webhook_secret(value: str | None, dev_default: str) -> bool:
    v = (value or "").strip()
    return v == dev_default or len(v) < MIN_WEBHOOK_SECRET_LEN


class _Env:
    """Reads a given mapping (tests), or the saved settings then the server environment when none is given."""

    def __init__(self, env: dict | None):
        self._env = env

    def get(self, name: str):
        return get_setting(name) if self._env is None else self._env.get(name)


def webhook_warnings(env: dict | None = None) -> list[str]:
    """Webhook secrets still on their public development defaults (warned in every mode)."""
    env = _Env(env)
    out = []
    if weak_webhook_secret(env.get("BLOOM_WEBHOOK_SECRET"), DEV_BLOOM_SECRET):
        out.append("BLOOM_WEBHOOK_SECRET is unset or the public development default: anyone can sign Bloom webhook events")
    if weak_webhook_secret(env.get("TEAMS_CLIENT_STATE"), DEV_TEAMS_CLIENT_STATE):
        out.append("TEAMS_CLIENT_STATE is unset or the public development default: anyone can post Teams notifications")
    return out


def app_env(env: dict | None = None) -> str:
    v = _Env(env).get("APP_ENV") if env is not None else os.environ.get("APP_ENV")
    return (v or "").strip().lower()


def seed_password_problem(password: str | None, *, demo_login: bool) -> str | None:
    """Seeded accounts (super admin included) all get SEED_ADMIN_PASSWORD. Never seed an empty or short one, and never the
    public development default outside a demo host."""
    pw = password or ""
    if len(pw.strip()) < MIN_PASSWORD_LEN:
        return f"SEED_ADMIN_PASSWORD is empty or shorter than {MIN_PASSWORD_LEN} characters"
    if pw == DEV_SEED_PASSWORD and not demo_login:
        return "SEED_ADMIN_PASSWORD is the public development default"
    return None


def problems(*, jwt_secret: str | None, demo_login: bool, env: dict | None = None) -> list[str]:
    """What blocks a start with these settings (empty when it may start). Local dev and demos (DEMO_LOGIN on, APP_ENV not
    a hosted environment) are never blocked; DEMO_LOGIN on a hosted APP_ENV no longer switches the guard off."""
    where = app_env(env)
    if demo_login and where in {"production", "prod"}:
        return ["DEMO_LOGIN must be off in production: it allows passwordless sign-in as the super admin"]
    if demo_login and where not in HOSTED_ENVS:
        return []
    env = _Env(env)
    out = []
    s = (jwt_secret or "").strip()
    if s in DEV_JWT_SECRETS or len(s) < MIN_SECRET_LEN:
        out.append(f"JWT_SECRET is empty, the development default or shorter than {MIN_SECRET_LEN} characters")
    if weak_webhook_secret(env.get("TEAMS_CLIENT_STATE"), DEV_TEAMS_CLIENT_STATE):
        out.append(f"TEAMS_CLIENT_STATE must be set ({MIN_WEBHOOK_SECRET_LEN}+ characters, not the public default) "
                   "in every M365_MODE")
    if weak_webhook_secret(env.get("BLOOM_WEBHOOK_SECRET"), DEV_BLOOM_SECRET):
        out.append(f"BLOOM_WEBHOOK_SECRET must be set ({MIN_WEBHOOK_SECRET_LEN}+ characters, not the public default) "
                   "in every BLOOM_MODE")
    # P27 (SEC3-1): mock Microsoft sign-in accepts `mock:<email>` as proof of identity
    if (env.get("M365_SSO_ENABLED") or "off") == "on" and (env.get("M365_MODE") or "mock").lower() == "mock":
        out.append("M365_SSO_ENABLED=on needs M365_MODE=graph on a hosted server (mock mode accepts any email as proof)")
    # P24 (SEC-B-19): a wildcard lets any site call the API from a signed-in browser and makes passkeys trust any origin
    origins = [o.strip() for o in (env.get("CORS_ORIGINS") or "*").split(",") if o.strip()]
    if not origins or "*" in origins:
        out.append("CORS_ORIGINS must list the app and website origins, not *")
    return out


def hosted_warnings(env: dict | None = None) -> list[str]:
    """Settings a hosted server should have; logged at start, not blocking (P24)."""
    env = _Env(env)
    out = []
    if not (env.get("FIELD_ENCRYPTION_KEY") or "").strip():
        out.append("FIELD_ENCRYPTION_KEY is unset: MFA secrets and saved integration keys are encrypted with a key derived "
                   "from JWT_SECRET, so a leaked JWT secret also opens them")
    if (env.get("MFA_ENFORCE") or "false").lower() != "true":
        out.append("MFA_ENFORCE is off: roles marked as needing two-step sign-in can still sign in without it")
    return out


def mock_allowed() -> bool:
    """P27 (SEC3-1, SEC3-8): mock integrations that trust the caller (mock Microsoft sign-in codes, the public development
    webhook secrets, the unsigned mock bot) exist only on a demo server: DEMO_LOGIN on and APP_ENV not a hosted one."""
    return bool(config.DEMO_LOGIN) and app_env() not in HOSTED_ENVS


def dev_webhook_secrets_allowed() -> bool:
    """The webhooks accept the public development secrets only on demo servers (local dev, E2E), never a hosted one."""
    return mock_allowed()


def enforce():
    for w in webhook_warnings():
        log.warning("INSECURE (dev only): %s", w)
    if not config.DEMO_LOGIN or app_env() in HOSTED_ENVS:
        for w in hosted_warnings():
            log.warning("INSECURE: %s", w)
    if config.DEMO_LOGIN and not app_env():
        # P25 (SEC-B2-1): the guard trusts DEMO_LOGIN only off a hosted APP_ENV. Tokens are bound to server sessions, so
        # the default JWT secret cannot mint a sign-in, but a hosted server should still say what it is.
        log.warning("APP_ENV is unset with DEMO_LOGIN on: startup checks are relaxed. Set APP_ENV=local here, or "
                    "staging/production on a hosted server")
    if config.DEMO_LOGIN and app_env() in HOSTED_ENVS:
        # P28 (SEC4-3): one-click demo sign-in and the mock mailbox are off on a hosted server (mock_allowed()), so the
        # demo buttons stop working; DEMO_LOGIN on a hosted server only keeps seeded demo accounts alive.
        log.warning("DEMO_LOGIN is on with APP_ENV=%s: demo sign-in, mock mailboxes and mock webhooks are refused here; "
                    "switch DEMO_LOGIN off and deactivate or re-password the seeded demo accounts", app_env())
    found = problems(jwt_secret=config.JWT_SECRET, demo_login=config.DEMO_LOGIN)
    if found:
        for p in found:
            log.critical("Refusing to start: %s", p)
        raise InsecureConfig("Refusing to start with insecure settings: " + "; ".join(found))
