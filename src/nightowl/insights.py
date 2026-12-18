"""Baseline band and body-position analysis, from the baby's own recorded nights."""
import datetime as dt
import json

from . import notes, stats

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


def foot_of(db, night: dt.date, tz=None) -> str:
    """Which foot the sock was on for a night: the newest "sock on" tap during that night (noon to noon) wins, then a "left foot" / "right foot" tag
    on the night note, else odd calendar days are left and even days right (the date the night starts on)."""
    if tz is not None:
        start, end = stats.night_window(night, tz)
        tapped = db.rows("SELECT value FROM marks WHERE kind = 'foot' AND ts >= ? AND ts < ? ORDER BY ts DESC LIMIT 1", (start, end))
        if tapped:
            return tapped[0]["value"]
    tags = notes.get(db, night.isoformat(), night.isoformat()).get(night.isoformat(), {}).get("tags", [])
    return "left" if "left foot" in tags else "right" if "right foot" in tags else "left" if (night + dt.timedelta(days=1)).day % 2 else "right"


def code_profile(db, today: dt.date, tz, nights: int = 30, foot: str | None = None) -> dict:
    """Per `bp` code, what the other numbers look like while it is showing: how often a heart rate is present, the average heart
    rate and movement, and how often he is asleep. Totals only, no readings. Helps tell "on his back" from "off" from "tummy"."""
    acc: dict[int, dict] = {}
    for i in range(nights):
        if foot and foot_of(db, today - dt.timedelta(days=i), tz) != foot:
            continue
        for r in db.between(*stats.night_window(today - dt.timedelta(days=i), tz)):
            if r["bp"] is None:
                continue
            a = acc.setdefault(r["bp"], {"n": 0, "hr_n": 0, "hr": 0.0, "mv_n": 0, "mv": 0.0, "asleep": 0})
            a["n"] += 1
            a["asleep"] += r["sleep"] in stats.ASLEEP
            if r["hr"] is not None:
                a["hr_n"] += 1
                a["hr"] += r["hr"]
            if r["movement"] is not None:
                a["mv_n"] += 1
                a["mv"] += r["movement"]
    return {str(k): {"readings": a["n"], "with_heart_rate": round(a["hr_n"] / a["n"], 2), "avg_hr": round(a["hr"] / a["hr_n"], 1) if a["hr_n"] else None,
                     "avg_movement": round(a["mv"] / a["mv_n"], 2) if a["mv_n"] else None, "asleep_share": round(a["asleep"] / a["n"], 2)}
            for k, a in sorted(acc.items())}


def recent_codes(db, now: float, minutes: int = 90) -> list[list]:
    """The last `minutes` of readings as [unix time, bp code, movement, sleep flag], oldest first. For matching a moment you remember
    ("on his tummy from 10:50 to 11:10") to the codes shown then. Codes and counts only: no heart rate or oxygen."""
    return [[r["ts"], r["bp"], r["movement"], r["sleep"]] for r in db.between(int(now - minutes * 60), int(now) + 1)]
