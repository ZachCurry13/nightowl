"""What changed: the last seven nights against the seven before, in plain words. Only nights with enough data count."""
import datetime as dt
import statistics

from . import stats
from .review import MIN_COVERED

MIN_NIGHTS = 3
LIMITS = {"bed_min": 30, "asleep_min": 45, "avg_hr": 5, "avg_ox": 1.5}


def _week(db, today: dt.date, tz, offset: int) -> list[dict]:
    out = []
    for i in range(offset, offset + 7):
        day = today - dt.timedelta(days=i)
        start, end = stats.night_window(day, tz)
        rows = db.between(start, end)
        m = stats.summarize(rows)
        if m["covered_min"] >= MIN_COVERED:
            window = stats.sleep_window(rows)
            out.append({**m, "bed_min": window and (window[0] - start) // 60})
    return out


def _mean(nights, key):
    vals = [n[key] for n in nights if n.get(key) is not None]
    return statistics.mean(vals) if len(vals) >= MIN_NIGHTS else None


def compare(db, today: dt.date, tz) -> dict:
    this, before = _week(db, today, tz, 0), _week(db, today, tz, 7)
    if len(this) < MIN_NIGHTS or len(before) < MIN_NIGHTS:
        return {"enough": False, "nights": [len(this), len(before)]}
    items = []
    for key, label in (("bed_min", "Bedtime"), ("asleep_min", "Time asleep"), ("avg_hr", "Average heart rate"), ("avg_ox", "Average oxygen")):
        a, b = _mean(this, key), _mean(before, key)
        if a is None or b is None:
            continue
        diff = round(a - b, 1)
        items.append({"label": label, "key": key, "now": round(a, 1), "before": round(b, 1), "diff": diff, "notable": abs(diff) >= LIMITS[key]})
    return {"enough": True, "nights": [len(this), len(before)], "items": items}
