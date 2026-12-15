"""Routes for the phone-nudge settings and a test message."""
import asyncio
import re

from aiohttp import web

from . import nudges
from .webcommon import db_of, json_body, require_admin


def _state(db) -> dict:
    return {"on": db.get_meta("nudge_on") == "1", "url_set": bool(db.get_meta("nudge_url")), "battery": int(db.get_meta("nudge_battery") or nudges.BATTERY_LOW),
            "silent_min": int(db.get_meta("nudge_silent_min") or nudges.SILENT_MIN),
            "quiet_on": db.get_meta("quiet_on") == "1", "quiet_from": db.get_meta("quiet_from") or "21:00", "quiet_to": db.get_meta("quiet_to") or "06:00",
            "skin_alert": db.get_meta("skin_alert") == "1", "summary_on": db.get_meta("summary_on") == "1", "summary_time": db.get_meta("summary_time") or "07:30"}   # the address itself is never sent back: it may hold a secret topic


async def nudges_get(request):
    require_admin(request, write=False)
    return web.json_response(await asyncio.to_thread(_state, db_of(request)))


async def nudges_post(request):
    require_admin(request)
    body, db = await json_body(request), db_of(request)
    try:
        if body.get("url"):
            await asyncio.to_thread(db.set_meta, "nudge_url", nudges.clean_url(body["url"]))
        for key, meta, low, high in (("battery", "nudge_battery", 5, 50), ("silent_min", "nudge_silent_min", 10, 240)):
            if key in body:
                value = int(body[key])
                if not low <= value <= high:
                    raise ValueError(f"{key} must be between {low} and {high}")
                await asyncio.to_thread(db.set_meta, meta, str(value))
        for key in ("quiet_from", "quiet_to", "summary_time"):
            if key in body:
                if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", str(body[key])):
                    raise ValueError(f"{key} must look like 21:00")
                await asyncio.to_thread(db.set_meta, key, body[key])
    except (ValueError, TypeError) as err:
        raise web.HTTPBadRequest(text=str(err)) from None
    for key in ("quiet_on", "summary_on", "skin_alert"):
        if key in body:
            await asyncio.to_thread(db.set_meta, key, "1" if body[key] is True else "0")
    if "on" in body:
        await asyncio.to_thread(db.set_meta, "nudge_on", "1" if body["on"] is True else "0")
    return web.json_response(await asyncio.to_thread(_state, db))


async def nudges_test(request):
    require_admin(request)
    url = db_of(request).get_meta("nudge_url")
    if not url:
        raise web.HTTPBadRequest(text="Add a push address first.")
    try:
        await nudges.send(url, "This is a test message from NightOwl.")
    except Exception as err:
        raise web.HTTPFailedDependency(text=f"Test failed: {type(err).__name__}") from None
    return web.json_response({"sent": True})


ROUTES = [web.get("/api/nudges", nudges_get), web.post("/api/nudges", nudges_post), web.post("/api/nudges/test", nudges_test)]
