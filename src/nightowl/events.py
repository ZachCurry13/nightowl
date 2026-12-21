"""Events for other apps: a short JSON message to a web address when the baby falls asleep, wakes, or an alert fires.
Messages hold no readings. Home Assistant (webhook trigger), Node-RED and similar tools can act on them.
Off until an address is saved; each event has its own switch."""
import asyncio
import json
import logging
import time

import aiohttp

from .nudges import clean_url
from . import restarts
from .settled import LOOKBACK, baseline_hr, settled

log = logging.getLogger("nightowl")
KINDS = ("asleep", "woke", "alert")
SETTLE_MIN = 3        # minutes in a state before it counts, so a restless minute is not a wake-up


def get(db) -> dict:
    return {"url_set": bool(db.get_meta("ev_url")), **{k: db.get_meta(f"ev_{k}") == "1" for k in (*KINDS, "light")}}


def clean(body: dict) -> dict:
    out = {}
    if body.get("url"):
        out["url"] = clean_url(body["url"])
    for k in (*KINDS, "light"):
        if k in body:
            out[k] = "1" if body[k] is True else "0"
    return out


async def post(url: str, payload: dict) -> None:
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as s, s.post(url, json=payload) as r:
        await r.content.read(1024)
        if r.status >= 300:
            raise ValueError(f"The address answered {r.status}")


async def fire(db, kind: str, extra: dict | None = None, now: float | None = None, force: bool = False) -> bool:
    """Send one event if there is an address and the event is switched on (a test ignores the switch). False if nothing was sent."""
    url = await asyncio.to_thread(db.get_meta, "ev_url")
    if not url or not (force or await asyncio.to_thread(db.get_meta, f"ev_{kind}") == "1"):
        return False
    payload = {"source": "nightowl", "event": kind, "time": int(now or time.time()), **(extra or {})}
    if kind == "woke" and await asyncio.to_thread(db.get_meta, "ev_light") == "1":
        payload["hint"] = "dim_red_light"
    try:
        await post(url, payload)
    except (aiohttp.ClientError, ValueError, TimeoutError) as err:
        log.warning("event %s not sent: %s", kind, type(err).__name__)
        return False
    return True


class Eventer:
    """Watches the sleep state and sends 'asleep' and 'woke' when it changes and holds for a few minutes."""
    def __init__(self, db, now=time.time):
        self.db, self.now, self.state = db, now, None

    async def tick(self) -> str | None:
        now = self.now()
        rows = await asyncio.to_thread(restarts.rows, self.db, int(now - LOOKBACK), int(now) + 1)
        kind, minutes = settled(rows, now, await asyncio.to_thread(baseline_hr, self.db, now))
        if kind is None or minutes < SETTLE_MIN or kind == self.state:
            return None
        first, self.state = self.state is None, kind   # the first look after a start only learns the state; it sends nothing
        if first:
            return None
        await fire(self.db, "asleep" if kind == "asleep" else "woke", now=now)
        return kind

    async def run(self) -> None:
        while True:
            try:
                await self.tick()
            except Exception:
                log.exception("event check failed")
            await asyncio.sleep(30)
