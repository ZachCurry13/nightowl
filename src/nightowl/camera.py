"""One standard camera (HTTP snapshot or RTSP, as Thingino and many others offer). Everything stays on your own network.
Settings live in the meta table as cam_<name>; the password is never sent back to the page. Every call has a timeout and a size limit."""
import asyncio
import re
import shutil
from urllib.parse import quote

import aiohttp

from . import recap
from .webcommon import read_limited

DEFAULTS = {"on": "0", "host": "", "user": "", "pass": "", "snap": "", "rtsp": "", "motion": "1", "onvif": "1", "ai": "0", "hook": "", "hook_key": "", "paused": "0", "charger_pause": "0", "ai_model": "moondream"}
HOST = re.compile(r"[A-Za-z0-9.\-]{1,100}(:[0-9]{1,5})?")   # an address, with a port if the camera uses one for its web page
SNAPS = ("/image.jpg", "/x/ch0.jpg", "/snapshot.jpg", "/cgi-bin/snapshot.cgi")            # tried in this order; the first that returns a picture wins
RTSPS = ("/ch0", "/ch1", "/live", "/stream1", "/unicast", "/h264Preview_01_main")        # the same, for streams (ffmpeg)
LIMIT = 2 * 1024 * 1024
FFMPEG = shutil.which("ffmpeg")


def get(db) -> dict:
    return {k: db.get_meta(f"cam_{k}") or v for k, v in DEFAULTS.items()}


def save(db, **kw) -> None:
    for k, v in kw.items():
        db.set_meta(f"cam_{k}", str(v))


def clean_host(text) -> str:
    host = str(text or "").strip().removeprefix("http://").removeprefix("rtsp://").split("/")[0]
    if not (HOST.fullmatch(host) and recap.is_local(f"http://{host}")):
        raise ValueError("The camera address must be on your own network, like 192.168.1.30")
    return host


def rtsp_url(c: dict) -> str:
    return f"rtsp://{quote(c['user'], safe='')}:{quote(c['pass'], safe='')}@{c['host'].split(':')[0]}:554{c['rtsp']}"


async def _ffmpeg(args: list[str], stdin: bytes | None = None, seconds: float = 10) -> tuple[bytes, bytes]:
    """Run ffmpeg with a list of arguments (never a shell). Output beyond LIMIT is dropped; a slow run is killed."""
    if not FFMPEG:
        raise RuntimeError("ffmpeg is not installed")
    p = await asyncio.create_subprocess_exec(FFMPEG, "-nostdin" if stdin is None else "-hide_banner", "-loglevel", "info" if "volumedetect" in " ".join(args) else "error", *args,
                                             stdin=asyncio.subprocess.PIPE if stdin is not None else asyncio.subprocess.DEVNULL,
                                             stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
    try:
        out, err = await asyncio.wait_for(p.communicate(stdin), seconds)
    except asyncio.TimeoutError:
        p.kill()
        await p.wait()
        raise
    return out[:LIMIT], err[-4000:]


async def http_snapshot(c: dict, path: str) -> bytes | None:
    auth = aiohttp.BasicAuth(c["user"], c["pass"]) if c["user"] else None
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=5)) as s, s.get(f"http://{c['host']}{path}", auth=auth) as r:
        if r.status == 401:
            raise PermissionError
        raw = await read_limited(r.content, LIMIT)
    return raw if r.status == 200 and raw[:2] == b"\xff\xd8" and len(raw) <= LIMIT else None


async def rtsp_snapshot(c: dict) -> bytes | None:
    out, _ = await _ffmpeg(["-rtsp_transport", "tcp", "-i", rtsp_url(c), "-frames:v", "1", "-f", "image2", "-c:v", "mjpeg", "-"], seconds=10)
    return out if out[:2] == b"\xff\xd8" else None


async def probe(c: dict) -> dict:
    """Try the usual addresses. Returns {"jpeg", "snap", "rtsp"} for what worked, or {"error": plain words}.
    A refused login on the web picture does not stop the search: some cameras accept the same login only on the stream (or the other way round)."""
    found = {"jpeg": None, "snap": "", "rtsp": ""}
    refused = False
    for path in SNAPS:
        try:
            jpeg = await http_snapshot(c, path)
        except PermissionError:
            refused = True
            continue
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError):
            break   # nothing answers on the web port, so the other paths will not either
        if jpeg:
            found.update(jpeg=jpeg, snap=path)
            break
    if FFMPEG:
        for path in RTSPS:
            try:
                jpeg = await rtsp_snapshot({**c, "rtsp": path})
            except (asyncio.TimeoutError, RuntimeError, OSError):
                continue
            if jpeg:
                found.update(rtsp=path, jpeg=found["jpeg"] or jpeg)
                break
    if not found["jpeg"]:
        if refused:
            return {"error": "The camera said the username or password is wrong, and the video stream did not work with it either. Some cameras use a different login for the stream than for the web page; try that one."}
        return {"error": "Could not get a picture. Check the address, that the camera is on, and the username and password."}
    return found


async def snapshot(c: dict) -> bytes | None:
    if c["snap"]:
        return await http_snapshot(c, c["snap"])
    return await rtsp_snapshot(c) if c["rtsp"] else None


async def tiny(jpeg: bytes) -> bytes | None:
    """The picture as 32 x 18 grey pixels (576 bytes), for comparing one picture with the next."""
    out, _ = await _ffmpeg(["-i", "pipe:0", "-vf", "scale=32:18,format=gray", "-frames:v", "1", "-f", "rawvideo", "-"], stdin=jpeg, seconds=5)
    return out if len(out) == 576 else None


def change(a: bytes, b: bytes) -> float:
    """Average difference between two tiny pictures, 0 to 255."""
    return sum(abs(x - y) for x, y in zip(a, b)) / len(a)


async def loudest(c: dict) -> float | None:
    """The loudest moment in 3 seconds of the camera's sound, in dB (0 is the maximum, quiet rooms are far below -40); None without sound."""
    _, err = await _ffmpeg(["-rtsp_transport", "tcp", "-t", "3", "-i", rtsp_url(c), "-vn", "-af", "volumedetect", "-f", "null", "-"], seconds=12)
    m = re.search(rb"max_volume: (-?[0-9.]+) dB", err)
    return float(m.group(1)) if m else None


def sound_input(c: dict) -> list[str]:
    return ["-rtsp_transport", "tcp", "-i", rtsp_url(c)]


def sound_args(c: dict) -> list[str]:
    """ffmpeg arguments that turn the camera's sound into a small mono MP3 stream a phone can play (a few seconds behind)."""
    return [*sound_input(c), "-vn", "-ac", "1", "-ar", "22050", "-c:a", "libmp3lame", "-b:a", "48k", "-f", "mp3", "-"]
