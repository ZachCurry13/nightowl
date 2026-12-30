"""The camera's live sound and live video, passed on to a page for as long as it takes them. Nothing is saved, and the video is not re-encoded, so it costs the server next to nothing.
Live video is only for phones that reach NightOwl straight over the home network: it is far too much to send around over the internet, and tunnels do not allow it."""
import asyncio
import time

from aiohttp import web

from . import camera, home
from .auth import may_stay
from .webcommon import CAM, db_of

STREAM_MAX = 30 * 60   # seconds before one connection ends; a page that is still there starts a new one by itself
LISTENERS = VIEWERS = 2   # shortcut: every listener and viewer is one ffmpeg and one connection to the camera; share one when more people watch at once
QUIET_S = 15           # a camera that sends nothing for this long has stopped
SEND_S = 15            # a phone that takes nothing for this long is gone, so its place is free again
MP4 = ["-an", "-c:v", "copy", "-f", "mp4", "-movflags", "frag_every_frame+empty_moov+default_base_moof", "-flush_packets", "1", "-"]   # every frame is a small piece a page can play at once


def video_input(c: dict) -> list[str]:
    return ["-fflags", "nobuffer", "-flags", "low_delay", "-rtsp_transport", camera.transport(c), "-allowed_media_types", "video", "-analyzeduration", "500000", "-i", camera.rtsp_url(c)]


def has_live(request, c: dict) -> bool:
    """Whether the page that asks can have live video: switched on, and it asks straight over the home network."""
    return c["live"] == "1" and c["on"] == "1" and bool(c["rtsp"] and camera.FFMPEG) and home.direct(request)


async def _pass_on(request, w, p, first: bytes, kind: str):
    resp = web.StreamResponse(headers={"Content-Type": kind, "Cache-Control": "no-store"})
    try:
        await resp.prepare(request)
        await resp.write(first)
        end = time.monotonic() + STREAM_MAX
        while time.monotonic() < end and not w.reason and may_stay(request) and (chunk := await asyncio.wait_for(p.stdout.read(65536), QUIET_S)):
            await asyncio.wait_for(resp.write(chunk), SEND_S)
    except (asyncio.TimeoutError, ConnectionResetError):
        if request.transport:
            request.transport.abort()   # the page must notice now, not when its own patience ends
    return resp


async def sound(request):
    w = request.app[CAM]
    c = await asyncio.to_thread(camera.get, db_of(request))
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
        return await _pass_on(request, w, p, first, "audio/mpeg")
    except asyncio.TimeoutError:
        raise web.HTTPNotFound(text="The camera sent no sound.") from None
    finally:
        w.listeners -= 1
        await camera.stop(p)


async def live(request):
    w = request.app[CAM]
    c = await asyncio.to_thread(camera.get, db_of(request))
    if not has_live(request, c) or w.reason:
        raise web.HTTPNotFound(text="Live video is switched off, or you are not on the home network.")
    if w.viewers >= VIEWERS:
        raise web.HTTPTooManyRequests(text="Two phones are already watching live.")
    w.viewers += 1
    p = None
    try:
        p = await asyncio.create_subprocess_exec(camera.FFMPEG, "-nostdin", "-loglevel", "error", *video_input(c), *MP4, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
        first = await asyncio.wait_for(p.stdout.read(65536), QUIET_S)
        if not first:
            raise web.HTTPNotFound(text="The camera sent no video.")
        return await _pass_on(request, w, p, first, "video/mp4")
    except asyncio.TimeoutError:
        raise web.HTTPNotFound(text="The camera sent no video.") from None
    finally:
        w.viewers -= 1
        await camera.stop(p)


ROUTES = [web.get("/api/camera/sound", sound), web.get("/api/camera/live", live)]
