"""Routes for "stay signed in": on or off, for how many days, and sign out everywhere."""
import asyncio

from aiohttp import web

from .auth import SESSIONS, cookie_name, person_of
from .webcommon import CFG, db_of, json_body, require_admin


def _state(request) -> dict:
    db, s = db_of(request), request.app[SESSIONS]
    return {"on": db.get_meta("stay_on") != "0", "days": s.days()}


async def session_get(request):
    require_admin(request, write=False)
    return web.json_response(await asyncio.to_thread(_state, request))


async def session_post(request):
    require_admin(request)
    body, db = await json_body(request), db_of(request)
    if "days" in body:
        if not (isinstance(body["days"], int) and not isinstance(body["days"], bool) and 1 <= body["days"] <= 90):
            raise web.HTTPBadRequest(text="days must be between 1 and 90")
        await asyncio.to_thread(db.set_meta, "stay_days", str(body["days"]))
    if "on" in body:
        await asyncio.to_thread(db.set_meta, "stay_on", "1" if body["on"] is True else "0")
        if body["on"] is not True:   # turning it off also forgets what was saved; this browser keeps working until a restart
            await asyncio.to_thread(db.run, "DELETE FROM sessions")
    return web.json_response(await asyncio.to_thread(_state, request))


async def signout_all(request):
    require_admin(request)
    await asyncio.to_thread(request.app[SESSIONS].clear, person_of(request))   # the account from the settings file: everyone; someone else: their own devices
    resp = web.json_response({"ok": True})
    resp.del_cookie(cookie_name(request.app[CFG]), path="/")
    return resp


ROUTES = [web.get("/api/session", session_get), web.post("/api/session", session_post), web.post("/api/session/signout-all", signout_all)]
