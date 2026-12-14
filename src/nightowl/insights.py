"""Baseline band and body-position analysis, from the baby's own recorded nights."""
import datetime as dt
import json

from . import stats

LABELS = ("back", "side", "tummy", "off", "unsure")  # "off": sock not on the baby (real data: code 7 while charging)


def baseline(db, day: dt.date, tz, nights: int = 14, min_samples: int = 30) -> list[dict]:
    """Usual asleep heart-rate range (10th to 90th percentile) for each hour of the night,
    from the previous `nights` nights. Hours with too few samples are left out."""
    by_hour: dict[int, list[float]] = {}
    for i in range(1, nights + 1):
        for r in db.between(*stats.night_window(day - dt.timedelta(days=i), tz)):
            if r["hr"] is not None and r["sleep"] in stats.ASLEEP:
                by_hour.setdefault(dt.datetime.fromtimestamp(r["ts"], tz).hour, []).append(r["hr"])
    start, end = stats.night_window(day, tz)
    band = []
    for t0 in range(start, end, 3600):
        vals = sorted(by_hour.get(dt.datetime.fromtimestamp(t0, tz).hour, []))
        if len(vals) >= min_samples:
            band.append({"t0": t0, "t1": t0 + 3600, "lo": vals[len(vals) // 10], "hi": vals[(len(vals) * 9) // 10]})
    return band


def start_of_sleep_codes(db, today: dt.date, tz, nights: int = 30, minutes: int = 10) -> dict:
    """Which `bp` codes appear in the first minutes of each night's sleep. He is always
    put down on his back, so the most common code there is a candidate for "back"."""
    counts: dict[int, int] = {}
    used = 0
    for i in range(nights):
        rows = db.between(*stats.night_window(today - dt.timedelta(days=i), tz))
        window = stats.sleep_window(rows)
        if not window:
            continue
        codes = [r["bp"] for r in rows if window[0] <= r["ts"] < window[0] + minutes * 60 and r["bp"] is not None
                 and r["hr"] is not None]  # worn readings only
        if codes:
            used += 1
            for c in codes:
                counts[c] = counts.get(c, 0) + 1
    total = sum(counts.values())
    top = max(counts, key=counts.get) if counts else None
    suggestion = top if total >= 20 and counts[top] / total >= 0.6 else None
    return {"counts": {str(k): v for k, v in sorted(counts.items())}, "nights": used, "samples": total,
            "suggestion": suggestion, "share": round(counts[top] / total, 2) if top is not None else None}


def get_labels(db) -> dict:
    try:
        data = json.loads(db.get_meta("bp_labels") or "{}")
    except ValueError:
        data = {}
    return {k: v for k, v in data.items() if v in LABELS} if isinstance(data, dict) else {}


def set_label(db, code: int, label: str) -> dict:
    if label not in LABELS:
        raise ValueError(f"label must be one of {', '.join(LABELS)}")
    labels = get_labels(db)
    labels[str(int(code))] = label
    db.set_meta("bp_labels", json.dumps(labels))
    return labels
