"""Remembers when NightOwl started, so a hole in the readings can be explained ("NightOwl restarted") instead of looking like a sock problem."""
import json

KEEP = 100
MIN_GAP_FILL = 120  # a hole longer than this (two missed readings) is worth filling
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


BRIDGE_MAX = 1800   # seconds: the longest restart hole that is carried across for the Live minutes and the automations


def fill(rows: list[dict], restarts: list[int]) -> list[dict]:
    """Rows with a hole that NightOwl's own restart caused filled in, so the minutes in a state keep counting through a restart.
    Only when the hole is under BRIDGE_MAX, a restart happened inside it, and the readings on both sides match (same sleep state, sock worn, off the charger).
    The filled rows are copies of the reading before the hole, marked synthetic; they are for the Live page and the automations only, never saved and never in totals."""
    if not restarts:
        return rows

    def worn(r):
        return r.get("hr") is not None and not (r.get("charging") or 0) > 0
    out = []
    for a, b in zip(rows, rows[1:] + [None]):
        out.append(a)
        if b is None or not MIN_GAP_FILL < b["ts"] - a["ts"] <= BRIDGE_MAX or not (worn(a) and worn(b)):
            continue
        same = a["sleep"] == b["sleep"] or (a["sleep"] in (8, 15) and b["sleep"] in (8, 15))
        if same and any(a["ts"] < r <= b["ts"] for r in restarts):
            out.extend({**a, "ts": t, "synthetic": True} for t in range(a["ts"] + 60, b["ts"], 60))
    return out


def rows(db, start: int, end: int) -> list[dict]:
    """Stored readings from start to end with restart holes filled (see fill)."""
    return fill(db.between(start, end), recent(db, KEEP))


def gaps(times: list[int], restarts: list[int]) -> list[dict]:
    """Holes between consecutive reading times, as {start, end, minutes, restart}. restart is True if NightOwl started inside the hole."""
    out = []
    for a, b in zip(times, times[1:]):
        if b - a > MIN_GAP:
            out.append({"start": a, "end": b, "minutes": round((b - a) / 60), "restart": any(a < r <= b for r in restarts)})
    return out
