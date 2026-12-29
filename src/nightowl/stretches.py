"""How long the sleep between wakings is: the sleep between bedtime and wake time, cut at each waking (see liveinfo.WAKING_S), and wherever the sock showed no sleep
for more than stats.MAX_GAP. With the sock off, charging or out of reach nobody knows whether the baby slept, so the sleep before and after is never added together."""
from . import liveinfo, stats


def of(rows: list[dict]) -> dict | None:
    """The asleep minutes in each stretch: how many, the average, the longest and when it was, and what ended them. None when there is no night of sleep."""
    window = stats.sleep_window(rows)
    if not window:
        return None
    bed, wake = window
    wakes = [a for a, b in liveinfo.waking_spans(rows) if a >= bed and b <= wake]
    inside, parts = [r for r in rows if bed <= r["ts"] <= wake], []   # a part is [start, end, seconds asleep]
    woke = lambda a, b: any(a <= w <= b for w in wakes)
    for r, following in zip(inside, inside[1:]):
        if r["sleep"] not in stats.ASLEEP:
            continue
        if not parts or r["ts"] - parts[-1][1] > stats.MAX_GAP or woke(parts[-1][1], r["ts"]):
            parts.append([r["ts"], r["ts"], 0])
        step = following["ts"] - r["ts"]
        parts[-1][1] = r["ts"]
        if step <= stats.MAX_GAP:   # asleep until the next reading; after a longer hole nobody knows
            parts[-1][1] += step
            parts[-1][2] += step
    parts = [p for p in parts if p[2]]
    if not parts:
        return None
    mins, best = [round(p[2] / 60, 1) for p in parts], max(parts, key=lambda p: p[2])
    return {"count": len(parts), "avg_min": round(sum(mins) / len(mins), 1), "longest_min": max(mins), "longest": best[:2], "wakings": len(wakes),
            "breaks": sum(not woke(p[1], q[0]) for p, q in zip(parts, parts[1:])),      # stretches that ended with no sleep reading instead of a waking
            "awake_min": max(0, round((wake - bed) / 60 - sum(mins)))}   # time not asleep between bedtime and wake time
