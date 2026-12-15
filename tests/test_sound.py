"""Nursery sound, events, quiet hours, morning summary, automatic backup and stay-signed-in. Fakes only: no speaker, no network, no real disks."""
import asyncio
import datetime as dt
import os
import stat
import sys
import tempfile
import unittest
import wave
from unittest import mock
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from aiohttp.test_utils import TestClient, TestServer  # noqa: E402

from nightowl import autobackup, cast, events, morning, noise, nudges, sessions, sound  # noqa: E402
from nightowl import collector as col  # noqa: E402
from nightowl.config import Config  # noqa: E402
from nightowl.db import DB  # noqa: E402
from nightowl.settled import settled  # noqa: E402
from nightowl.web import make_app  # noqa: E402
from tests.helpers import WRITE, sign_in  # noqa: E402

UTC = ZoneInfo("UTC")


def fake_write(name, path):
    with open(path, "wb") as f:
        f.write(b"RIFFdata")


def row(ts, sleep=8, hr=120, charging=0):
    return {"ts": ts, "hr": hr, "ox": 98, "sleep": sleep, "charging": charging, "battery": 80, "movement": 0}


def run_of(kind, start, minutes):
    return [row(start + i * 60, kind) for i in range(minutes + 1)]


class FakeSpeaker:
    def __init__(self):
        self.calls, self.heard = [], "playing"

    def play(self, host, url, volume, mime):
        self.calls.append(("play", host, url, volume, mime))

    def stop(self, host):
        self.calls.append(("stop", host))

    def state(self, host):
        return self.heard


class SettledTests(unittest.TestCase):
    def test_flagged_asleep_is_not_trusted_when_he_is_moving_or_the_heart_rate_looks_awake(self):
        rows = run_of(8, 1000, 6)
        moving = [dict(r, movement=45) for r in rows]
        self.assertEqual(settled(moving, rows[-1]["ts"])[0], "awake")                      # moving about is awake, whatever the flag says
        self.assertEqual(settled(rows, rows[-1]["ts"], hr_awake=125)[0], None)             # 120 is not 8 below an awake 125: not sure
        self.assertEqual(settled(rows, rows[-1]["ts"], hr_awake=140)[0], "asleep")         # clearly below his awake level
        stirred = rows[:3] + [dict(rows[3], movement=30)] + rows[4:]
        self.assertEqual(settled(stirred, rows[-1]["ts"]), ("asleep", 2.0))                # a stir restarts the clock

    def test_a_hole_in_the_readings_restarts_the_clock(self):
        rows = run_of(8, 1000, 3) + [row(1000 + 180 + 200 + i * 60) for i in range(3)]     # a 200 s hole
        self.assertEqual(settled(rows, rows[-1]["ts"])[1], 2.0)

    def test_states_and_minutes(self):
        self.assertEqual(settled(run_of(8, 1000, 6), 1000 + 360), ("asleep", 6.0))
        self.assertEqual(settled(run_of(1, 1000, 4), 1000 + 240), ("awake", 4.0))
        mixed = run_of(1, 1000, 3) + [row(1000 + 240 + i * 60, 15) for i in range(3)]
        self.assertEqual(settled(mixed, mixed[-1]["ts"]), ("asleep", 2.0))

    def test_no_state_when_old_charging_unknown_or_no_heart_rate(self):
        rows = run_of(8, 1000, 6)
        self.assertEqual(settled(rows, rows[-1]["ts"] + 400), (None, 0.0))
        self.assertEqual(settled(rows[:-1] + [row(rows[-1]["ts"], 8, charging=1)], rows[-1]["ts"])[0], None)
        self.assertEqual(settled(rows[:-1] + [row(rows[-1]["ts"], 0)], rows[-1]["ts"])[0], None)
        self.assertEqual(settled(rows[:-1] + [row(rows[-1]["ts"], 8, hr=0)], rows[-1]["ts"])[0], None)
        self.assertEqual(settled([], 5), (None, 0.0))

    def test_a_long_hole_breaks_the_run(self):
        rows = run_of(8, 1000, 3) + run_of(8, 1000 + 180 + 900, 3)
        self.assertEqual(settled(rows, rows[-1]["ts"])[1], 3.0)


