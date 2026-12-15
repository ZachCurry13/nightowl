"""Holes in the readings (and which ones are a NightOwl restart), and reading whole uploads. Fakes only."""
import asyncio
import csv
import io
import os
import sys
import tempfile
import time
import unittest
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from aiohttp.test_utils import TestClient, TestServer  # noqa: E402

from nightowl import collector as col  # noqa: E402
from nightowl import restarts  # noqa: E402
from nightowl.config import Config  # noqa: E402
from nightowl.db import COLUMNS, DB  # noqa: E402
from nightowl.web import make_app  # noqa: E402
from nightowl.webcommon import read_limited  # noqa: E402
from tests.helpers import WRITE, sign_in  # noqa: E402

UTC = ZoneInfo("UTC")


class GapTests(unittest.TestCase):
    def test_a_hole_is_found_and_a_restart_inside_it_is_named(self):
        times = [1000, 1060, 1120, 1500, 1560]               # 380 s hole between 1120 and 1500
        self.assertEqual(restarts.gaps(times, []), [{"start": 1120, "end": 1500, "minutes": 6, "restart": False}])
        self.assertTrue(restarts.gaps(times, [1300])[0]["restart"])
        self.assertFalse(restarts.gaps(times, [900])[0]["restart"])   # a start outside the hole does not explain it
        self.assertEqual(restarts.gaps([1000, 1060, 1300], []), [])   # 240 s is only a slow minute, not a hole
        self.assertEqual(restarts.gaps([], []), [])

    def test_restarts_are_kept_newest_last_and_trimmed(self):
        db = DB(":memory:")
        for i in range(restarts.KEEP + 5):
            restarts.record(db, 1000 + i)
        self.assertEqual(len(restarts.recent(db, 1000)), restarts.KEEP)
        self.assertEqual(restarts.recent(db, 2), [1000 + restarts.KEEP + 3, 1000 + restarts.KEEP + 4])
        db.set_meta("restarts", "not json")
        self.assertEqual(restarts.recent(db), [])                    # a damaged value never breaks the page


class StreamTests(unittest.IsolatedAsyncioTestCase):
    async def test_read_limited_collects_small_pieces_and_signals_too_long(self):
        class Slow:                                                  # hands back 10 bytes at a time, like a network does
            def __init__(self, data):
                self.data = data

            async def read(self, n):
                piece, self.data = self.data[:min(n, 10)], self.data[min(n, 10):]
                return piece
        self.assertEqual(await read_limited(Slow(b"x" * 95), 1000), b"x" * 95)
        self.assertEqual(len(await read_limited(Slow(b"x" * 500), 100)), 101)


class RouteTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = DB(":memory:")
        cfg = Config("me@example.com", "pw", "world", 60, self.tmp.name, UTC, 8080, "u", "p", data_dir=self.tmp.name)
        self.client = TestClient(TestServer(make_app(cfg, self.db, col.Status(), 1.0)))
        await self.client.start_server()
        await sign_in(self.client)

    async def asyncTearDown(self):
        await self.client.close()
        self.db.close()

    def reading(self, ts):
        return {"ts": ts, "hr": 120, "ox": 98, "ox10": 98, "skin": 800, "sleep": 8, "movement": 0, "battery": 70, "charging": 0, "base_on": 1, "bp": 4,
                "signal": -60, "sock_conn": 1, "alerts": "", "src": "live", "raw": None}

    async def test_night_lists_the_hole_and_names_the_restart(self):
        base = int(time.time()) - 1800
        self.db.insert_many([self.reading(base + t) for t in (0, 60, 120, 600, 660)])
        restarts.record(self.db, base + 300)
        night = await (await self.client.get("/api/night")).json()
        self.assertEqual([(g["minutes"], g["restart"]) for g in night["gaps"]], [(8, True)])

    async def test_a_large_csv_import_is_read_in_full(self):
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(COLUMNS)
        for i in range(12000):   # about 1 MB: one read(n) used to stop after about 900 rows
            w.writerow([1700000000 + i, 120, 98, 98, 800, 8, 0, 70, 0, 1, 4, -60, 1, "", "live", "x" * 20])
        r = await self.client.post("/api/import/readings", data=buf.getvalue().encode(), headers=WRITE)
        self.assertEqual(await r.json(), {"read": 12000, "added": 12000})

    async def test_diagnostics_show_recent_restarts(self):
        from nightowl import keys
        restarts.record(self.db, 1234)
        _, key = keys.create(self.db, "t", [], 7)
        d = await (await self.client.get("/api/access/diagnostics", headers={"Authorization": f"Bearer {key}"})).json()
        self.assertEqual(d["restarts"], [1234])


if __name__ == "__main__":
    unittest.main()
