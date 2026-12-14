"""Security headers, request limits and the client address."""
from urllib.parse import urlsplit

from aiohttp import web

from .webcommon import CFG

CSP = ("default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
       "connect-src 'self'; manifest-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'")
BASE = {
    "Content-Security-Policy": CSP, "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer", "Cross-Origin-Opener-Policy": "same-origin", "Cross-Origin-Resource-Policy": "same-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=(), usb=()",
}


def client_ip(request: web.Request) -> str:
    """The address that connected. Proxy headers count only when NIGHTOWL_TRUST_PROXY is on,
    because otherwise anyone could write any address into them."""
    if request.app[CFG].trust_proxy:
        h = request.headers
        if h.get("CF-Connecting-IP"):
            return h["CF-Connecting-IP"].strip()[:64]
        if h.get("X-Forwarded-For"):
            return h["X-Forwarded-For"].split(",")[-1].strip()[:64]   # the entry our own proxy added
    return request.remote or "?"


def same_origin(request: web.Request) -> bool:
    """For changes: a browser sends Origin on cross-site posts; it must name this site."""
    origin = request.headers.get("Origin")
    if not origin:
        return True
    host = request.headers.get("X-Forwarded-Host") if request.app[CFG].trust_proxy else None
    return urlsplit(origin).netloc == (host or request.host)


def _apply(headers, request: web.Request) -> None:
    for k, v in BASE.items():
        headers.setdefault(k, v)
    if not request.path.startswith(("/static/", "/themes/")):
        headers.setdefault("Cache-Control", "no-store")
    if request.app[CFG].https:
        headers.setdefault("Strict-Transport-Security", "max-age=15552000")


@web.middleware
async def headers_mw(request: web.Request, handler):
    try:
        resp = await handler(request)
    except web.HTTPException as ex:
        _apply(ex.headers, request)
        raise
    _apply(resp.headers, request)
    return resp
