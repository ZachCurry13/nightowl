"""What the watcher does with each listen when crying detection is on: a dot on the night chart, and (only if switched on) a phone notification."""
import asyncio

from aiohttp import web

from . import camera, cry
from .webcommon import db_of, require_admin

PUSH_GAP = 600   # at most one crying notification per this many seconds
RUN = 2          # listens in a row above the threshold before a notification (the dot needs only one)


def threshold(c: dict) -> int:
    """Percent; the model's score is not a probability, so this is tuned by hand with the test in Settings. UNTESTED default."""
    try:
        return min(95, max(10, int(c["cry_thr"] or 50)))
    except ValueError:
        return 50


async def check(w, c: dict, pcm: bytes, now: float) -> None:
    try:
        got = await asyncio.to_thread(cry.score, pcm)
    except Exception as err:  # noqa: BLE001
        w.error = f"Crying detection failed [{type(err).__name__}]"
        return
    if got is None:
        return
    w.cry_last = (now, got)
    hit = got * 100 >= threshold(c)
    w._cry_run = w._cry_run + 1 if hit else 0
    if hit:
        await w._note("cry", f"{got * 100:.0f}%", now, 60)
    if w._cry_run >= RUN and c["cry_push"] == "1" and w.notify and now - w._last["cry_push"] >= PUSH_GAP:
        w._last["cry_push"] = now
        try:
            await w.notify("cry", "Crying heard on the camera. Take a look.", alert=True)
        except Exception as err:  # noqa: BLE001
            w.error = f"Crying notification failed [{type(err).__name__}]"


async def crytest(request):
    """Listen for 3 seconds right now and say how much like crying it sounded. Nothing is saved."""
    require_admin(request)
    db = db_of(request)
    c = await asyncio.to_thread(camera.get, db)
    if not (cry.available() and camera.FFMPEG and c["rtsp"]):
        raise web.HTTPBadRequest(text="Crying detection needs the camera's sound and the sound model, and one of them is missing here.")
    try:
        pcm = await camera.listen(c)
        got = await asyncio.to_thread(cry.score, pcm) if pcm else None
    except (OSError, asyncio.TimeoutError, RuntimeError):
        raise web.HTTPBadGateway(text="The camera did not answer.") from None
    if got is None:
        raise web.HTTPBadGateway(text="The camera sent no sound.")
    return web.json_response({"score": round(got * 100), "loud": round(camera.peak_db(pcm) or -99), "threshold": threshold(c)})
