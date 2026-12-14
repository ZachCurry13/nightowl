"""Signal tests: pick a spot for the base station, run a timed test, compare spots.

Judged on facts we can see (how long readings kept arriving, dropouts) first and the
signal number second. The signal scale is unverified; higher is assumed stronger.
"""
import re

LOCATION = re.compile(r"\w[\w '\-]{0,39}")
DURATIONS = (5, 10, 20, 30, 60)   # minutes
GAP = 120                         # seconds without a reading counts as a dropout
MIN_COVERAGE, MIN_READINGS = 80, 5


class TestError(ValueError):
    pass


def clean_location(raw) -> str:
    text = " ".join(str(raw or "").split())
    if not LOCATION.fullmatch(text):
        raise TestError("Name the spot with 1 to 40 letters, numbers, spaces, - or '")
    return text


def start(db, status, location, minutes, now: float) -> int:
    if minutes not in DURATIONS:
        raise TestError(f"Choose one of {', '.join(map(str, DURATIONS))} minutes")
    place = clean_location(location)
    if db.running_test(now):
        raise TestError("A test is already running")
    end = int(now) + minutes * 60
    test_id = db.start_test(place, int(now), end)
    status.fast_until = end
    return test_id


def stop(db, status, now: float) -> bool:
    test = db.running_test(now)
    if test:
        db.stop_test(test["id"], int(now))
    status.fast_until = 0
    return test is not None


def result(rows: list[dict], start_ts: int, end_ts: int) -> dict:
    """Metrics for readings inside [start_ts, end_ts]."""
    pts = [r for r in rows if start_ts <= r["ts"] <= end_ts]
    edges = [start_ts] + [r["ts"] for r in pts] + [end_ts]
    gaps = [b - a for a, b in zip(edges, edges[1:])]
    sig = [r["signal"] for r in pts if r["signal"] is not None]
    covered = sum(g for g in gaps if g <= GAP)
    return {
        "readings": len(pts), "coverage_pct": round(100 * covered / max(end_ts - start_ts, 1)),
        "dropouts": sum(g > GAP for g in gaps), "longest_gap_s": max(gaps),
        "avg": round(sum(sig) / len(sig), 1) if sig else None,
        "min": min(sig) if sig else None, "max": max(sig) if sig else None,
    }


def describe(db, test: dict, now: float) -> dict:
    running = not test["stopped"] and test["end_ts"] > now
    end = int(min(test["end_ts"], now))
    rows = db.between(test["start_ts"], end + 1)
    res = result(rows, test["start_ts"], end)
    return {
        "id": test["id"], "location": test["location"], "start": test["start_ts"], "end": test["end_ts"],
        "running": running, "stopped": bool(test["stopped"]), **res,
        "valid": not running and res["coverage_pct"] >= MIN_COVERAGE and res["readings"] >= MIN_READINGS,
        "series": [{"t": r["ts"], "v": r["signal"]} for r in rows if r["signal"] is not None][-300:],
    }


def compare(tests: list[dict]) -> dict:
    """Group finished, valid tests by spot and pick the best: fewest dropouts per hour,
    then the higher average signal."""
    spots: dict[str, dict] = {}
    for t in tests:
        if not t["valid"]:
            continue
        s = spots.setdefault(t["location"].lower(), {"location": t["location"], "tests": 0, "hours": 0.0,
                                                     "dropouts": 0, "avgs": [], "min": None})
        s["tests"] += 1
        s["hours"] += (t["end"] - t["start"]) / 3600
        s["dropouts"] += t["dropouts"]
        if t["avg"] is not None:
            s["avgs"].append(t["avg"])
        if t["min"] is not None:
            s["min"] = t["min"] if s["min"] is None else min(s["min"], t["min"])
    out = [{"location": s["location"], "tests": s["tests"], "dropouts_per_hour": round(s["dropouts"] / s["hours"], 1),
            "avg": round(sum(s["avgs"]) / len(s["avgs"]), 1) if s["avgs"] else None, "min": s["min"]}
           for s in spots.values()]
    out.sort(key=lambda s: (s["dropouts_per_hour"], -(s["avg"] if s["avg"] is not None else -1e9)))
    return {"spots": out, "best": out[0]["location"] if len(out) > 1 else None}
