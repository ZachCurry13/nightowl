"""Keeps an eye on the camera: a picture every few seconds while a page is looking (shown on Live), movement from the camera's own events or by comparing pictures, a short
listen for loud sound and crying, and, only if switched on, a position check by the local AI that can also tell a webhook when the crib fills or empties.
Pictures come first: everything slow (listening, the AI, the camera's events) runs beside the picture loop, so it never holds a picture up.
All limits below are first guesses that nothing has been tested against."""
import asyncio
import logging
import time
from collections import deque

import aiohttp

from . import camaudio, camera, camevents, cry
from .camnotice import Noticing

log = logging.getLogger("nightowl")
EVERY = 5            # seconds between pictures, and before the camera is asked again after it did not answer
TEST_FOR = 30        # seconds the Movement test keeps the faster picture checks going after it last asked
LISTEN_EVERY = 60    # seconds between listens
CRY_EVERY = 20       # seconds between listens while crying detection is on
LOOK_EVERY = 120     # seconds between position checks
VIEW_FOR = 20        # seconds the watcher keeps taking pictures after a page last asked for one
STALE = 30           # a picture older than this is not shown as "now"
OUTAGE = 30          # seconds without a picture (while someone wants one) before it is worth a line in the log
DOCK_MAX = 12 * 3600  # a charging reading older than this no longer means the sock is on the dock (it may just have stopped reporting)


def docked(db, now: float) -> bool:
    last = db.latest()
    return bool(last) and (last.get("charging") or 0) > 0 and now - last["ts"] <= DOCK_MAX


def why_no_picture(err: Exception) -> str:
    if isinstance(err, PermissionError):
        return "wrong username or password"
    if isinstance(err, RuntimeError):
        return str(err)
    return "the camera did not answer" if isinstance(err, (OSError, asyncio.TimeoutError, aiohttp.ClientError)) else type(err).__name__


