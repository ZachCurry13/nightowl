"""When the sound starts and stops: sock-on, a set time, a start window, a clock stop, the charger, and the history log. Fake speaker, fixed clock."""
import datetime as dt
import os
import sys
import tempfile
import unittest
from unittest import mock
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from nightowl import noise, sound, soundlog, soundrules  # noqa: E402
from nightowl.db import DB  # noqa: E402
from tests.test_sound import FakeSpeaker, fake_write, row  # noqa: E402

NY = ZoneInfo("America/New_York")
BASE = {"on": "1", "speaker": "192.168.1.20", "base": "http://192.168.1.10:8080", "name": "pink"}


def at(h, m=0, day=14):
    return dt.datetime(2026, 12, day, h, m, tzinfo=NY).timestamp()


class RuleTests(unittest.TestCase):
    s = dict(sound.DEFAULTS)

    def test_window_runs_past_midnight(self):
        s = {**self.s, "win_on": "1", "win_from": "18:00", "win_to": "08:00"}
        self.assertEqual([soundrules.in_window(s, at(h), NY) for h in (12, 17, 18, 23, 2, 7, 8)], [False, False, True, True, True, True, False])
        self.assertTrue(soundrules.in_window(self.s, at(12), NY))          # off means always

    def test_timed_start_fires_once_in_the_ten_minutes_after_its_time(self):
        s = {**self.s, "start_time": "19:30"}
        self.assertEqual([soundrules.timed_start_due(s, at(*t), NY, "") for t in ((19, 29), (19, 30), (19, 39), (19, 41))], [False, True, True, False])
        self.assertFalse(soundrules.timed_start_due(s, at(19, 31), NY, "2026-12-14"))   # already did today

    def test_clock_stop_is_the_first_stop_time_after_the_start(self):
        s = {**self.s, "stop_at_on": "1", "stop_at": "06:30"}
        started = at(20)
        self.assertEqual([soundrules.clock_stop_due(s, started, at(*t, day=d), NY) for t, d in (((23, 0), 14), ((6, 29), 15), ((6, 30), 15))], [False, False, True])
        self.assertFalse(soundrules.clock_stop_due({**s, "stop_at_on": "0"}, started, at(9, 0, 15), NY))

    def test_settings_checks(self):
        cur = dict(sound.DEFAULTS)
        ok = sound.clean({"start_mode": "on_foot", "delay": 20, "stop_at": "06:45", "stop_after": 840, "win_on": True, "stop_charger": True}, cur, False)
        self.assertEqual((ok["start_mode"], ok["delay"], ok["stop_at"], ok["stop_after"], ok["win_on"], ok["stop_charger"]), ("on_foot", "20", "06:45", "840", "1", "1"))
        for body in ({"start_mode": "now"}, {"stop_at": "25:00"}, {"start_time": "7pm"}, {"delay": 500}, {"stop_after": 900}):
            with self.assertRaises(ValueError, msg=str(body)):
                sound.clean(body, cur, False)


class PlayerWhenTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.db, self.tmp, self.spk, self.t = DB(":memory:"), tempfile.TemporaryDirectory(), FakeSpeaker(), at(20)
        self.addCleanup(self.tmp.cleanup)
        for k, v in BASE.items():
            self.db.set_meta(f"sound_{k}", v)
        patch = mock.patch.object(noise, "write", fake_write)
        patch.start()
        self.addCleanup(patch.stop)
        self.p = sound.SoundPlayer(self.db, self.tmp.name, now=lambda: self.t, speaker=self.spk, tz=NY)

    def set(self, **kw):
        for k, v in kw.items():
            self.db.set_meta(f"sound_{k}", v)

    def feed(self, minutes, sleep=1, charging=0, hr=130):
        start = int(self.t) - minutes * 60
        self.db.insert_many([{**row(start + i * 60, sleep, hr=hr, charging=charging), "skin": None, "ox10": None, "base_on": 1, "bp": None, "signal": None,
                              "sock_conn": None, "alerts": "", "src": "live", "raw": None} for i in range(minutes + 1)])

    def plays(self):
        return [c for c in self.spk.calls if c[0] == "play"]

    async def test_on_foot_starts_for_a_new_session_after_the_delay_and_ignores_one_already_running(self):
        self.set(start_mode="on_foot", delay="10")
        self.feed(15)
        await self.p.tick()
        self.assertEqual(self.plays(), [])               # already on when NightOwl noticed: does not count
        self.t += 3600
        self.feed(5, charging=1)                          # on the charger, then he is dressed
        self.t += 600
        self.feed(5)
        await self.p.tick()
        self.assertEqual(self.plays(), [])               # only 5 minutes since the sock went on (delay is 10)
        self.t += 360
        self.feed(6)
        await self.p.tick()
        self.assertEqual(len(self.plays()), 1)
        await self.p.tick()
        self.assertEqual(len(self.plays()), 1)           # once per session

    async def test_a_dock_glitch_does_not_start_the_sound(self):
        self.set(start_mode="on_foot", delay="0")
        await self.p.tick()                               # nothing on yet
        self.t += 3600
        self.feed(5, charging=1)                          # on the dock
        self.t += 60
        self.feed(2)                                      # then two readings that look worn, with the dock still just reported
        await self.p.tick()
        self.assertEqual(self.plays(), [])
        self.t += 1000
        self.feed(5, hr=0)                                # a zero heart rate is not on his foot
        await self.p.tick()
        self.assertEqual(self.plays(), [])

    async def test_the_first_session_after_a_start_with_no_sock_on_does_play(self):
        self.set(start_mode="on_foot", delay="0")
        await self.p.tick()                               # NightOwl starts with the sock off
        self.t += 3600
        self.feed(6)
        await self.p.tick()
        self.assertEqual(len(self.plays()), 1)

    async def test_start_window_blocks_a_daytime_nap(self):
        self.set(start_mode="on_foot", delay="0", win_on="1", win_from="18:00", win_to="08:00")
        await self.p.tick()                               # nothing on yet: remembers there is no session
        self.t = at(13)
        self.feed(5)
        await self.p.tick()
        self.assertEqual(self.plays(), [])

    async def test_at_time_starts_once_and_only_in_its_ten_minutes(self):
        self.set(start_mode="at_time", start_time="19:30")
        self.t = at(19, 35)
        await self.p.tick()
        self.assertEqual(len(self.plays()), 1)
        await self.p.halt(sound.get(self.db))
        await self.p.tick()
        self.assertEqual(len(self.plays()), 1)           # not again the same day
        self.p.timed_done, self.t = "", at(21)
        await self.p.tick()
        self.assertEqual(len(self.plays()), 1)           # too late for today's start

    async def test_stops_on_the_charger_and_at_the_clock_and_logs_each_play(self):
        self.set(start_mode="at_time", start_time="20:00", stop_after="840", stop_charger="1", stop_at_on="1", stop_at="06:30")
        self.t = at(20, 2)
        self.feed(5)
        await self.p.tick()
        self.assertTrue(self.p.playing)
        self.t = at(23)
        self.feed(5)
        await self.p.tick()
        self.assertTrue(self.p.playing)                   # all night: nothing says stop
        self.t = at(3)
        self.feed(5, charging=1)
        await self.p.tick()
        self.assertFalse(self.p.playing)                  # sock went on the charger
        log = soundlog.within(self.db, 0, 2 ** 31)
        self.assertEqual([(e["start"], e["stop"] is not None) for e in log], [(int(at(20, 2)), True)])
        self.set(start_mode="at_time")
        self.p.timed_done, self.t = "", at(20, 1, day=15)
        await self.p.start(sound.get(self.db))
        self.t = at(6, 31, day=16)
        await self.p.tick()
        self.assertFalse(self.p.playing)                  # the clock stop (the sock is still off the charger)


class LogTests(unittest.TestCase):
    def test_same_sound_going_round_is_one_play_and_old_entries_are_trimmed(self):
        db = DB(":memory:")
        soundlog.start(db, 1000, "pink")
        soundlog.start(db, 1600, "pink")
        soundlog.stop(db, 2000)
        self.assertEqual(soundlog.within(db, 0, 5000), [{"start": 1000, "stop": 2000, "name": "pink"}])
        for i in range(80):
            soundlog.start(db, 10000 + i * 10, f"n{i}")
        self.assertEqual(len(soundlog.within(db, 0, 10 ** 9)), soundlog.KEEP)


class WatchTests(unittest.TestCase):
    def rows(self, now, skin_c, minutes=40, hr=130, charging=0):
        return [{**row(int(now) - i * 60, 8, hr=hr, charging=charging), "skin": skin_c} for i in range(minutes, -1, -1)]

    def test_sock_off_needs_a_recent_worn_reading_then_ten_quiet_minutes(self):
        from nightowl import liveinfo
        now = 100000
        worn = self.rows(now - 1200, 33, 60)
        quiet = [row(now - 600 + i * 60, 8, hr=None) for i in range(11)]
        self.assertTrue(liveinfo.off_foot(worn + quiet, now))
        self.assertFalse(liveinfo.off_foot(worn + quiet[:5], now))                       # only about 5 minutes
        self.assertFalse(liveinfo.off_foot(worn + [dict(r, charging=1) for r in quiet], now))   # on the dock is not "came off"
        self.assertFalse(liveinfo.off_foot(quiet, now))                                    # never worn lately

    def test_skin_warm_needs_both_windows_above_usual_and_enough_history(self):
        from nightowl import liveinfo
        db, now = DB(":memory:"), 10 * 86400
        history = [{**r, "ts": r["ts"] - 3 * 86400} for r in self.rows(now, 32, 120)]       # usual 32 C asleep
        db.insert_many([{**r, "ox10": None, "base_on": 1, "bp": None, "signal": None, "sock_conn": None, "alerts": "", "src": "live", "raw": None} for r in history])
        warm = self.rows(now, 34, 40)
        self.assertEqual(liveinfo.skin_warm(db, warm, now), True)                           # 34 vs 32 C is 3.6 F up
        self.assertEqual(liveinfo.skin_warm(db, self.rows(now, 32, 40), now), False)
        brief = self.rows(now, 32, 40)[:-10] + self.rows(now, 34, 40)[-10:]
        self.assertEqual(liveinfo.skin_warm(db, brief, now), False)                         # warm for 10 minutes only
        self.assertEqual(liveinfo.skin_warm(DB(":memory:"), warm, now), False)              # nothing to compare with


if __name__ == "__main__":
    unittest.main()
