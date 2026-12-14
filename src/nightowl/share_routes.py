"""Routes for making, listing and revoking share links, the month review, and the public share pages."""
import asyncio
import datetime as dt
import time
from pathlib import Path

from aiohttp import web

from . import review, shares, stats
from .webcommon import CFG, db_of, json_body, require_admin

PAGE = Path(__file__).parent / "static" / "share.html"
MISS_LIMIT, MISS_WINDOW = 20, 600
_misses: dict[str, list[float]] = {}   # per address; resets on restart (shortcut: in memory only)
KEEP = ("t", "hr", "ox", "sleep", "skin", "movement")


def _month(request, text) -> tuple[int, int]:
    try:
        return review.parse_month(str(text))
    except ValueError as err:
        raise web.HTTPBadRequest(text=str(err)) from None


async def review_get(request):
    require_admin(request, write=False)
    cfg = request.app[CFG]
    default = stats.current_night(time.time(), cfg.tz).strftime("%Y-%m")
    year, month = _month(request, request.query.get("month", default))
    return web.json_response(await asyncio.to_thread(review.month_review, db_of(request), year, month, cfg.tz))


def _snapshot(db, cfg, body) -> tuple[str, str, dict]:
    if body.get("kind") == "review":
        year, month = review.parse_month(str(body.get("month")))
        title = dt.date(year, month, 1).strftime("%B %Y") + " in review"
        data = review.month_review(db, year, month, cfg.tz)
        if not data["enough"]:
            raise shares.ShareError("Not enough nights with data in that month to share a review")
        return "review", title, data
    day = dt.date.fromisoformat(str(body.get("date")))
    data = stats.night(db, day, cfg.tz)
    data["series"] = [{k: p[k] for k in KEEP} for p in data["series"]]
    return "night", "Night of " + day.strftime("%b %-d"), data


async def shares_post(request):
    require_admin(request)
    body, db, cfg = await json_body(request), db_of(request), request.app[CFG]
    try:
        kind, title, data = await asyncio.to_thread(_snapshot, db, cfg, body)
        share_id, token = await asyncio.to_thread(shares.create, db, kind, title, data, int(body.get("days", 7)))
    except (ValueError, TypeError) as err:  # ShareError is a ValueError
        raise web.HTTPBadRequest(text=str(err)) from None
    return web.json_response({"id": share_id, "path": f"/s/{token}"})


async def shares_get(request):
    require_admin(request, write=False)
    return web.json_response(await asyncio.to_thread(shares.active, db_of(request)))


async def shares_revoke(request):
    require_admin(request)
    try:
        sid = int(request.match_info["id"])
    except ValueError:
        raise web.HTTPBadRequest(text="Bad id.") from None
    return web.json_response({"revoked": await asyncio.to_thread(shares.revoke, db_of(request), sid)})


def _quiet(request: web.Request) -> None:
    now, who = time.time(), request.remote or "?"
    recent = [t for t in _misses.get(who, []) if now - t < MISS_WINDOW]
    _misses[who] = recent
    if len(recent) >= MISS_LIMIT:
        raise web.HTTPTooManyRequests(text="Too many wrong links. Try again later.")


async def _find(request):
    _quiet(request)
    found = await asyncio.to_thread(shares.lookup, db_of(request), request.match_info["token"])
    if found is None:
        _misses.setdefault(request.remote or "?", []).append(time.time())
        await asyncio.sleep(1)
        raise web.HTTPNotFound(text="This link does not exist or has expired.")
    return found


_HEADERS = {"Cache-Control": "no-store", "X-Robots-Tag": "noindex", "Referrer-Policy": "no-referrer"}


async def share_page(request):
    await _find(request)
    html = PAGE.read_text(encoding="utf-8").replace("{{THEME}}", request.app[CFG].theme)
    return web.Response(text=html, content_type="text/html", headers=_HEADERS)


async def share_data(request):
    return web.json_response(await _find(request), headers=_HEADERS)


ROUTES = [
    web.get("/api/review", review_get),
    web.get("/api/shares", shares_get), web.post("/api/shares", shares_post), web.post("/api/shares/{id}/revoke", shares_revoke),
    web.get("/s/{token}", share_page), web.get("/s/{token}/data", share_data),
]
PUBLIC_FILES = tuple(f"/static/{n}" for n in ("style.css", "charts.js", "share.js", "slides.js", "format.js"))   # the share page needs these without a login
