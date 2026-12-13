"""Will a Bloom product open inside the app? (SALES-14)

A browser that refuses a frame (CSP `frame-ancestors`, `X-Frame-Options`) still fires the iframe's `load` event on its
own error page, so the web app cannot tell from inside the page. The server asks once: it reads the response headers
of the configured embed address and says whether the app's origin may frame it. Only the configured Bloom embed
addresses are fetched (never a caller-given URL). Answers are cached for ten minutes."""

import time
from collections.abc import Mapping
from urllib.parse import urlsplit

import httpx

from app.core.settings_store import get_setting

ORIGINS = {"connect": "https://app.connect.bybloomlabs.com", "engage": "https://app.engage.bybloomlabs.com"}
SETTINGS = {"connect": ("CONNECT_EMBED_URL", "REACT_APP_CONNECT_EMBED_URL"),
            "engage": ("ENGAGE_EMBED_URL", "REACT_APP_ENGAGE_EMBED_URL")}
TTL_S = 600
_cache: dict[tuple[str, str], tuple[float, dict]] = {}


def embed_url(product: str) -> str:
    a, b = SETTINGS[product]
    return (get_setting(a) or get_setting(b) or ORIGINS[product]).rstrip("/")


def _origin(url: str | None) -> str | None:
    if not url:
        return None
    p = urlsplit(url)
    return f"{p.scheme}://{p.netloc}".lower() if p.scheme and p.netloc else None


def _source_allows(src: str, app_origin: str, target_origin: str) -> bool:
    s = src.strip().strip('"').lower().rstrip("/")
    if s == "*":
        return True
    if s == "'self'":
        return app_origin == target_origin
    if s in ("'none'", ""):
        return False
    if s in ("https:", "http:"):
        return app_origin.startswith(s)
    app = urlsplit(app_origin)
    sp = urlsplit(s if "://" in s else f"{app.scheme}://{s}")
    host = sp.hostname or ""
    if sp.scheme and sp.scheme != app.scheme:
        return False
    if host.startswith("*."):
        return (app.hostname or "").endswith(host[1:])
    return host == (app.hostname or "") and (sp.port or None) in (None, app.port)


def verdict(headers: Mapping[str, str], app_origin: str | None, target_origin: str) -> dict:
    """{"frameable": bool, "reason": str}. CSP frame-ancestors wins over X-Frame-Options, as in browsers."""
    h = {k.lower(): v for k, v in headers.items()}
    app = (app_origin or "").lower().rstrip("/")
    for part in (h.get("content-security-policy") or "").split(";"):
        bits = part.strip().split()
        if bits and bits[0].lower() == "frame-ancestors":
            ok = bool(app) and any(_source_allows(x, app, target_origin) for x in bits[1:])
            return {"frameable": ok, "reason": "" if ok else f"It only allows itself to be shown by: {' '.join(bits[1:]) or 'nobody'}."}
    xfo = (h.get("x-frame-options") or "").strip().lower()
    if xfo == "deny" or (xfo == "sameorigin" and app != target_origin):
        return {"frameable": False, "reason": "It refuses to be shown inside another site."}
    return {"frameable": True, "reason": ""}


async def check(product: str, app_origin: str | None) -> dict:
    """{"frameable": True | False | None, "reason", "url"}. None: the address could not be reached, so the app falls
    back to its load timeout."""
    url = embed_url(product)
    key = (url, (app_origin or "").lower())
    hit = _cache.get(key)
    if hit and time.monotonic() - hit[0] < TTL_S:
        return hit[1]
    from app.core.netguard import public_url
    if not await public_url(url):
        return {"frameable": None, "reason": "", "url": url}
    # P25 (SEC-B2-6): follow redirects by hand and check every hop, so a public address cannot bounce the server to an
    # internal one
    try:
        async with httpx.AsyncClient(timeout=5, follow_redirects=False) as http:
            hop = url
            for _ in range(4):
                async with http.stream("GET", hop, headers={"User-Agent": "JB Elite One embed check"}) as r:
                    nxt = r.headers.get("location") if r.is_redirect else None
                    if not nxt:
                        res = {**verdict(r.headers, app_origin, _origin(hop) or _origin(url)), "url": url}
                        break
                hop = str(httpx.URL(hop).join(nxt))
                if not await public_url(hop):
                    return {"frameable": None, "reason": "", "url": url}
            else:
                return {"frameable": None, "reason": "", "url": url}
    except httpx.HTTPError:
        return {"frameable": None, "reason": "", "url": url}
    _cache[key] = (time.monotonic(), res)
    return res
