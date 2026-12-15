"""Routes for the events-to-other-apps settings and a test event."""
import asyncio

from aiohttp import web

from . import events
from .webcommon import db_of, json_body, require_admin


async def events_get(request):
    require_admin(request, write=False)
    return web.json_response(await asyncio.to_thread(events.get, db_of(request)))   # the address itself is never sent back: it may hold a secret


async def events_post(request):
    require_admin(request)
    body, db = await json_body(request), db_of(request)
    try:
        changes = events.clean(body)
    except ValueError as err:
        raise web.HTTPBadRequest(text=str(err)) from None
    for k, v in changes.items():
        await asyncio.to_thread(db.set_meta, f"ev_{k}", v)
    return web.json_response(await asyncio.to_thread(events.get, db))


async def events_test(request):
    require_admin(request)
    if not await events.fire(db_of(request), "test", force=True):
        raise web.HTTPFailedDependency(text="Not sent. Save an address first, and check that it answers.")
    return web.json_response({"sent": True})


ROUTES = [web.get("/api/events", events_get), web.post("/api/events", events_post), web.post("/api/events/test", events_test)]
