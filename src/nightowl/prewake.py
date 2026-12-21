"""What the sock reported in the 30 minutes before each recent waking, next to how things were just before that.
Read-only data for looking at real nights before any "may be waking up" notice exists."""
import statistics

from . import liveinfo, stats

LEAD_S = 30 * 60     # the window before a waking that is listed
BASE_S = 60 * 60     # the hour before that window, used as "how things were"
DAYS = 14
KEEP = 20            # newest wakings listed
MIN_ASLEEP = 10      # a waking needs this many asleep readings in its lead window (skips a sock put on awake)


def summary(db, now: float) -> list[dict]:
    rows = db.between(int(now - DAYS * 86400), int(now) + 1)
    out = []
    for start, end in liveinfo.waking_spans(rows):
        lead = [r for r in rows if start - LEAD_S <= r["ts"] < start]
        if sum(r["sleep"] in stats.ASLEEP for r in lead) < MIN_ASLEEP:
            continue
        base = [r for r in rows if start - LEAD_S - BASE_S <= r["ts"] < start - LEAD_S and r["sleep"] in stats.ASLEEP]
        hrs, mvs = [r["hr"] for r in base if r["hr"] is not None], [r["movement"] for r in base if r["movement"] is not None]
        out.append({"start": start, "awake_min": round((end - start) / 60),
                    "before": {"hr": statistics.median(hrs) if hrs else None, "movement": round(statistics.fmean(mvs), 1) if mvs else None, "readings": len(base)},
                    "lead": [[r["ts"] - start, r["hr"], r["movement"], r["sleep"]] for r in lead]})   # [seconds before the waking (negative), hr, movement, sleep code]
    return out[-KEEP:]