class Watcher(Noticing):
    def __init__(self, db, ai_url: str = ""):
        self.db, self._ai_url = db, ai_url   # ai_url: the starting choice from the environment; the one picked in the app wins
        self.notify = None   # the bell and phones (set at start)
        self.listeners = self.viewers = 0   # phones listening to the live sound, and watching live video, right now
        self.meter = camaudio.Meter(self)   # the live sound meter's single listening connection
        self._lock, self._jobs = asyncio.Lock(), {}
        self.reason = ""   # "" running, "paused" switched off by hand, "charger" sock on the dock
        self.test_until = self.watch_until = 0.0   # pictures are only taken while a page is looking (or something needs them)
        self._last = {"prune": 0.0}
        self.forget()

    def forget(self) -> None:
        """Start clean: nothing seen, heard or wrong yet (a camera was added or removed)."""
        self.stop_jobs()
        self.jpeg, self.ts, self.error, self._retry_at = None, 0.0, "", 0.0   # error: why there is no picture
        self._down = None   # (first, latest) failed try since the last good picture
        self.tested = self.looked = None   # (time, picture) of the last Picture check; (time, picture, word) of the last position check
        self.trouble: dict[str, str] = {}   # what is wrong with an extra (AI, webhook, crying). It never hides the picture
        self.motion_source, self.motion_error = "", ""   # "camera" when the camera's own events work, else "pictures"
        self.events_ok, self._sub, self._sub_at, self._sub_retry = False, "", 0.0, 0.0
        self.scores, self.hits = deque(maxlen=60), deque(maxlen=30)   # the Movement test: recent scores, and when the camera's own events arrived
        self._prev = None   # (time, area, tiny picture) to compare the next picture with
        self._in, self._seen, self._votes = None, None, 0   # crib last reported filled (True) or empty (False); the latest answer, and how often in a row
        self.cry_last, self._cry_run = None, 0   # (time, score) of the latest listen; listens in a row that sounded like crying
        self._last = {"motion": 0.0, "sound": 0.0, "cry": 0.0, "cry_push": -1e9, "listen": 0.0, "look": 0.0, "prune": self._last["prune"]}

    def ai(self) -> str:
        return self.db.get_meta("ai_url") or self._ai_url

    def fresh(self) -> bytes | None:
        return self.jpeg if self.jpeg and time.time() - self.ts <= STALE else None

    # ---- jobs beside the picture loop ----
    def aside(self, name: str, work, *args) -> asyncio.Task:
        """Run something slow beside the loop, one of each kind at a time."""
        if (t := self._jobs.get(name)) and not t.done():
            return t

        async def run():
            try:
                await work(*args)
            except Exception as err:  # noqa: BLE001  (a side job must never stop the watcher)
                log.warning("camera: %s failed [%s]", name, type(err).__name__)
        self._jobs[name] = asyncio.create_task(run())
        return self._jobs[name]

    def stop_jobs(self) -> None:
        self.meter.stop()
        for t in self._jobs.values():
            t.cancel()

    async def run(self) -> None:
        while True:
            try:
                await self.tick()
            except Exception as err:   # never let the loop die
                self.error = f"{type(err).__name__}"
                log.warning("camera check failed [%s]", self.error)
            await asyncio.sleep(2 if time.time() < self.test_until else EVERY)

    async def awake(self, c: dict, now: float) -> bool:
        """Whether the camera may be used right now. While it is paused nothing is fetched, noted or shown, and what was running stops at once."""
        on = c["on"] == "1" and bool(c["host"])
        self.reason = "" if not on else "paused" if c["paused"] == "1" else "charger" if c["charger_pause"] == "1" and await asyncio.to_thread(docked, self.db, now) else ""
        if on and not self.reason:
            return True
        self.stop_jobs()
        self.jpeg, self._prev, self.error, self._sub, self.events_ok = None, None, "", "", False
        return False

    async def tick(self) -> None:
        c, now = await asyncio.to_thread(camera.get, self.db), time.time()
        if not await self.awake(c, now):
            return
        for extra, used in (("look", c["ai"] == "1"), ("hook", c["ai"] == "1" and c["hook"]), ("cry", c["cry"] == "1")):
            if not used:
                self.trouble.pop(extra, None)   # switched off, so its last problem no longer matters
        if now - self._last["prune"] > 86400:
            self._last["prune"] = now
            await asyncio.to_thread(camevents.prune, self.db, now)
        await self._events(c, now)
        cry_on = c["cry"] == "1" and cry.available()
        if not self.meter.running and (c["motion"] == "1" or cry_on) and camera.FFMPEG and c["rtsp"] and now - self._last["listen"] >= (CRY_EVERY if cry_on else LISTEN_EVERY):
            self._last["listen"] = now
            self.aside("listen", self._sound, c, now, cry_on)
        compare = bool(camera.FFMPEG) and (now < self.test_until or (c["motion"] == "1" and not self.events_ok))   # without the camera's own events, movement needs pictures
        ai_due = c["ai"] == "1" and now - self._last["look"] >= LOOK_EVERY
        if not (now < self.watch_until or compare or ai_due):
            return   # nobody is looking and nothing needs a picture, so the camera is left alone
        jpeg = await self._grab(c)
        if not jpeg:
            return
        if compare:
            await self._motion(jpeg, self.ts, c, note=c["motion"] == "1" and not self.events_ok)
        if ai_due:
            self._last["look"] = now
            self.aside("look", self._look, c, jpeg, now)

    # ---- pictures ----
    async def _grab(self, c: dict) -> bytes | None:
        """One picture from the camera (one at a time; a picture taken a moment ago by someone else is reused, and a camera that just failed gets a rest)."""
        async with self._lock:
            now = time.time()
            if self.fresh() is not None and now - self.ts < (1.5 if now < self.test_until else EVERY - 1):
                return self.jpeg
            if now < self._retry_at:
                return None
            try:
                jpeg = await camera.snapshot(c)
                why = "" if jpeg else "the camera sent something that is not a picture"
            except Exception as err:  # noqa: BLE001
                jpeg, why = None, why_no_picture(err)
            now = time.time()
            if not jpeg:
                self.error, self._retry_at, self._down = f"No picture: {why}", now + EVERY, (self._down[0] if self._down and now - self._down[1] < 60 else now, now)
                return None
            if self._down and self._down[1] - self._down[0] >= OUTAGE:
                log.warning("camera: there was no picture for %d seconds (%s)", self._down[1] - self._down[0], self.error.removeprefix("No picture: "))
            self._down = None
            self.jpeg, self.ts, self.error = jpeg, time.time(), ""
            return jpeg

    async def for_viewer(self) -> bytes | None:
        """The picture for a page that is looking now: it also tells the watcher to keep taking pictures for a little while."""
        self.watch_until = time.time() + VIEW_FOR
        if (got := self.fresh()) is not None or self.reason:
            return got
        c = await asyncio.to_thread(camera.get, self.db)
        if c["on"] != "1" or not c["host"]:
            return None
        try:
            return await asyncio.wait_for(self._grab(c), 20)
        except asyncio.TimeoutError:
            return None
