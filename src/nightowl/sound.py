"""The nursery sound: settings, the sound files, and the loop that starts and stops the sound on the speaker.
Off until switched on. It plays only after he has been asleep with good readings for a while, never at a volume above the cap.
This is a convenience; it never replaces the Owlet app's alarms."""
import asyncio
import aiohttp
import logging
import os
import time
from zoneinfo import ZoneInfo

from . import cast, noise, restarts, soundlog, soundpack, soundrules
from .soundsettings import CUSTOM_TYPES, DEFAULTS, LIMITS, MAX_CUSTOM, clean, get, token  # noqa: F401  (re-exported for the routes and tests)
from .liveinfo import session
from .settled import FRESH, LOOKBACK, baseline_hr, settled

log = logging.getLogger("nightowl")
class SoundPlayer:
    def __init__(self, db, folder: str, now=time.time, speaker=cast, tz=None):
        self.db, self.folder, self.now, self.speaker, self.tz = db, folder, now, speaker, tz
        self.foot_done, self.timed_done = None, ""   # the sock session and the day that already had their start
        self.playing, self.started, self.armed, self.error, self._lock = False, 0.0, False, "", asyncio.Lock()
        self._test, self.jobs, self._bg = None, {}, set()

    def custom(self) -> tuple[str, str] | None:
        """(path, content type) of the uploaded file, if there is one."""
        for ext, mime in CUSTOM_TYPES.items():
            path = os.path.join(self.folder, f"custom.{ext}")
            if os.path.exists(path):
                return path, mime
        return None

    async def file_for(self, name: str) -> tuple[str, str]:
        """Path and type of a sound, making it first if it does not exist yet."""
        if name.startswith("pack-"):
            path = soundpack.path_for(self.folder, name[5:])
            if not os.path.exists(path):
                raise ValueError("That sound is not downloaded")
            return path, "audio/wav"
        if name == "custom":
            found = self.custom()
            if not found:
                raise ValueError("No file uploaded")
            return found
        path = os.path.join(self.folder, f"{name}.wav")
        async with self._lock:
            if not os.path.exists(path):
                os.makedirs(self.folder, exist_ok=True)
                await asyncio.to_thread(noise.write, name, path)
        return path, "audio/wav"

    def install(self, item: dict) -> None:
        """Download a listed free sound in the background; the page watches self.jobs."""
        if self.jobs.get(item["id"], {}).get("state") == "working":
            return
        job = self.jobs[item["id"]] = {"state": "working", "text": "Starting…"}
        task = asyncio.create_task(self._install(item, job))
        self._bg.add(task)
        task.add_done_callback(self._bg.discard)

    async def _install(self, item: dict, job: dict) -> None:
        try:
            await soundpack.install(item, self.folder, job)
            self.jobs.pop(item["id"], None)
        except (ValueError, aiohttp.ClientError, TimeoutError, OSError) as err:
            job.update(state="error", text=str(err) if isinstance(err, ValueError) else f"The download failed ({type(err).__name__})")
            log.warning("sound pack %s: %s", item["id"], job["text"])
        except Exception:   # never leave the page waiting on a job that died
            job.update(state="error", text="Something went wrong while getting this sound")
            log.exception("sound pack %s failed", item["id"])

    async def start(self, s: dict) -> None:
        path, mime = await self.file_for(s["name"])
        url = f"{s['base']}/sound/{await asyncio.to_thread(token, self.db)}/{s['name']}.{path.rsplit('.', 1)[1]}"
        await asyncio.to_thread(self.speaker.play, s["speaker"], url, int(s["volume"]) / 100, mime)
        self.playing, self.started, self.error = True, self.now(), ""
        await asyncio.to_thread(soundlog.start, self.db, self.started, s["name"])

    async def halt(self, s: dict) -> None:
        await self._ended()
        try:
            await asyncio.to_thread(self.speaker.stop, s["speaker"])
        except cast.CastError as err:
            self.error = str(err)
            log.warning("sound: %s", err)

    async def test_later(self) -> None:
        """Start the test in the background and return at once: a slow speaker must not make the web request time out (a proxy answers 504 after about 30 s).
        The page watches `playing` and `error` in /api/sound."""
        s = await asyncio.to_thread(get, self.db)
        if not (s["speaker"] and s["base"]):
            raise ValueError("Fill in both addresses first")
        self.error = ""

        async def go():
            try:
                await self.test()
            except (ValueError, cast.CastError) as err:
                self.error = str(err)
                log.warning("sound test failed: %s", err)
            except Exception:
                self.error = "The test failed for an unknown reason"
                log.exception("sound test failed")
        task = asyncio.create_task(go())
        self._bg.add(task)
        task.add_done_callback(self._bg.discard)

    async def test(self, seconds: int = 10) -> None:
        """Play for a few seconds so the speaker and the address can be checked."""
        s = await asyncio.to_thread(get, self.db)
        if not (s["speaker"] and s["base"]):
            raise ValueError("Fill in both addresses first")
        await self.start(s)
        self.armed = False
        async def later():
            await asyncio.sleep(seconds)
            await self.halt(s)
        self._test = asyncio.create_task(later())

    async def _ended(self) -> None:
        """The sound is no longer playing: close its entry in the history."""
        if self.playing:
            await asyncio.to_thread(soundlog.stop, self.db, self.now())
        self.playing = False

    async def _should_start(self, s: dict, now: float, rows: list[dict], state: str | None, minutes: float) -> bool:
        """Whether the chosen start rule says go right now. The start window applies to 'asleep' and 'on_foot'."""
        mode = s["start_mode"]
        if mode == "at_time":
            due = soundrules.timed_start_due(s, now, self.tz, self.timed_done)
            if due:
                self.timed_done = soundrules._local(now, self.tz).date().isoformat()
            return due
        if not soundrules.in_window(s, now, self.tz):
            return False
        if mode == "on_foot":
            wide = await asyncio.to_thread(restarts.rows, self.db, int(now - 14 * 3600), int(now) + 1)
            sess = session(wide)
            begun = soundrules.foot_begun(sess, wide, now) if sess and now - sess[-1]["ts"] <= FRESH else None
            if self.foot_done is None:
                self.foot_done = begun or 0   # a session already running when NightOwl starts (or the sound is switched on) does not count; 0 means "none yet"
                return False
            if begun and begun != self.foot_done and now - begun >= int(s["delay"]) * 60:
                self.foot_done = begun
                return True
            return False
        return self.armed and state == "asleep" and minutes >= int(s["minutes"])

    async def tick(self) -> None:
        s = await asyncio.to_thread(get, self.db)
        ready = s["on"] == "1" and s["speaker"] and s["base"]
        if not ready:
            if self.playing and not (self._test and not self._test.done()):
                await self.halt(s)
            self.armed, self.foot_done = False, None
            return
        now = self.now()
        rows = await asyncio.to_thread(restarts.rows, self.db, int(now - LOOKBACK), int(now) + 1)
        state, minutes = settled(rows, now, await asyncio.to_thread(baseline_hr, self.db, now))
        if state == "awake":
            self.armed = True
        try:
            if not self.playing:
                if await self._should_start(s, now, rows, state, minutes):
                    await self.start(s)
                    self.armed = False
            elif self._test and not self._test.done():
                return
            elif (now - self.started >= int(s["stop_after"]) * 60 or (s["stop_wake"] == "1" and state == "awake" and minutes >= 3)
                  or (s["stop_charger"] == "1" and soundrules.on_charger(rows, now)) or soundrules.clock_stop_due(s, self.started, now, self.tz)):
                await self.halt(s)
            else:
                heard = await asyncio.to_thread(self.speaker.state, s["speaker"])
                if heard == "finished":
                    await self.start(s)     # the file ran out; go round again
                elif heard == "stopped":
                    await self._ended()     # someone stopped it on purpose; leave it off until the next start
        except (cast.CastError, ValueError) as err:
            self.error, self.armed = str(err), False
            log.warning("sound: %s", err)

    async def run(self) -> None:
        while True:
            try:
                await self.tick()
            except Exception:   # a sound problem must never stop anything else
                log.exception("sound check failed")
            await asyncio.sleep(30)
