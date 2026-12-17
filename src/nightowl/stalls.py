"""A record of the times Owlet stopped sending new readings, to look for a pattern."""
import json
import logging
import time

log = logging.getLogger("nightowl")
KEEP = 100
AFTER_S, AFTER_READS = 600, 3   # old readings for this long and this many times in a row, so one slow answer is not a stall


def load(db) -> list[dict]:
    try:
        return json.loads(db.get_meta("stalls") or "[]")
    except ValueError:
        return []


def note(db, row: dict, stale: bool, streak: int, now: float) -> None:
    """Open a stall when readings have been old for a while; close it on the first new one."""
    entries = load(db)
    ongoing = bool(entries) and entries[-1]["end"] is None
    if stale and not ongoing:
        start = row.get("ts") or int(now)
        if streak < AFTER_READS or now - start < AFTER_S:
            return
        charging = (row.get("charging") or 0) > 0
        entries.append({"start": start, "end": None, "charging": charging, "battery": row.get("battery")})
        log.log(logging.INFO if charging else logging.WARNING, "Owlet stopped sending new readings at %s UTC (sock %s)",
                time.strftime("%m-%d %H:%M", time.gmtime(start)), "charging" if charging else "not charging")
    elif not stale and ongoing:
        entries[-1]["end"] = row["ts"]
        log.info("Owlet readings are back after %d minutes", round((row["ts"] - entries[-1]["start"]) / 60))
    else:
        return
    db.set_meta("stalls", json.dumps(entries[-KEEP:]))
