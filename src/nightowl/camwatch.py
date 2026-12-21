"""Keeps an eye on the camera: a picture every few seconds while a page is looking (shown on Live), motion by comparing pictures, a short listen for loud sound,
and, only if switched on, a position check (back, stomach, side, moving, empty) by the local AI that can also tell a webhook when the crib fills or empties. All limits below are first guesses that nothing has been tested against."""
import aiohttp
import asyncio
import logging
import time
from xml.etree import ElementTree as ET

from collections import deque

from . import camaudio, camera, camevents, camcry, cry, camhook, camlook, camonvif, camsense

log = logging.getLogger("nightowl.camera")
EVERY = 5            # seconds between pictures
TEST_FOR = 30        # seconds the Movement test keeps the faster picture checks going after it last asked
QUIET_S = 60         # at most one motion or sound note per this many seconds
LISTEN_EVERY = 60    # seconds between listens
CRY_EVERY = 20       # seconds between listens while crying detection is on
LOUD_DB = -25.0      # UNTESTED: the loudest moment above this counts as loud
LOOK_EVERY = 120     # seconds between position checks
MOVING_S = 60        # a movement note this recent counts as 'moving' without asking the AI
ONVIF_RETRY = 60     # seconds before asking the camera for events again after a failure
ONVIF_RENEW = 3000   # seconds; the subscription is asked for 1 hour, so it is started again before then
VIEW_FOR = 20        # seconds the watcher keeps taking pictures after a page last asked for one
HOOK_VOTES = 2       # the same answer this many checks in a row before the webhook is told
STALE = 30           # a picture older than this is not shown as "now"
DOCK_MAX = 12 * 3600  # a charging reading older than this no longer means the sock is on the dock (it may just have stopped reporting)


def docked(db, now: float) -> bool:
    last = db.latest()
    return bool(last) and (last.get("charging") or 0) > 0 and now - last["ts"] <= DOCK_MAX


