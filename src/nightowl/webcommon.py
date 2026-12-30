"""Shared web helpers: app keys, database access, and the admin check for changes."""
from aiohttp import web

CFG, DBK, STATUS, STARTED = (web.AppKey("cfg"), web.AppKey("db"), web.AppKey("status"), web.AppKey("started"))
CAM = web.AppKey("camera_watcher")
NEST = web.AppKey("nest")


def db_of(request: web.Request):
    db = request.app[DBK]
    if db is None:
        raise web.HTTPServiceUnavailable(text="Storage is not available; see the container log.")
    return db


def require_admin(request: web.Request, write: bool = True) -> None:
    """Changes need a custom header, which other websites cannot add to a request."""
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


def text_of(body: dict, key: str, limit: int) -> str:
    """A text from a request, cut at the limit. Half characters (JSON allows them) become question marks, or every later use would fail on them."""
    return str(body.get(key, ""))[:limit].encode(errors="replace").decode()


async def read_limited(stream, limit: int) -> bytes:
    """All the stream holds, up to limit + 1 bytes (one more than the limit, so a caller can tell it was too long).
    A single read(n) may return less than is there, which silently cut large uploads short."""
    out = bytearray()
    while len(out) <= limit:
        chunk = await stream.read(min(65536, limit + 1 - len(out)))
        if not chunk:
            break
        out += chunk
    return bytes(out)
