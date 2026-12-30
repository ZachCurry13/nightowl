"""Routes for phone notifications (subscribe, unsubscribe, test) and the bell (notices)."""
import asyncio
import time

from aiohttp import web

from . import webpush
from .auth import person_of
from .push_send import push_all
from .webcommon import CFG, db_of, json_body, require_admin

KEY = web.AppKey("push_key")
MAX_SUBS = 20


def push_key(app):
    """The server's push key, made on first use. None when the config folder is not writable or the file is damaged."""
    if app.get(KEY) is None:
        try:
            app[KEY] = webpush.load_or_make_key(app[CFG].config_dir)
        except (OSError, ValueError):
            return None
    return app[KEY]


async def state_get(request):
    require_admin(request, write=False)
    app, db = request.app, db_of(request)
    key = await asyncio.to_thread(push_key, app)
    count = (await asyncio.to_thread(db.rows, "SELECT COUNT(*) AS n FROM push_subs"))[0]["n"]
    return web.json_response({"key": webpush.b64(webpush.public_bytes(key)) if key else None, "phones": count, "https": app[CFG].https})


async def subscribe_post(request):
    require_admin(request)
    body, db = await json_body(request), db_of(request)
    keys = body.get("keys") if isinstance(body.get("keys"), dict) else {}
    try:
        endpoint, p256dh, auth = str(body.get("endpoint", "")), str(keys.get("p256dh", "")), str(keys.get("auth", ""))
        if not webpush.allowed_endpoint(endpoint) or len(endpoint) > 600:
            raise ValueError("That is not a browser push service")
        if len(webpush.unb64(p256dh)) != 65 or len(webpush.unb64(auth)) != 16:
            raise ValueError("Bad subscription keys")
        n = (await asyncio.to_thread(db.rows, "SELECT COUNT(*) AS n FROM push_subs WHERE endpoint != ?", (endpoint,)))[0]["n"]
        if n >= MAX_SUBS:
            raise ValueError("Too many phones; turn one off first")
    except ValueError as err:
        raise web.HTTPBadRequest(text=str(err)) from None
    await asyncio.to_thread(db.run, "INSERT OR REPLACE INTO push_subs (endpoint, p256dh, auth, created) VALUES (?, ?, ?, ?)", (endpoint, p256dh, auth, int(time.time())))
    await asyncio.to_thread(db.run, "INSERT OR REPLACE INTO push_people (endpoint, person) VALUES (?, ?)", (endpoint, person_of(request)))   # a person who is removed takes their phones along
    return web.json_response({"ok": True})


async def unsubscribe_post(request):
    require_admin(request)
    body = await json_body(request)
    await asyncio.to_thread(db_of(request).run, "DELETE FROM push_subs WHERE endpoint = ?", (str(body.get("endpoint", "")),))
    return web.json_response({"ok": True})


async def test_post(request):
    require_admin(request)
    key = await asyncio.to_thread(push_key, request.app)
    if key is None:
        raise web.HTTPBadRequest(text="Phone notifications need a writable config folder.")
    return web.json_response(await push_all(key, db_of(request), {"title": "NightOwl", "body": "This is a test notification.", "tag": "test"}, urgent=True))


async def notices_get(request):
    require_admin(request, write=False)
    db = db_of(request)
    rows = await asyncio.to_thread(db.rows, "SELECT id, ts, kind, text, seen FROM notices ORDER BY id DESC LIMIT 30")
    return web.json_response({"notices": rows, "unseen": sum(1 for r in rows if not r["seen"])})


async def notices_seen(request):
    require_admin(request)
    await asyncio.to_thread(db_of(request).run, "UPDATE notices SET seen = 1 WHERE seen = 0")
    return web.json_response({"ok": True})


ROUTES = [web.get("/api/push/state", state_get), web.post("/api/push/subscribe", subscribe_post), web.post("/api/push/unsubscribe", unsubscribe_post),
          web.post("/api/push/test", test_post), web.get("/api/notices", notices_get), web.post("/api/notices/seen", notices_seen)]
