"""What the camera noticed: movement (its own events, or two pictures compared), loud sound and crying, the position the AI sees, and the webhook that tells another system.
Each finding is a short note (camevents); nothing seen or heard is saved. Mixed into camwatch.Watcher, which decides when each of these runs."""
import asyncio
from xml.etree import ElementTree as ET

from . import camaudio, camcry, camera, camevents, camhook, camlook, camonvif, camsense

QUIET_S = 60         # at most one sound note per this many seconds
MOVING_S = 60        # a movement note this recent counts as 'moving' without asking the AI
ONVIF_RETRY = 60     # seconds before asking the camera for events again after a failure
ONVIF_RENEW = 3000   # seconds; the subscription is asked for 1 hour, so it is started again before then
ONVIF_WAIT = 2       # seconds a picture may wait for the camera's events; a slower answer is picked up at the next look
HOOK_VOTES = 2       # the same answer this many checks in a row before the webhook is told
COMPARE_MAX = 30     # seconds; pictures further apart than this are not compared, since the light may have changed in between


class Noticing:
    async def _note(self, kind: str, value: str, now: float, gap: int = QUIET_S) -> None:
        if now - self._last[kind] >= gap:
            self._last[kind] = now
            await asyncio.to_thread(camevents.add, self.db, kind, value, now)

    async def _events(self, c: dict, now: float) -> None:
        """Movement from the camera's own events when it offers them; otherwise the caller compares pictures."""
        if c["motion"] != "1" or c["onvif"] != "1":
            self.events_ok = False
        elif self._sub or now >= self._sub_retry:
            await asyncio.wait({self.aside("events", self._onvif, c, now)}, timeout=ONVIF_WAIT)
        if c["motion"] == "1":
            self.motion_source = "camera" if self.events_ok else "pictures"

    async def _onvif(self, c: dict, now: float) -> None:
        try:
            if not self._sub or now - self._sub_at > ONVIF_RENEW:
                self._sub, self._sub_at = await camonvif.subscribe(c), now
            moved = camonvif.motion_started(await camonvif.pull(c, self._sub))
        except Exception as err:  # noqa: BLE001
            self._sub, self._sub_retry, self.events_ok = "", now + ONVIF_RETRY, False
            self.motion_error = "wrong login for events" if isinstance(err, PermissionError) else "the camera does not offer events" if isinstance(err, (RuntimeError, ET.ParseError)) else "no answer"
            return
        self.motion_error, self.events_ok = "", True
        if moved:
            self.hits.append(now)
            await self._note("motion", "camera", now, camsense.gap(c["gap"]))

    async def _motion(self, jpeg: bytes, now: float, c: dict, note: bool = True) -> None:
        small = await camera.tiny(jpeg, c["area"])
        prev, self._prev = self._prev, (now, c["area"], small)
        if not (prev and small and prev[2]) or prev[1] != c["area"] or now - prev[0] > COMPARE_MAX or now == prev[0]:
            return
        mean, share = camsense.measure(prev[2], small)
        hit = camsense.ratio(mean, share, camsense.level(c["sens"])) >= 1
        self.scores.append((now, round(mean, 1), round(share, 1), hit))
        if hit and note:
            await self._note("motion", f"{mean:.0f}", now, camsense.gap(c["gap"]))

    async def _sound(self, c: dict, now: float, cry_on: bool = False) -> None:
        try:
            pcm = await camera.listen(c)
        except (OSError, asyncio.TimeoutError, RuntimeError):
            return
        loud = camera.peak_db(pcm)
        if loud is not None and loud >= camaudio.LOUD_DB:
            await self._note("sound", f"{loud:.0f} dB", now)
        if pcm and cry_on:
            await camcry.check(self, c, pcm, now)

    async def _look(self, c: dict, jpeg: bytes, now: float) -> None:
        url = await asyncio.to_thread(self.ai)
        if not url:
            self.trouble["look"] = "The position check is on, but no AI server is chosen yet (Settings, Insights)."
            return
        try:
            seen = "moving" if now - self._last["motion"] < MOVING_S else await camlook.pose(url, c["ai_model"], jpeg)
        except Exception as err:  # noqa: BLE001
            self.trouble["look"] = "The position check did not work: " + camlook.why(err, c["ai_model"])
            return
        self.trouble.pop("look", None)
        if seen != "moving":
            self.looked = (int(now), jpeg, seen)
        await asyncio.to_thread(camevents.add, self.db, "pose", seen, now)
        if c["hook"] and seen != "unclear":
            await self._hook(c, seen != "empty", now)

    async def _hook(self, c: dict, filled: bool, now: float) -> None:
        self._votes = self._votes + 1 if filled == self._seen else 1
        self._seen = filled
        if filled == self._in or self._votes < HOOK_VOTES:
            return
        try:
            await camhook.send(c["hook"], c["hook_key"], "baby_in_crib" if filled else "crib_empty", now)
        except Exception as err:  # noqa: BLE001
            self.trouble["hook"] = f"The webhook did not accept the message ({str(err) if isinstance(err, RuntimeError) else type(err).__name__}). It is tried again at the next check."
            return
        self._in = filled   # saved only once it was told, so a failed call is tried again
        self.trouble.pop("hook", None)
