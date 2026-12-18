"""How well the sock's state and NightOwl's guess match the marks: for each "asleep" or "woke" mark, how many minutes until each source said so,
and for each body-position mark, which position codes the sock reported afterward. Read-only; it is for judging, not for deciding anything."""
import statistics
from collections import Counter, defaultdict

from . import estimate, marks
from .stats import ASLEEP

DAYS = 30
WAIT_S = 3600      # a source that has not agreed within an hour did not agree
SETTLE_S = 60      # position codes are read from this long after the mark...
SPAN_S = 240       # ...until this long after


def _sock(r):
    return "asleep" if r["sleep"] in ASLEEP else "awake" if r["sleep"] == 1 else None


def scores(db, now: float) -> dict:
    ms = marks.between(db, now - DAYS * 86400, now)
    rows = db.between(int(now - DAYS * 86400 - 3600), int(now) + 1)
    sources = {"sock": [_sock(r) for r in rows], "estimate": estimate.label_rows(rows, estimate.levels(db, now))}
    out, positions = {"sock": defaultdict(list), "estimate": defaultdict(list)}, defaultdict(Counter)
    for m in ms:
        want = {"asleep": "asleep", "woke": "awake"}.get(m["kind"])
        if want:
            for name, labels in sources.items():
                hit = next((r["ts"] - m["ts"] for r, lab in zip(rows, labels) if r["ts"] >= m["ts"] and lab == want and r["ts"] - m["ts"] <= WAIT_S), None)
                out[name][m["kind"]].append(None if hit is None else round(hit / 60, 1))
        elif m["kind"] == "position":
            positions[m["value"]].update(str(r["bp"]) for r in rows if m["ts"] + SETTLE_S <= r["ts"] <= m["ts"] + SPAN_S and r["bp"] is not None)
    def pack(lags):
        found = [x for x in lags if x is not None]
        return {"marks": len(lags), "agreed": len(found), "median_lag_min": statistics.median(found) if found else None}
    return {"days": DAYS, "marks": len(ms), "sleep": {n: {k: pack(v) for k, v in kinds.items()} for n, kinds in out.items()},
            "position_codes": {v: dict(c.most_common()) for v, c in positions.items()}}   # lag 0 means it already said so when the mark was made
