"""What to do while the sock sits on its charger: ask Owlet as usual, less often, or not until the evening.

Each request also tells the base station to start sending, and it may be that asking all day is what
makes it stop (unproven). So the owner can choose to ask less.
"""
import datetime as dt
import re

MODES = ("normal", "slow", "pause")
SLOW = 300   # seconds between checks while slowed down


def settings(db) -> dict:
    return {"mode": db.get_meta("charge_mode") or "normal", "from": db.get_meta("charge_from") or "07:00",
            "until": db.get_meta("charge_until") or "17:30"}


def save(db, body: dict) -> dict:
    new = {**settings(db), **{k: body[k] for k in ("mode", "from", "until") if k in body}}
    if new["mode"] not in MODES:
        raise ValueError(f"mode must be one of {', '.join(MODES)}")
    for key in ("from", "until"):
        if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", str(new[key])):
            raise ValueError(f"{key} must look like 17:30")
    if new["from"] >= new["until"]:
        raise ValueError("The start time must be earlier than the resume time")
    for key, value in new.items():
        db.set_meta(f"charge_{key}", value)
    return new


def paused(chosen: dict, now: float, tz=None) -> bool:
    """Pause mode, and the local time is inside the daytime window. Outside it a charging sock is only slowed down,
    so a top-up at night never stops the night from being recorded."""
    clock = dt.datetime.fromtimestamp(now, tz or dt.timezone.utc).strftime("%H:%M")
    return chosen["mode"] == "pause" and chosen["from"] <= clock < chosen["until"]


def clock_text(value: str) -> str:
    return dt.datetime.strptime(value, "%H:%M").strftime("%I:%M %p").lstrip("0")
