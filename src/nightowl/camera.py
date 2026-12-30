"""One standard camera (HTTP snapshot or RTSP, as Thingino and many others offer). Everything stays on your own network.
Settings live in the meta table as cam_<name>; the password is never sent back to the page. Every call has a timeout and a size limit."""
import asyncio
import math
import re
import shutil
from array import array
from urllib.parse import quote

import aiohttp

from . import camonvif, camsense, recap
from .webcommon import read_limited

DEFAULTS = {"on": "0", "live": "0", "host": "", "user": "", "pass": "", "snap": "", "rtsp": "", "rtsp_port": "", "rtsp_transport": "", "rtsp_small": "", "stream": "", "motion": "1", "onvif": "1", "sens": "3", "cry": "0", "meter": "0", "cry_push": "0", "cry_thr": "30", "look_more": "0", "gap": "60", "area": "", "ai": "0", "hook": "", "hook_key": "", "paused": "0", "charger_pause": "0", "ai_model": "moondream"}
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


def stream_path(c: dict) -> str:
    """The stream NightOwl pulls: the camera's smaller second stream if that was chosen (lighter on the camera and its Wi-Fi), else the main one."""
    return c["rtsp_small"] if c.get("stream") == "small" and c.get("rtsp_small") else c["rtsp"]


def rtsp_url(c: dict) -> str:
    port = int(c.get("rtsp_port") or 554)   # the smaller stream is assumed to be on the same port as the main one
    return f"rtsp://{quote(c['user'], safe='')}:{quote(c['pass'], safe='')}@{c['host'].split(':')[0]}:{port}{stream_path(c)}"


def transport(c: dict) -> str:
    return "udp" if c.get("rtsp_transport") == "udp" else "tcp"


async def _ffmpeg(args: list[str], stdin: bytes | None = None, seconds: float = 10) -> tuple[bytes, bytes]:
    """Run ffmpeg with a list of arguments (never a shell). Output beyond LIMIT is dropped; a slow run is killed."""
    if not FFMPEG:
        raise RuntimeError("ffmpeg is not installed")
    p = await asyncio.create_subprocess_exec(FFMPEG, "-nostdin" if stdin is None else "-hide_banner", "-loglevel", "error", *args,
                                             stdin=asyncio.subprocess.PIPE if stdin is not None else asyncio.subprocess.DEVNULL,
                                             stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
    try:
        out, err = await asyncio.wait_for(p.communicate(stdin), seconds)
    finally:
        await stop(p)   # too slow, or nobody is waiting any more: never leave one running
    return out[:LIMIT], err[-4000:]


async def stop(p) -> None:
    if p and p.returncode is None:
        p.kill()
        await p.wait()


async def http_snapshot(c: dict, path: str) -> bytes | None:
    auth = aiohttp.BasicAuth(c["user"], c["pass"]) if c["user"] else None
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=5)) as s, s.get(f"http://{c['host']}{path}", auth=auth) as r:
        if r.status == 401:
            raise PermissionError
        raw = await read_limited(r.content, LIMIT)
    return raw if r.status == 200 and raw[:2] == b"\xff\xd8" and len(raw) <= LIMIT else None


def plain(err: bytes) -> str:
    """ffmpeg's complaint in a few plain words (the first match wins)."""
    t = err.decode(errors="replace").lower()
    for key, words in (("401", "login refused"), ("unauthorized", "login refused"), ("404", "no stream at that address"), ("not found", "no stream at that address"),
                       ("connection refused", "connection refused"), ("reset", "connection dropped"), ("end of file", "connection dropped"), ("invalid data", "connection dropped"),
                       ("timed out", "no answer"), ("no route", "no route to the camera")):
        if key in t:
            return words
    lines = [ln for ln in t.splitlines() if ln.strip()]
    return (lines[-1][:80] if lines else "no picture came back")


async def rtsp_snapshot(c: dict, seconds: float = 15) -> bytes | None:
    """One picture from the stream. Raises RuntimeError with the reason in plain words when it fails."""
    try:
        out, err = await _ffmpeg(["-rtsp_transport", transport(c), "-i", rtsp_url(c), "-frames:v", "1", "-f", "image2", "-c:v", "mjpeg", "-"], seconds=seconds)
    except asyncio.TimeoutError:
        raise RuntimeError(f"no picture within {seconds:.0f} seconds") from None
    if out[:2] != b"\xff\xd8":
        raise RuntimeError(plain(err))
    return out


