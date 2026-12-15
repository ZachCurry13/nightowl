"""Remembers when NightOwl started, so a hole in the readings can be explained ("NightOwl restarted") instead of looking like a sock problem."""
import json

KEEP = 100
MIN_GAP = 300      # seconds between two readings before it counts as a hole (the sock reports about once a minute)


def _all(db) -> list[int]:
    try:
        return [int(t) for t in json.loads(db.get_meta("restarts") or "[]")]
    except (ValueError, TypeError):
        return []


def record(db, now: float) -> None:
    db.set_meta("restarts", json.dumps((_all(db) + [int(now)])[-KEEP:]))


def recent(db, n: int = 20) -> list[int]:
    return _all(db)[-n:]


def gaps(times: list[int], restarts: list[int]) -> list[dict]:
    """Holes between consecutive reading times, as {start, end, minutes, restart}. restart is True if NightOwl started inside the hole."""
    out = []
    for a, b in zip(times, times[1:]):
        if b - a > MIN_GAP:
            out.append({"start": a, "end": b, "minutes": round((b - a) / 60), "restart": any(a < r <= b for r in restarts)})
    return out
