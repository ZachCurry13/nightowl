"""Phone nudges: a short push message (ntfy style) for the sock battery and for missing readings.
Off until you switch it on and give an address. Messages hold no health values. This is a convenience only and
never replaces the Owlet app's alarms."""
import asyncio
import ipaddress
import logging
import time
from urllib.parse import urlsplit

import aiohttp

log = logging.getLogger("nightowl")
REPEAT_S = 6 * 3600       # the same nudge is not repeated sooner than this
SILENT_MIN = 30           # minutes without a reading before "no readings"
BATTERY_LOW = 20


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
    if not latest or (latest.get("charging") or 0) > 0:
        return out
    if latest.get("battery") is not None and latest["battery"] <= battery_low:
        out["battery"] = f"Sock battery is {round(latest['battery'])}%. Put it on the charger."
    if now - latest["ts"] > silent_min * 60:
        out["silent"] = f"No readings for {round((now - latest['ts']) / 60)} minutes. Check the sock and base station."
    return out


async def send(url: str, message: str) -> None:
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as s, s.post(url, data=message.encode(), headers={"Title": "NightOwl"}) as r:
        await r.content.read(1024)
        if r.status >= 300:
            raise ValueError(f"The push service answered {r.status}")


class Nudger:
    def __init__(self, db, status=None, now=time.time, push_key=None):
        self.db, self.status, self.now, self.push_key, self.sent = db, status, now, push_key, {}

    async def tick(self) -> list[str]:
        """One look: send what is due and not recently sent; forget nudges whose cause has cleared."""
        if self.db.get_meta("nudge_on") != "1":
            return []
        now = self.now()
        latest = await asyncio.to_thread(self.db.latest)
        todo = due(latest, now, int(self.db.get_meta("nudge_silent_min") or SILENT_MIN), int(self.db.get_meta("nudge_battery") or BATTERY_LOW), getattr(self.status, "state", ""))
        self.sent = {k: t for k, t in self.sent.items() if k in todo}
        sent = []
        for name, message in todo.items():
            if now - self.sent.get(name, 0) >= REPEAT_S:
                self.sent[name] = now
                sent.append(name)
                await asyncio.to_thread(self.db.run, "INSERT INTO notices (ts, kind, text) VALUES (?, ?, ?)", (int(now), name, message))
                await self._deliver(message)
        return sent

    async def _deliver(self, message: str) -> None:
        """The bell already has it; also try the push address and every phone. One failing never blocks the others."""
        url = self.db.get_meta("nudge_url")
        if url:
            try:
                await send(url, message)
            except (aiohttp.ClientError, ValueError, TimeoutError) as err:
                log.warning("nudge not sent to the push address: %s", type(err).__name__)
        if self.push_key:
            from .push_send import push_all
            await push_all(self.push_key(), self.db, {"title": "NightOwl", "body": message})

    async def run(self) -> None:
        while True:
            try:
                await self.tick()
            except Exception:  # a nudge problem must never stop anything else
                log.exception("nudge check failed")
            await asyncio.sleep(60)