class NoiseTests(unittest.TestCase):
    def test_every_sound_is_a_valid_wav_that_is_not_silent(self):
        with mock.patch.object(noise, "BLOCK_S", 2), mock.patch.object(noise, "FADE_S", 1), mock.patch.object(noise, "REPEATS", 2), tempfile.TemporaryDirectory() as d:
            for name in noise.SOUNDS:
                path = os.path.join(d, f"{name}.wav")
                noise.write(name, path)
                with wave.open(path) as w:
                    self.assertEqual((w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()), (1, 2, noise.RATE, 4 * noise.RATE))
                    self.assertTrue(any(w.readframes(4000)))
            with self.assertRaises(ValueError):
                noise.write("../evil", os.path.join(d, "x.wav"))
            self.assertEqual(sorted(os.listdir(d)), sorted(f"{n}.wav" for n in noise.SOUNDS))   # no half-written leftovers


    def test_sounds_are_measurably_different_and_never_clip(self):
        def stats(name):
            with mock.patch.object(noise, "BLOCK_S", 6), mock.patch.object(noise, "FADE_S", 1):
                xs = noise.block(name)
            v = sum(x * x for x in xs) / len(xs)
            kurt = sum(x ** 4 for x in xs) / len(xs) / v ** 2
            crossings = sum(1 for a, b in zip(xs, xs[1:]) if (a < 0) != (b < 0)) / len(xs)
            return kurt, crossings, max(abs(x) for x in xs)
        s = {n: stats(n) for n in noise.SOUNDS}
        self.assertTrue(all(peak < 32767 for _, _, peak in s.values()))
        self.assertGreater(s["rain"][0], 2 * s["white"][0])                       # rain is made of drops: spiky, white noise is not
        self.assertGreater(s["white"][1], 2 * s["pink"][1])                       # white is brighter than pink,
        self.assertGreater(s["pink"][1], s["brown"][1])                           # which is brighter than brown
        self.assertGreater(s["ocean"][0], 1.5 * s["brown"][0])                    # ocean swells and fades


class SettingsTests(unittest.TestCase):
    cur = dict(sound.DEFAULTS)

    def test_good_values(self):
        out = sound.clean({"speaker": "192.168.1.20", "base": "http://192.168.1.10:8080/", "volume": 25, "on": True}, self.cur, False)
        self.assertEqual((out["speaker"], out["base"], out["volume"], out["on"]), ("192.168.1.20", "http://192.168.1.10:8080", "25", "1"))

    def test_bad_values(self):
        for body in ({"speaker": "8.8.8.8"}, {"speaker": "a b"}, {"base": "http://192.168.1.10/path"}, {"base": "http://example.com"}, {"volume": 90}, {"volume": True},
                     {"minutes": 0}, {"name": "nope"}, {"name": "custom"}, {"on": True}):
            with self.assertRaises(ValueError, msg=str(body)):
                sound.clean(body, self.cur, False)


class PlayerTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.db, self.tmp, self.spk, self.t = DB(":memory:"), tempfile.TemporaryDirectory(), FakeSpeaker(), 100000.0
        self.addCleanup(self.tmp.cleanup)
        for k, v in {"on": "1", "speaker": "192.168.1.20", "base": "http://192.168.1.10:8080", "name": "pink", "minutes": "5", "stop_after": "30"}.items():
            self.db.set_meta(f"sound_{k}", v)
        patch = mock.patch.object(noise, "write", fake_write)
        patch.start()
        self.addCleanup(patch.stop)
        self.p = sound.SoundPlayer(self.db, self.tmp.name, now=lambda: self.t, speaker=self.spk)

    def feed(self, kind, minutes):
        """Add readings up to 'now' that have been in this state for the given minutes."""
        start = int(self.t) - minutes * 60
        self.db.insert_many([{**row(start + i * 60, kind), "skin": None, "ox10": None, "base_on": 1, "bp": None, "signal": None, "sock_conn": None, "alerts": "", "src": "live", "raw": None} for i in range(minutes + 1)])

    def plays(self):
        return [c for c in self.spk.calls if c[0] == "play"]

    async def test_waits_to_see_him_awake_first_then_starts_after_the_minutes(self):
        self.feed(8, 10)
        await self.p.tick()
        self.assertEqual(self.plays(), [])          # asleep already when it was switched on: stays quiet
        self.t += 3600
        self.feed(1, 5)
        await self.p.tick()
        self.t += 600
        self.feed(8, 3)
        await self.p.tick()
        self.assertEqual(self.plays(), [])          # only 3 minutes asleep
        self.t += 180
        self.feed(8, 6)
        await self.p.tick()
        self.assertEqual(len(self.plays()), 1)
        url = self.plays()[0][2]
        self.assertTrue(url.startswith("http://192.168.1.10:8080/sound/") and url.endswith("/pink.wav"))
        self.assertEqual(self.plays()[0][3:], (0.3, "audio/wav"))   # the cap is the default 30%

    async def arm_and_start(self):
        self.feed(1, 5)
        await self.p.tick()
        self.t += 400
        self.feed(8, 7)
        await self.p.tick()
        self.assertTrue(self.p.playing)

    async def test_stops_on_the_timer_and_does_not_restart_while_still_asleep(self):
        await self.arm_and_start()
        self.t += 31 * 60
        self.feed(8, 31)
        await self.p.tick()
        self.assertEqual(self.spk.calls[-1], ("stop", "192.168.1.20"))
        await self.p.tick()
        self.assertEqual(len(self.plays()), 1)

    async def test_plays_again_when_the_file_runs_out_and_respects_a_manual_stop(self):
        await self.arm_and_start()
        self.t += 60
        self.feed(8, 1)
        self.spk.heard = "finished"
        await self.p.tick()
        self.assertEqual(len(self.plays()), 2)
        self.t += 60
        self.feed(8, 1)
        self.spk.heard = "stopped"                  # someone said "stop" to the speaker
        await self.p.tick()
        self.assertFalse(self.p.playing)
        self.t += 60
        self.feed(8, 1)
        await self.p.tick()
        self.assertEqual(len(self.plays()), 2)      # left alone until he has been awake again

    async def test_stop_when_he_wakes_is_optional(self):
        await self.arm_and_start()
        self.t += 600
        self.feed(1, 5)
        await self.p.tick()
        self.assertTrue(self.p.playing)             # off by default
        self.db.set_meta("sound_stop_wake", "1")
        await self.p.tick()
        self.assertFalse(self.p.playing)

    async def test_speaker_trouble_is_remembered_and_not_retried_in_a_loop(self):
        def boom(*a):
            raise cast.CastError("Could not reach the speaker")
        self.spk.play = boom
        self.feed(1, 5)
        await self.p.tick()
        self.t += 400
        self.feed(8, 7)
        await self.p.tick()
        self.assertIn("Could not reach", self.p.error)
        self.assertFalse(self.p.armed)

    async def test_switching_off_stops_it(self):
        await self.arm_and_start()
        self.db.set_meta("sound_on", "0")
        await self.p.tick()
        self.assertEqual(self.spk.calls[-1][0], "stop")


class EventTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.db, self.sent = DB(":memory:"), []
        async def fake(url, payload):
            self.sent.append((url, payload))
        patch = mock.patch.object(events, "post", fake)
        patch.start()
        self.addCleanup(patch.stop)

    async def test_nothing_is_sent_without_an_address_or_a_switch(self):
        self.assertFalse(await events.fire(self.db, "asleep"))
        self.db.set_meta("ev_url", "http://192.168.1.30:8123/api/webhook/x")
        self.assertFalse(await events.fire(self.db, "asleep"))
        self.db.set_meta("ev_asleep", "1")
        self.assertTrue(await events.fire(self.db, "asleep", now=5))
        self.assertEqual(self.sent[0][1], {"source": "nightowl", "event": "asleep", "time": 5})

    async def test_night_light_hint_only_on_wake(self):
        self.db.set_meta("ev_url", "http://192.168.1.30/x")
        for k in ("woke", "asleep", "light"):
            self.db.set_meta(f"ev_{k}", "1")
        await events.fire(self.db, "woke")
        await events.fire(self.db, "asleep")
        self.assertEqual(self.sent[0][1]["hint"], "dim_red_light")
        self.assertNotIn("hint", self.sent[1][1])

    async def test_eventer_learns_silently_then_sends_changes_that_hold(self):
        self.db.set_meta("ev_url", "http://192.168.1.30/x")
        self.db.set_meta("ev_asleep", "1")
        self.db.set_meta("ev_woke", "1")
        t = [10000.0]
        e = events.Eventer(self.db, now=lambda: t[0])
        def add(kind, minutes):
            self.db.insert_many([{**row(int(t[0]) - (minutes - i) * 60, kind), "skin": None, "ox10": None, "base_on": 1, "bp": None, "signal": None, "sock_conn": None, "alerts": "", "src": "live", "raw": None} for i in range(minutes + 1)])
        add(1, 5)
        self.assertIsNone(await e.tick())
        self.assertEqual(self.sent, [])
        t[0] += 600
        add(8, 2)
        self.assertIsNone(await e.tick())           # 2 minutes is not enough
        add(8, 5)
        self.assertEqual(await e.tick(), "asleep")
        self.assertIsNone(await e.tick())           # no repeat
        self.assertEqual([p["event"] for _, p in self.sent], ["asleep"])


class QuietAndMorningTests(unittest.IsolatedAsyncioTestCase):
    def at(self, hour, minute=0):
        return dt.datetime(2026, 12, 14, hour, minute, tzinfo=UTC).timestamp()

    def test_quiet_hours_cross_midnight(self):
        db = DB(":memory:")
        self.assertFalse(nudges.in_quiet(db, self.at(23), UTC))      # off by default
        db.set_meta("quiet_on", "1")
        for hour, expect in ((22, True), (23, True), (2, True), (5, True), (6, False), (12, False), (20, False), (21, True)):
            self.assertEqual(nudges.in_quiet(db, self.at(hour), UTC), expect, hour)

    async def test_quiet_hours_hold_battery_but_not_silence(self):
        db, t = DB(":memory:"), self.at(23)
        db.set_meta("nudge_on", "1")
        db.set_meta("quiet_on", "1")
        db.insert_many([{**row(int(t) - 4000, 8), "battery": 10, "skin": None, "ox10": None, "base_on": 1, "bp": None, "signal": None, "sock_conn": None, "alerts": "", "src": "live", "raw": None}])
        n = nudges.Nudger(db, now=lambda: t, tz=UTC)
        self.assertEqual(await n.tick(), ["silent"])                  # urgent: still sent
        n.now = lambda: self.at(7)
        self.assertIn("battery", await n.tick())                      # held until the quiet hours ended

    async def test_morning_message_once_a_day_and_only_with_data(self):
        db, sent = DB(":memory:"), []
        class N:
            async def notify(self, kind, message):
                sent.append((kind, message))
        t = [self.at(6)]
        m = morning.Morning(db, N(), UTC, now=lambda: t[0])
        db.set_meta("summary_on", "1")
        db.insert_many([{**row(int(t[0]) - 3600, 8), "skin": None, "ox10": None, "base_on": 1, "bp": None, "signal": None, "sock_conn": None, "alerts": "", "src": "live", "raw": None}])
        self.assertFalse(await m.tick())                               # before 7:30
        t[0] = self.at(8)
        self.assertTrue(await m.tick())
        self.assertFalse(await m.tick())                               # not twice
        self.assertEqual(sent, [("summary", morning.TEXT)])
        t[0] += 3 * 86400                                              # no readings for days: nothing to summarize
        self.assertFalse(await m.tick())


