"""Shared web helpers: app keys, database access, and the admin check for changes."""
from aiohttp import web

CFG, DBK, STATUS, STARTED = (web.AppKey("cfg"), web.AppKey("db"), web.AppKey("status"), web.AppKey("started"))
ROLE = web.RequestKey("role", str)  # "admin" or "guest", set after login


def db_of(request: web.Request):
    db = request.app[DBK]
    if db is None:
        raise web.HTTPServiceUnavailable(text="Storage is not available; see the container log.")
    return db


def require_admin(request: web.Request, write: bool = True) -> None:
    """Guests (view-only login) may read the dashboard but not change anything or see logs.
    Changes also need a custom header, which other websites cannot add to a request."""
    if request.get(ROLE) != "admin":
        raise web.HTTPForbidden(text="This login is view-only.")
    if write and request.headers.get("X-NightOwl") != "1":
        raise web.HTTPForbidden(text="Missing X-NightOwl header.")


async def json_body(request: web.Request) -> dict:
    try:
        data = await request.json()
    except ValueError:
        raise web.HTTPBadRequest(text="Body must be JSON.") from None
    if not isinstance(data, dict):
        raise web.HTTPBadRequest(text="Body must be a JSON object.")
    return data
