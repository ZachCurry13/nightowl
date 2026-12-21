"""Nights and trends from stored readings. A night runs from noon to noon, local time."""
import datetime as dt

from . import feeding

# UNVERIFIED meanings of the sock's sleep_state number (from memory of other
# projects and one sample reading; check against the Owlet app). One place to fix.
SLEEP_NAMES = {0: "unknown", 1: "awake", 8: "light", 15: "deep"}
ASLEEP = {8, 15}
MAX_GAP = 300  # seconds; a longer hole between readings is not counted as sleep


def night_window(day: dt.date, tz) -> tuple[int, int]:
    start = dt.datetime.combine(day, dt.time(12), tzinfo=tz)
    end = dt.datetime.combine(day + dt.timedelta(days=1), dt.time(12), tzinfo=tz)
    return int(start.timestamp()), int(end.timestamp())


def night_rows(db, day: dt.date, tz) -> list[dict]:
    """One night's readings the way every total counts them: a feeding noted by hand is awake, whatever the sock said."""
    return feeding.apply(db, db.between(*night_window(day, tz)))


def current_night(now: float, tz) -> dt.date:
    local = dt.datetime.fromtimestamp(now, tz)
    return local.date() if local.hour >= 12 else local.date() - dt.timedelta(days=1)


def asleep_minutes(rows: list[dict]) -> float:
    total = 0
    for a, b in zip(rows, rows[1:]):
        gap = b["ts"] - a["ts"]
        if a["sleep"] in ASLEEP and gap <= MAX_GAP:
            total += gap
    return round(total / 60, 1)


MIN_RUN = 20 * 60  # a stretch of sleep shorter than this does not count as going to bed


def sleep_runs(rows: list[dict]) -> list[tuple[int, int]]:
    """Unbroken stretches of sleep (readings less than MAX_GAP apart), at least MIN_RUN long."""
    runs, start, prev = [], None, None
    for r in rows:
        if r["sleep"] in ASLEEP and start is not None and r["ts"] - prev <= MAX_GAP:
            prev = r["ts"]
            continue
        if start is not None:
            runs.append((start, prev))
        start = r["ts"] if r["sleep"] in ASLEEP else None
        prev = start
    if start is not None:
        runs.append((start, prev))
    return [(a, b) for a, b in runs if b - a >= MIN_RUN]


def sleep_window(rows: list[dict]) -> tuple[int, int] | None:
    """(bedtime, wake time) as the start of the first and end of the last long stretch of sleep."""
    runs = sleep_runs(rows)
    return (runs[0][0], runs[-1][1]) if runs else None


def covered_minutes(rows: list[dict]) -> float:
    """Minutes of the night actually observed (readings less than MAX_GAP apart).
    Nights with little coverage have unreliable totals and averages."""
    return round(sum(b["ts"] - a["ts"] for a, b in zip(rows, rows[1:]) if b["ts"] - a["ts"] <= MAX_GAP) / 60, 1)


def _avg(rows, key):
    vals = [r[key] for r in rows if r[key] is not None]
    return round(sum(vals) / len(vals), 1) if vals else None


def summarize(rows: list[dict]) -> dict:
    ox = [r["ox"] for r in rows if r["ox"] is not None]
    return {
        "readings": len(rows),
        "avg_hr": _avg(rows, "hr"),
        "avg_ox": _avg(rows, "ox"),
        "min_ox": min(ox) if ox else None,
        "sleep_hr": _avg([r for r in rows if r["sleep"] in ASLEEP], "hr"),
        "asleep_min": asleep_minutes(rows),
        "covered_min": covered_minutes(rows),
    }


def night(db, day: dt.date, tz) -> dict:
    rows = night_rows(db, day, tz)
    series = [{"t": r["ts"], "hr": r["hr"], "ox": r["ox"], "sleep": r["sleep"], "skin": r["skin"],
               "movement": r["movement"], "bp": r["bp"], "signal": r["signal"]} for r in rows]
    window = sleep_window(rows)
    from . import stretches   # local import: stretches needs liveinfo, which needs this module
    return {"date": day.isoformat(), "series": series, "summary": {**summarize(rows), "stretch": stretches.of(rows)},
            "bed_ts": window and window[0], "wake_ts": window and window[1],
            "sleep_names": {str(k): v for k, v in SLEEP_NAMES.items()}}


def trends(db, days: int, today: dt.date, tz) -> list[dict]:
    """One summary per night, oldest first, for the last `days` nights."""
    from . import stretches
    out = []
    for i in range(days - 1, -1, -1):
        day = today - dt.timedelta(days=i)
        start, rows = night_window(day, tz)[0], night_rows(db, day, tz)
        window = sleep_window(rows)
        out.append({"date": day.isoformat(), **summarize(rows), "stretch": stretches.of(rows),
                    "bed_min": window and (window[0] - start) // 60, "wake_min": window and (window[1] - start) // 60})
    return out
