"""Routes for going straight to the server at home: its address there, the pass for a page, and the answer that shows it really is this server."""
import asyncio
import re
import secrets
import time

from aiohttp import web

from . import home
from .auth import SESSIONS, cookie_name
from .webcommon import CFG, DBK, db_of, json_body, require_admin, text_of


async def state_get(request):
    require_admin(request, write=False)
    db = db_of(request)
    url, seen = await asyncio.to_thread(lambda: (db.get_meta("home_url") or "", db.get_meta("home_seen") or ""))
    return web.json_response({"url": url, "seen": seen, "here": home.direct(request)})


async def address_post(request):
    require_admin(request)
    try:
        url = home.clean(text_of(await json_body(request), "url", 200))
    except ValueError as err:
        raise web.HTTPBadRequest(text=str(err)) from None
    await asyncio.to_thread(db_of(request).set_meta, "home_url", url)
    return web.json_response({"url": url})


async def pass_post(request):
    """For a signed-in page: where the server is at home, a question with its answer to recognize it by, and the pass to send only after that."""
    require_admin(request)
    own, sign_in, origin = request.app[home.HOME], request.app[SESSIONS].key(request.cookies.get(cookie_name(request.app[CFG]))), request.headers.get("Origin")
    url = await asyncio.to_thread(db_of(request).get_meta, "home_url")
    if not (url and sign_in and origin):
        return web.json_response({"url": ""})
    own.origins.add(origin)
    nonce, (token, ends) = secrets.token_hex(16), own.give(sign_in, time.time())
    return web.json_response({"url": url, "nonce": nonce, "proof": own.sign("hello", nonce), "token": token, "ends": ends, "reads": sorted(home.READS)})


async def hello(request):
    """Open to anyone on the home network, and only there: elsewhere someone could fetch the right answer here and pretend to be this server."""
    nonce = request.query.get("n", "")
    if not home.direct(request) or not re.fullmatch(r"[0-9a-f]{32}", nonce):
        raise web.HTTPNotFound()
    return web.json_response({"proof": request.app[home.HOME].sign("hello", nonce)})


def page_opened(request) -> list[str]:
    """The home addresses this page may ask. A page opened at one of them shows which it is, so nobody has to look it up."""
    db = request.app[DBK]
    if db is None:
        return []
    url, seen = db.get_meta("home_url") or "", db.get_meta("home_seen") or ""
    if home.direct(request) and not re.match(r"(localhost|127\.)", request.host):
        try:
            here = home.clean(f"{request.scheme}://{request.host}")
        except ValueError:
            here = seen
        if here != seen and not db.read_only:
            db.set_meta("home_seen", here)
            seen = here
    return list(dict.fromkeys(u for u in (url, seen) if u))


ROUTES = [web.get("/api/home", state_get), web.post("/api/home", address_post), web.post("/api/home/pass", pass_post), web.get(home.HELLO, hello)]
