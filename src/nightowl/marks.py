"""Notes about what really happened (rocking, asleep, woke, feeding, body position, which foot the sock is on), to check the sock's state and NightOwl's own guess against."""
import time

KINDS = ("rocking", "asleep", "woke", "position", "feeding", "fed", "foot")
FEET = ("left", "right")
POSITIONS = ("back", "left side", "right side", "tummy", "held")
AGO = (0, 5, 10)   # minutes: a mark is often made a little after the fact


def _changed(db) -> None:
    db.set_meta("marks_rev", str(int(time.time() * 1000)))   # the night chart's cache watches this


def _check(kind, value) -> str:
    if kind not in KINDS:
        raise ValueError("Unknown mark")
    if kind == "position":
        if value not in POSITIONS:
            raise ValueError("Unknown position")
    elif kind == "foot":
        if value not in FEET:
            raise ValueError("Choose left or right foot")
    else:
        value = ""
    return value


def add(db, kind, value, ago, now: float) -> dict:
    value = _check(kind, value)
    if ago not in AGO:
        raise ValueError("Choose now, 5 or 10 minutes ago")
    ts = int(now - ago * 60)
    db.run("INSERT INTO marks (ts, kind, value) VALUES (?, ?, ?)", (ts, kind, value))
    _changed(db)
    return {"ts": ts, "kind": kind, "value": value}


def put(db, kind, value, ts: int) -> None:
    """What was so at one exact moment, in place of what was said about it before."""
    value = _check(kind, value)
    db.run("DELETE FROM marks WHERE kind = ? AND ts = ?", (kind, ts))
    db.run("INSERT INTO marks (ts, kind, value) VALUES (?, ?, ?)", (ts, kind, value))
    _changed(db)


def undo(db) -> bool:
    gone = db.run("DELETE FROM marks WHERE id = (SELECT MAX(id) FROM marks)").rowcount > 0
    if gone:
        _changed(db)
    return gone


def between(db, start: int, end: int) -> list[dict]:
    return db.rows("SELECT ts, kind, value FROM marks WHERE ts BETWEEN ? AND ? ORDER BY ts", (int(start), int(end)))


def recent(db, n: int = 20) -> list[dict]:
    return db.rows("SELECT ts, kind, value FROM marks ORDER BY id DESC LIMIT ?", (n,))
