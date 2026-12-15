"""Routes for the hand-typed nursery temperature."""
import asyncio

from aiohttp import web

from . import room
from .webcommon import db_of, json_body, require_admin


def _state(db, date) -> dict:
    return {"usual": room.get_usual(db), "night": room.get_night(db, date) if date else None}


async def room_get(request):
    require_admin(request, write=False)
    return web.json_response(await asyncio.to_thread(_state, db_of(request), request.query.get("date")))


async def room_post(request):
    require_admin(request)
    body, db = await json_body(request), db_of(request)
    try:
        if "usual" in body:
            u = body["usual"] or {}
            await asyncio.to_thread(room.set_usual, db, u.get("lo"), u.get("hi"))
        if "night" in body:
            await asyncio.to_thread(room.set_night, db, body.get("date"), body["night"])
    except (ValueError, TypeError) as err:
        raise web.HTTPBadRequest(text=str(err)) from None
    return web.json_response(await asyncio.to_thread(_state, db, body.get("date")))


ROUTES = [web.get("/api/room", room_get), web.post("/api/room", room_post)]
