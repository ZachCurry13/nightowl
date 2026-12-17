"""Routes for the charger setting and the list of times readings stopped."""
import asyncio

from aiohttp import web

from . import charger, stalls
from .webcommon import db_of, json_body, require_admin


def _state(db) -> dict:
    return {**charger.settings(db), "stalls": stalls.load(db)[-10:][::-1]}


async def charger_get(request):
    require_admin(request, write=False)
    return web.json_response(await asyncio.to_thread(_state, db_of(request)))


async def charger_post(request):
    require_admin(request)
    body, db = await json_body(request), db_of(request)
    try:
        await asyncio.to_thread(charger.save, db, body)
    except (ValueError, TypeError) as err:
        raise web.HTTPBadRequest(text=str(err)) from None
    return web.json_response(await asyncio.to_thread(_state, db))


ROUTES = [web.get("/api/charger", charger_get), web.post("/api/charger", charger_post)]
