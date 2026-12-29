"""Sleep and feeding rhythm: when the baby usually falls asleep and wakes in the night.
A wake-up is a stretch of at least WAKE_MIN minutes between two sleep stretches where the sock was reading and not showing sleep.
It is a guess from the sock's own awake/asleep reading; compare it with the nights you remember."""
import datetime as dt
import statistics

from . import stats, stretches
from .review import MIN_COVERED

DAYS = 14
WAKE_MIN = 10          # minutes awake before it counts; change here if it finds too many or too few
GROUP = 45             # minutes: wake-ups this close on different nights are the same usual wake-up
MIN_SHARE = 0.3        # a usual wake-up has to appear on this share of the nights
MIN_NIGHTS = 4


def wakeups(rows: list[dict]) -> list[int]:
    """Start times (unix seconds) of wake-ups between sleep stretches."""
    runs, out = stats.sleep_runs(rows), []
    for (_, end), (begin, _) in zip(runs, runs[1:]):
        gap = [r for r in rows if end <= r["ts"] <= begin]
        awake = sum(b["ts"] - a["ts"] for a, b in zip(gap, gap[1:]) if b["ts"] - a["ts"] <= stats.MAX_GAP and a["sleep"] not in stats.ASLEEP)
        if awake >= WAKE_MIN * 60:
            out.append(end)
    return out


def _clusters(times: list[tuple[int, int]], nights: int) -> list[dict]:
    """times: (night index, minutes after noon). Group close ones; keep the ones seen on enough nights."""
    groups, cur = [], []
    for night, m in sorted(times, key=lambda t: t[1]):
        if cur and m - cur[-1][1] > GROUP:
            groups.append(cur)
            cur = []
        cur.append((night, m))
    if cur:
        groups.append(cur)
    out = []
    for g in groups:
        seen = len({n for n, _ in g})
        if seen / nights >= MIN_SHARE:
            out.append({"minutes": round(statistics.median(m for _, m in g)), "nights": seen})
    return out


def summary(db, today: dt.date, tz) -> dict:
    nights = []
    for i in range(DAYS):
        day = today - dt.timedelta(days=i)
        start, rows = stats.night_window(day, tz)[0], stats.night_rows(db, day, tz)
        if stats.covered_minutes(rows) < MIN_COVERED:
            continue
        runs = stats.sleep_runs(rows)
        if not runs:
            continue
        nights.append({"bed": (runs[0][0] - start) // 60, "wakes": [(w - start) // 60 for w in wakeups(rows)], "longest": stretches.of(rows)["longest_min"]})   # the same rule as the Night page
    if len(nights) < MIN_NIGHTS:
        return {"enough": False, "nights": len(nights), "need": MIN_NIGHTS}
    beds = [n["bed"] for n in nights]
    return {"enough": True, "nights": len(nights), "days": DAYS, "wake_min": WAKE_MIN,
            "bed_median": round(statistics.median(beds)), "bed_spread": round(statistics.pstdev(beds)),
            "wakes_per_night": round(statistics.mean(len(n["wakes"]) for n in nights), 1),
            "longest_median": round(statistics.median(n["longest"] for n in nights)),
            "usual_wakes": _clusters([(i, m) for i, n in enumerate(nights) for m in n["wakes"]], len(nights))}
