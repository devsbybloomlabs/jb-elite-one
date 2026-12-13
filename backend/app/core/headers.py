"""Security headers on every API response (PLT-08). TLS itself is terminated by the host."""

import logging

from fastapi import Request
from fastapi.responses import JSONResponse

log = logging.getLogger("jb.errors")

HEADERS = {
    "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Content-Security-Policy": "frame-ancestors 'none'",  # P27 (SEC3-16); file routes set their own, stricter one first
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Cache-Control": "no-store",
}


async def security_headers(request: Request, call_next):
    try:
        response = await call_next(request)
    except Exception:  # an unhandled error still answers inside CORS, so the browser sees a 500, not "can't reach"
        log.exception("Unhandled error on %s %s", request.method, request.url.path)
        response = JSONResponse({"detail": "Something went wrong on the server. Try again, or tell support if it keeps happening."},
                                status_code=500)
    for k, v in HEADERS.items():
        response.headers.setdefault(k, v)
    return response
