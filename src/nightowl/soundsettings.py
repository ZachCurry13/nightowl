"""The nursery sound's saved settings and what may be saved. Stored in the meta table as sound_<name>."""
import re
import secrets

from . import noise, recap, soundpack

DEFAULTS = {"on": "0", "speaker": "", "base": "", "name": "pink", "volume": "30", "minutes": "10", "stop_after": "60", "stop_wake": "0",
            "start_mode": "asleep", "delay": "0", "start_time": "19:30", "win_on": "0", "win_from": "18:00", "win_to": "08:00",
            "stop_at_on": "0", "stop_at": "06:30", "stop_charger": "0"}
LIMITS = {"volume": (5, 60), "minutes": (1, 60), "stop_after": (5, 840), "delay": (0, 120)}
START_MODES = ("asleep", "on_foot", "at_time")
TIMES = ("start_time", "win_from", "win_to", "stop_at")
FLAGS = ("on", "stop_wake", "win_on", "stop_at_on", "stop_charger")
CUSTOM_TYPES = {"wav": "audio/wav", "mp3": "audio/mpeg", "ogg": "audio/ogg", "m4a": "audio/mp4"}
MAX_CUSTOM = 25 * 1024 * 1024
HOST = re.compile(r"[A-Za-z0-9.\-]{1,100}")


def get(db) -> dict:
    return {k: db.get_meta(f"sound_{k}") or v for k, v in DEFAULTS.items()}


def clean(body: dict, current: dict, has_custom: bool, packs: set = frozenset()) -> dict:
    """The settings to save from a request; raises ValueError with a plain message."""
    out = {}
    if "speaker" in body:
        host = str(body["speaker"]).strip()
        if host and not (HOST.fullmatch(host) and recap.is_local(f"http://{host}")):
            raise ValueError("The speaker address must be on your own network, like 192.168.1.20")
        out["speaker"] = host
    if "base" in body:
        base = str(body["base"]).strip().rstrip("/")
        if base and not (recap.is_local(base) and base.count("/") == 2):
            raise ValueError("Use an address on your own network like http://192.168.1.10:8080, with no path")
        out["base"] = base
    if "name" in body:
        name = body["name"]
        if name not in noise.SOUNDS and not (name == "custom" and has_custom) and not (isinstance(name, str) and name.startswith("pack-") and name[5:] in packs):
            raise ValueError("Unknown sound")
        out["name"] = body["name"]
    for key, (low, high) in LIMITS.items():
        if key in body:
            if not isinstance(body[key], (int, float)) or isinstance(body[key], bool) or not low <= body[key] <= high:
                raise ValueError(f"{key} must be between {low} and {high}")
            out[key] = str(int(body[key]))
    for key in FLAGS:
        if key in body:
            out[key] = "1" if body[key] is True else "0"
    if "start_mode" in body:
        if body["start_mode"] not in START_MODES:
            raise ValueError("Unknown start choice")
        out["start_mode"] = body["start_mode"]
    for key in TIMES:
        if key in body:
            if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", str(body[key])):
                raise ValueError(f"{key} must look like 19:30")
            out[key] = body[key]
    if (out.get("on") or current["on"]) == "1" and not ((out.get("speaker") if "speaker" in out else current["speaker"]) and (out.get("base") if "base" in out else current["base"])):
        raise ValueError("Fill in both addresses before turning the sound on")
    return out


def token(db) -> str:
    t = db.get_meta("sound_token")
    if not t:
        t = secrets.token_urlsafe(24)
        db.set_meta("sound_token", t)
    return t
