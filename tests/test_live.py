"""Live page numbers (time in state, monitoring time, wakings, skin against usual), room temperature, and the status route."""
import os
import sys
import tempfile
import unittest
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from aiohttp.test_utils import TestClient, TestServer  # noqa: E402

from nightowl import collector as col  # noqa: E402
from nightowl import liveinfo, room  # noqa: E402
from nightowl.config import Config  # noqa: E402
from nightowl.db import DB  # noqa: E402
from nightowl.web import make_app  # noqa: E402
from tests.helpers import WRITE, sign_in  # noqa: E402
from tests.test_sound import row  # noqa: E402

UTC = ZoneInfo("UTC")
FULL = {"skin": 33, "ox10": None, "base_on": 1, "bp": None, "signal": None, "sock_conn": None, "alerts": "", "src": "live", "raw": None}


def seq(start, plan):
    """Readings a minute apart from a plan like [(sleep code, minutes), ...]; returns (rows, the time after the last one)."""
    rows, t = [], start
    for sleep, minutes in plan:
        for _ in range(minutes):
            rows.append({**row(t, sleep), **{k: v for k, v in FULL.items() if k != "skin"}, "skin": 33})
            t += 60
    return rows, t - 60


class LiveInfoTests(unittest.TestCase):
    def test_minutes_in_state_since_the_sock_went_on_and_wakings(self):
        rows, last = seq(100000, [(1, 10), (15, 8), (8, 7), (1, 2), (8, 4), (1, 5), (15, 8)])
        s = liveinfo.session(rows)
        self.assertEqual(len(s), len(rows))
        self.assertEqual(liveinfo.run_of(s, lambda r: r["sleep"] == 15), 7)         # 8 readings = 7 minutes in deep
        self.assertEqual(liveinfo.run_of(s, lambda r: r["sleep"] in (8, 15)), 7)
        self.assertEqual(liveinfo.wakings(s), 1)                                     # the 2 min awake is too short; the 5 min one counts; the first awake is before sleep

    def test_minutes_since_the_last_real_awake_stretch(self):
        rows, _ = seq(100000, [(15, 5), (1, 5), (8, 10)])
        self.assertEqual(liveinfo.since_awake(rows), 10)                      # the awake stretch ended 10 minutes before the newest reading
        rows, _ = seq(100000, [(15, 5), (1, 2), (8, 10)])
        self.assertIsNone(liveinfo.since_awake(rows))                         # a 2 minute stir is not a waking
        rows, _ = seq(100000, [(15, 5), (1, 5)])
        self.assertEqual(liveinfo.since_awake(rows), 0)                       # awake right now
        self.assertIsNone(liveinfo.since_awake(seq(100000, [(15, 20)])[0]))   # never awake since the sock went on

    def test_session_starts_after_the_charger_or_a_long_hole(self):
        first, t = seq(100000, [(15, 10)])
        gap, t2 = seq(t + 1800, [(15, 5)])                                           # a half hour hole
        dock = [{**row(t2 + 60, 15, charging=1)}]
        after = [{**r, "ts": r["ts"] + t2 + 120 - 100000} for r in seq(100000, [(1, 5)])[0]]
        self.assertEqual(len(liveinfo.session(first + gap)), 5)
        self.assertEqual(len(liveinfo.session(first + gap + dock + after)), 5)

    def test_skin_against_usual(self):
        db, now = DB(":memory:"), 10 * 86400
        usual, _ = seq(now - 3 * 86400, [(15, 120)])
        db.insert_many(usual)                                                       # 33 C asleep is his usual
        recent, last = seq(now - 15 * 60, [(15, 16)])
        info = liveinfo.skin_info(db, [dict(r, skin=35) for r in recent], last)
        self.assertEqual((info["note"], info["delta_f"]), ("warmer than usual", 3.6))
        self.assertEqual(liveinfo.skin_info(db, recent, last)["note"], "about usual")
        self.assertEqual(liveinfo.skin_info(DB(":memory:"), recent, last)["note"], "")   # no history, no judgment


