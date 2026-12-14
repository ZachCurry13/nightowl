"""History import with a fake Owlet history. No network, no real disks."""
import datetime as dt
import json
import os
import sys
import unittest
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from owletapi.exceptions import OwletRateLimitError  # noqa: E402

from nightowl import backfill  # noqa: E402
from nightowl.collector import Status  # noqa: E402
from nightowl.config import Config  # noqa: E402
from nightowl.db import DB  # noqa: E402

UTC = ZoneInfo("UTC")


def stamp(day, hour=1):
    return f"2026-11-{day:02d}T{hour:02d}:00:00Z"


def ts(day, hour=1):
    return int(dt.datetime(2026, 11, day, hour, tzinfo=UTC).timestamp())


def point(day, hr=120, bp=4, hour=1):
    vitals = {"hr": hr, "ox": 98 if hr else 0, "bp": bp, "ss": 8, "chg": 0, "bat": 60, "bso": 1}
    return {"created_at": stamp(day, hour), "value": json.dumps(vitals)}


class FakeHistory:
    """Newest-first pages of `size`, honoring the end-date filter (inclusive), like the cloud."""

    def __init__(self, points, size=3, fail_after=None):
        self.points, self.size, self.calls, self.fail_after = points, size, [], fail_after

    async def __call__(self, query):
        self.calls.append(query)
        if self.fail_after is not None and len(self.calls) > self.fail_after:
            raise OwletRateLimitError("slow down", retry_after=60)
        end = query.split("=", 1)[1] if "=" in query else "9999"
        older = sorted((p for p in self.points if p["created_at"] <= end), key=lambda p: p["created_at"], reverse=True)
        return older[: self.size]


async def no_sleep(_):
    return None


class HistoryRowTests(unittest.TestCase):
    def test_maps_vitals_and_drops_sentinels(self):
        row = backfill.history_row(point(5, hr=0, bp=7))
        self.assertEqual((row["ts"], row["src"], row["alerts"]), (ts(5), "history", ""))
        self.assertEqual((row["hr"], row["ox"], row["bp"], row["sleep"], row["battery"]), (None, None, 7, 8, 60.0))

    def test_unusable_values_are_skipped(self):
        for bad in ({"created_at": stamp(5), "value": "nope"}, {"created_at": None, "value": "{}"},
                    {"created_at": stamp(5), "value": "[1]"}, {"created_at": "garbage", "value": "{}"}):
            self.assertIsNone(backfill.history_row(bad), bad)


class ImportTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.db = DB(":memory:")
        self.addCleanup(self.db.close)
        self.all = [point(d) for d in range(1, 11)]  # Nov 1..10

    async def run_import(self, fetch, **kw):
        return await backfill.import_history(fetch, self.db, sleep=no_sleep, **{"before": ts(30), **kw})

    async def test_imports_everything_once_across_pages(self):
        added, finished = await self.run_import(FakeHistory(self.all))
        self.assertEqual((added, finished), (10, True))
        self.assertEqual(self.db.latest()["src"], "history")
        self.assertEqual(await self.run_import(FakeHistory(self.all)), (0, True))  # re-run adds nothing

    async def test_only_values_before_first_live_reading(self):
        added, _ = await self.run_import(FakeHistory(self.all), before=ts(6))
        self.assertEqual(added, 5)  # Nov 1..5
        self.assertEqual(self.db.latest()["ts"], ts(5))

    async def test_since_stops_going_back(self):
        fetch = FakeHistory(self.all)
        added, finished = await self.run_import(fetch, since=ts(7))
        self.assertEqual((added, finished), (4, True))  # Nov 7..10
        self.assertLess(len(fetch.calls), 4)  # did not keep paging to the beginning

    async def test_page_limit_pauses_and_resume_finishes(self):
        added, finished = await self.run_import(FakeHistory(self.all), max_pages=2)
        self.assertFalse(finished)
        cursor = self.db.get_meta("backfill_end")
        self.assertEqual(cursor, stamp(6))  # newest 6 values read (Nov 10..6 with overlap)
        more, finished = await self.run_import(FakeHistory(self.all), end=cursor)
        self.assertTrue(finished)
        self.assertEqual(added + more, 10)

    async def test_empty_history(self):
        self.assertEqual(await self.run_import(FakeHistory([])), (0, True))


class FakeReader:
    def __init__(self, history):
        self.ready, self.history = True, history


class RunTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.db, self.status = DB(":memory:"), Status()
        self.addCleanup(self.db.close)
        self.cfg = Config("", "", "world", 60, "/x", UTC, 8080, "", "", backfill_since=None)
        self.points = [point(d) for d in range(1, 6)]
        self.db.insert({"ts": ts(20), "hr": 100.0})  # a live reading, so older history only

    async def test_runs_once_then_stays_done(self):
        fetch = FakeHistory(self.points)
        await backfill.run_backfill(self.cfg, FakeReader(fetch), self.db, self.status, sleep=no_sleep)
        self.assertEqual(self.db.get_meta("backfill_done"), "1")
        self.assertTrue(self.db.has_history())
        calls = len(fetch.calls)
        await backfill.run_backfill(self.cfg, FakeReader(fetch), self.db, self.status, sleep=no_sleep)
        self.assertEqual(len(fetch.calls), calls)
        self.assertEqual(self.status.backfill, "")

    async def test_failure_leaves_it_to_resume_and_never_raises(self):
        fetch = FakeHistory(self.points, fail_after=1)
        await backfill.run_backfill(self.cfg, FakeReader(fetch), self.db, self.status, sleep=no_sleep)
        self.assertIsNone(self.db.get_meta("backfill_done"))
        self.assertEqual(self.status.backfill, "")
        self.assertIsNotNone(self.db.get_meta("backfill_end"))  # resume point saved

    async def test_waits_until_the_login_is_ready(self):
        reader = FakeReader(FakeHistory(self.points))
        reader.ready = False
        waits = []

        async def sleep(n):
            waits.append(n)
            reader.ready = True

        await backfill.run_backfill(self.cfg, reader, self.db, self.status, sleep=sleep)
        self.assertEqual(waits[:1], [30])
        self.assertEqual(self.db.get_meta("backfill_done"), "1")


class DBTests(unittest.TestCase):
    def test_new_pieces(self):
        db = DB(":memory:")
        self.addCleanup(db.close)
        self.assertEqual(db.insert_many([{"ts": 1}, {"ts": 2, "src": "history"}, {"ts": 1}]), 2)
        self.assertEqual(db.first_live_ts(), 1)
        self.assertTrue(db.has_history())
        db.set_meta("k", "v")
        self.assertEqual((db.get_meta("k"), db.get_meta("none")), ("v", None))


if __name__ == "__main__":
    unittest.main()
