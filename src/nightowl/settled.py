"""Is the baby asleep or awake right now, and for how long? Shared by the sound, the events and the MQTT sensor.
The sock's own "asleep" flag is not trusted alone: on real data it marked about a quarter of the high-movement readings as asleep, and
about 20 minutes of one evening spent awake. So "asleep" here also needs little movement, a heart rate clearly below the baby's own
awake level (when there is enough data to know it), fresh steady readings, and the sock off the charger. Doubt counts as not asleep."""
import statistics

from .stats import ASLEEP

FRESH = 180        # seconds; the newest reading must be this recent
LOOKBACK = 2400    # seconds of readings to read
MAX_GAP = 150      # seconds; a longer hole breaks the run (readings come about once a minute)
MOVE_MAX = 10      # movement above this is not sleep, whatever the sock flag says (calm sleep averages about 0.4 to 2, active play about 45)
HR_MARGIN = 8      # asleep needs a heart rate at least this far below the awake median
AWAKE_WINDOW = 36 * 3600
MIN_AWAKE_SAMPLES = 30
_cache: dict = {}


def baseline_hr(db, now: float) -> float | None:
    """The usual awake heart rate: the median of the sock's awake readings over the last day and a half, or None if there are too few."""
    slot = (id(db), int(now) // 600)
    if slot not in _cache:
        rows = db.between(int(now - AWAKE_WINDOW), int(now) + 1)
        beats = [r["hr"] for r in rows if r["sleep"] == 1 and r["hr"] and not (r.get("charging") or 0)]
        _cache.clear()
        _cache[slot] = statistics.median(beats) if len(beats) >= MIN_AWAKE_SAMPLES else None
    return _cache[slot]


def settled(rows: list[dict], now: float, hr_awake: float | None = None) -> tuple[str | None, float]:
    """('asleep' or 'awake' or None, whole minutes in that state). rows are oldest first.
    None when the newest reading is old, the sock is charging, or the evidence is mixed."""
    if not rows or now - rows[-1]["ts"] > FRESH or (rows[-1].get("charging") or 0) > 0:
        return None, 0.0

    def kind(r):
        if not r.get("hr") or (r.get("charging") or 0) > 0:
            return None
        if r["sleep"] in ASLEEP:
            if (r.get("movement") or 0) > MOVE_MAX:
                return "awake"     # moving about is awake, whatever the flag says
            if hr_awake is not None and r["hr"] > hr_awake - HR_MARGIN:
                return None        # flagged asleep but the heart rate looks awake: not sure
            return "asleep"
        return "awake" if r["sleep"] == 1 else None

    now_kind = kind(rows[-1])
    if now_kind is None:
        return None, 0.0
    start = rows[-1]["ts"]
    for r in reversed(rows[:-1]):
        if kind(r) != now_kind or start - r["ts"] > MAX_GAP:
            break
        start = r["ts"]
    return now_kind, (rows[-1]["ts"] - start) / 60
