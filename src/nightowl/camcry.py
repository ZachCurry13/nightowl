"""What the watcher does with each listen when crying detection is on: a dot on the night chart, and (only if switched on) a phone notification."""
import asyncio

from aiohttp import web

from . import camera, cry
from .webcommon import db_of, require_admin

PUSH_GAP = 600   # at most one crying notification per this many seconds
RUN = 2          # listens in a row above the threshold before a notification (the dot needs only one)
ROW_GAP = 90     # listens further apart than this are not "in a row" (the camera was paused, or did not answer)


def threshold(c: dict) -> int:
    """Percent; the model's score is not a probability, so this is tuned by hand with the test in Settings. UNTESTED default."""
    try:
        return min(95, max(10, int(c["cry_thr"] or 50)))
    except (TypeError, ValueError):
        return 50


async def check(w, c: dict, pcm: bytes, now: float) -> None:
    try:
        got = await asyncio.to_thread(cry.score, pcm)
    except Exception as err:  # noqa: BLE001
        got = None
        w.trouble["cry"] = f"Crying detection failed ({type(err).__name__})."
    else:
        w.trouble.pop("cry", None)
        if got is None:
            w.trouble["cry"] = "Crying detection is on, but its sound model could not be loaded on this computer."
    if got is None:
        return
    if w.cry_last and now - w.cry_last[0] > ROW_GAP:
        w._cry_run = 0
    w.cry_last = (now, got)
    hit = got * 100 >= threshold(c)
    w._cry_run = w._cry_run + 1 if hit else 0
    if hit:
        await w._note("cry", f"{got * 100:.0f}%", now, 60)
    if w._cry_run >= RUN and c["cry_push"] == "1" and w.notify and now - w._last["cry_push"] >= PUSH_GAP:
        w._last["cry_push"] = now
        w.aside("notify", w.notify, "cry", "Crying heard on the camera. Take a look.", True)   # beside the listening: a slow push service must not hold up the sound


async def crytest(request):
    """Listen for 3 seconds right now and say how much like crying it sounded. Nothing is saved."""
    from .cam_routes import CAM   # late: cam_routes imports this module
    require_admin(request)
    c = await asyncio.to_thread(camera.get, db_of(request))
    if not (cry.available() and camera.FFMPEG and c["rtsp"]):
        raise web.HTTPBadRequest(text="Crying detection needs the camera's sound and the sound model, and one of them is missing here.")
    if request.app[CAM].reason or c["on"] != "1":
        raise web.HTTPBadRequest(text="The camera is paused, so there is nothing to listen to.")
    try:
        pcm = await camera.listen(c)
    except (OSError, asyncio.TimeoutError, RuntimeError):
        raise web.HTTPBadGateway(text="The camera did not answer.") from None
    if not pcm:
        raise web.HTTPBadGateway(text="The camera sent no sound.")
    got = await asyncio.to_thread(cry.score, pcm)
    if got is None:
        raise web.HTTPBadGateway(text="The sound model could not be loaded on this computer, so crying cannot be scored.")
    return web.json_response({"score": round(got * 100), "loud": round(camera.peak_db(pcm)), "threshold": threshold(c)})
