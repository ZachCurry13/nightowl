"""The nursery sound: settings, the sound files, and the loop that starts and stops the sound on the speaker.
Off until switched on. It plays only after he has been asleep with good readings for a while, never at a volume above the cap.
This is a convenience; it never replaces the Owlet app's alarms."""
import asyncio
import aiohttp
import logging
import os
import re
import secrets
import time

from . import cast, noise, recap, soundpack
from .settled import LOOKBACK, baseline_hr, settled

log = logging.getLogger("nightowl")
DEFAULTS = {"on": "0", "speaker": "", "base": "", "name": "pink", "volume": "30", "minutes": "10", "stop_after": "60", "stop_wake": "0"}
LIMITS = {"volume": (5, 60), "minutes": (1, 60), "stop_after": (5, 480)}
CUSTOM_TYPES = {"wav": "audio/wav", "mp3": "audio/mpeg", "ogg": "audio/ogg", "m4a": "audio/mp4"}
MAX_CUSTOM = 25 * 1024 * 1024
HOST = re.compile(r"[A-Za-z0-9.\-]{1,100}")


def get(db) -> dict:
    return {k: db.get_meta(f"sound_{k}") or v for k, v in DEFAULTS.items()}


def clean(body: dict, current: dict, has_custom: bool, packs: set = frozenset()) -> dict:
    """The settings to save from a request; raises ValueError with a plain message."""
    out = {}
    if "speaker" in body:
        host = str(body["speaker"]).strip()
        if host and not (HOST.fullmatch(host) and recap.is_local(f"http://{host}")):
            raise ValueError("The speaker address must be on your own network, like 192.168.1.20")
        out["speaker"] = host
    if "base" in body:
        base = str(body["base"]).strip().rstrip("/")
        if base and not (recap.is_local(base) and base.count("/") == 2):
            raise ValueError("Use an address on your own network like http://192.168.1.10:8080, with no path")
        out["base"] = base
    if "name" in body:
        name = body["name"]
        if name not in noise.SOUNDS and not (name == "custom" and has_custom) and not (isinstance(name, str) and name.startswith("pack-") and name[5:] in packs):
            raise ValueError("Unknown sound")
        out["name"] = body["name"]
    for key, (low, high) in LIMITS.items():
        if key in body:
            if not isinstance(body[key], (int, float)) or isinstance(body[key], bool) or not low <= body[key] <= high:
                raise ValueError(f"{key} must be between {low} and {high}")
            out[key] = str(int(body[key]))
    for key in ("on", "stop_wake"):
        if key in body:
            out[key] = "1" if body[key] is True else "0"
    if (out.get("on") or current["on"]) == "1" and not ((out.get("speaker") if "speaker" in out else current["speaker"]) and (out.get("base") if "base" in out else current["base"])):
        raise ValueError("Fill in both addresses before turning the sound on")
    return out


def token(db) -> str:
    t = db.get_meta("sound_token")
    if not t:
        t = secrets.token_urlsafe(24)
        db.set_meta("sound_token", t)
    return t


class SoundPlayer:
    def __init__(self, db, folder: str, now=time.time, speaker=cast):
        self.db, self.folder, self.now, self.speaker = db, folder, now, speaker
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

    async def halt(self, s: dict) -> None:
        self.playing = False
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

    async def tick(self) -> None:
        s = await asyncio.to_thread(get, self.db)
        ready = s["on"] == "1" and s["speaker"] and s["base"]
        if not ready:
            if self.playing and not (self._test and not self._test.done()):
                await self.halt(s)
            self.armed = False
            return
        now = self.now()
        rows = await asyncio.to_thread(self.db.between, int(now - LOOKBACK), int(now) + 1)
        state, minutes = settled(rows, now, await asyncio.to_thread(baseline_hr, self.db, now))
        if state == "awake":
            self.armed = True
        try:
            if not self.playing:
                if self.armed and state == "asleep" and minutes >= int(s["minutes"]):
                    await self.start(s)
                    self.armed = False
            elif self._test and not self._test.done():
                return
            elif now - self.started >= int(s["stop_after"]) * 60 or (s["stop_wake"] == "1" and state == "awake" and minutes >= 3):
                await self.halt(s)
            else:
                heard = await asyncio.to_thread(self.speaker.state, s["speaker"])
                if heard == "finished":
                    await self.start(s)     # the file ran out; go round again
                elif heard == "stopped":
                    self.playing = False    # someone stopped it on purpose; leave it off until he sleeps again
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