async def probe(c: dict) -> dict:
    """Try the usual addresses. Returns {"jpeg", "snap", "rtsp"} for what worked, or {"error": plain words that say what happened}.
    A refused login on the web picture does not stop the search: some cameras accept the same login only on the stream (or the other way round)."""
    found = {"jpeg": None, "snap": "", "rtsp": "", "rtsp_port": "", "rtsp_transport": "", "rtsp_small": ""}
    notes: list[str] = []   # what went wrong, shown to the person when nothing works
    refused = False
    for path in SNAPS:
        try:
            jpeg = await http_snapshot(c, path)
        except PermissionError:
            refused = True
            continue
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError):
            notes.append("web page: no answer")
            break   # nothing answers on the web port, so the other paths will not either
        if jpeg:
            found.update(jpeg=jpeg, snap=path)
            break
    if refused and not found["jpeg"]:
        notes.append("web page: login refused")
    asked: list[tuple[str, int]] = []   # what the camera itself says (ONVIF), the way UniFi Protect finds the stream
    if c["user"]:
        try:
            asked = await camonvif.stream_addresses(c)
            notes.append("ONVIF says the streams are at " + ", ".join(f"{p} (port {n})" for p, n in asked) if asked else "ONVIF listed no streams")
        except PermissionError:
            notes.append("ONVIF: login refused")
        except Exception as err:  # noqa: BLE001
            notes.append("ONVIF: " + ("no answer" if isinstance(err, (aiohttp.ClientError, asyncio.TimeoutError, OSError)) else "no usable reply"))
    if FFMPEG:
        tries = [*asked, *[(p, 554) for p in RTSPS if p not in [a[0] for a in asked]]]
        for i, (path, port) in enumerate(tries):
            for how in (("tcp", "udp") if i == 0 else ("tcp",)):   # if the first address drops TCP, try UDP once: some cameras only serve that
                cc = {**c, "rtsp": path, "rtsp_port": str(port), "rtsp_transport": how}
                try:
                    jpeg = await rtsp_snapshot(cc, seconds=20 if i == 0 and how == "tcp" else 10)
                except (RuntimeError, OSError) as err:
                    notes.append(f"stream {path}{'' if port == 554 else f' port {port}'} by {how.upper()}: {err}")
                    continue
                if jpeg:
                    found.update(rtsp=path, rtsp_port=str(port), rtsp_transport=how, jpeg=found["jpeg"] or jpeg,
                                 rtsp_small=next((p for p, n in asked if p != path and n == port), ""))   # the camera's other stream, if it listed one
                    break
            if found["rtsp"]:
                break
    elif not found["jpeg"]:
        notes.append("ffmpeg is missing, so the stream could not be tried")
    if not found["jpeg"]:
        head = "The camera said the username or password is wrong on its web page. Some cameras use a different login for the stream than for the web page; try that one." if refused else "Could not get a picture. Check the address, that the camera is on, and the username and password."
        return {"error": f"{head} What happened: " + "; ".join(notes[:9]) + "."}
    return found


async def snapshot(c: dict) -> bytes | None:
    if c["snap"]:
        return await http_snapshot(c, c["snap"])
    return await rtsp_snapshot(c) if c["rtsp"] else None


async def tiny(jpeg: bytes, area: str = "") -> bytes | None:
    """The picture (or only its zoomed-in area) as 64 x 36 gray pixels, for comparing one picture with the next."""
    out, _ = await _ffmpeg(["-i", "pipe:0", "-vf", f"{camsense.crop(area)}scale={camsense.W}:{camsense.H},format=gray", "-frames:v", "1", "-f", "rawvideo", "-"], stdin=jpeg, seconds=5)
    return out if len(out) == camsense.W * camsense.H else None


PCM = ["-ac", "1", "-ar", "16000", "-f", "s16le", "-"]   # raw 16 kHz mono 16-bit samples
MP3 = ["-ac", "1", "-ar", "22050", "-c:a", "libmp3lame", "-b:a", "48k", "-f", "mp3", "-"]   # small, and any phone can play it


def sound_input(c: dict, everything: bool = False) -> list[str]:
    """ffmpeg's input for the camera's sound. Only the sound is asked for: otherwise the camera sends its whole video too, just to be thrown away.
    everything=True asks for both, for a camera that will not send one by itself."""
    return ["-rtsp_transport", transport(c), *([] if everything else ["-allowed_media_types", "audio"]), "-i", rtsp_url(c)]


async def listen(c: dict, seconds: int = 3) -> bytes:
    """A few seconds of the camera's sound as raw samples (kept in memory only, never saved); empty when it has none."""
    for everything in (False, True):
        out, _ = await _ffmpeg(["-t", str(seconds), *sound_input(c, everything), "-vn", *PCM], seconds=seconds + 9)
        if out:
            return out
    return b""


async def sound_stream(c: dict, out: list[str], first: int, seconds: float = 15):
    """The camera's sound for as long as someone wants it: (the running ffmpeg, its first `first` bytes), or (None, b"") when the camera sends none."""
    for everything in (False, True):
        p = await asyncio.create_subprocess_exec(FFMPEG, "-nostdin", "-loglevel", "error", *sound_input(c, everything), "-vn", *out,
                                                 stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
        try:
            return p, await asyncio.wait_for(p.stdout.readexactly(first), seconds)
        except asyncio.IncompleteReadError:   # it ended by itself: no sound this way
            await stop(p)
        except BaseException:
            await stop(p)
            raise
    return None, b""


def peak_db(pcm: bytes) -> float | None:
    """The loudest sample in dB (0 is the maximum, quiet rooms are far below -40); None when there is no sound."""
    a = array("h", pcm[: len(pcm) // 2 * 2])
    return 20 * math.log10(max(max(a), -min(a), 1) / 32768) if a else None
