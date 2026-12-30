"""Sign-in with a session cookie: the login page, sign-in, sign-out, and the guard in front of everything."""
import asyncio
import hashlib
import hmac
import logging

from aiohttp import web

from . import __version__, home, pages, people, share_routes
from .secure import client_ip, same_origin
from .sessions import LoginGuard, Sessions
from .webcommon import CFG, DBK, json_body, text_of

log = logging.getLogger("nightowl")
SESSIONS, LOGINS, CHECKING = web.AppKey("sessions"), web.AppKey("logins"), web.AppKey("checking")
PUBLIC = {"/healthz", home.HELLO, "/join", "/api/join", "/static/join.js", "/login", "/api/login", "/static/login.js", "/static/theme.js", "/static/icon-192.png", "/sw.js"} | set(share_routes.PUBLIC_FILES)


def cookie_name(cfg) -> str:
    return "__Host-nightowl" if cfg.https else "nightowl"   # __Host- makes browsers insist on Secure and no Domain


def person_of(request: web.Request) -> int | None:
    """The number of the person who is signed in (0: the account from the settings file), or None."""
    return request.app[SESSIONS].person(request.cookies.get(cookie_name(request.app[CFG])))


def signed_in(request: web.Request) -> bool:
    return person_of(request) is not None


def may_stay(request: web.Request) -> bool:
    """Whether what this request came with still opens the door: a sign-in, or a page's pass for the home network. Video and sound that are already running ask again too."""
    return signed_in(request) or home.may_read(request, request.app[SESSIONS])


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
    if (answer := home.knock(request)) is not None:
        return answer
    if request.method not in ("GET", "HEAD") and not same_origin(request):
        return web.Response(status=403, text="Cross-site request blocked.")
    if _public(cfg, request.path) or may_stay(request):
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
    who, body = client_ip(request), await json_body(request)
    user, password = text_of(body, "username", 200), text_of(body, "password", 200)
    async with request.app[CHECKING]:   # one at a time: a check takes time and memory on purpose, and a crowd of guesses must not get past the limit together
        wait = logins.retry_after(who)
        if wait:
            return web.json_response({"error": "Too many tries. Wait a few minutes."}, status=429, headers={"Retry-After": str(wait)})
        a = hmac.compare_digest(user.encode(), cfg.web_user.encode())     # both checked, so timing
        b = hmac.compare_digest(password.encode(), cfg.web_password.encode())   # does not say which was wrong
        person = people.OWNER if a and b else await asyncio.to_thread(people.check, request.app[DBK], user, password)
        logins.fail(who) if person is None else logins.ok(who)
    if person is None:
        log.warning("failed sign-in from %s", who)
        await asyncio.sleep(1)
        return web.json_response({"error": "Wrong username or password."}, status=401)
    return await welcome(request, person)


async def welcome(request, person: int) -> web.Response:
    """The answer that signs this browser in."""
    cfg, sessions, resp = request.app[CFG], request.app[SESSIONS], web.json_response({"ok": True})
    token = await asyncio.to_thread(sessions.create, None, person)
    if person and await asyncio.to_thread(people.name_of, request.app[DBK], person) is None:   # removed while the password was being checked
        await asyncio.to_thread(sessions.revoke, token)
        raise web.HTTPUnauthorized(text="This sign-in was removed.")
    resp.set_cookie(cookie_name(cfg), token, max_age=await asyncio.to_thread(sessions.days) * 86400, path="/",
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
    app[SESSIONS], app[LOGINS], app[CHECKING] = Sessions(cfg.session_days, db, fingerprint), LoginGuard(), asyncio.Lock()
