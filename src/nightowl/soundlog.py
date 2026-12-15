"""When the nursery sound played, so the Night page can show it next to how he slept. The last KEEP plays only."""
import json

KEEP = 60


def _load(db) -> list[dict]:
    try:
        data = json.loads(db.get_meta("sound_log") or "[]")
    except ValueError:
        return []
    return [e for e in data if isinstance(e, dict) and isinstance(e.get("start"), int)] if isinstance(data, list) else []


def start(db, ts: float, name: str) -> None:
    log = _load(db)
    if log and log[-1].get("stop") is None:
        if log[-1].get("name") == str(name)[:40]:
            return              # the same sound going round again, not a new play
        log[-1]["stop"] = int(ts)   # the last one was never closed (a restart): end it here
    log.append({"start": int(ts), "stop": None, "name": str(name)[:40]})
    db.set_meta("sound_log", json.dumps(log[-KEEP:]))


def stop(db, ts: float) -> None:
    log = _load(db)
    if log and log[-1].get("stop") is None:
        log[-1]["stop"] = int(ts)
        db.set_meta("sound_log", json.dumps(log))


def within(db, t0: int, t1: int) -> list[dict]:
    return [e for e in _load(db) if e["start"] < t1 and (e.get("stop") or e["start"]) >= t0]
