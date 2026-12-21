"""NightOwl's own guess at asleep or awake, shown beside the sock's state. It changes nothing else (not the totals, wakings, alerts, sound or events).
Rules only, and the numbers are untuned guesses until there are marks to check them against (see scoring.py).
A reading is awake if there is movement. Asleep needs calm and, when this baby's own levels are known, a heart rate nearer the asleep level than the awake level.
The sock's "awake" is overridden only when that calm, low heart rate holds for STILL_READS readings in a row. A short run is "unsure" (None)."""
import statistics

from . import settled
from .stats import ASLEEP

MOVE_MAX = 10      # movement above this is awake (same as settled.py)
MID = 0.4          # "low" is within this fraction of the way from the asleep level up to the awake level
STILL_READS = 5    # calm and low in a row before the sock's "awake" is overridden
HOLD_READS = 3     # a different state must hold this long, so one restless reading is not a waking
MAX_GAP = 300      # seconds; a longer hole breaks a run
WINDOW = 7 * 86400
_cache: dict = {}


def levels(db, now: float):
    """(asleep heart rate, awake heart rate): medians over the last week, or None if either is unknown."""
    slot = (id(db), int(now) // 600)
    if slot not in _cache:
        rows = db.between(int(now - WINDOW), int(now) + 1)
        quiet = [r["hr"] for r in rows if r["sleep"] in ASLEEP and (r["movement"] or 0) <= MOVE_MAX and r["hr"] and not (r.get("charging") or 0)]
        awake = settled.baseline_hr(db, now)
        _cache.clear()
        _cache[slot] = (statistics.median(quiet), awake) if len(quiet) >= 30 and awake and statistics.median(quiet) < awake else None
    return _cache[slot]


def _raw(r, lv):
    if not r.get("hr") or (r.get("charging") or 0) > 0:
        return None
    if (r.get("movement") or 0) > MOVE_MAX:
        return "awake"
    low = lv is None or r["hr"] <= lv[0] + (lv[1] - lv[0]) * MID
    if r["sleep"] in ASLEEP:
        return "asleep" if low else None
    if r["sleep"] == 1:
        return "still" if low and lv is not None else "awake"
    return None


def label_rows(rows: list[dict], lv) -> list:
    """'asleep', 'awake' or None (unsure) for each reading, oldest first."""
    raw = [_raw(r, lv) for r in rows]
    out, i = [None] * len(rows), 0
    while i < len(rows):
        j = i + 1
        while j < len(rows) and raw[j] == raw[i] and rows[j]["ts"] - rows[j - 1]["ts"] <= MAX_GAP:
            j += 1
        n = j - i
        if raw[i] == "still" and n >= STILL_READS:
            out[i:j] = ["asleep"] * n
        elif raw[i] in ("asleep", "awake") and n >= HOLD_READS:
            out[i:j] = [raw[i]] * n
        i = j
    return out


def current(db, now: float) -> dict | None:
    """The guess right now and for how many minutes it has held, or None if there is no fresh reading."""
    rows = db.between(int(now - 2400), int(now) + 1)
    if not rows or now - rows[-1]["ts"] > 180:
        return None
    got = label_rows(rows, levels(db, now))
    if got[-1] is None:
        return {"state": None, "minutes": 0}
    k = len(got) - 1
    while k > 0 and got[k - 1] == got[-1] and rows[k]["ts"] - rows[k - 1]["ts"] <= MAX_GAP:
        k -= 1
    return {"state": got[-1], "minutes": round((rows[-1]["ts"] - rows[k]["ts"]) / 60)}
