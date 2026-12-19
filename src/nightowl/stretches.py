"""How long he sleeps between wakings: the sleep between his bedtime and wake time, cut at each waking (see liveinfo.WAKING_S)."""
from . import liveinfo, stats


def of(rows: list[dict]) -> dict | None:
    """{"count", "avg_min", "longest_min"} of the asleep minutes in each stretch; None when there is no night of sleep."""
    window = stats.sleep_window(rows)
    if not window:
        return None
    bed, wake = window
    cuts, prev = [], bed
    for a, b in liveinfo.waking_spans(rows):
        if a >= bed and b <= wake:
            cuts.append((prev, a))
            prev = b
    cuts.append((prev, wake))
    mins = [m for a, b in cuts if (m := stats.asleep_minutes([r for r in rows if a <= r["ts"] <= b])) > 0]
    if not mins:
        return None
    return {"count": len(mins), "avg_min": round(sum(mins) / len(mins), 1), "longest_min": max(mins), "wakings": len(cuts) - 1,
            "awake_min": max(0, round((wake - bed) / 60 - sum(mins)))}   # awake time between bedtime and wake time
