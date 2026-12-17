"""Charger polling options and the stall log. Fakes only."""
import datetime as dt
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from nightowl import charger, nudges, stalls  # noqa: E402
from nightowl import collector as col  # noqa: E402
from nightowl.db import DB  # noqa: E402


def at(clock: str) -> float:
    return dt.datetime.fromisoformat(f"2026-11-03T{clock}+00:00").timestamp()


class Reader:
    info = None

    def __init__(self, clock):
        self.clock, self.calls, self.charging, self.age = clock, 0, 1, 0

    async def read(self):
        self.calls += 1
        return {"ts": int(self.clock[0] - self.age), "charging": self.charging, "battery": 80.0, "hr": None}


class ChargerTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.db = DB(":memory:")
        self.addCleanup(self.db.close)
        self.clock = [at("08:00")]
        self.reader = Reader(self.clock)
        self.status = col.Status()
        self.collector = col.Collector(60, self.reader, self.db, self.status, now=lambda: self.clock[0])

    async def run_minutes(self, minutes):
        before = self.reader.calls
        for _ in range(minutes):
            await self.collector.step()
            self.clock[0] += 60
        return self.reader.calls - before

    async def test_normal_mode_asks_every_time(self):
        self.assertEqual(await self.run_minutes(10), 10)

    async def test_slow_mode_asks_every_five_minutes_and_returns_to_normal(self):
        charger.save(self.db, {"mode": "slow"})
        self.assertEqual(await self.run_minutes(30), 6)
        self.reader.charging = 0
        await self.run_minutes(5)
        self.assertEqual(await self.run_minutes(10), 10)

    async def test_old_answer_after_a_wait_is_asked_again_once(self):
        charger.save(self.db, {"mode": "slow"})
        await self.run_minutes(1)
        self.reader.age = 300
        self.assertEqual(await self.run_minutes(9), 2)   # the due check, then one more a minute later

    async def test_pause_holds_until_the_set_time_then_slows(self):
        charger.save(self.db, {"mode": "pause", "from": "07:00", "until": "17:30"})
        await self.run_minutes(1)
        self.assertEqual(await self.run_minutes(60), 0)
        self.assertEqual((self.status.state, self.status.detail), ("paused", "The sock was on the charger. Checking again at 5:30 PM."))
        self.clock[0] = at("17:30")
        self.assertEqual(await self.run_minutes(10), 2)

    async def test_pause_never_applies_at_night_and_a_running_test_wins(self):
        charger.save(self.db, {"mode": "pause"})
        self.assertFalse(charger.paused(charger.settings(self.db), at("02:00")))
        await self.run_minutes(1)
        self.status.fast_until = self.clock[0] + 600
        self.assertEqual(await self.run_minutes(5), 5)

    def test_bad_settings_are_refused(self):
        for bad in ({"mode": "off"}, {"until": "25:00"}, {"from": "18:00", "until": "07:00"}):
            with self.assertRaises(ValueError, msg=bad):
                charger.save(self.db, bad)
        self.assertEqual(charger.settings(self.db)["mode"], "normal")

    def test_no_missing_readings_alert_while_paused(self):
        self.assertEqual(nudges.due({"ts": 0, "charging": 0, "battery": 5}, 10_000, state="paused"), {})

    async def test_a_stall_is_opened_and_closed(self):
        self.reader.charging = 0
        await self.run_minutes(1)
        last = int(self.clock[0] - 60)
        for _ in range(20):
            self.reader.age = self.clock[0] - last
            await self.run_minutes(1)
        self.assertEqual(stalls.load(self.db), [{"start": last, "end": None, "charging": False, "battery": 80.0}])
        self.reader.age = 0
        await self.run_minutes(1)
        self.assertEqual(stalls.load(self.db)[0]["end"], int(self.clock[0] - 60))

    async def test_one_old_answer_after_a_long_pause_is_not_a_stall(self):
        self.reader.age = 30_000
        await self.run_minutes(1)
        self.reader.age = 0
        await self.run_minutes(3)
        self.assertEqual(stalls.load(self.db), [])


if __name__ == "__main__":
    unittest.main()
