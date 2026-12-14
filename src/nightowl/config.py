"""Settings come from environment variables only. Secrets are never printed."""
import datetime as dt
import os
import re
from dataclasses import dataclass, field
from zoneinfo import ZoneInfo

MIN_POLL, MAX_POLL = 30, 600


class ConfigError(ValueError):
    pass


@dataclass(frozen=True)
class Config:
    owlet_email: str = field(repr=False)
    owlet_password: str = field(repr=False)
    region: str
    poll_seconds: int
    config_dir: str
    tz: ZoneInfo
    port: int
    web_user: str = field(repr=False)
    web_password: str = field(repr=False)
    theme: str = "night"
    data_dir: str = "/data"
    backfill: bool = True
    backfill_since: int | None = None  # UTC epoch; None means as far back as Owlet has data
    https: bool = False        # true when users reach the app over https (marks cookies Secure, sends HSTS)
    trust_proxy: bool = False  # true only when a reverse proxy or tunnel is the only way in
    session_days: int = 30
    ollama_url: str = ""      # a model on your own network; empty means the AI explanation is unavailable
    ollama_model: str = ""
    mqtt_host: str = ""        # a broker on your own network; empty means no MQTT
    mqtt_port: int = 1883
    mqtt_user: str = field(default="", repr=False)
    mqtt_password: str = field(default="", repr=False)
    mqtt_prefix: str = "nightowl"
    sock_number: int = 1       # which sock on the Owlet account to follow, counting from 1

    @property
    def owlet_ready(self) -> bool:
        return bool(self.owlet_email and self.owlet_password)

    @property
    def web_ready(self) -> bool:
        return bool(self.web_user and self.web_password)


def _flag(env: dict, name: str) -> bool:
    return env.get(name, "").strip().lower() in ("1", "on", "yes", "true")


def _int(env: dict, name: str, default: int, low: int, high: int) -> int:
    raw = env.get(name, "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError:
        raise ConfigError(f"{name} must be a whole number") from None
    if not low <= value <= high:
        raise ConfigError(f"{name} must be between {low} and {high}")
    return value


def load(env: dict | None = None) -> Config:
    env = os.environ if env is None else env
    region = env.get("OWLET_REGION", "world").strip().lower()
    if region not in ("world", "europe"):
        raise ConfigError('OWLET_REGION must be "world" (US and others) or "europe"')
    tz_name = env.get("TZ", "").strip() or "UTC"
    try:
        tz = ZoneInfo(tz_name)
    except (KeyError, ValueError, OSError):
        raise ConfigError(f"TZ {tz_name!r} is not a known time zone") from None
    theme = env.get("NIGHTOWL_THEME", "").strip() or "night"
    if not re.fullmatch(r"[a-z0-9_-]+", theme):
        raise ConfigError("NIGHTOWL_THEME may only use a-z, 0-9, - and _")
    mqtt_prefix = env.get("NIGHTOWL_MQTT_PREFIX", "").strip() or "nightowl"
    if not re.fullmatch(r"[A-Za-z0-9_-]+(/[A-Za-z0-9_-]+)*", mqtt_prefix):
        raise ConfigError("NIGHTOWL_MQTT_PREFIX may only use letters, digits, - _ and /")
    since = env.get("BACKFILL_SINCE", "").strip()
    since_ts = None
    if since:
        try:
            since_ts = int(dt.datetime.combine(dt.date.fromisoformat(since), dt.time(), tzinfo=tz).timestamp())
        except ValueError:
            raise ConfigError("BACKFILL_SINCE must be a date like 2026-08-01") from None
    return Config(
        owlet_email=env.get("OWLET_EMAIL", "").strip(),
        owlet_password=env.get("OWLET_PASSWORD", ""),
        region=region,
        poll_seconds=_int(env, "POLL_SECONDS", 60, MIN_POLL, MAX_POLL),
        config_dir=env.get("NIGHTOWL_CONFIG_DIR", "/config"),
        tz=tz,
        port=_int(env, "PORT", 8080, 1, 65535),
        web_user=env.get("NIGHTOWL_USERNAME", "").strip(),
        web_password=env.get("NIGHTOWL_PASSWORD", ""),
        theme=theme,
        data_dir=env.get("NIGHTOWL_DATA_DIR", "/data"),
        backfill=env.get("BACKFILL", "on").strip().lower() not in ("off", "0", "no", "false"),
        backfill_since=since_ts,
        https=_flag(env, "NIGHTOWL_HTTPS"),
        trust_proxy=_flag(env, "NIGHTOWL_TRUST_PROXY"),
        session_days=_int(env, "NIGHTOWL_SESSION_DAYS", 30, 1, 90),
        ollama_url=env.get("NIGHTOWL_OLLAMA_URL", "").strip(),
        ollama_model=env.get("NIGHTOWL_OLLAMA_MODEL", "").strip(),
        mqtt_host=env.get("NIGHTOWL_MQTT_HOST", "").strip(),
        mqtt_port=_int(env, "NIGHTOWL_MQTT_PORT", 1883, 1, 65535),
        mqtt_user=env.get("NIGHTOWL_MQTT_USER", "").strip(),
        mqtt_password=env.get("NIGHTOWL_MQTT_PASSWORD", ""),
        mqtt_prefix=mqtt_prefix,
        sock_number=_int(env, "OWLET_SOCK", 1, 1, 10),
    )
