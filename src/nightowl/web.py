"""Dashboard server: JSON data, HTTP Basic login, /healthz. Home-network use."""
import asyncio
import base64
import datetime as dt
import hmac
import os
import re
import time

from aiohttp import web

from . import insights, stats
from .api_routes import ROUTES
from .share_routes import PUBLIC_FILES, ROUTES as SHARE_ROUTES
from .stats import SLEEP_NAMES
from .webcommon import CFG, DBK, STARTED, STATUS, db_of

STATIC = os.path.join(os.path.dirname(__file__), "static")
THEMES = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", "..", "themes"))


def _login_ok(header: str, user: str, password: str) -> bool:
    try:
        scheme, _, token = header.partition(" ")
        given_user, _, given_pw = base64.b64decode(token, validate=True).decode().partition(":")
    except (ValueError, UnicodeDecodeError):
        return False
    if scheme.lower() != "basic":
        return False
    # both compared, so timing does not reveal which one was wrong
    a = hmac.compare_digest(given_user.encode(), user.encode())
    b = hmac.compare_digest(given_pw.encode(), password.encode())
    return a and b


@web.middleware
async def guard(request: web.Request, handler):
    if request.path == "/healthz":
        return web.Response(text="ok")
    cfg = request.app[CFG]
    if cfg.web_ready and (request.path.startswith("/s/") or request.path in PUBLIC_FILES or request.path == f"/themes/{cfg.theme}.css"):
        return await handler(request)  # share pages check their own secret link code
    if not cfg.web_ready:
        return web.Response(status=503, text="Set NIGHTOWL_USERNAME and NIGHTOWL_PASSWORD to open the dashboard.")
    if not _login_ok(request.headers.get("Authorization", ""), cfg.web_user, cfg.web_password):
        await asyncio.sleep(1)  # slows password guessing
        return web.Response(status=401, headers={"WWW-Authenticate": 'Basic realm="NightOwl"'})
    return await handler(request)


def _label(row):
    return None if row is None else {**row, "sleep_name": SLEEP_NAMES.get(row["sleep"])}


async def status(request):
    app = request.app
    st, cfg = app[STATUS], app[CFG]
    latest = await asyncio.to_thread(db_of(request).latest)
    now = time.time()
    return web.json_response({
        "state": st.state, "detail": st.detail, "poll_seconds": cfg.poll_seconds,
        "test_running": st.fast_until > now,
        "backfill": st.backfill, "has_history": await asyncio.to_thread(db_of(request).has_history),
        "seconds_since_ok": None if st.last_ok is None else round(now - st.last_ok),
        "latest": _label(latest),
        "latest_age": None if latest is None else round(now - latest["ts"]),
    })


async def night(request):
    cfg = request.app[CFG]
    try:
        day = dt.date.fromisoformat(request.query["date"]) if "date" in request.query \
            else stats.current_night(time.time(), cfg.tz)
    except ValueError:
        raise web.HTTPBadRequest(text="date must be YYYY-MM-DD") from None
    db = db_of(request)
    data = await asyncio.to_thread(stats.night, db, day, cfg.tz)
    data["band"] = await asyncio.to_thread(insights.baseline, db, day, cfg.tz)
    data["bp_labels"] = insights.get_labels(db)
    return web.json_response(data)


async def trends(request):
    cfg = request.app[CFG]
    try:
        days = min(max(int(request.query.get("days", "14")), 1), 90)
    except ValueError:
        raise web.HTTPBadRequest(text="days must be a number") from None
    today = stats.current_night(time.time(), cfg.tz)
    return web.json_response(await asyncio.to_thread(stats.trends, db_of(request), days, today, cfg.tz))


def _theme(cfg) -> tuple[str, str]:
    """Theme name and file; an unknown name falls back to "night"."""
    path = os.path.join(THEMES, cfg.theme + ".css")
    return (cfg.theme, path) if os.path.isfile(path) else ("night", os.path.join(THEMES, "night.css"))


def _page_color(path: str) -> str:
    """The theme's --page color, reused for the browser bar and the app splash screen."""
    try:
        with open(path, encoding="utf-8") as f:
            m = re.search(r"--page:\s*(#[0-9a-fA-F]{3,8})", f.read())
    except OSError:
        m = None
    return m.group(1) if m else "#000000"


async def index(request):
    with open(os.path.join(STATIC, "index.html"), encoding="utf-8") as f:
        html = f.read()
    name, path = _theme(request.app[CFG])
    html = html.replace("{{THEME}}", name).replace("{{PAGE_COLOR}}", _page_color(path))
    return web.Response(text=html, content_type="text/html")


async def manifest(request):
    color = _page_color(_theme(request.app[CFG])[1])
    return web.json_response({
        "name": "NightOwl", "short_name": "NightOwl", "start_url": "/", "scope": "/",
        "display": "standalone", "background_color": color, "theme_color": color,
        "icons": [{"src": f"/static/icon-{n}.png", "sizes": f"{n}x{n}", "type": "image/png",
                   "purpose": "any maskable"} for n in (192, 512)],
    }, content_type="application/manifest+json")


def make_app(cfg, db, status_obj, started: float = 0.0) -> web.Application:
    app = web.Application(middlewares=[guard])
    app[CFG], app[DBK], app[STATUS], app[STARTED] = cfg, db, status_obj, started
    app.add_routes([
        web.get("/", index), web.get("/api/status", status),
        web.get("/api/night", night), web.get("/api/trends", trends),
        web.get("/manifest.webmanifest", manifest), *ROUTES, *SHARE_ROUTES,
        web.static("/static/", STATIC), web.static("/themes/", THEMES),
    ])
    return app