class Watcher:
    def __init__(self, db):
        self.test_until, self.scores, self.hits = 0.0, deque(maxlen=60), deque(maxlen=30)   # the Movement test: recent scores, and when the camera's own events arrived
        self.watch_until, self._lock = 0.0, asyncio.Lock()   # pictures are only taken while a page is looking (or something needs them)
        self.listeners = 0   # phones listening to the live sound right now
        self.motion_source, self.motion_error = "", ""   # "camera" when the camera's own events work, else "pictures"
        self._sub, self._sub_at, self._sub_retry = "", 0.0, 0.0
        self.db, self.jpeg, self.ts, self.error, self.reason = db, None, 0.0, "", ""   # reason: "" running, "paused" switched off by hand, "charger" sock on the dock
        self._prev, self._in, self._votes = None, None, 0   # _in: crib last reported filled (True) or empty (False)
        self.meter = camaudio.Meter(self)   # the live sound meter's single listening connection
        self.notify, self.cry_last, self._cry_run = None, None, 0   # notify: the bell and phones (set at start); cry_last: (time, score) of the latest listen
        self._last = {"motion": 0.0, "sound": 0.0, "cry": 0.0, "cry_push": -1e9, "listen": 0.0, "look": 0.0, "prune": 0.0}

    def fresh(self) -> bytes | None:
        return self.jpeg if self.jpeg and time.time() - self.ts <= STALE else None

    async def run(self) -> None:
        while True:
            try:
                await self.tick()
            except asyncio.CancelledError:
                raise
            except Exception as err:   # never let the loop die
                self.error = f"{type(err).__name__}"
                log.warning("camera check failed [%s]", self.error)
            await asyncio.sleep(2 if time.time() < self.test_until else EVERY)

    async def tick(self) -> None:
        c = await asyncio.to_thread(camera.get, self.db)
        if c["on"] != "1" or not c["host"]:
            self.jpeg, self._prev = None, None
            return
        now = time.time()
        self.reason = "paused" if c["paused"] == "1" else "charger" if c["charger_pause"] == "1" and await asyncio.to_thread(docked, self.db, now) else ""
        if self.reason:
            self.jpeg, self._prev, self.error, self._sub = None, None, "", ""   # nothing is fetched, noted or shown while paused
            return
        if now - self._last["prune"] > 86400:
            self._last["prune"] = now
            await asyncio.to_thread(camevents.prune, self.db, now)
        from_camera = False
        if c["motion"] == "1":
            from_camera = c["onvif"] == "1" and await self._onvif(c, now)
            self.motion_source = "camera" if from_camera else "pictures"
        cry_on = c["cry"] == "1" and cry.available()
        if not self.meter.running and (c["motion"] == "1" or cry_on) and camera.FFMPEG and c["rtsp"] and now - self._last["listen"] >= (CRY_EVERY if cry_on else LISTEN_EVERY):
            self._last["listen"] = now
            await self._sound(c, now, cry_on)
        testing = now < self.test_until
        compare = bool(camera.FFMPEG) and (testing or (c["motion"] == "1" and not from_camera))   # without the camera's own events, movement needs pictures
        ai_due = c["ai"] == "1" and now - self._last["look"] >= LOOK_EVERY
        if not (now < self.watch_until or compare or ai_due):
            return   # nobody is looking and nothing needs a picture, so the camera is left alone
        jpeg = await self._grab(c)
        if not jpeg:
            return
        if compare:
            await self._motion(jpeg, now, c, note=c["motion"] == "1" and not from_camera)
        if ai_due:
            self._last["look"] = now
            await self._look(c, jpeg, now)

    async def _grab(self, c: dict) -> bytes | None:
        """One picture from the camera (one at a time; a picture taken a moment ago by someone else is reused)."""
        async with self._lock:
            if (got := self.fresh()) is not None and time.time() - self.ts < (1.5 if time.time() < self.test_until else EVERY):
                return got
            try:
                jpeg = await camera.snapshot(c)
            except Exception as err:  # noqa: BLE001
                self.error = "No picture: " + ("wrong username or password" if isinstance(err, PermissionError) else str(err) if isinstance(err, RuntimeError) else "the camera did not answer" if isinstance(err, (OSError, asyncio.TimeoutError, aiohttp.ClientError)) else type(err).__name__)
                return None
            if not jpeg:
                self.error = "No picture"
                return None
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

    async def _note(self, kind: str, value: str, now: float, gap: int = QUIET_S) -> None:
        if now - self._last[kind] >= gap:
            self._last[kind] = now
            await asyncio.to_thread(camevents.add, self.db, kind, value, now)

    async def _onvif(self, c: dict, now: float) -> bool:
        """Movement from the camera's own events. False means not available, so the caller compares pictures instead."""
        if not self._sub and now < self._sub_retry:
            return False
        try:
            if not self._sub or now - self._sub_at > ONVIF_RENEW:
                self._sub, self._sub_at = await camonvif.subscribe(c), now
            if camonvif.motion_started(await camonvif.pull(c, self._sub)):
                self.hits.append(now)
                await self._note("motion", "camera", now, camsense.gap(c["gap"]))
        except Exception as err:  # noqa: BLE001
            self._sub, self._sub_retry = "", now + ONVIF_RETRY
            self.motion_error = "wrong login for events" if isinstance(err, PermissionError) else "the camera does not offer events" if isinstance(err, (RuntimeError, ET.ParseError)) else "no answer"
            return False
        self.motion_error = ""
        return True

    async def _motion(self, jpeg: bytes, now: float, c: dict, note: bool = True) -> None:
        small = await camera.tiny(jpeg, c["area"])
        prev, self._prev = self._prev, small
        if not (prev and small):
            return
        mean, share = camsense.measure(prev, small)
        lvl = camsense.level(c["sens"])
        hit = camsense.ratio(mean, share, lvl) >= 1
        self.scores.append((now, round(mean, 1), round(share, 1), hit))
        if hit and note:
            await self._note("motion", f"{mean:.0f}", now, camsense.gap(c["gap"]))

    async def _sound(self, c: dict, now: float, cry_on: bool = False) -> None:
        pcm = None
        try:
            if cry_on:
                pcm = await camera.listen(c)
                loud = camera.peak_db(pcm)
            else:
                loud = await camera.loudest(c)
        except (OSError, asyncio.TimeoutError, RuntimeError):
            return
        if loud is not None and loud >= LOUD_DB:
            await self._note("sound", f"{loud:.0f} dB", now)
        if pcm:
            await camcry.check(self, c, pcm, now)

    async def _look(self, c: dict, jpeg: bytes, now: float) -> None:
        url = await asyncio.to_thread(self.db.get_meta, "ai_url")
        if not url:
            self.error = "AI is on but no AI server is chosen yet (Insights > AI)"
            return
        moving = now - self._last["motion"] < MOVING_S
        try:
            seen = "moving" if moving else await camlook.pose(url, c["ai_model"], jpeg)
        except Exception as err:  # noqa: BLE001
            self.error = f"Position check failed [{type(err).__name__}]"
            return
        await asyncio.to_thread(camevents.add, self.db, "pose", seen, now)
        if c["hook"] and seen != "unclear":
            await self._hook(c, seen != "empty", now)

    async def _hook(self, c: dict, filled: bool, now: float) -> None:
        self._votes = 0 if filled == self._in else self._votes + 1
        if self._votes < HOOK_VOTES:
            return
        try:
            await camhook.send(c["hook"], c["hook_key"], "baby_in_crib" if filled else "crib_empty", now)
        except Exception as err:  # noqa: BLE001
            self.error = f"Webhook failed [{type(err).__name__}]"   # tried again at the next check, since the state is not saved
            return
        self._in, self._votes = filled, 0
