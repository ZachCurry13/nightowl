"""A short morning message: "last night's summary is ready". It holds no numbers; the summary stays in the app.
Off until switched on. Sent once a day at the time you pick, only if the sock reported something in the last day."""
import asyncio
import datetime as dt
import logging
import time

from .nudges import _minutes

log = logging.getLogger("nightowl")
TEXT = "Last night's summary is ready."


class Morning:
    def __init__(self, db, nudger, tz=None, now=time.time):
        self.db, self.nudger, self.tz, self.now = db, nudger, tz, now

    async def tick(self) -> bool:
        db, now = self.db, self.now()
        if db.get_meta("summary_on") != "1":
            return False
        local = dt.datetime.fromtimestamp(now, self.tz or dt.timezone.utc)
        if local.hour * 60 + local.minute < _minutes(db.get_meta("summary_time") or "07:30") or db.get_meta("summary_last") == local.date().isoformat():
            return False
        await asyncio.to_thread(db.set_meta, "summary_last", local.date().isoformat())   # marked first: a failed send is not retried all morning
        latest = await asyncio.to_thread(db.latest)
        if not latest or now - latest["ts"] > 86400:
            return False
        await self.nudger.notify("summary", TEXT)
        return True

    async def run(self) -> None:
        while True:
            try:
                await self.tick()
            except Exception:
                log.exception("morning summary failed")
            await asyncio.sleep(60)
