"""Is he asleep or awake right now, and for how long? Shared by the sound, the events and the MQTT sensor.
Only good readings count: fresh, a heart rate present, sock not on the charger, and a known sleep state."""
from .stats import ASLEEP, MAX_GAP

FRESH = 180        # seconds; the newest reading must be this recent
LOOKBACK = 2400    # seconds of readings to read


def settled(rows: list[dict], now: float) -> tuple[str | None, float]:
    """('asleep' or 'awake' or None, whole minutes in that state). rows are oldest first.
    None when the newest reading is old, the sock is charging, or the state is unknown."""
    if not rows or now - rows[-1]["ts"] > FRESH or (rows[-1].get("charging") or 0) > 0:
        return None, 0.0
    def kind(r):
        if not r.get("hr") or (r.get("charging") or 0) > 0:
            return None
        return "asleep" if r["sleep"] in ASLEEP else "awake" if r["sleep"] == 1 else None
    now_kind = kind(rows[-1])
    if now_kind is None:
        return None, 0.0
    start = rows[-1]["ts"]
    for r in reversed(rows[:-1]):
        if kind(r) != now_kind or start - r["ts"] > MAX_GAP:
            break
        start = r["ts"]
    return now_kind, (rows[-1]["ts"] - start) / 60
