"""Month in review: a handful of facts about one calendar month of nights.

Only nights with enough observed data count. Nothing is invented when there is too little.
"""
import datetime as dt
import statistics

from . import stats

MIN_COVERED = 60    # minutes of observed readings for a night to count
MIN_NIGHTS = 3      # fewer counted nights than this: no review


def month_days(year: int, month: int) -> list[dt.date]:
    first = dt.date(year, month, 1)
    nxt = dt.date(year + (month == 12), month % 12 + 1, 1)
    return [first + dt.timedelta(days=i) for i in range((nxt - first).days)]


def parse_month(text: str) -> tuple[int, int]:
    year, month = text.split("-")
    if not (len(year) == 4 and len(month) == 2 and 1 <= int(month) <= 12):
        raise ValueError("month must look like 2026-12")
    return int(year), int(month)


def _nights(db, year: int, month: int, tz) -> list[dict]:
    out = []
    for day in month_days(year, month):
        start, end = stats.night_window(day, tz)
        rows = db.between(start, end)
        m = stats.summarize(rows)
        if m["covered_min"] < MIN_COVERED:
            continue
        window = stats.sleep_window(rows)
        moves = [r["movement"] for r in rows if r["movement"] is not None]
        out.append({"date": day.isoformat(), **m, "bed": window and (window[0] - start) // 60,
                    "wake": window and (window[1] - start) // 60, "move": sum(moves) / len(moves) if moves else None})
    return out


def _avg(items, key):
    vals = [i[key] for i in items if i[key] is not None]
    return sum(vals) / len(vals) if vals else None


def _pick(items, key, best):
    vals = [i for i in items if i[key] is not None]
    if not vals:
        return None
    i = best(vals, key=lambda x: x[key])
    return {"date": i["date"], "value": i[key]}


def month_review(db, year: int, month: int, tz) -> dict:
    nights = _nights(db, year, month, tz)
    py, pm = (year - 1, 12) if month == 1 else (year, month - 1)
    prev_hr = _avg(_nights(db, py, pm, tz), "avg_hr")
    out = {"month": f"{year}-{month:02d}", "days_in_month": len(month_days(year, month)),
           "nights_used": len(nights), "enough": len(nights) >= MIN_NIGHTS}
    if not out["enough"]:
        return out
    beds = [n["bed"] for n in nights if n["bed"] is not None]
    wakes = [n["wake"] for n in nights if n["wake"] is not None]
    avg_hr = _avg(nights, "avg_hr")
    out.update({
        "avg_asleep_min": _avg(nights, "asleep_min"),
        "longest": _pick(nights, "asleep_min", max), "shortest": _pick(nights, "asleep_min", min),
        "avg_hr": avg_hr, "prev_avg_hr": prev_hr, "hr_change": None if avg_hr is None or prev_hr is None else avg_hr - prev_hr,
        "lowest_ox": _pick(nights, "min_ox", min),
        "calmest": _pick(nights, "move", min), "toughest": _pick(nights, "move", max),
        "bed_median": statistics.median(beds) if beds else None, "wake_median": statistics.median(wakes) if wakes else None,
        "bed_spread_min": statistics.pstdev(beds) if len(beds) > 1 else None,
    })
    return out
