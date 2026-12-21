"""When the nursery sound may start or stop, as small checks the player calls. Times are the server's local clock."""
import datetime as dt

CHARGER_FRESH = 900   # seconds; a charging reading this recent means the sock is on the dock
DOCK_QUIET = 900      # seconds after a charging reading during which "put on the foot" cannot start the sound (the dock can report readings that look worn)
FOOT_READINGS = 3     # this many readings in a row with a believable heart rate and a known sleep state before it counts as on the foot
FOOT_HR = (50, 230)
TIMED_WINDOW = 600    # a timed start only fires in the 10 minutes after its time, so a late restart does not play at a strange hour


def _min(text: str) -> int:
    h, m = text.split(":")
    return int(h) * 60 + int(m)


def _local(now: float, tz) -> dt.datetime:
    return dt.datetime.fromtimestamp(now, tz or dt.timezone.utc)


def in_window(s: dict, now: float, tz) -> bool:
    """True when the start window is off, or now is inside it (it may run past midnight)."""
    if s["win_on"] != "1":
        return True
    a, b, cur = _min(s["win_from"]), _min(s["win_to"]), _local(now, tz)
    cur = cur.hour * 60 + cur.minute
    return a <= cur < b if a <= b else cur >= a or cur < b


def timed_start_due(s: dict, now: float, tz, done_date: str) -> bool:
    """True once a day, in the minutes after start_time."""
    local = _local(now, tz)
    target = local.replace(hour=0, minute=0, second=0, microsecond=0) + dt.timedelta(minutes=_min(s["start_time"]))
    return local.date().isoformat() != done_date and 0 <= (local - target).total_seconds() < TIMED_WINDOW


def clock_stop_due(s: dict, started: float, now: float, tz) -> bool:
    """True once the clock passes stop_at (the first one after the sound started, so 8 PM to 6:30 AM works)."""
    if s["stop_at_on"] != "1":
        return False
    begun = _local(started, tz)
    target = begun.replace(hour=0, minute=0, second=0, microsecond=0) + dt.timedelta(minutes=_min(s["stop_at"]))
    if target <= begun:
        target += dt.timedelta(days=1)
    return _local(now, tz) >= target


def foot_begun(sess: list[dict], rows: list[dict], now: float) -> int | None:
    """When the sock really went on the foot: the start of the newest run of at least FOOT_READINGS good readings in the current session, else None.
    Nothing counts within DOCK_QUIET seconds of a charging reading."""
    if any((r.get("charging") or 0) > 0 and now - r["ts"] < DOCK_QUIET for r in rows):
        return None
    run: list[dict] = []
    for r in reversed(sess):
        if not (r.get("hr") and FOOT_HR[0] <= r["hr"] <= FOOT_HR[1] and r.get("sleep") in (1, 8, 15)):
            break
        run.append(r)
    return run[-1]["ts"] if len(run) >= FOOT_READINGS else None


def on_charger(rows: list[dict], now: float) -> bool:
    return bool(rows) and (rows[-1].get("charging") or 0) > 0 and now - rows[-1]["ts"] <= CHARGER_FRESH
