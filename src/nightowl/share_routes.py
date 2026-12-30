"""Routes for making, listing and revoking share links, the month review, and the public share pages."""
import asyncio
import datetime as dt
import time

from aiohttp import web

from . import cache, insights, pages, review, shares, stats
from .secure import client_ip
from .webcommon import CFG, db_of, json_body, require_admin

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
    db, py, pm = db_of(request), year - (month == 1), month - 1 or 12   # the review also looks at the month before
    start = stats.night_window(review.month_days(py, pm)[0], cfg.tz)[0]
    end = stats.night_window(review.month_days(year, month)[-1], cfg.tz)[1]
    text = await asyncio.to_thread(request.app[cache.CACHE].get_json, db, ("review", year, month), start, end,
                                   lambda: review.month_review(db, year, month, cfg.tz), db.get_meta("marks_rev") or "")
    return cache.json_response(text)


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
    labels = insights.get_labels(db, insights.foot_of(db, day, cfg.tz))
    keep = KEEP + ("bp",) if labels else KEEP   # the position code goes out only once the user has labeled codes
    data["series"] = [{k: p[k] for k in keep} for p in data["series"]]
    data["skin_unit"] = db.get_meta("skin_unit") or "celsius"   # a viewer is not signed in, so the copy carries the unit
    data["bp_labels"] = labels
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
    now, who = time.time(), client_ip(request)
    recent = [t for t in _misses.get(who, []) if now - t < MISS_WINDOW]
    _misses[who] = recent
    if len(recent) >= MISS_LIMIT:
        raise web.HTTPTooManyRequests(text="Too many wrong links. Try again later.")


async def _find(request):
    _quiet(request)
    found = await asyncio.to_thread(shares.lookup, db_of(request), request.match_info["token"])
    if found is None:
        _misses.setdefault(client_ip(request), []).append(time.time())
        await asyncio.sleep(1)
        raise web.HTTPNotFound(text="This link does not exist or has expired.")
    return found


_HEADERS = {"Cache-Control": "no-store", "X-Robots-Tag": "noindex", "Referrer-Policy": "no-referrer"}


async def share_page(request):
    await _find(request)
    resp = pages.render(request, "share.html", versioned=True)   # a CDN may cache plain /static/ files for hours
    resp.headers.update(_HEADERS)
    return resp


async def share_data(request):
    return web.json_response(await _find(request), headers=_HEADERS)


ROUTES = [
    web.get("/api/review", review_get),
    web.get("/api/shares", shares_get), web.post("/api/shares", shares_post), web.post("/api/shares/{id}/revoke", shares_revoke),
    web.get("/s/{token}", share_page), web.get("/s/{token}/data", share_data),
]
PUBLIC_FILES = tuple(f"/static/{n}" for n in ("style.css", "parts.css", "material.css", "charts.js", "nightchart.js", "readout.js", "nightcards.js", "share.js", "slides.js", "format.js"))   # the share page needs these without a login
