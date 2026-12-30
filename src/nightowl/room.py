"""The room's temperature: typed in by hand (the usual range, and a different number for one night), and measured where a Nest thermostat is connected (nest.py)."""
import re
import sqlite3

LOW_F, HIGH_F = 40, 95
FRESH = 1800   # seconds; an older measurement is not "now"


def _num(v) -> float:
    n = round(float(v), 1)
    if not LOW_F <= n <= HIGH_F:
        raise ValueError(f"Room temperature must be between {LOW_F} and {HIGH_F} °F")
    return n


def get_usual(db) -> dict | None:
    lo, hi = db.get_meta("room_lo"), db.get_meta("room_hi")
    return {"lo": float(lo), "hi": float(hi)} if lo and hi else None


def set_usual(db, lo, hi) -> None:
    if lo in (None, "") and hi in (None, ""):
        db.run("DELETE FROM meta WHERE k IN ('room_lo', 'room_hi')")
        return
    lo, hi = _num(lo), _num(hi if hi not in (None, "") else lo)
    if lo > hi:
        lo, hi = hi, lo
    db.set_meta("room_lo", str(lo))
    db.set_meta("room_hi", str(hi))


def get_night(db, date: str) -> float | None:
    v = db.get_meta(f"room_{date}")
    return float(v) if v else None


def set_night(db, date: str, value) -> None:
    if not re.fullmatch(r"\d{4}-\d\d-\d\d", str(date)):
        raise ValueError("date must be YYYY-MM-DD")
    if value in (None, ""):
        db.run("DELETE FROM meta WHERE k = ?", (f"room_{date}",))
    else:
        db.set_meta(f"room_{date}", str(_num(value)))


def newest(db) -> dict | None:
    """The last measurement, {ts, f}."""
    try:
        return next(iter(db.rows("SELECT ts, f FROM room_temps ORDER BY ts DESC LIMIT 1")), None)
    except sqlite3.OperationalError:   # a file from before this table that can only be read
        return None


def _measured(db, start: float, end: float) -> str:
    """The lowest and highest measurement in that time. In whole degrees: a thermostat on a wall is not more exact than that."""
    last = newest(db)
    if not last or last["ts"] < start:
        return ""
    r = db.rows("SELECT MIN(f) AS lo, MAX(f) AS hi FROM room_temps WHERE ts BETWEEN ? AND ?", (int(start), int(end)))[0]
    if r["lo"] is None:
        return ""
    lo, hi = round(r["lo"]), round(r["hi"])
    return f"Room {lo}°F at the thermostat" if lo == hi else f"Room {lo} to {hi}°F at the thermostat"


def now_text(db, date: str, now: float, connected: bool) -> str:
    """For Live. A thermostat that went quiet says so, instead of showing an old number or the usual one."""
    last = newest(db) if connected else None
    if not connected or get_night(db, date) is not None:
        return text(db, date)
    return _measured(db, last["ts"], now) if last and now - last["ts"] <= FRESH else "Room: no reading from the thermostat right now"


def text(db, date: str, start: float = 0, end: float = 0) -> str:
    """One line for a screen: tonight's number if you set one, else what was measured from start to end, else the usual range, else nothing."""
    night = get_night(db, date)
    if night is not None:
        return f"Room {night:g}°F tonight"
    seen = end and _measured(db, start, end)
    if seen:
        return seen
    u = get_usual(db)
    return "" if not u else f"Room usually {u['lo']:g}°F" if u["lo"] == u["hi"] else f"Room usually {u['lo']:g} to {u['hi']:g}°F"
