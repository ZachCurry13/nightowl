"""The nursery's temperature, typed in by hand: the usual range, and a different number for one night. No sensor is read."""
import re

LOW_F, HIGH_F = 40, 95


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


def text(db, date: str) -> str:
    """One line for a screen: tonight's number if you set one, else the usual range, else nothing."""
    night = get_night(db, date)
    if night is not None:
        return f"Room {night:g}°F tonight"
    u = get_usual(db)
    return "" if not u else f"Room usually {u['lo']:g}°F" if u["lo"] == u["hi"] else f"Room usually {u['lo']:g} to {u['hi']:g}°F"
