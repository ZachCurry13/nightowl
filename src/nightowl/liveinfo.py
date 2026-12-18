"""Plain-English extras for the Live page: how long in this state, how long the sock has been on, wakings, and how his skin compares with usual.
Every threshold here is a first guess from one baby's data, set at the top so it is easy to change after real nights."""
import datetime as dt
import statistics

from . import feeding, restarts, skin, stats

SESSION_GAP = 900      # seconds; a longer hole means the sock was off (or out of range): a new monitoring session
WAKING_S = 180         # an awake stretch at least this long, after sleep, counts as a waking (Owlet's own rule is not known)
SKIN_DAYS = 7
SKIN_MIN_SAMPLES = 60  # worn asleep readings needed before "usual" means anything
SKIN_WARM_F = 2.0      # UNTESTED: this much above his usual is called warmer
SKIN_ALERT_F = 3.0     # UNTESTED: the optional alert uses this
SKIN_WINDOW_S = 600
_cache: dict = {}


def worn(r: dict) -> bool:
    return r.get("hr") is not None and not (r.get("charging") or 0) > 0


def session(rows: list[dict]) -> list[dict]:
    """The readings since the sock was last put on (worn readings with no hole over SESSION_GAP), ending at the newest one."""
    out: list[dict] = []
    for r in reversed(rows):
        if not worn(r) or (out and out[-1]["ts"] - r["ts"] > SESSION_GAP):
            break
        out.append(r)
    return out[::-1]


def run_of(rows: list[dict], same) -> int:
    """Minutes the newest readings have all satisfied `same`, with no hole over MAX_GAP."""
    if not rows or not same(rows[-1]):
        return 0
    start = rows[-1]["ts"]
    for r in reversed(rows[:-1]):
        if not same(r) or start - r["ts"] > stats.MAX_GAP:
            break
        start = r["ts"]
    return round((rows[-1]["ts"] - start) / 60)


def waking_spans(rows: list[dict]) -> list[tuple[int, int]]:
    """(start, end) of each awake stretch of WAKING_S or more that comes after sleep."""
    spans, seen_sleep, start, prev = [], False, None, None
    for r in rows + [None]:
        awake = r is not None and r["sleep"] == 1 and (prev is None or r["ts"] - prev <= stats.MAX_GAP)
        if awake:
            start = r["ts"] if start is None else start
            prev = r["ts"]
            continue
        if start is not None and seen_sleep and prev - start >= WAKING_S:
            spans.append((start, prev))
        start, prev = None, None
        if r is not None:
            seen_sleep = seen_sleep or r["sleep"] in stats.ASLEEP
            if r["sleep"] == 1:   # a new awake stretch begins after a hole
                start = prev = r["ts"]
    return spans


def wakings(rows: list[dict]) -> int:
    """Awake stretches of WAKING_S or more that come after sleep."""
    return len(waking_spans(rows))


def since_awake(rows: list[dict]) -> int | None:
    """Minutes since the end of the last awake stretch (WAKING_S or more) in these readings; 0 if awake now; None if there was none."""
    end, start, prev = None, None, None
    for r in rows:
        if r["sleep"] == 1 and (prev is None or r["ts"] - prev <= stats.MAX_GAP):
            start = r["ts"] if start is None else start
            prev = r["ts"]
            continue
        if start is not None and prev - start >= WAKING_S:
            end = prev
        start = prev = r["ts"] if r["sleep"] == 1 else None
    if rows and rows[-1]["sleep"] == 1:
        return 0
    if start is not None and prev - start >= WAKING_S:
        end = prev
    return None if end is None else round((rows[-1]["ts"] - end) / 60)


