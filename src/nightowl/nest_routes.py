"""Routes for the Nest thermostat: set it up, pick one, forget it. The client secret and Google's permission are never sent to the page."""
import asyncio
import time

from aiohttp import web

from . import room
from .nest import TOLD, NestError
from .webcommon import NEST, db_of, json_body, require_admin


async def _view(request):
    n, s = request.app[NEST], request.app[NEST].saved
    last = await asyncio.to_thread(room.newest, db_of(request)) if n.connected else None
    return web.json_response({
        "project": s.get("project", ""), "client": s.get("client", ""), "ready": bool(s.get("secret")), "connected": n.connected, "link": n.link() if s.get("secret") else "",
        "devices": [{"name": t["name"], "label": t["label"]} for t in n.found], "device": s.get("device", ""), "error": n.error, "lost": n.error == TOLD["invalid_grant"],
        "f": last and last["f"], "age": last and max(0, round(time.time() - last["ts"])),
    })


async def nest_get(request):
    require_admin(request, write=False)
    return await _view(request)


async def nest_post(request):
    """One step at a time: {project, client, secret}, then {address} (where Google's permission page ended), then {device} when there is more than one, or {forget: true}."""
    require_admin(request)
    body, n = await json_body(request), request.app[NEST]
    try:
        if body.get("forget") is True:
            await n.forget()
        elif "address" in body:
            if not n.saved.get("secret"):
                raise NestError("Save the three codes from Google first.")
            await n.connect(body["address"])
        elif "device" in body:
            await n.choose(body["device"])
        else:
            await n.set_project(body.get("project"), body.get("client"), body.get("secret"))
    except NestError as err:
        raise web.HTTPBadRequest(text=str(err)) from None
    if n.connected:   # show at once whether it works; a problem is shown on the card
        await n.look()
        n.wake.set()
    return await _view(request)


ROUTES = [web.get("/api/nest", nest_get), web.post("/api/nest", nest_post)]
