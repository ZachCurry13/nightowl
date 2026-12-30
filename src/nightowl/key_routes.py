"""Routes for making and revoking access keys (signed in), and the read-only data a key can fetch (key only)."""
import asyncio
import datetime as dt
import json
import time

from aiohttp import web

from . import camposes, changes, charger, fieldactivity, insights, keys, marks, notes, positiontest, prewake, reports, restarts, rhythm, room, scoring, signal_test, stalls, stats
from .auth import LOGINS
from .logstore import scrub
from .secure import client_ip
from .webcommon import CFG, NEST, STARTED, STATUS, db_of, json_body, require_admin

PREFIX = "/api/access/"   # reachable without a login cookie; every handler below checks the key itself


async def keys_get(request):
    require_admin(request, write=False)
    return web.json_response(await asyncio.to_thread(keys.active, db_of(request)))


async def keys_post(request):
    require_admin(request)
    body = await json_body(request)
    scopes = body.get("scopes", [])
    try:
        if not isinstance(scopes, list):
            raise keys.AccessKeyError("scopes must be a list")
        key_id, key = await asyncio.to_thread(keys.create, db_of(request), str(body.get("name", "")), scopes, int(body.get("days", 30)))
    except (ValueError, TypeError) as err:  # AccessKeyError is a ValueError
        raise web.HTTPBadRequest(text=str(err)) from None
    return web.json_response({"id": key_id, "key": key})   # shown once; only its hash is kept


async def keys_revoke(request):
    require_admin(request)
    try:
        key_id = int(request.match_info["id"])
    except ValueError:
        raise web.HTTPBadRequest(text="Bad id.") from None
    return web.json_response({"revoked": await asyncio.to_thread(keys.revoke, db_of(request), key_id)})


async def _key(request, scope: str = "diagnostics") -> dict:
    """The key record for this request, or an error. Wrong keys count against the same lockout as wrong passwords."""
    logins, who = request.app[LOGINS], client_ip(request)
    wait = logins.retry_after(who)
    if wait:
        raise web.HTTPTooManyRequests(text="Too many tries.", headers={"Retry-After": str(wait)})
    auth = request.headers.get("Authorization", "")
    found = await asyncio.to_thread(keys.lookup, db_of(request), auth[7:].strip()[:200]) if auth.startswith("Bearer ") else None
    if found is None:
        logins.fail(who)
        await asyncio.sleep(1)
        raise web.HTTPUnauthorized(text="Missing, wrong, revoked or expired key.", headers={"WWW-Authenticate": "Bearer"})
    if scope not in found["scopes"]:
        raise web.HTTPForbidden(text=f"This key does not have the {scope} scope.")
    return found


def _diagnostics(request) -> dict:
    app, db, now = request.app, db_of(request), time.time()
    out = reports.build_bundle(app[CFG], db, app[STATUS], app[STARTED], now)
    out["signal_tests"] = [signal_test.describe(db, t, now) for t in db.list_tests(10)]
    open_reports = []
    for r in db.list_reports(limit=10):
        full = db.get_report(r["id"])
        bundle = json.loads(full["bundle"])
        bundle["recent_log"] = bundle.get("recent_log", [])[-60:]
        open_reports.append({**r, "bundle": bundle})
    out["open_reports"] = open_reports
    today = stats.current_night(now, app[CFG].tz)
    out["body_position"] = {"start_of_sleep": insights.start_of_sleep_codes(db, today, app[CFG].tz), "by_code": insights.code_profile(db, today, app[CFG].tz),
                            "labels": insights.get_labels(db), "labels_by_foot": {f: insights.get_labels(db, f) for f in ("left", "right")}, "learned_from_camera": camposes.learned(db, now, app[CFG].tz), "recent_codes": insights.recent_codes(db, now),
                            "by_code_and_foot": {f: insights.code_profile(db, today, app[CFG].tz, foot=f) for f in ("left", "right")}}   # [time, code, movement, sleep] for the last 90 minutes
    out["field_activity"] = fieldactivity.activity(db, now)   # how often each sock field changes (last 12 hours)
    out["position_tests"] = [positiontest.analyze(db, r) for r in positiontest.runs(db)[-3:]]
    out["charger"] = charger.settings(db)
    out["nest"] = {"connected": app[NEST].connected, "error": scrub(app[NEST].error, []), "newest": room.newest(db)}   # Google's own words can name the project
    out["marks"] = marks.recent(db, 60)   # what really happened, noted by hand (newest first)
    out["sleep_scores"] = scoring.scores(db, now)   # the sock and the NightOwl guess against the marks
    out["pre_waking"] = prewake.summary(db, now)   # the 30 minutes before each recent waking
    out["stalls"] = stalls.load(db)[-30:]   # when Owlet stopped sending new readings (unix seconds)
    out["restarts"] = restarts.recent(db, 20)   # when NightOwl started, newest last (unix seconds)
    out["night_notes"] = notes.get(db, (today - dt.timedelta(days=30)).isoformat(), today.isoformat())
    try:
        out["owlet_properties"] = json.loads(db.get_meta("property_probe") or "[]")   # names and shapes only, never values
    except ValueError:
        out["owlet_properties"] = []
    return out


async def access_diagnostics(request):
    await _key(request)
    return web.json_response(await asyncio.to_thread(_diagnostics, request))


async def access_summaries(request):
    await _key(request, "summaries")
    cfg, db = request.app[CFG], db_of(request)
    try:
        days = min(max(int(request.query.get("days", "30")), 1), 90)
    except ValueError:
        raise web.HTTPBadRequest(text="days must be a number") from None
    today = stats.current_night(time.time(), cfg.tz)
    return web.json_response(await asyncio.to_thread(stats.trends, db, days, today, cfg.tz))


async def access_clear(request):
    await _key(request, "clear")
    try:
        report_id = int(request.match_info["id"])
    except ValueError:
        raise web.HTTPBadRequest(text="Bad id.") from None
    return web.json_response({"cleared": await asyncio.to_thread(db_of(request).clear_report, report_id)})


async def access_rhythm(request):
    """The sleep and feeding rhythm and the week-versus-week changes: patterns only, no readings. Needs the summaries scope."""
    await _key(request, "summaries")
    cfg, db = request.app[CFG], db_of(request)
    today = stats.current_night(time.time(), cfg.tz)
    return web.json_response({"rhythm": await asyncio.to_thread(rhythm.summary, db, today, cfg.tz), "changes": await asyncio.to_thread(changes.compare, db, today, cfg.tz)})


ROUTES = [
    web.get("/api/keys", keys_get), web.post("/api/keys", keys_post), web.post("/api/keys/{id}/revoke", keys_revoke),
    web.get(PREFIX + "diagnostics", access_diagnostics), web.get(PREFIX + "summaries", access_summaries), web.get(PREFIX + "rhythm", access_rhythm),
    web.post(PREFIX + "reports/{id}/clear", access_clear),
]
