"""Dashboard server: JSON data, session login, /healthz."""
import asyncio
import datetime as dt
import time

from aiohttp import web

from . import auth, insights, pages, stats
from .api_routes import ROUTES
from .secure import headers_mw
from .share_routes import ROUTES as SHARE_ROUTES
from .stats import SLEEP_NAMES
from .webcommon import CFG, DBK, STARTED, STATUS, db_of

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


async def index(request):
    return pages.render(request, "index.html")


async def manifest(request):
    color = pages.page_color(pages.theme_of(request.app[CFG])[1])
    return web.json_response({
        "name": "NightOwl", "short_name": "NightOwl", "start_url": "/", "scope": "/",
        "display": "standalone", "background_color": color, "theme_color": color,
        "icons": [{"src": f"/static/icon-{n}.png", "sizes": f"{n}x{n}", "type": "image/png",
                   "purpose": "any maskable"} for n in (192, 512)],
    }, content_type="application/manifest+json")


def make_app(cfg, db, status_obj, started: float = 0.0) -> web.Application:
    app = web.Application(middlewares=[headers_mw, auth.guard], client_max_size=64 * 1024)
    auth.install(app, cfg.session_days)
    app[CFG], app[DBK], app[STATUS], app[STARTED] = cfg, db, status_obj, started
    app.add_routes([
        web.get("/", index), web.get("/api/status", status),
        web.get("/api/night", night), web.get("/api/trends", trends),
        web.get("/manifest.webmanifest", manifest), *ROUTES, *SHARE_ROUTES, *auth.ROUTES,
        web.static("/static/", pages.STATIC), web.static("/themes/", pages.THEMES),
    ])
    return app
