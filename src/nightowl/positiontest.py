"""Guided position test: the baby is put in known positions one after another, the sock is polled at the fastest allowed rate, and each step
is compared with the position code (bp) and the other fields. Nothing is labeled by this: it only shows what the readings did."""
import json
from collections import Counter

STEPS = ("On the back", "On the left side", "On the right side", "On the stomach (held, awake)", "Held upright at 45° on a chest", "On the back again",
         "On the left side again", "On the right side again")
HOLDS = (60, 90, 120, 180, 240)   # seconds per step   # 60 is still accepted but the screen offers 90 and up: the sock reports about once a minute
SETTLE = 45             # seconds at the start of a step that are ignored: the sock took 12 to 70 s to react after a move in the first real test
MOVE_MAX = 10           # readings with more movement than this are left out (code 1 went with movement, not position)
MIN_READINGS = 4        # fewer calm readings than this in a step is "too few", not a result
CLEAR_SHARE = 0.6
SLACK = 30              # a reading stamped just after the step ended still counts
MAXRUN = 60 * 60        # a test is abandoned after this long
KEEP = 10
META = "postest_runs"


class TestError(ValueError):
    pass


def runs(db) -> list[dict]:
    try:
        got = json.loads(db.get_meta(META) or "[]")
        return got if isinstance(got, list) else []
    except ValueError:
        return []


def _save(db, all_runs):
    db.set_meta(META, json.dumps(all_runs[-KEEP:]))


def _live(all_runs, now: float) -> dict | None:
    r = (all_runs or [None])[-1]
    return r if r and not r.get("ended") and now - r["started"] < MAXRUN else None


def active(db, now: float) -> dict | None:
    return _live(runs(db), now)


def start(db, status, foot, hold, now: float) -> dict:
    if foot not in ("left", "right"):
        raise TestError("Choose left or right foot")
    if hold not in HOLDS:
        raise TestError(f"Choose one of {', '.join(map(str, HOLDS))} seconds")
    if active(db, now):
        raise TestError("A position test is already running")
    run = {"started": int(now), "foot": foot, "hold": hold, "ended": None, "steps": [{"name": n, "start": None} for n in STEPS]}
    _save(db, runs(db) + [run])
    status.fast_until = now + MAXRUN
    return run


def ready(db, now: float) -> dict:
    all_runs = runs(db)
    run = _live(all_runs, now)
    if not run:
        raise TestError("No position test is running")
    done = [s for s in run["steps"] if s["start"]]
    if done and now - done[-1]["start"] < run["hold"]:
        raise TestError("Wait for the current step to finish")
    if len(done) == len(run["steps"]):
        raise TestError("All steps are done: finish the test")
    run["steps"][len(done)]["start"] = int(now)
    _save(db, all_runs)
    return run


def finish(db, status, now: float) -> bool:
    all_runs = runs(db)
    run = _live(all_runs, now)
    if run:
        run["ended"] = int(now)
        _save(db, all_runs)
    status.fast_until = 0
    return run is not None


def _vitals(r) -> dict:
    try:
        got = json.loads(r.get("raw") or "{}")
        return got if isinstance(got, dict) else {}
    except ValueError:
        return {}


def analyze_step(db, step, hold) -> dict:
    t0 = step["start"]
    before = [r for r in db.between(t0 - 180, t0 + 1)][-1:]
    rows = db.between(t0 + 1, t0 + hold + SLACK + 1)
    settled = [r for r in rows if r["ts"] >= t0 + SETTLE] or rows
    calm = [r for r in settled if (r.get("movement") or 0) <= MOVE_MAX]
    codes = Counter(r["bp"] for r in calm if r["bp"] is not None)
    top = codes.most_common(1)
    n = sum(codes.values())
    base = _vitals(before[0]) if before else {}
    first: dict[str, int] = {}   # seconds from the tap to the first reading where each field differed from just before
    for r in rows:
        for k, v in _vitals(r).items():
            if k in base and v != base[k] and k not in first:
                first[k] = r["ts"] - t0
    bp_change = next((r["ts"] - t0 for r in rows if before and r["bp"] != before[0]["bp"]), None)
    return {"name": step["name"], "readings": len(rows), "codes": {str(k): v for k, v in codes.most_common()},
            "top": top[0][0] if top else None, "share": round(top[0][1] / n, 2) if n else None,
            "calm": n, "moving": len(settled) - len(calm),
            "enough": n >= MIN_READINGS,
            "clear": n >= MIN_READINGS and top[0][1] / n >= CLEAR_SHARE, "code_before": before[0]["bp"] if before else None,
            "code_changed_after_s": bp_change, "fields_changed_after_s": dict(sorted(first.items(), key=lambda kv: kv[1]))}


def analyze(db, run: dict) -> dict:
    steps = [analyze_step(db, s, run["hold"]) for s in run["steps"] if s["start"]]
    clear = [s for s in steps if s["clear"]]
    tops = Counter(s["top"] for s in clear)
    # the same position twice should give the same code: that is the first thing to check
    tops = {s["name"]: s["top"] for s in clear}
    repeats = {s["name"][:-6]: [tops[s["name"][:-6]], tops[s["name"]]] for s in clear if s["name"].endswith(" again") and s["name"][:-6] in tops}
    tops = Counter(s["top"] for s in clear)
    return {"started": run["started"], "foot": run["foot"], "hold": run["hold"], "ended": run["ended"], "steps": steps, "repeats": repeats,
            "codes_shared_by_steps": {str(c): [s["name"] for s in clear if s["top"] == c] for c, n in tops.items() if n > 1}}
