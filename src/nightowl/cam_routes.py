"""Routes for the camera card: find, connect (adds the camera), switches, picture."""
import asyncio
import time

from aiohttp import web

from . import camaudio, camcry, camdiscover, camera, camevents, cry, camhook, camlook, camonvif, camposes, camsense, camwatch
from .camwatch import Watcher
from .webcommon import db_of, json_body, require_admin

CAM = web.AppKey("camera_watcher")
NONE_FOUND = "Nothing found on its own. Type the camera's address instead (its IP, shown in your router or the camera's app)."


def _view(db, w: Watcher) -> dict:
    """What the page needs to know. The password, the webhook key and the picture itself are never in it."""
    c, now, seen = camera.get(db), time.time(), w.fresh() is not None
    flags = {k: c[k] == "1" for k in ("on", "motion", "onvif", "look_more", "ai", "paused", "charger_pause", "meter", "cry", "cry_push")}
    return {**flags, "host": c["host"], "user": c["user"], "has_pass": bool(c["pass"]), "snap": bool(c["snap"]), "rtsp": bool(c["rtsp"]), "ffmpeg": bool(camera.FFMPEG),
            "small": c["stream"] == "small", "can_small": bool(c["rtsp"]),
            "has_picture": seen, "picture_age": round(now - w.ts) if seen else None, "reason": w.reason,
            "error": "" if seen else w.error, "trouble": list(w.trouble.values()),   # one missed picture is not a problem yet; a fault in an extra never hides the picture
            "sens": camsense.level(c["sens"]), "gap": camsense.gap(c["gap"]), "area": camsense.clean_area(c["area"]), "motion_source": w.motion_source, "motion_error": w.motion_error,
            "ai_model": c["ai_model"], "ai_server": bool(w.ai()), "hook": c["hook"], "has_hook_key": bool(c["hook_key"]),
            "cry_thr": camcry.threshold(c), "cry_ok": cry.available(), "cry_last": w.cry_last, "last": camevents.latest(db, now)}


async def state(request):
    db = db_of(request)
    return web.json_response(await asyncio.to_thread(_view, db, request.app[CAM]))


async def find(request):
    require_admin(request)
    found = await camdiscover.find()
    return web.json_response({"found": found, "hint": "" if found else NONE_FOUND})


async def connect(request):
    require_admin(request)
    body, db, w = await json_body(request), db_of(request), request.app[CAM]
    try:
        host = camera.clean_host(body.get("host"))
    except ValueError as err:
        raise web.HTTPBadRequest(text=str(err)) from None
    c = {**camera.DEFAULTS, "host": host, "user": str(body.get("user") or "")[:60], "pass": str(body.get("pass") or "")[:120]}
    found = await camera.probe(c)
    if found.get("error"):
        raise web.HTTPBadRequest(text=found["error"])
    # A picture came back, so the camera is added and switched on at once; the card then shows the live picture, with Remove camera if it is the wrong one.
    await asyncio.to_thread(camera.save, db, on="1", host=host, user=c["user"], **{"pass": c["pass"]}, snap=found["snap"], rtsp=found["rtsp"], rtsp_port=found["rtsp_port"], rtsp_transport=found["rtsp_transport"], rtsp_small=found["rtsp_small"], stream="")
    w.forget()
    w.jpeg, w.ts = found["jpeg"], time.time()
    return web.json_response({"ok": True, "sound": bool(found["rtsp"])})


async def confirm(request):   # no longer used by the card (connect adds the camera); kept so a page opened before the update does not error
    require_admin(request)
    db = db_of(request)
    if not camera.get(db)["host"]:
        raise web.HTTPBadRequest(text="Connect a camera first.")
    await asyncio.to_thread(camera.save, db, on="1")
    return web.json_response({"ok": True})


async def settings(request):
    require_admin(request)
    body, db = await json_body(request), db_of(request)
    out = {k: "1" if body[k] is True else "0" for k in ("motion", "onvif", "ai", "paused", "charger_pause", "look_more", "cry", "cry_push", "meter") if k in body}
    if "small" in body:
        out["stream"] = "small" if body["small"] is True else "main"
        c = await asyncio.to_thread(camera.get, db)
        if body["small"] is True and not c["rtsp_small"]:   # a camera set up before this option existed: ask it now which other stream it has
            try:
                got = await camonvif.stream_addresses(c)
            except Exception:  # noqa: BLE001
                got = []
            other = next((p for p, n in got if p != c["rtsp"] and n == int(c["rtsp_port"] or 554)), "")
            if not other:
                raise web.HTTPBadRequest(text="The camera did not list a second, smaller stream.")
            out["rtsp_small"] = other
    if "ai_model" in body:
        from .ai_setup import clean_model
        out["ai_model"] = clean_model(body["ai_model"])
    try:
        if "hook" in body:
            out["hook"] = camhook.clean_url(body["hook"])
    except ValueError as err:
        raise web.HTTPBadRequest(text=str(err)) from None
    if "sens" in body:
        out["sens"] = str(camsense.level(body["sens"]))
    if "gap" in body:
        out["gap"] = str(camsense.gap(body["gap"]))
    if "cry_thr" in body:
        out["cry_thr"] = str(camcry.threshold(body))
    if "area" in body:
        out["area"] = camsense.clean_area(body["area"])
    if "hook_key" in body:
        out["hook_key"] = str(body["hook_key"] or "")[:200]
    await asyncio.to_thread(camera.save, db, **out)
    w = request.app[CAM]
    if "small" in body or body.get("meter") is False:
        w.meter.stop()   # its connection is to the other stream, or no longer wanted
    if "paused" in body or "charger_pause" in body:
        await w.awake(await asyncio.to_thread(camera.get, db), time.time())   # so the card shows the new state at once
    return web.json_response(await asyncio.to_thread(_view, db, w))


