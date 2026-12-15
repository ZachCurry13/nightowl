"""Routes for the free sounds: start a download, remove one. The page polls /api/sound for progress."""
import asyncio
import os

from aiohttp import web

from . import soundpack
from .sound_routes import PLAYER, state_of
from .webcommon import db_of, json_body, require_admin


async def pack_install(request):
    require_admin(request)
    item = soundpack.get(str((await json_body(request)).get("id", "")))
    if not item:
        raise web.HTTPBadRequest(text="Unknown sound")
    request.app[PLAYER].install(item)
    return web.json_response(await asyncio.to_thread(state_of, request))


async def pack_remove(request):
    require_admin(request)
    item = soundpack.get(str((await json_body(request)).get("id", "")))
    if not item:
        raise web.HTTPBadRequest(text="Unknown sound")
    p, db = request.app[PLAYER], db_of(request)
    p.jobs.pop(item["id"], None)
    path = soundpack.path_for(p.folder, item["id"])
    if os.path.exists(path):
        os.remove(path)
    if db.get_meta("sound_name") == f"pack-{item['id']}":
        await asyncio.to_thread(db.set_meta, "sound_name", "pink")   # the chosen sound is gone: back to the default
    return web.json_response(await asyncio.to_thread(state_of, request))


ROUTES = [web.post("/api/sound/pack", pack_install), web.post("/api/sound/pack/remove", pack_remove)]
