"""A daily backup file in the data folder, keeping the last few. Off until switched on.
The file is the whole database, so it is private to the account that runs NightOwl (mode 0600). It is written whole and then moved,
so a half-written file never counts, and an old backup is removed only after a new one is saved."""
import asyncio
import datetime as dt
import logging
import os
import re
import time

from .nudges import _minutes

log = logging.getLogger("nightowl")
NAME = re.compile(r"nightowl-(\d{4}-\d{2}-\d{2})\.db")


def folder(cfg) -> str:
    return os.path.join(cfg.data_dir, "backups")


def listing(path: str) -> list[dict]:
    """Backups, newest first, as {name, size, date}."""
    try:
        names = sorted((n for n in os.listdir(path) if NAME.fullmatch(n)), reverse=True)
    except FileNotFoundError:
        return []
    return [{"name": n, "size": os.path.getsize(os.path.join(path, n)), "date": NAME.fullmatch(n).group(1)} for n in names]


def save(db, path: str, day: dt.date, keep: int) -> str:
    os.makedirs(path, exist_ok=True)
    target, tmp = os.path.join(path, f"nightowl-{day.isoformat()}.db"), os.path.join(path, "backup.part")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(db.backup_bytes())
    os.replace(tmp, target)
    for old in listing(path)[keep:]:
        os.remove(os.path.join(path, old["name"]))
    return target


class AutoBackup:
    def __init__(self, db, cfg, now=time.time):
        self.db, self.cfg, self.now, self.error = db, cfg, now, ""

    async def tick(self) -> bool:
        db = self.db
        if db.get_meta("backup_on") != "1":
            return False
        local = dt.datetime.fromtimestamp(self.now(), self.cfg.tz)
        path = folder(self.cfg)
        if local.hour * 60 + local.minute < _minutes(db.get_meta("backup_time") or "03:00") or any(b["date"] == local.date().isoformat() for b in listing(path)):
            return False
        try:
            await asyncio.to_thread(save, db, path, local.date(), int(db.get_meta("backup_keep") or 7))
        except OSError as err:   # a full or read-only disk must not break anything else
            self.error = f"Could not save the backup ({type(err).__name__})"
            log.warning(self.error)
            return False
        self.error = ""
        return True

    async def run(self) -> None:
        while True:
            try:
                await self.tick()
            except Exception:
                log.exception("backup failed")
            await asyncio.sleep(300)
