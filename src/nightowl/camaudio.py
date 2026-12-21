"""A steady listen to the camera's sound, only while a page is looking: a sound level every second for the live meter, and (if crying detection is on) a crying score every
few seconds. It is one connection to the camera, opened when a page asks for the level and closed shortly after the last page stops asking. Sound is never saved."""
import asyncio
import math
import time
from array import array
from collections import deque

from aiohttp import web

from . import camcry, camera, cry
from .webcommon import db_of

CHUNK = 32000    # one second of 16 kHz mono 16-bit sound
IDLE_S = 20      # seconds after the last page asked before the connection is closed
WINDOW = 3       # seconds of sound scored for crying each time
RETRY_S = 15     # seconds to wait before opening the connection again after a failure
LOUD_DB = -25.0  # same limit as the loud-sound note (see camwatch)


def levels(pcm: bytes) -> tuple[float, float]:
    """(average, loudest) of the sound in dB, 0 being the maximum; about -90 for silence."""
    a = array("h", pcm[: len(pcm) // 2 * 2])
    if not a:
        return -90.0, -90.0
    rms = math.sqrt(sum(x * x for x in a) / len(a)) or 1
    peak = max(max(a), -min(a), 1)
    return 20 * math.log10(rms / 32768), 20 * math.log10(peak / 32768)


class Meter:
    def __init__(self, watcher):
        self.w, self.until, self.task, self.db, self.ts, self.error, self.retry_at = watcher, 0.0, None, None, 0.0, "", 0.0   # retry_at: no new connection before this time after a failure

    @property
    def running(self) -> bool:
        return self.task is not None and not self.task.done()

    def ping(self, c: dict) -> None:
        self.until = time.time() + IDLE_S
        if not self.running and time.time() >= self.retry_at:   # a camera without sound is not asked again every second
            self.task = asyncio.create_task(self._run(c))

    async def _run(self, c: dict) -> None:
        proc = None
        try:
            proc = await asyncio.create_subprocess_exec(camera.FFMPEG, "-nostdin", "-loglevel", "error", "-rtsp_transport", camera.transport(c), "-i", camera.rtsp_url(c),
                                                        "-vn", "-ac", "1", "-ar", "16000", "-f", "s16le", "-", stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
            ring, n = deque(maxlen=WINDOW), 0
            while time.time() < self.until:
                chunk = await asyncio.wait_for(proc.stdout.readexactly(CHUNK), 10)
                rms, peak = await asyncio.to_thread(levels, chunk)
                self.db, self.ts, self.error = rms, time.time(), ""
                if peak >= LOUD_DB:
                    await self.w._note("sound", f"{peak:.0f} dB", self.ts)
                ring.append(chunk)
                n += 1
                if n % WINDOW == 0 and len(ring) == WINDOW and cry.available():
                    c = await asyncio.to_thread(camera.get, self.w.db)
                    if c["cry"] == "1":
                        await camcry.check(self.w, c, b"".join(ring), self.ts)
        except (asyncio.IncompleteReadError, asyncio.TimeoutError, OSError):
            self.error, self.retry_at = "The camera sent no sound.", time.time() + RETRY_S
        finally:
            self.db = None
            if proc and proc.returncode is None:
                proc.kill()
                await proc.wait()


async def level(request):
    """The latest sound level (and crying score) for the live meter. Asking keeps the listening connection open for a little while."""
    w = request.app[camera_key()]
    c = await asyncio.to_thread(camera.get, db_of(request))
    if c["meter"] != "1" or c["on"] != "1" or w.reason or not (camera.FFMPEG and c["rtsp"]):
        return web.json_response({"on": False})
    w.meter.ping(c)
    now, m, last = time.time(), w.meter, w.cry_last
    return web.json_response({"on": True, "db": round(m.db, 1) if m.db is not None and now - m.ts < 5 else None, "error": m.error,
                              "cry_on": c["cry"] == "1", "cry": round(last[1], 3) if last else None, "cry_age": round(now - last[0]) if last else None, "threshold": camcry.threshold(c)})


def camera_key():
    from .cam_routes import CAM   # late: cam_routes imports this module
    return CAM
