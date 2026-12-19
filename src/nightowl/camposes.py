"""How the camera's position word lines up with the sock's position code (bp) at the same time. Counts only; nothing here says which is right."""
from . import insights

SPAN = 120   # seconds either side of the camera check within which a sock reading counts


def compare(db, now: float, days: int = 14) -> dict:
    got = db.rows("SELECT e.value AS pose, (SELECT r.bp FROM readings r WHERE r.ts BETWEEN e.ts - ? AND e.ts + ? AND r.bp IS NOT NULL AND COALESCE(r.charging, 0) = 0 "
                  "ORDER BY ABS(r.ts - e.ts) LIMIT 1) AS bp FROM cam_events e WHERE e.kind = 'pose' AND e.ts >= ?", (SPAN, SPAN, int(now - days * 86400)))
    out: dict[str, dict] = {}
    for g in got:
        if g["bp"] is not None:
            out.setdefault(g["pose"], {}).setdefault(int(g["bp"]), 0)
            out[g["pose"]][int(g["bp"])] += 1
    return {"poses": {p: sorted(c.items(), key=lambda kv: -kv[1]) for p, c in out.items()}, "labels": insights.get_labels(db)}