async def remove(request):
    require_admin(request)
    db, w = db_of(request), request.app[CAM]
    await asyncio.to_thread(camera.save, db, on="0", host="", user="", snap="", rtsp="", rtsp_port="", rtsp_transport="", rtsp_small="", stream="", area="", paused="0", **{"pass": ""})   # the zoomed-in area belongs to this camera's picture
    w.forget()
    return web.json_response({"ok": True})


async def picturecheck(request):
    """The Picture check test: the picture the camera shows now goes to the AI server on your own network and the answers come back. Nothing is saved."""
    require_admin(request)
    db, w = db_of(request), request.app[CAM]
    c, url = await asyncio.to_thread(camera.get, db), await asyncio.to_thread(w.ai)
    if not url:
        raise web.HTTPBadRequest(text="No AI server is chosen yet (Insights, AI).")
    jpeg = await w.for_viewer()
    if jpeg is None:
        raise web.HTTPBadRequest(text="The camera has no picture right now.")
    started = time.time()
    try:
        answers = await camlook.describe(url, c["ai_model"], jpeg, c["look_more"] == "1")
    except Exception as err:  # noqa: BLE001
        raise web.HTTPBadRequest(text=f"The check did not work: {camlook.why(err, c['ai_model'])}") from None
    return web.json_response({"answers": answers, "model": c["ai_model"], "seconds": round(time.time() - started, 1)})


async def motiontest(request):
    """Recent movement scores for the Movement test. Asking also makes the watcher check pictures every 2 seconds for the next 30."""
    w, now = request.app[CAM], time.time()
    w.test_until = w.watch_until = now + camwatch.TEST_FOR
    c = await asyncio.to_thread(camera.get, db_of(request))
    lvl = camsense.level(c["sens"])
    return web.json_response({"ffmpeg": bool(camera.FFMPEG), "source": w.motion_source, "level": lvl, "limits": camsense.LEVELS[lvl],
                              "scores": [[round(now - t, 1), m, s, h] for t, m, s, h in w.scores], "events": [round(now - t, 1) for t in w.hits]})


async def positions(request):
    return web.json_response(await asyncio.to_thread(camposes.compare, db_of(request), time.time()))


LISTEN_MAX = 30 * 60    # seconds before one listener's connection ends; a page that is still listening starts a new one by itself
LISTENERS = 2           # at most this many at once (each is one ffmpeg process)
SEND_S = 15             # a phone that takes nothing for this long is gone, so its place is free again


async def sound(request):
    db, w = db_of(request), request.app[CAM]
    c = await asyncio.to_thread(camera.get, db)
    if c["on"] != "1" or not c["rtsp"] or not camera.FFMPEG or w.reason:
        raise web.HTTPNotFound(text="No camera sound right now.")
    if w.listeners >= LISTENERS:
        raise web.HTTPTooManyRequests(text="Two phones are already listening.")
    w.listeners += 1
    p = None
    try:
        p, first = await camera.sound_stream(c, camera.MP3, 1)
        if p is None:
            raise web.HTTPNotFound(text="The camera sent no sound.")
        resp = web.StreamResponse(headers={"Content-Type": "audio/mpeg", "Cache-Control": "no-store"})
        await resp.prepare(request)
        await resp.write(first)
        end = time.monotonic() + LISTEN_MAX
        while time.monotonic() < end and not w.reason:
            chunk = await asyncio.wait_for(p.stdout.read(4096), 15)
            if not chunk:
                break
            await asyncio.wait_for(resp.write(chunk), SEND_S)
        return resp
    except (asyncio.TimeoutError, ConnectionResetError):
        return web.Response(status=204)
    finally:
        w.listeners -= 1
        await camera.stop(p)


async def picture(request):
    jpeg = await request.app[CAM].for_viewer()
    if jpeg is None:
        raise web.HTTPNotFound(text="No picture right now.")
    return web.Response(body=jpeg, content_type="image/jpeg", headers={"Cache-Control": "no-store"})


ROUTES = [web.get("/api/camera", state), web.post("/api/camera/find", find), web.post("/api/camera/connect", connect), web.post("/api/camera/confirm", confirm),
          web.post("/api/camera/settings", settings), web.post("/api/camera/crytest", camcry.crytest), web.get("/api/camera/level", camaudio.level), web.post("/api/camera/remove", remove), web.get("/api/camera/picture", picture), web.get("/api/camera/positions", positions), web.get("/api/camera/motiontest", motiontest), web.post("/api/camera/picturecheck", picturecheck), web.get("/api/camera/sound", sound)]


def install(app: web.Application, db, ai_url: str = "") -> None:
    app[CAM] = Watcher(db, ai_url)   # __main__ sets .notify once the nudger exists
