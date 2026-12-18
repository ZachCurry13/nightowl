"""Routes for the guided position test."""
import asyncio
import time

from aiohttp import web

from . import insights, positiontest as pt, stats
from .webcommon import CFG, STATUS, db_of, json_body, require_admin


def _state(db, tz, now) -> dict:
    last = (pt.runs(db) or [None])[-1]
    return {"steps": pt.STEPS, "holds": pt.HOLDS, "now": now, "active": pt.active(db, now) is not None,
            "default_foot": insights.foot_of(db, stats.current_night(now, tz), tz), "run": last, "analysis": pt.analyze(db, last) if last else None}


async def get(request):
    require_admin(request, write=False)
    return web.json_response(await asyncio.to_thread(_state, db_of(request), request.app[CFG].tz, time.time()))


async def post(request):
    require_admin(request)
    body, db, now = await json_body(request), db_of(request), time.time()
    try:
        act = body.get("action")
        if act == "start":
            await asyncio.to_thread(pt.start, db, request.app[STATUS], body.get("foot"), body.get("hold"), now)
        elif act == "ready":
            await asyncio.to_thread(pt.ready, db, now)
        elif act == "finish":
            await asyncio.to_thread(pt.finish, db, request.app[STATUS], now)
        else:
            raise pt.TestError("Unknown action")
    except pt.TestError as e:
        raise web.HTTPBadRequest(text=str(e))
    return web.json_response(await asyncio.to_thread(_state, db, request.app[CFG].tz, time.time()))


ROUTES = [web.get("/api/postest", get), web.post("/api/postest", post)]
