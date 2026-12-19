"""How the camera's position word lines up with the sock's position code (bp) at the same time. Counts only; nothing here says which is right."""
import bisect

from . import insights

SPAN = 120   # seconds either side of the camera check within which a sock reading counts


def compare(db, now: float, days: int = 14) -> dict:
    start = int(now - days * 86400)
    events = db.rows("SELECT ts, value FROM cam_events WHERE kind = 'pose' AND ts >= ?", (start,))
    reads = db.rows("SELECT ts, bp FROM readings WHERE ts >= ? AND bp IS NOT NULL AND COALESCE(charging, 0) = 0 ORDER BY ts", (start - SPAN,))
    times = [r["ts"] for r in reads]   # plain Python, so it does not depend on the SQLite version
    out: dict[str, dict] = {}
    for e in events:
        i = bisect.bisect_left(times, e["ts"])
        near = [reads[j] for j in (i - 1, i) if 0 <= j < len(reads) and abs(times[j] - e["ts"]) <= SPAN]
        if near:
            bp = int(min(near, key=lambda r: abs(r["ts"] - e["ts"]))["bp"])
            out.setdefault(e["value"], {}).setdefault(bp, 0)
            out[e["value"]][bp] += 1
    return {"poses": {p: sorted(c.items(), key=lambda kv: -kv[1]) for p, c in out.items()}, "labels": insights.get_labels(db)}
