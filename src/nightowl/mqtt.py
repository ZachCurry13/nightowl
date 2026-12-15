"""Publish live readings to an MQTT broker on your own network, with Home Assistant auto-discovery.
Off unless NIGHTOWL_MQTT_HOST is set. Publish-only, QoS 0, plain TCP: a minimal client so nothing extra is installed."""
import asyncio
import json
import logging

from . import recap
from . import restarts
from .settled import LOOKBACK, baseline_hr, settled

log = logging.getLogger("nightowl")
FIELDS = {"hr": ("Heart rate", "bpm", None), "ox": ("Oxygen", "%", None), "battery": ("Sock battery", "%", "battery"), "movement": ("Movement", None, None),
          "sleep": ("Sleep state", None, None), "charging": ("Charging", None, None)}


def _len(n: int) -> bytes:
    out = bytearray()
    while True:
        n, b = divmod(n, 128)
        out.append(b | (128 if n else 0))
        if not n:
            return bytes(out)


def _str(s: str) -> bytes:
    raw = s.encode()
    return len(raw).to_bytes(2, "big") + raw


def connect_packet(client_id: str, user: str = "", password: str = "") -> bytes:
    flags = (0x80 if user else 0) | (0x40 if user and password else 0) | 0x02
    body = _str("MQTT") + bytes([4, flags]) + (60).to_bytes(2, "big") + _str(client_id) + (_str(user) if user else b"") + (_str(password) if user and password else b"")
    return b"\x10" + _len(len(body)) + body


def publish_packet(topic: str, payload: str, retain: bool = False) -> bytes:
    body = _str(topic) + payload.encode()
    return bytes([0x30 | (1 if retain else 0)]) + _len(len(body)) + body


def discovery(prefix: str) -> list[tuple[str, str]]:
    """Home Assistant discovery messages: one sensor per field, all read from one JSON state topic."""
    out = []
    for key, (name, unit, cls) in FIELDS.items():
        cfg = {"name": f"NightOwl {name}", "state_topic": f"{prefix}/state", "value_template": "{{ value_json.%s }}" % key,
               "unique_id": f"nightowl_{key}", "device": {"identifiers": ["nightowl"], "name": "NightOwl"}}
        if unit:
            cfg["unit_of_measurement"] = unit
        if cls:
            cfg["device_class"] = cls
        out.append((f"homeassistant/sensor/nightowl_{key}/config", json.dumps(cfg)))
    cfg = {"name": "NightOwl Asleep", "state_topic": f"{prefix}/state", "value_template": "{{ value_json.asleep }}",
           "unique_id": "nightowl_asleep", "device": {"identifiers": ["nightowl"], "name": "NightOwl"}}   # on after a few minutes asleep with good readings
    out.append(("homeassistant/binary_sensor/nightowl_asleep/config", json.dumps(cfg)))
    return out


async def publish(host: str, port: int, user: str, password: str, messages: list[tuple[str, str, bool]]) -> None:
    if not recap.is_local(f"http://{host}"):
        raise ValueError("The MQTT broker must be on your own network")
    reader, writer = await asyncio.wait_for(asyncio.open_connection(host, port), 5)
    try:
        writer.write(connect_packet("nightowl", user, password))
        ack = await asyncio.wait_for(reader.readexactly(4), 5)
        if ack[0] != 0x20 or ack[3] != 0:
            raise ValueError(f"The broker refused the connection (code {ack[3]})")
        for topic, payload, retain in messages:
            writer.write(publish_packet(topic, payload, retain))
        writer.write(b"\xe0\x00")
        await asyncio.wait_for(writer.drain(), 5)
    finally:
        writer.close()


class Publisher:
    """Sends each new reading; announces the sensors to Home Assistant once per start."""
    def __init__(self, cfg, db):
        self.cfg, self.db, self.last_ts, self.announced = cfg, db, 0, False

    async def tick(self) -> bool:
        latest = await asyncio.to_thread(self.db.latest)
        if not latest or latest["ts"] == self.last_ts:
            return False
        c = self.cfg
        msgs = [] if self.announced else [(t, p, True) for t, p in discovery(c.mqtt_prefix)]
        state = {k: latest.get(k) for k in FIELDS}
        rows = await asyncio.to_thread(restarts.rows, self.db, latest["ts"] - LOOKBACK, latest["ts"] + 1)
        kind, minutes = settled(rows, latest["ts"], await asyncio.to_thread(baseline_hr, self.db, latest["ts"]))
        state["asleep"] = "ON" if kind == "asleep" and minutes >= 3 else "OFF"
        msgs.append((f"{c.mqtt_prefix}/state", json.dumps(state), True))
        await publish(c.mqtt_host, c.mqtt_port, c.mqtt_user, c.mqtt_password, msgs)
        self.announced, self.last_ts = True, latest["ts"]
        return True

    async def run(self) -> None:
        while True:
            try:
                await self.tick()
            except Exception as err:
                log.warning("MQTT publish failed: %s", type(err).__name__)
            await asyncio.sleep(30)
