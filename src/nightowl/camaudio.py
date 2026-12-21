"""A steady listen to the camera's sound, only while a page is looking: a sound level every second for the live meter, and (if crying detection is on) a crying score every
few seconds. It is one connection to the camera, opened when a page asks for the level and closed shortly after the last page stops asking. Sound is never saved."""
import asyncio
import logging
import math
import time
from array import array
from collections import deque

from aiohttp import web

from . import camcry, camera, cry
from .webcommon import db_of

log = logging.getLogger("nightowl")
CHUNK = 32000    # one second of 16 kHz mono 16-bit sound
IDLE_S = 20      # seconds after the last page asked before the connection is closed
WINDOW = 3       # seconds of sound scored for crying each time
RETRY_S = 15     # seconds to wait before opening the connection again after a failure
LOUD_DB = -25.0  # UNTESTED: a moment above this counts as a loud sound


def level_db(pcm: bytes) -> float:
    """How loud the sound is on average, in dB, 0 being the maximum; about -90 for silence."""
    a = array("h", pcm[: len(pcm) // 2 * 2])
    rms = math.sqrt(sum(x * x for x in a) / len(a)) if a else 0
    return 20 * math.log10(max(rms, 1) / 32768)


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

    def stop(self) -> None:
        """Close the connection now (the camera was paused, removed or the meter switched off)."""
        self.until, self.error, self.retry_at = 0.0, "", 0.0
        if self.running:
            self.task.cancel()

    async def _run(self, c: dict) -> None:
        p = None
        try:
            p, chunk = await camera.sound_stream(c, camera.PCM, CHUNK)
            ring, n = deque(maxlen=WINDOW), 0
            while p and time.time() < self.until:
                self.db, self.ts, self.error = await asyncio.to_thread(level_db, chunk), time.time(), ""
                peak = camera.peak_db(chunk)
                if peak >= LOUD_DB:
                    await self.w._note("sound", f"{peak:.0f} dB", self.ts)
                ring.append(chunk)
                n += 1
                if n % WINDOW == 0 and cry.available():
                    c = await asyncio.to_thread(camera.get, self.w.db)
                    if c["cry"] == "1":
                        await camcry.check(self.w, c, b"".join(ring), self.ts)
                chunk = await asyncio.wait_for(p.stdout.readexactly(CHUNK), 10)
            if p:
                return   # nobody is asking any more
            self._failed("The camera sent no sound.")
        except (asyncio.IncompleteReadError, asyncio.TimeoutError, OSError):
            self._failed("The camera's sound stopped.")
        except Exception as err:  # noqa: BLE001
            log.warning("sound meter stopped [%s]", type(err).__name__)
            self._failed("The sound meter stopped.")
        finally:
            self.db = None
            await camera.stop(p)

    def _failed(self, why: str) -> None:
        self.error, self.retry_at = why, time.time() + RETRY_S


async def level(request):
    """The latest sound level (and crying score) for the live meter. Asking keeps the listening connection open for a little while."""
    from .cam_routes import CAM   # late: cam_routes imports this module
    w = request.app[CAM]
    c = await asyncio.to_thread(camera.get, db_of(request))
    if c["meter"] != "1" or c["on"] != "1" or w.reason or not (camera.FFMPEG and c["rtsp"]):
        return web.json_response({"on": False})
    w.meter.ping(c)
    now, m, last = time.time(), w.meter, w.cry_last
    return web.json_response({"on": True, "db": round(m.db, 1) if m.db is not None and now - m.ts < 5 else None, "error": m.error,
                              "cry_on": c["cry"] == "1", "cry": round(last[1], 3) if last else None, "cry_age": round(now - last[0]) if last else None, "threshold": camcry.threshold(c)})
