"""Dashboard server: JSON data, session login, /healthz."""
import asyncio
import os
import datetime as dt
import time

from aiohttp import web

from . import __version__, auth, cache, camevents, estimate, feeding, home, home_routes, insights, marks, pages, restarts, stats
from .api_routes import ROUTES
from .secure import csp, headers_mw
from .ai_routes import PULLER
from .ai_routes import ROUTES as AI_ROUTES
from .ai_setup import Puller
from .backup_routes import ROUTES as BACKUP_ROUTES
from .compare_routes import ROUTES as COMPARE_ROUTES
from .event_routes import ROUTES as EVENT_ROUTES
from .extra_routes import ROUTES as EXTRA_ROUTES
from .key_routes import ROUTES as KEY_ROUTES
from .nudge_routes import ROUTES as NUDGE_ROUTES
from .people_routes import ROUTES as PEOPLE_ROUTES
from .push_routes import ROUTES as PUSH_ROUTES
from .session_routes import ROUTES as SESSION_ROUTES
from .share_routes import ROUTES as SHARE_ROUTES
from . import liveinfo, nest, nest_routes, room, soundlog, sound_routes
from .owlet import TokenStore
from .postest_routes import ROUTES as POSTEST_ROUTES
from .charger_routes import ROUTES as CHARGER_ROUTES
from .mark_routes import ROUTES as MARK_ROUTES
from . import cam_routes
from .room_routes import ROUTES as ROOM_ROUTES
from .pack_routes import ROUTES as PACK_ROUTES
from .stats import SLEEP_NAMES
from .webcommon import CFG, DBK, NEST, STARTED, STATUS, db_of


def _label(row):
    return None if row is None else {**row, "sleep_name": SLEEP_NAMES.get(row["sleep"])}


async def status(request):
    app = request.app
    st, cfg = app[STATUS], app[CFG]
    latest = await asyncio.to_thread(db_of(request).latest)
    now = time.time()
    db = db_of(request)
    extra = await asyncio.to_thread(liveinfo.compute, db, now, cfg.tz)
    return web.json_response({
        **extra, "room": await asyncio.to_thread(room.now_text, db, stats.current_night(now, cfg.tz).isoformat(), now, app[NEST].connected),
        "version": __version__, "state": st.state, "detail": st.detail, "poll_seconds": cfg.poll_seconds,
        "test_running": st.fast_until > now,
        "backfill": st.backfill, "has_history": await asyncio.to_thread(db_of(request).has_history),
        "seconds_since_ok": None if st.last_ok is None else round(now - st.last_ok),
        "latest": _label(feeding.apply(db, [latest])[0] if latest else None), "estimate": await asyncio.to_thread(estimate.current, db, now),
        "latest_age": None if latest is None else round(now - latest["ts"]),
        "position": await asyncio.to_thread(insights.position_now, db, latest, now, cfg.tz),
    })


async def night(request):
    cfg = request.app[CFG]
    try:
        day = dt.date.fromisoformat(request.query["date"]) if "date" in request.query \
            else stats.current_night(time.time(), cfg.tz)
    except ValueError:
        raise web.HTTPBadRequest(text="date must be YYYY-MM-DD") from None
    db, start_end = db_of(request), stats.night_window(day, cfg.tz)
    labels = await asyncio.to_thread(lambda: insights.get_labels(db, insights.foot_of(db, day, cfg.tz)))   # what the sock's codes mean depends on the foot

    def compute():
        data = stats.night(db, day, cfg.tz)
        data["band"] = insights.baseline(db, day, cfg.tz)
        data["bp_labels"] = labels
        data["gaps"] = restarts.gaps([p["t"] for p in data["series"]], restarts.recent(db, 100))
        data["sound"] = soundlog.within(db, *start_end)
        data["room"] = room.text(db, day.isoformat(), *([data["series"][i]["t"] for i in (0, -1)] if data["series"] else ()))   # while the sock was on
        data["estimate"] = estimate.label_rows(db.between(*start_end), estimate.levels(db, time.time()))   # one label per series point, same readings
        data["marks"] = marks.between(db, *start_end)
        data["cam"] = camevents.between(db, *start_end)
        return data

    # the usual-range band looks 14 nights back, so the cached copy covers that span too
    text = await asyncio.to_thread(request.app[cache.CACHE].get_json, db, ("night", day), start_end[0] - 14 * 86400, start_end[1],
                                   compute, str(labels) + (db.get_meta("restarts") or "") + (db.get_meta("sound_log") or "")
                                   + (db.get_meta("marks_rev") or "") + (db.get_meta("cam_rev") or "") + (db.get_meta("room_lo") or "") + (db.get_meta("room_hi") or "") + (db.get_meta(f"room_{day.isoformat()}") or ""))
    return cache.json_response(text)


