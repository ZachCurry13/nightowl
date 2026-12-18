"""Routes for the marks: what really happened, noted by hand."""
import asyncio
import time

from aiohttp import web

from . import marks
from .webcommon import db_of, json_body, require_admin


async def get(request):
    require_admin(request, write=False)
    return web.json_response({"marks": await asyncio.to_thread(marks.recent, db_of(request)), "positions": marks.POSITIONS, "ago": marks.AGO})


async def post(request):
    require_admin(request)
    body, db = await json_body(request), db_of(request)
    try:
        await asyncio.to_thread(marks.add, db, body.get("kind"), body.get("value"), body.get("ago", 0), time.time())
    except ValueError as e:
        raise web.HTTPBadRequest(text=str(e)) from None
    return web.json_response({"marks": await asyncio.to_thread(marks.recent, db)})


async def undo(request):
    require_admin(request)
    db = db_of(request)
    await asyncio.to_thread(marks.undo, db)
    return web.json_response({"marks": await asyncio.to_thread(marks.recent, db)})


ROUTES = [web.get("/api/marks", get), web.post("/api/marks", post), web.post("/api/marks/undo", undo)]