class RestartBridgeTests(unittest.TestCase):
    def db_with_hole(self, restart, after_sleep=15, hole_min=10, charging_after=0):
        now = int(__import__("time").time())
        first, t = seq(now - (20 + hole_min + 20) * 60, [(15, 20)])
        second, _ = seq(t + hole_min * 60, [(after_sleep, 20)])
        second = [dict(r, charging=charging_after) for r in second]
        db = DB(":memory:")
        db.insert_many(first + second)
        if restart:
            db.set_meta("restarts", "[%d]" % (t + 120))
        return db, now

    def test_a_restart_hole_keeps_the_minutes_counting(self):
        db, now = self.db_with_hole(restart=True)
        live = liveinfo.compute(db, now, UTC)
        self.assertGreaterEqual(live["run"]["asleep_minutes"], 48)         # 20 + 10 + 20 minutes, not just the last 20
        self.assertGreaterEqual(live["monitoring_min"], 48)

    def test_the_same_hole_without_a_restart_still_breaks_the_run(self):
        db, now = self.db_with_hole(restart=False)
        live = liveinfo.compute(db, now, UTC)
        self.assertLessEqual(live["run"]["asleep_minutes"], 20)

    def test_not_carried_across_a_different_state_the_charger_or_a_long_hole(self):
        for kw in ({"after_sleep": 1}, {"charging_after": 1}, {"hole_min": 45}):
            db, now = self.db_with_hole(restart=True, **kw)
            self.assertLessEqual(liveinfo.compute(db, now, UTC)["run"]["asleep_minutes"], 20, kw)

    def test_filled_readings_are_copies_marked_synthetic_and_stored_data_is_untouched(self):
        from nightowl import restarts
        db, now = self.db_with_hole(restart=True)
        stored = db.between(0, 2 ** 31)
        filled = restarts.rows(db, 0, 2 ** 31)
        self.assertGreater(len(filled), len(stored))
        self.assertEqual(sum(1 for r in filled if r.get("synthetic")), len(filled) - len(stored))
        self.assertEqual(len(db.between(0, 2 ** 31)), len(stored))


class RoomTests(unittest.TestCase):
    def test_usual_and_a_different_night(self):
        db = DB(":memory:")
        self.assertEqual(room.text(db, "2026-12-14"), "")
        room.set_usual(db, 67, 66)
        self.assertEqual(room.text(db, "2026-12-14"), "Room usually 66 to 67°F")
        room.set_night(db, "2026-12-14", 70.5)
        self.assertEqual(room.text(db, "2026-12-14"), "Room 70.5°F tonight")
        self.assertEqual(room.text(db, "2026-12-13"), "Room usually 66 to 67°F")
        room.set_night(db, "2026-12-14", None)
        room.set_usual(db, None, None)
        self.assertEqual(room.text(db, "2026-12-14"), "")
        for bad in (20, 120, "hot"):
            with self.assertRaises(ValueError):
                room.set_usual(db, bad, bad)
        with self.assertRaises(ValueError):
            room.set_night(db, "tonight", 66)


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

    async def test_room_settings_validate_and_show_in_status_and_night(self):
        self.assertEqual((await self.client.post("/api/room", json={"usual": {"lo": 66, "hi": 67}})).status, 403)
        self.assertEqual((await self.client.post("/api/room", json={"usual": {"lo": 5, "hi": 6}}, headers=WRITE)).status, 400)
        r = await self.client.post("/api/room", json={"usual": {"lo": 66, "hi": 67}}, headers=WRITE)
        self.assertEqual((await r.json())["usual"], {"lo": 66.0, "hi": 67.0})
        status = await (await self.client.get("/api/status")).json()
        self.assertEqual(status["room"], "Room usually 66 to 67°F")
        self.assertEqual((await self.client.post("/api/room", json={"date": "2026-12-14", "night": 71}, headers=WRITE)).status, 200)
        night = await (await self.client.get("/api/night?date=2026-12-14")).json()
        self.assertEqual((night["room"], night["sound"]), ("Room 71°F tonight", []))

    async def test_status_carries_the_live_numbers(self):
        import time
        rows, _ = seq(int(time.time()) - 15 * 60, [(15, 16)])
        self.db.insert_many(rows)
        s = await (await self.client.get("/api/status")).json()
        self.assertEqual((s["run"]["name"], s["run"]["minutes"], s["run"]["asleep_minutes"], s["wakings"]), ("deep", 15, 15, 0))
        self.assertTrue(14 <= s["monitoring_min"] <= 16)
        self.assertEqual((s["hr10"], s["last_night"]), (120, None))


if __name__ == "__main__":
    unittest.main()
