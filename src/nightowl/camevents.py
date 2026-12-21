"""What the camera noticed (motion, loud sound, the position the AI sees). Only these short records are kept, never video, and only for KEEP_DAYS."""
import time

KEEP_DAYS = 30
LATEST_S = 12 * 3600   # seconds; an older note is not shown as the latest
KINDS = ("motion", "sound", "pose", "cry")   # older copies also stored "look" notes; they just age out


def add(db, kind: str, value: str, now: float) -> None:
    db.run("INSERT INTO cam_events (ts, kind, value) VALUES (?, ?, ?)", (int(now), kind, str(value)[:300]))
    db.set_meta("cam_rev", str(int(time.time() * 1000)))   # the night chart's cache watches this


def between(db, start: int, end: int) -> list[dict]:
    return db.rows("SELECT ts, kind, value FROM cam_events WHERE ts BETWEEN ? AND ? ORDER BY ts", (int(start), int(end)))


def last(db, kind: str, since: float = 0) -> dict | None:
    got = db.rows("SELECT ts, value FROM cam_events WHERE ts >= ? AND kind = ? ORDER BY ts DESC, id DESC LIMIT 1", (int(since), kind))
    return got[0] if got else None


def latest(db, now: float) -> dict:
    """The newest note of each kind, for the screens. They show a clock time and no date, so an older one would look like tonight's: those are left out."""
    return {k: last(db, k, now - LATEST_S) for k in KINDS}


def prune(db, now: float) -> None:
    db.run("DELETE FROM cam_events WHERE ts < ?", (int(now - KEEP_DAYS * 86400),))