async def trends(request):
    cfg = request.app[CFG]
    try:
        days = min(max(int(request.query.get("days", "14")), 1), 90)
    except ValueError:
        raise web.HTTPBadRequest(text="days must be a number") from None
    today, db = stats.current_night(time.time(), cfg.tz), db_of(request)
    start = stats.night_window(today - dt.timedelta(days=days), cfg.tz)[0]
    text = await asyncio.to_thread(request.app[cache.CACHE].get_json, db, ("trends", days, today), start,
                                   stats.night_window(today, cfg.tz)[1], lambda: stats.trends(db, days, today, cfg.tz), db.get_meta("marks_rev") or "")   # a feeding noted by hand changes the totals
    return cache.json_response(text)


async def index(request):
    resp = pages.render(request, "index.html", versioned=True)
    resp.headers["Content-Security-Policy"] = csp(await asyncio.to_thread(home_routes.page_opened, request))
    return resp


async def service_worker(request):
    """Public (the browser fetches it before sign-in works for the worker); it holds no data."""
    with open(os.path.join(pages.STATIC, "sw.js"), "rb") as f:   # the release number is put in, so every release installs a new worker with its own offline copy
        return web.Response(body=f.read().replace(b"{{VERSION}}", __version__.encode()), content_type="application/javascript", headers={"Cache-Control": "no-cache"})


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
    auth.install(app, cfg, db)
    home.install(app)
    app[cache.CACHE] = cache.ResultCache()
    app[PULLER] = Puller()
    app[CFG], app[DBK], app[STATUS], app[STARTED] = cfg, db, status_obj, started
    sound_routes.install(app, cfg, db)
    cam_routes.install(app, db, cfg.ollama_url)
    app[NEST] = nest.Nest(db, TokenStore(os.path.join(cfg.config_dir, "nest.json")))
    app.add_routes([
        web.get("/", index), web.get("/api/status", status),
        web.get("/api/night", night), web.get("/api/trends", trends),
        web.get("/manifest.webmanifest", manifest), *ROUTES, *SHARE_ROUTES, *KEY_ROUTES, *COMPARE_ROUTES, *AI_ROUTES, *EXTRA_ROUTES, *NUDGE_ROUTES, *PUSH_ROUTES, *EVENT_ROUTES, *sound_routes.ROUTES, *PACK_ROUTES, *ROOM_ROUTES, *nest_routes.ROUTES, *POSTEST_ROUTES, *CHARGER_ROUTES, *MARK_ROUTES, *cam_routes.ROUTES, *BACKUP_ROUTES, *SESSION_ROUTES, *PEOPLE_ROUTES, *home_routes.ROUTES, web.get("/sw.js", service_worker), *auth.ROUTES,
        web.static(f"/static/v/{__version__}/", pages.STATIC), web.static("/static/", pages.STATIC), web.static(f"/themes/v/{__version__}/", pages.THEMES), web.static("/themes/", pages.THEMES),
    ])
    return app