def _skin_usual(db, now: float) -> float | None:
    slot = (id(db), int(now) // 1800)
    if slot not in _cache:
        rows = db.between(int(now - SKIN_DAYS * 86400), int(now) + 1)
        vals = [r["skin"] for r in rows if r["skin"] is not None and worn(r) and r["sleep"] in stats.ASLEEP]
        _cache.clear()
        _cache[slot] = statistics.median(vals) if len(vals) >= SKIN_MIN_SAMPLES else None
    return _cache[slot]


def skin_info(db, rows: list[dict], now: float) -> dict:
    """Skin now (average of the last 10 minutes, in F) against his usual asleep skin over the last week."""
    unit = db.get_meta("skin_unit") or "celsius"
    recent = [r["skin"] for r in rows if r["skin"] is not None and worn(r) and now - r["ts"] <= SKIN_WINDOW_S]
    if not recent:
        return {"now_f": None, "usual_f": None, "delta_f": None, "note": ""}
    usual = _skin_usual(db, now)
    now_f = skin.to_f(sum(recent) / len(recent), unit)
    usual_f = None if usual is None else skin.to_f(usual, unit)
    delta = None if usual_f is None else round(now_f - usual_f, 1)
    note = "" if delta is None else "warmer than usual" if delta >= SKIN_WARM_F else "cooler than usual" if delta <= -SKIN_WARM_F else "about usual"
    return {"now_f": now_f, "usual_f": usual_f, "delta_f": delta, "note": note}


def skin_warm(db, rows: list[dict], now: float) -> bool:
    """True when both the last 10 minutes and the last 30 minutes of skin readings are SKIN_ALERT_F or more above his usual."""
    usual = _skin_usual(db, now)
    if usual is None:
        return False
    unit = db.get_meta("skin_unit") or "celsius"
    for span in (SKIN_WINDOW_S, 1800):
        vals = [r["skin"] for r in rows if r["skin"] is not None and worn(r) and now - r["ts"] <= span]
        if len(vals) < 3 or skin.to_f(sum(vals) / len(vals), unit) - skin.to_f(usual, unit) < SKIN_ALERT_F:
            return False
    return True


def off_foot(rows: list[dict], now: float) -> bool:
    """The base is still reporting but the sock has not read him for 10 minutes, after it had in the last 3 hours (so: came off, or lost contact)."""
    if not rows or now - rows[-1]["ts"] > 180 or (rows[-1].get("charging") or 0) > 0 or any(worn(r) and now - r["ts"] < 600 for r in rows):
        return False
    return any(worn(r) and now - r["ts"] <= 3 * 3600 for r in rows)


def last_night(db, now: float, tz) -> dict | None:
    day = stats.current_night(now, tz) - dt.timedelta(days=1)
    rows = feeding.apply(db, db.between(*stats.night_window(day, tz)))
    if stats.covered_minutes(rows) < 120:
        return None
    from . import stretches
    return {"date": day.isoformat(), "asleep_min": stats.asleep_minutes(rows), "wakings": wakings(rows), "stretch": stretches.of(rows)}


def _avg10(sess: list[dict], now: float) -> int | None:
    vals = [r["hr"] for r in sess if now - r["ts"] <= 600]
    return round(sum(vals) / len(vals)) if vals else None


def compute(db, now: float, tz) -> dict:
    rows = feeding.apply(db, restarts.rows(db, int(now - 14 * 3600), int(now) + 1))
    sess = session(rows)
    latest = rows[-1] if rows else None
    name = stats.SLEEP_NAMES.get(latest["sleep"]) if latest else None
    asleep = run_of(sess, lambda r: r["sleep"] in stats.ASLEEP)
    return {
        "run": {"name": name, "minutes": run_of(sess, lambda r: r["sleep"] == latest["sleep"]) if sess else 0, "asleep_minutes": asleep},
        "monitor_start": sess[0]["ts"] if sess else None,
        "monitoring_min": round((sess[-1]["ts"] - sess[0]["ts"]) / 60) if sess else None,
        "wakings": wakings(sess) if sess else None,
        "since_awake_min": since_awake(sess) if sess else None,
        "hr10": _avg10(sess, now),
        "skin": skin_info(db, rows, now),
        "last_night": last_night(db, now, tz),
    }
