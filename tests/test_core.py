"""Config, storage, stats and the reading mapping. No network, no real disks."""
import datetime as dt
import json
import os
import sys
import unittest
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from nightowl import config, stats  # noqa: E402
from nightowl.db import DB  # noqa: E402
from nightowl.owlet import to_row  # noqa: E402
from owletapi.sock import Sock  # noqa: E402

FIXTURE = os.path.join(os.path.dirname(__file__), "fixtures", "properties_v3.json")
UTC = ZoneInfo("UTC")


class ConfigTests(unittest.TestCase):
    def test_defaults_and_hidden_secrets(self):
        c = config.load({"OWLET_EMAIL": "a@b.c", "OWLET_PASSWORD": "hunter2-secret"})
        self.assertEqual((c.region, c.poll_seconds, c.port), ("world", 60, 8080))
        self.assertNotIn("hunter2-secret", repr(c))
        self.assertNotIn("a@b.c", repr(c))

    def test_rejects_bad_values(self):
        for env in ({"OWLET_REGION": "mars"}, {"POLL_SECONDS": "5"}, {"POLL_SECONDS": "x"},
                    {"TZ": "Nowhere/Land"}, {"PORT": "0"}):
            with self.assertRaises(config.ConfigError, msg=env):
                config.load(env)


class DBTests(unittest.TestCase):
    def test_insert_dedupes_and_queries(self):
        db = DB(":memory:")
        self.addCleanup(db.close)
        self.assertTrue(db.insert({"ts": 100, "hr": 120.0, "alerts": "sock_off"}))
        self.assertFalse(db.insert({"ts": 100, "hr": 999.0}))  # same cloud time: ignored
        db.insert({"ts": 160, "hr": 118.0})
        self.assertEqual(db.latest()["ts"], 160)
        self.assertEqual([r["ts"] for r in db.between(100, 160)], [100])
        self.assertEqual(db.between(0, 1000)[0]["alerts"], "sock_off")


class StatsTests(unittest.TestCase):
    def test_asleep_minutes_skips_long_gaps_and_awake(self):
        rows = [{"ts": 0, "sleep": 8}, {"ts": 60, "sleep": 15}, {"ts": 120, "sleep": 1},
                {"ts": 180, "sleep": 8}, {"ts": 1000, "sleep": 8}]  # last gap too long
        self.assertEqual(stats.asleep_minutes(rows), 2.0)

    def test_night_window_is_noon_to_noon(self):
        a, b = stats.night_window(dt.date(2026, 12, 13), UTC)
        self.assertEqual(b - a, 86400)
        self.assertEqual(dt.datetime.fromtimestamp(a, UTC).hour, 12)

    def test_current_night_before_and_after_noon(self):
        t = lambda h: dt.datetime(2026, 12, 14, h, tzinfo=UTC).timestamp()
        self.assertEqual(stats.current_night(t(3), UTC), dt.date(2026, 12, 13))
        self.assertEqual(stats.current_night(t(15), UTC), dt.date(2026, 12, 14))

    def test_covered_minutes_ignores_sparse_stretches(self):
        rows = [{"ts": 0}, {"ts": 120}, {"ts": 240}, {"ts": 5000}]  # last gap is a hole
        self.assertEqual(stats.covered_minutes(rows), 4.0)
        full = [{"ts": r["ts"], "hr": None, "ox": None, "sleep": None} for r in rows]
        self.assertEqual(stats.summarize(full)["covered_min"], 4.0)
        self.assertEqual(stats.covered_minutes([]), 0)

    def test_summarize_empty(self):
        self.assertEqual(stats.summarize([])["avg_hr"], None)


class FakeAPI:
    def __init__(self, props):
        self.props = props

    async def get_properties(self, dsn):
        return {"response": self.props}


class MappingTests(unittest.IsolatedAsyncioTestCase):
    def props(self, vitals=None):
        with open(FIXTURE, encoding="utf-8") as f:
            items = {i["property"]["name"]: i["property"] for i in json.load(f)}
        if vitals:
            items["REAL_TIME_VITALS"]["value"] = json.dumps(vitals)
        return items

    async def read(self, props):
        sock = Sock(FakeAPI(props), {"dsn": "TEST"})
        await sock.update_properties()
        return to_row(sock)

    async def test_worn_sock(self):
        row = await self.read(self.props())
        self.assertEqual((row["hr"], row["ox"], row["skin"], row["sleep"]), (97, 99, 34, 8))
        self.assertEqual((row["charging"], row["base_on"], row["alerts"]), (0, 1, ""))
        self.assertEqual(row["ts"], int(dt.datetime(2023, 5, 24, 14, 15, 50, tzinfo=UTC).timestamp()))

    async def test_charging_sock_has_no_vitals(self):
        # shape seen on a real account: zeros while charging become None, never stored as values
        v = {"ox": 0, "hr": 0, "st": 0, "ss": 0, "bso": 0, "bat": 100, "chg": 2, "sc": 2, "oxta": 255}
        row = await self.read(self.props(v))
        self.assertEqual((row["hr"], row["ox"], row["skin"], row["ox10"]), (None, None, None, None))
        self.assertEqual((row["battery"], row["charging"], row["base_on"]), (100.0, 2, 0))

    async def test_unmapped_vitals_key_is_kept(self):
        row = await self.read(self.props({"hr": 100, "bp": 2, "ss": 8}))
        self.assertEqual(row["bp"], 2)
        self.assertIsNone((await self.read(self.props()))["bp"])  # fixture has no bp

    async def test_unreadable_vitals_do_not_crash(self):
        p = self.props()
        p["REAL_TIME_VITALS"]["value"] = "not json"
        row = await self.read(p)
        self.assertIsNone(row["hr"])


if __name__ == "__main__":
    unittest.main()
