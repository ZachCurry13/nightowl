"""One-shot check: sign in to Owlet, read the sock once, print the values.

Run:  OWLET_EMAIL=... OWLET_PASSWORD=... OWLET_REGION=world python3 scripts/owlet_check.py
(region is "world" or "europe"). Needs Python 3.11+ and aiohttp.

Optional: OWLET_LIST_PROPERTIES=1 lists property names; OWLET_PROBE_HISTORY=1 asks what past data exists.
Signs in once, makes at most two reads (the second only if the first is old),
then exits. It prints no password, token or serial number, and saves nothing.
Do not run it in a loop: repeated sign-ins can get your login blocked for a while.
"""
import asyncio
import datetime
import json
import os
import sys

import aiohttp

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from owletapi.api import OwletAPI  # noqa: E402
from owletapi.exceptions import OwletError  # noqa: E402
from owletapi.sock import Sock  # noqa: E402

SHOW = [
    "heart_rate", "oxygen_saturation", "oxygen_10_av", "skin_temperature",
    "sleep_state", "movement", "battery_percentage", "battery_minutes",
    "charging", "base_station_on", "sock_connection", "signal_strength",
    "low_heart_rate_alert", "high_heart_rate_alert", "low_oxygen_alert",
    "critical_oxygen_alert", "low_battery_alert", "sock_disconnected", "sock_off",
]
STALE_AFTER = 120  # seconds; older than this means the base was idle, wait and re-read


def age(sock: Sock) -> float | None:
    when = sock.last_updated_at
    return None if when is None else (datetime.datetime.now(datetime.UTC) - when).total_seconds()


def _points(items) -> list[dict]:
    if isinstance(items, dict):  # a paginated reply may be wrapped; shape not known yet
        items = items.get("datapoints") or []
    return [i.get("datapoint", i) for i in items if isinstance(i, dict)] if isinstance(items, list) else []


def _stamp(point: dict) -> str:
    return point.get("created_at") or point.get("data_updated_at") or point.get("updated_at") or ""


def _span(points: list[dict]) -> str:
    stamps = sorted(t for t in map(_stamp, points) if t)
    return f"{stamps[0]} .. {stamps[-1]}" if stamps else "no dates"


async def probe_history(sock: Sock) -> None:
    """Read-only: ask the cloud for stored past values of REAL_TIME_VITALS and page back
    through older ones (at most 10 extra pages, 1 s apart). Prints counts, dates and tallies
    of a few small status numbers, never any other value. GET only, via the guarded client path."""
    base = f"/dsns/{sock.serial}/properties/REAL_TIME_VITALS/datapoints.json"

    async def get(query: str) -> list[dict]:
        return _points(await sock.api._request("GET", base + query))  # noqa: SLF001

    print("History probe (read-only):")
    first = await get("")
    print(f"  plain request: {len(first)} values, {_span(first)}")
    if first:
        print(f"  fields on one stored value: {', '.join(sorted(first[0]))}")
    for query in ("?limit=100", "?paginated=true&limit=100"):
        try:
            print(f"  {query}: {len(await get(query))} values")
        except OwletError as err:
            print(f"  {query}: not accepted ({err})")
    seen = {_stamp(p): p for p in first}
    end = min((t for t in seen if t), default="")
    for page in range(1, 11):
        if not end:
            break
        await asyncio.sleep(1)
        try:
            older = await get(f"?filter[created_at_end_date]={end}")
        except OwletError as err:
            print(f"  older page {page}: not accepted ({err})")
            break
        new = {_stamp(p): p for p in older if _stamp(p) not in seen}
        print(f"  older page {page}: {len(older)} values, {len(new)} new, {_span(older)}")
        if not new:
            break
        seen.update(new)
        end = min(t for t in new if t)
    tally = {"bp": {}, "ss": {}, "chg": {}}
    worn = 0
    for p in seen.values():
        try:
            vitals = json.loads(p.get("value"))
        except (TypeError, ValueError):
            continue
        worn += bool(vitals.get("hr")) and bool(vitals.get("ox"))
        for k in tally:
            tally[k][vitals.get(k)] = tally[k].get(vitals.get(k), 0) + 1
    print(f"  TOTAL {len(seen)} values, {_span(list(seen.values()))}")
    print(f"  with a real heart rate and oxygen: {worn}")
    for k, counts in tally.items():
        print(f"  {k} values seen (value: how many): {dict(sorted(counts.items(), key=str))}")


async def main() -> int:
    email, password = os.environ.get("OWLET_EMAIL"), os.environ.get("OWLET_PASSWORD")
    region = os.environ.get("OWLET_REGION", "world")
    if not email or not password:
        print("Set OWLET_EMAIL and OWLET_PASSWORD (and OWLET_REGION: world or europe).")
        return 2
    timeout = aiohttp.ClientTimeout(total=20)
    async with aiohttp.ClientSession(timeout=timeout) as session:
        try:
            api = OwletAPI(region, email, password, session=session, timeout=20)
            await api.authenticate()
            print("Sign-in: OK")
            devices = (await api.get_devices())["response"]
            print(f"Socks found: {len(devices)}")
            sock = Sock(api, devices[0]["device"])
            await sock.update_properties()
            if (a := age(sock)) is None or a > STALE_AFTER:
                print("Reading is old or has no time; the base was probably idle. Waiting 20 s, one more read.")
                await asyncio.sleep(20)
                await sock.update_properties()
            if os.environ.get("OWLET_PROBE_HISTORY") == "1":
                await probe_history(sock)
        except OwletError as err:  # messages never contain credentials
            print(f"FAILED: {type(err).__name__}: {err}")
            return 1
        except (aiohttp.ClientError, TimeoutError) as err:
            print(f"FAILED (network): {type(err).__name__}: {err}")
            return 1
    if os.environ.get("OWLET_LIST_PROPERTIES") == "1":
        # Discovery: names, types and sizes only, never values, so nothing personal is printed.
        print("Properties the cloud returned for this sock:")
        for name, prop in sorted(sock.raw_properties.items()):
            value = prop.get("value")
            print(f"  {name:32} {prop.get('base_type')!s:10} updated {prop.get('data_updated_at')}  size {len(str(value))}")
        vitals = sock.raw_properties.get("REAL_TIME_VITALS", {}).get("value")
        try:
            print("REAL_TIME_VITALS keys:", ", ".join(sorted(json.loads(vitals))))
        except (TypeError, ValueError):
            print("REAL_TIME_VITALS: not readable as JSON")
    print(f"Model: {sock.model}   sock generation: {sock.version}   firmware: {sock.sw_version}")
    a = age(sock)
    print(f"Reading time (UTC): {sock.last_updated_at}   age: {'unknown' if a is None else f'{a:.0f} s'}")
    for key in SHOW:
        if key in sock.properties:
            print(f"  {key:24} {sock.properties[key]!r}")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
