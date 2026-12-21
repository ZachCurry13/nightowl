"""Phone nudges: a short push message (ntfy style) for the sock battery and for missing readings.
Off until you switch it on and give an address. Messages hold no health values. This is a convenience only and
never replaces the Owlet app's alarms."""
import asyncio
import datetime as dt
import ipaddress
import logging
import time
from urllib.parse import urlsplit

import aiohttp

log = logging.getLogger("nightowl")
REPEAT_S = 6 * 3600       # the same nudge is not repeated sooner than this
SILENT_MIN = 30           # minutes without a reading before "no readings"
BATTERY_LOW = 20
URGENT = {"login", "silent", "sock_off", "skin_warm", "cry"}   # still sent during quiet hours, and wake a phone that is lying idle
SHORT_LIVED = {"cry": 600}   # seconds after which an undelivered message is dropped, because it would only mislead; an hour for the others


def clean_url(text) -> str:
    parts = urlsplit(str(text or "").strip())
    if parts.scheme not in ("http", "https") or not parts.hostname or parts.username or parts.password:
        raise ValueError("Use an address like https://ntfy.sh/your-secret-topic")
    try:
        ip = ipaddress.ip_address(parts.hostname)
        if ip.is_link_local or ip.is_unspecified or ip.is_multicast:
            raise ValueError("That address is not allowed")
    except ValueError as err:
        if "not allowed" in str(err):
            raise
    return text.strip()[:300]


def due(latest: dict | None, now: float, silent_min: int = SILENT_MIN, battery_low: int = BATTERY_LOW, state: str = "") -> dict[str, str]:
    """Which nudges apply right now, as {name: message}. Charging sock: no nudges about it (it is on the dock)."""
    out = {"login": "Owlet rejected the login. Check the email and password."} if state == "login_rejected" else {}
    if state == "paused" or not latest or (latest.get("charging") or 0) > 0:
        return out
    if latest.get("battery") is not None and latest["battery"] <= battery_low:
        out["battery"] = f"Sock battery is {round(latest['battery'])}%. Put it on the charger."
    if now - latest["ts"] > silent_min * 60:
        out["silent"] = f"No readings for {round((now - latest['ts']) / 60)} minutes. Check the sock and base station."
    return out


async def send(url: str, message: str, urgent: bool = False) -> None:
    headers = {"Title": "NightOwl", **({"Priority": "high"} if urgent else {})}   # the names ntfy uses; other services ignore them
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as s, s.post(url, data=message.encode(), headers=headers) as r:
        await r.content.read(1024)
        if r.status >= 300:
            raise ValueError(f"The push service answered {r.status}")


def _minutes(text: str) -> int:
    h, m = text.split(":")
    return int(h) * 60 + int(m)


def in_quiet(db, now: float, tz=None) -> bool:
    """True during the quiet hours you set (they may run past midnight)."""
    if db.get_meta("quiet_on") != "1":
        return False
    start, end = _minutes(db.get_meta("quiet_from") or "21:00"), _minutes(db.get_meta("quiet_to") or "06:00")
    local = dt.datetime.fromtimestamp(now, tz or dt.timezone.utc)
    cur = local.hour * 60 + local.minute
    return start <= cur < end if start <= end else cur >= start or cur < end


class Nudger:
    def __init__(self, db, status=None, now=time.time, push_key=None, tz=None):
        self.db, self.status, self.now, self.push_key, self.tz, self.sent = db, status, now, push_key, tz, {}

    async def tick(self) -> list[str]:
        """One look: send what is due and not recently sent; forget nudges whose cause has cleared."""
        if self.db.get_meta("nudge_on") != "1":
            return []
        now = self.now()
        latest = await asyncio.to_thread(self.db.latest)
        todo = due(latest, now, int(self.db.get_meta("nudge_silent_min") or SILENT_MIN), int(self.db.get_meta("nudge_battery") or BATTERY_LOW), getattr(self.status, "state", ""))
        todo.update(await asyncio.to_thread(self._watch, now))
        self.sent = {k: t for k, t in self.sent.items() if k in todo}
        sent, quiet = [], await asyncio.to_thread(in_quiet, self.db, now, self.tz)
        for name, message in todo.items():
            if quiet and name not in URGENT:
                continue   # nothing is marked as sent, so it goes out when the quiet hours end if it still applies
            if now - self.sent.get(name, 0) >= REPEAT_S:
                self.sent[name] = now
                sent.append(name)
                await self.notify(name, message, alert=True)
        return sent

    def _watch(self, now: float) -> dict[str, str]:
        """Nudges that need the last few hours of readings: the sock came off, and (only if switched on) skin warmer than usual."""
        from . import liveinfo   # late: keeps this module light for the tests that only use due()
        rows = self.db.between(int(now - 3 * 3600), int(now) + 1)
        out = {}
        if liveinfo.off_foot(rows, now):
            out["sock_off"] = "The sock is not reading him. It may have come off or lost contact."
        if self.db.get_meta("skin_alert") == "1" and liveinfo.skin_warm(self.db, rows, now):
            out["skin_warm"] = "His skin temperature has been higher than usual for a while. Check the room and his bedding."
        return out

    async def notify(self, kind: str, message: str, alert: bool = False) -> None:
        """Bell first, then the push address and phones; an alert is also an event for other apps."""
        await asyncio.to_thread(self.db.run, "INSERT INTO notices (ts, kind, text) VALUES (?, ?, ?)", (int(self.now()), kind, message))
        await self._deliver(kind, message)
        if alert:
            from . import events   # late: events imports this module
            await events.fire(self.db, "alert", {"kind": kind})

    async def _deliver(self, kind: str, message: str) -> None:
        """The bell already has it; also try the push address and every phone. One failing never blocks the others."""
        url, urgent = self.db.get_meta("nudge_url"), kind in URGENT
        if url:
            try:
                await send(url, message, urgent)
            except (aiohttp.ClientError, ValueError, TimeoutError) as err:
                log.warning("nudge not sent to the push address: %s", type(err).__name__)
        if self.push_key:
            from .push_send import push_all
            await push_all(self.push_key(), self.db, {"title": "NightOwl", "body": message, "tag": kind}, urgent, SHORT_LIVED.get(kind, 3600))   # tag: a newer message replaces only its own kind

    async def run(self) -> None:
        while True:
            try:
                await self.tick()
            except Exception:  # a nudge problem must never stop anything else
                log.exception("nudge check failed")
            await asyncio.sleep(60)
