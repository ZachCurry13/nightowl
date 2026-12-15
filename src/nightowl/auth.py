"""Sign-in with a session cookie: the login page, sign-in, sign-out, and the guard in front of everything."""
import asyncio
import hashlib
import hmac
import logging

from aiohttp import web

from . import __version__, pages, share_routes
from .secure import client_ip, same_origin
from .sessions import LoginGuard, Sessions
from .webcommon import CFG, json_body

log = logging.getLogger("nightowl")
SESSIONS, LOGINS = web.AppKey("sessions"), web.AppKey("logins")
PUBLIC = {"/healthz", "/login", "/api/login", "/static/login.js", "/static/theme.js", "/static/icon-192.png", "/sw.js"} | set(share_routes.PUBLIC_FILES)


def cookie_name(cfg) -> str:
    return "__Host-nightowl" if cfg.https else "nightowl"   # __Host- makes browsers insist on Secure and no Domain


def signed_in(request: web.Request) -> bool:
    return request.app[SESSIONS].valid(request.cookies.get(cookie_name(request.app[CFG])))


def _unversioned(path: str) -> str:
    """/static/v/<version>/x.js is the same file as /static/x.js, so it is public exactly when that one is."""
    for kind in ("static", "themes"):
        prefix = f"/{kind}/v/{__version__}/"
        if path.startswith(prefix):
            return f"/{kind}/" + path[len(prefix):]
    return path


def _public(cfg, path: str) -> bool:
    path = _unversioned(path)
    return path in PUBLIC or path.startswith("/s/") or path.startswith("/api/access/") or path.startswith("/sound/") or path in {f"/themes/{n}.css" for n in ("night", "day", cfg.theme)}


@web.middleware
async def guard(request: web.Request, handler):
    cfg = request.app[CFG]
    if request.path == "/healthz":
        return web.Response(text="ok")
    if not cfg.web_ready:
        return web.Response(status=503, text="Set NIGHTOWL_USERNAME and NIGHTOWL_PASSWORD to open the dashboard.")
    if request.method not in ("GET", "HEAD") and not same_origin(request):
        return web.Response(status=403, text="Cross-site request blocked.")
    if _public(cfg, request.path) or signed_in(request):
        return await handler(request)
    if request.path == "/":
        raise web.HTTPFound("/login")
    return web.json_response({"error": "login required"}, status=401)


async def login_page(request):
    if signed_in(request):
        raise web.HTTPFound("/")
    return pages.render(request, "login.html")


async def login(request):
    cfg, logins = request.app[CFG], request.app[LOGINS]
    if request.headers.get("X-NightOwl") != "1":
        raise web.HTTPForbidden(text="Missing X-NightOwl header.")
    who = client_ip(request)
    wait = logins.retry_after(who)
    if wait:
        return web.json_response({"error": "Too many tries. Wait a few minutes."}, status=429, headers={"Retry-After": str(wait)})
    body = await json_body(request)
    user, password = str(body.get("username", ""))[:200], str(body.get("password", ""))[:200]
    a = hmac.compare_digest(user.encode(), cfg.web_user.encode())     # both checked, so timing
    b = hmac.compare_digest(password.encode(), cfg.web_password.encode())   # does not say which was wrong
    if not (a and b):
        logins.fail(who)
        log.warning("failed sign-in from %s", who)
        await asyncio.sleep(1)
        return web.json_response({"error": "Wrong username or password."}, status=401)
    logins.ok(who)
    resp = web.json_response({"ok": True})
    sessions = request.app[SESSIONS]
    resp.set_cookie(cookie_name(cfg), await asyncio.to_thread(sessions.create), max_age=await asyncio.to_thread(sessions.days) * 86400, path="/",
                    httponly=True, samesite="Lax", secure=cfg.https)
    return resp


async def logout(request):
    if request.headers.get("X-NightOwl") != "1":
        raise web.HTTPForbidden(text="Missing X-NightOwl header.")
    cfg = request.app[CFG]
    await asyncio.to_thread(request.app[SESSIONS].revoke, request.cookies.get(cookie_name(cfg)))
    resp = web.json_response({"ok": True})
    resp.del_cookie(cookie_name(cfg), path="/")
    return resp


ROUTES = [web.get("/login", login_page), web.post("/api/login", login), web.post("/api/logout", logout)]


def install(app: web.Application, cfg, db=None) -> None:
    fingerprint = hashlib.sha256(f"{cfg.web_user}\0{cfg.web_password}".encode()).hexdigest()
    app[SESSIONS], app[LOGINS] = Sessions(cfg.session_days, db, fingerprint), LoginGuard()