class BackupAndSessionTests(unittest.TestCase):
    def test_backup_keeps_the_newest_and_is_private(self):
        db = DB(":memory:")
        with tempfile.TemporaryDirectory() as d:
            for day in range(1, 6):
                autobackup.save(db, d, dt.date(2026, 12, day), 3)
            self.assertEqual([b["date"] for b in autobackup.listing(d)], ["2026-12-05", "2026-12-04", "2026-12-03"])
            self.assertEqual(stat.S_IMODE(os.stat(os.path.join(d, "nightowl-2026-12-05.db")).st_mode), 0o600)
            self.assertFalse(any(n.endswith(".part") for n in os.listdir(d)))
            self.assertEqual(autobackup.listing(os.path.join(d, "missing")), [])

    def test_sessions_survive_a_restart_but_not_a_password_change(self):
        db = DB(":memory:")
        first = sessions.Sessions(30, db, "fp1")
        token = first.create()
        self.assertTrue(sessions.Sessions(30, db, "fp1").valid(token))
        self.assertFalse(sessions.Sessions(30, db, "fp2").valid(token))
        self.assertNotIn(token, str(db.rows("SELECT * FROM sessions")))

    def test_off_means_nothing_is_saved_and_clear_signs_everyone_out(self):
        db = DB(":memory:")
        db.set_meta("stay_on", "0")
        s = sessions.Sessions(30, db, "fp")
        token = s.create()
        self.assertTrue(s.valid(token))
        self.assertFalse(sessions.Sessions(30, db, "fp").valid(token))
        db.set_meta("stay_on", "1")
        keep = s.create()
        s.clear()
        self.assertFalse(sessions.Sessions(30, db, "fp").valid(keep))
        self.assertFalse(s.valid(keep))


class RouteTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = DB(":memory:")
        cfg = Config("me@example.com", "pw", "world", 60, self.tmp.name, UTC, 8080, "u", "p", data_dir=self.tmp.name)
        self.client = TestClient(TestServer(make_app(cfg, self.db, col.Status(), 1.0)))
        await self.client.start_server()
        await sign_in(self.client)
        self.anon = TestClient(self.client.server)
        patch = mock.patch.object(noise, "write", fake_write)
        patch.start()
        self.addCleanup(patch.stop)

    async def asyncTearDown(self):
        await self.anon.close()
        await self.client.close()
        self.db.close()

    async def test_sound_settings_validate_and_need_the_header(self):
        r = await self.client.post("/api/sound", json={"volume": 20})
        self.assertEqual(r.status, 403)
        r = await self.client.post("/api/sound", json={"on": True}, headers=WRITE)
        self.assertEqual(r.status, 400)
        r = await self.client.post("/api/sound", json={"speaker": "192.168.1.20", "base": "http://192.168.1.10:8080", "name": "rain", "on": True}, headers=WRITE)
        s = await r.json()
        self.assertEqual((r.status, s["name"], s["on"], s["volume"]), (200, "rain", "1", "30"))
        with mock.patch.object(cast, "play", side_effect=cast.CastError("Could not reach the speaker")):   # never the real network
            r = await self.client.post("/api/sound/test", headers=WRITE)
            self.assertEqual((r.status, await r.json()), (200, {"started": True}))       # answers at once, even when the speaker is slow
            for _ in range(50):
                state = await (await self.client.get("/api/sound")).json()
                if state["error"]:
                    break
                await asyncio.sleep(0.05)
        self.assertEqual(state["error"], "Could not reach the speaker")                   # the page reads the failure from here

    async def test_the_speaker_can_fetch_with_the_secret_and_nobody_else(self):
        await self.client.post("/api/sound", json={"name": "white"}, headers=WRITE)
        token = sound.token(self.db)
        r = await self.anon.get(f"/sound/{token}/white.wav")
        self.assertEqual((r.status, r.headers["Content-Type"], r.headers["Access-Control-Allow-Origin"]), (200, "audio/wav", "*"))
        self.assertEqual((await self.anon.get(f"/sound/{token}x/white.wav")).status, 404)
        self.assertEqual((await self.anon.get(f"/sound/{token}/..%2Fnightowl.db")).status, 404)
        self.assertEqual((await self.anon.get(f"/sound/{token}/white.mp3")).status, 404)
        self.assertEqual((await self.anon.get("/api/sound")).status, 401)
        self.assertEqual((await self.anon.get("/api/sound/file/white.wav")).status, 401)
        self.assertEqual((await self.client.get("/api/sound/file/white.wav")).status, 200)

    async def test_upload_checks_the_file_and_the_size_and_can_be_picked(self):
        post = lambda ext, body: self.client.post(f"/api/sound/upload?ext={ext}", data=body, headers=WRITE)
        self.assertEqual((await post("exe", b"RIFF")).status, 400)
        self.assertEqual((await post("mp3", b"not music")).status, 400)
        self.assertEqual((await post("wav", b"")).status, 400)
        with mock.patch.object(sound, "MAX_CUSTOM", 100):
            self.assertEqual((await post("wav", b"RIFF" + b"x" * 200)).status, 413)
        self.assertEqual((await post("wav", b"RIFF" + b"x" * 50)).status, 200)
        r = await self.client.post("/api/sound", json={"name": "custom"}, headers=WRITE)
        self.assertEqual((await r.json())["custom_ext"], "wav")
        self.assertEqual([n for n in os.listdir(os.path.join(self.tmp.name, "sounds")) if n.endswith(".part")], [])

    async def test_event_address_is_never_sent_back(self):
        r = await self.client.post("/api/events", json={"url": "http://192.168.1.30:8123/api/webhook/secretid", "woke": True}, headers=WRITE)
        body = await r.json()
        self.assertTrue(body["url_set"] and body["woke"])
        self.assertNotIn("secretid", await (await self.client.get("/api/events")).text())
        self.assertEqual((await self.client.post("/api/events", json={"url": "ftp://x"}, headers=WRITE)).status, 400)

    async def test_quiet_summary_backup_and_session_settings(self):
        r = await self.client.post("/api/nudges", json={"quiet_on": True, "quiet_from": "22:30", "summary_time": "08:15"}, headers=WRITE)
        s = await r.json()
        self.assertEqual((s["quiet_on"], s["quiet_from"], s["summary_time"]), (True, "22:30", "08:15"))
        self.assertEqual((await self.client.post("/api/nudges", json={"quiet_to": "25:00"}, headers=WRITE)).status, 400)
        r = await self.client.post("/api/autobackup", json={"on": True, "keep": 2}, headers=WRITE)
        self.assertEqual((await r.json())["keep"], 2)
        self.assertEqual((await self.client.post("/api/autobackup", json={"keep": 99}, headers=WRITE)).status, 400)
        self.assertEqual((await self.client.post("/api/autobackup/now", headers=WRITE)).status, 200)
        self.assertEqual((await (await self.client.get("/api/autobackup")).json())["count"], 1)
        r = await self.client.post("/api/session", json={"days": 7}, headers=WRITE)
        self.assertEqual((await r.json())["days"], 7)
        self.assertEqual((await self.client.post("/api/session", json={"days": 400}, headers=WRITE)).status, 400)

    async def test_sign_out_everywhere_ends_this_session_too(self):
        self.assertEqual((await self.client.post("/api/session/signout-all", headers=WRITE)).status, 200)
        self.assertEqual((await self.client.get("/api/session")).status, 401)


if __name__ == "__main__":
    unittest.main()
