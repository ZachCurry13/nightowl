"""Routes for the automatic backup settings and a back-up-now button."""
import asyncio
import datetime as dt
import re

from aiohttp import web

from . import autobackup
from .webcommon import CFG, db_of, json_body, require_admin


def _state(request) -> dict:
    db, cfg = db_of(request), request.app[CFG]
    files = autobackup.listing(autobackup.folder(cfg))
    return {"on": db.get_meta("backup_on") == "1", "time": db.get_meta("backup_time") or "03:00", "keep": int(db.get_meta("backup_keep") or 7),
            "count": len(files), "last": files[0] if files else None}


async def backup_get(request):
    require_admin(request, write=False)
    return web.json_response(await asyncio.to_thread(_state, request))


async def backup_post(request):
    require_admin(request)
    body, db = await json_body(request), db_of(request)
    if "time" in body and not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", str(body["time"])):
        raise web.HTTPBadRequest(text="time must look like 03:00")
    if "keep" in body and not (isinstance(body["keep"], int) and not isinstance(body["keep"], bool) and 1 <= body["keep"] <= 30):
        raise web.HTTPBadRequest(text="keep must be between 1 and 30")
    for key, meta in (("time", "backup_time"), ("keep", "backup_keep")):
        if key in body:
            await asyncio.to_thread(db.set_meta, meta, str(body[key]))
    if "on" in body:
        await asyncio.to_thread(db.set_meta, "backup_on", "1" if body["on"] is True else "0")
    return web.json_response(await asyncio.to_thread(_state, request))


async def backup_now(request):
    require_admin(request)
    cfg = request.app[CFG]
    try:
        await asyncio.to_thread(autobackup.save, db_of(request), autobackup.folder(cfg), dt.datetime.now(cfg.tz).date(), int(db_of(request).get_meta("backup_keep") or 7))
    except OSError as err:
        raise web.HTTPInsufficientStorage(text=f"Could not save the backup ({type(err).__name__}). Check that the data folder is writable.") from None
    return web.json_response(await asyncio.to_thread(_state, request))


ROUTES = [web.get("/api/autobackup", backup_get), web.post("/api/autobackup", backup_post), web.post("/api/autobackup/now", backup_now)]
