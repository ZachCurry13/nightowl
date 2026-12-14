"""Signs in (reusing saved tokens) and turns one sock update into a flat reading."""
import datetime
import json
import os

import aiohttp

from owletapi.api import OwletAPI
from owletapi.exceptions import OwletError
from owletapi.sock import Sock

ALERT_KEYS = (
    "low_heart_rate_alert", "high_heart_rate_alert", "low_oxygen_alert",
    "high_oxygen_alert", "critical_oxygen_alert", "low_battery_alert",
    "critical_battery_alert", "lost_power_alert", "sock_disconnected", "sock_off",
)


class TokenFileError(RuntimeError):
    """The saved-login file exists but cannot be read; we refuse to overwrite it."""


class TokenStore:
    def __init__(self, path: str):
        self.path = path

    def load(self) -> dict:
        try:
            with open(self.path, encoding="utf-8") as f:
                data = json.load(f)
        except FileNotFoundError:
            return {}
        except (OSError, ValueError):
            raise TokenFileError(
                f"{self.path} is damaged or unreadable. Delete it to sign in fresh."
            ) from None
        return data if isinstance(data, dict) else {}

    def save(self, tokens: dict) -> None:
        tmp = self.path + ".tmp"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(tokens, f)
        os.replace(tmp, self.path)

    def forget(self) -> None:
        try:
            os.remove(self.path)
        except FileNotFoundError:
            pass


def _vital(raw, key: str) -> int | None:
    """A whole number from the raw vitals text, for keys the library does not map."""
    try:
        value = json.loads(raw)[key]
    except (TypeError, ValueError, KeyError):
        return None
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def row_from_props(props: dict, ts: int | None, raw: str | None) -> dict:
    """Flat reading from normalized properties (live or imported)."""
    base = props.get("base_station_on")
    return {
        "ts": ts,
        "hr": props.get("heart_rate"),
        "ox": props.get("oxygen_saturation"),
        "ox10": props.get("oxygen_10_av"),
        "skin": props.get("skin_temperature"),
        "sleep": props.get("sleep_state"),
        "movement": props.get("movement"),
        "battery": props.get("battery_percentage"),
        "charging": props.get("charging"),
        "base_on": None if base is None else int(bool(base)),
        "bp": _vital(raw, "bp"),
        "signal": props.get("signal_strength"),
        "sock_conn": props.get("sock_connection"),
        "alerts": ",".join(k for k in ALERT_KEYS if props.get(k) is True),
        "raw": raw if isinstance(raw, str) else None,
    }


def to_row(sock: Sock) -> dict:
    """Flat reading from a sock that has just been updated. ts is None if the
    cloud gave no usable reading time."""
    when = sock.last_updated_at
    raw = sock.raw_properties.get("REAL_TIME_VITALS", {}).get("value")
    return row_from_props(sock.properties, None if when is None else int(when.timestamp()), raw)


def age_seconds(row: dict, now: float) -> float | None:
    return None if row["ts"] is None else now - row["ts"]


class Reader:
    """Owns the Owlet login. Uses the first sock on the account."""

    def __init__(self, region: str, email: str, password: str, store: TokenStore, sock_number: int = 1):
        self._args = (region, email, password)
        self._number = sock_number
        self._count = 0
        self._store = store
        self._session: aiohttp.ClientSession | None = None
        self._api: OwletAPI | None = None
        self._sock: Sock | None = None
        self._saved: dict = {}

    async def _connect(self) -> None:
        t = self._store.load()
        self._session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=20))
        region, email, password = self._args
        self._api = OwletAPI(
            region, email, password, token=t.get("api_token"), expiry=t.get("expiry"),
            refresh=t.get("refresh"), session=self._session,
            activation_interval=30, timeout=20,
        )
        await self._api.authenticate()
        devices = (await self._api.get_devices())["response"]
        self._count = len(devices)
        if not 1 <= self._number <= len(devices):
            raise OwletError(f"OWLET_SOCK is {self._number} but the account has {len(devices)} sock(s)")
        self._sock = Sock(self._api, devices[self._number - 1]["device"])
        self._persist()

    def _persist(self) -> None:
        tokens = self._api.tokens
        if tokens != self._saved:
            self._store.save(tokens)
            self._saved = dict(tokens)

    async def read(self) -> dict:
        if self._sock is None:
            try:
                await self._connect()
            except BaseException:
                await self.close()
                raise
        try:
            await self._sock.update_properties()
        finally:
            self._persist()  # refreshed tokens are kept even if the read failed
        return to_row(self._sock)

    @property
    def info(self) -> dict | None:
        """Model and firmware of the sock, once connected."""
        s = self._sock
        return None if s is None else {"model": s.model, "firmware": s.sw_version, "generation": s.version, "socks_on_account": self._count, "following": self._number}

    def property_probe(self) -> list[dict]:
        """What the account's sock offers beyond live vitals: each property's name, type, size and, for JSON text, its key
        names. Never values, so nothing private is kept. Used to learn whether Owlet's own nightly summaries are reachable."""
        out = []
        for name, prop in sorted((self._sock.raw_properties if self._sock else {}).items())[:80]:
            if not isinstance(prop, dict):
                continue
            value, keys = prop.get("value"), None
            if isinstance(value, str) and value[:1] in "{[":
                try:
                    data = json.loads(value)
                    keys = sorted(data)[:40] if isinstance(data, dict) else f"list of {len(data)}"
                except ValueError:
                    pass
            out.append({"name": str(name)[:60], "type": str(prop.get("base_type", ""))[:20], "chars": len(str(value)) if value is not None else 0,
                        "keys": keys, "updated": str(prop.get("data_updated_at", ""))[:25]})
        return out

    @property
    def ready(self) -> bool:
        return self._sock is not None

    async def history(self, query: str) -> list[dict]:
        """Stored past REAL_TIME_VITALS values, newest first, up to 100 per call. GET only."""
        url = f"/dsns/{self._sock.serial}/properties/REAL_TIME_VITALS/datapoints.json{query}"
        items = await self._api._request("GET", url)  # private on purpose: the client's guarded, read-only path
        return [i.get("datapoint", i) for i in items if isinstance(i, dict)] if isinstance(items, list) else []

    async def forget_login(self) -> None:
        """Drop saved tokens so the next read signs in again with the password."""
        await self.close()
        self._store.forget()
        self._saved = {}

    async def close(self) -> None:
        if self._session is not None:
            await self._session.close()
        self._session = self._api = self._sock = None


def utc_now() -> float:
    return datetime.datetime.now(datetime.UTC).timestamp()
