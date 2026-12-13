"""Where links in emails point (P24). A saved or environment base URL wins; otherwise the caller's Origin, but only a
trusted one (a listed CORS origin or localhost), so nobody can make JB Elite mail a link to their own site."""

from urllib.parse import urlparse

from fastapi import Request

from app.core import config
from app.core.settings_store import get_setting


def base_url(request: Request | None, *setting_names: str) -> str:
    for name in setting_names:
        v = (get_setting(name, "") or "").rstrip("/")
        if v:
            return v
    origin = (request.headers.get("origin") or "") if request else ""
    host = urlparse(origin).hostname or ""
    listed = [o.strip().rstrip("/") for o in config.CORS_ORIGINS if o.strip() not in ("", "*")]
    if origin and (origin.rstrip("/") in listed or host in ("localhost", "127.0.0.1")):
        return origin.rstrip("/")
    return listed[0] if listed else "http://localhost:3000"
