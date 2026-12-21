"""The camera watcher: pictures come first, extras never hide them, pausing stops everything, and the real ffmpeg against a pretend camera on this computer."""
import asyncio
import os
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from nightowl import cam_routes, camaudio, camera, camevents, camhook, camlook, camwatch  # noqa: E402
from nightowl.db import DB  # noqa: E402
from tests.fake_rtsp import FakeCamera, clip, tone  # noqa: E402

JPEG = b"\xff\xd8\xff\xe0" + b"x" * 100


class Base(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = DB(f"{self.tmp.name}/t.db")
        self.addCleanup(self.db.close)
        camera.save(self.db, on="1", host="127.0.0.1:1", snap="/image.jpg", rtsp="/ch0", onvif="0")
        self.w = camwatch.Watcher(self.db)
        self.w.watch_until = time.time() + 60   # a page is looking
        self.shots = []

        async def snapshot(c):
            self.shots.append(time.time())
            return JPEG
        for name, new in (("snapshot", snapshot), ("tiny", mock.AsyncMock(return_value=bytes(2304))), ("FFMPEG", "ffmpeg"), ("listen", mock.AsyncMock(return_value=b""))):
            p = mock.patch.object(camera, name, new)
            p.start()
            self.addCleanup(p.stop)

    async def asyncTearDown(self):
        self.w.stop_jobs()

    async def idle(self):
        await asyncio.gather(*self.w._jobs.values(), return_exceptions=True)

    def view(self):
        return cam_routes._view(self.db, self.w)


class PictureFirstTests(Base):
    async def test_a_slow_listen_or_a_slow_ai_does_not_hold_up_the_picture(self):
        camera.save(self.db, ai="1")
        self.db.set_meta("ai_url", "http://127.0.0.1:9")

        async def slow(*_, **__):
            await asyncio.sleep(30)
        with mock.patch.object(camera, "listen", slow), mock.patch.object(camlook, "pose", slow):
            for _ in range(3):
                await asyncio.wait_for(self.w.tick(), 1)   # used to take as long as the listen and the AI together
                self.w.ts -= 10
        self.assertEqual(len(self.shots), 3)

    async def test_a_camera_that_is_slow_with_its_events_only_costs_a_moment(self):
        camera.save(self.db, onvif="1")

        async def slow(c, now):
            await asyncio.sleep(30)
        with mock.patch.object(self.w, "_onvif", slow), mock.patch("nightowl.camnotice.ONVIF_WAIT", 0.05):
            await asyncio.wait_for(self.w.tick(), 1)
        self.assertEqual((len(self.shots), self.w.motion_source), (1, "pictures"))

    async def test_an_extra_that_fails_is_reported_but_never_hides_the_picture(self):
        camera.save(self.db, ai="1", hook="http://127.0.0.1:9/h")
        await self.w.tick()
        await self.idle()
        got = self.view()
        self.assertEqual((got["error"], got["has_picture"]), ("", True))   # used to show "Camera needs attention" in place of the baby
        self.assertIn("no AI server is chosen", got["trouble"][0])
        self.db.set_meta("ai_url", "http://127.0.0.1:9")
        c = camera.get(self.db)
        with mock.patch.object(camlook, "pose", mock.AsyncMock(side_effect=LookupError("m"))):
            await self.w._look(c, JPEG, 1000)
        self.assertIn('the model "moondream" is not installed', self.view()["trouble"][0])
        with mock.patch.object(camlook, "pose", mock.AsyncMock(return_value="back")), mock.patch.object(camhook, "send", mock.AsyncMock(side_effect=RuntimeError("The webhook answered 500"))):
            await self.w._look(c, JPEG, 1000)
            await self.w._look(c, JPEG, 1120)
        self.assertEqual([t.split(" (")[0] for t in self.view()["trouble"]], ["The webhook did not accept the message"])   # the AI works again, so only this is left
        camera.save(self.db, ai="0")
        await self.w.tick()
        self.assertEqual(self.view()["trouble"], [])            # switched off: no longer a problem

    async def test_one_missed_picture_is_not_an_error_but_half_a_minute_without_one_is(self):
        await self.w.tick()
        self.w.ts -= 10
        with mock.patch.object(camera, "snapshot", mock.AsyncMock(side_effect=OSError)) as shot:
            await self.w.tick()
            self.assertEqual((self.view()["error"], self.view()["picture_age"]), ("", 10))   # the last picture stays, and says how old it is
            await self.w.tick()
            self.assertEqual(shot.await_count, 1)               # a camera that just failed gets a few seconds of rest
            self.w.ts -= 25
            self.assertEqual((self.view()["error"], self.view()["picture_age"]), ("No picture: the camera did not answer", None))

    async def test_a_real_outage_leaves_a_line_in_the_log_and_a_short_one_does_not(self):
        clock = [time.time()]
        with mock.patch.object(camwatch.time, "time", lambda: clock[0]), mock.patch.object(camwatch.log, "warning") as warn:
            c = camera.get(self.db)
            for seconds in (6, 60):
                with mock.patch.object(camera, "snapshot", mock.AsyncMock(side_effect=OSError)):
                    for _ in range(seconds // 6 + 1):
                        await self.w._grab(c)
                        clock[0] += 6
                await self.w._grab(c)                            # it answers again
                clock[0] += 6
                self.assertEqual(warn.call_count, 0 if seconds == 6 else 1)
        self.assertEqual(warn.call_args.args[1:], (60, "the camera did not answer"))


class NoticeTests(Base):
    async def test_pictures_far_apart_or_of_another_area_are_not_compared(self):
        c, shots = {**camera.get(self.db)}, iter([bytes([10] * 2304), bytes([200] * 2304), bytes([90] * 2304), bytes([200] * 2304), bytes([10] * 2304)])
        with mock.patch.object(camera, "tiny", lambda *_: asyncio.sleep(0, next(shots))):
            await self.w._motion(JPEG, 1000, c)
            await self.w._motion(JPEG, 1000 + 3600, c)          # an hour later the light is different: that is not movement
            await self.w._motion(JPEG, 4605, {**c, "area": "2.0,0.5,0.5"})
            self.assertEqual(camevents.last(self.db, "motion"), None)
            await self.w._motion(JPEG, 4610, {**c, "area": "2.0,0.5,0.5"})
            await self.w._motion(JPEG, 4610, {**c, "area": "2.0,0.5,0.5"})   # the same picture again says nothing
        self.assertEqual((camevents.last(self.db, "motion")["ts"], len(self.w.scores)), (4610, 1))

    async def test_the_webhook_needs_the_same_answer_twice_also_right_after_a_start(self):
        camera.save(self.db, hook="http://127.0.0.1:9/h")
        c = camera.get(self.db)
        with mock.patch.object(camhook, "send", mock.AsyncMock()) as send:
            for filled in (True, False, True):
                await self.w._hook(c, filled, 1)
            send.assert_not_called()                             # used to send after two different answers
            await self.w._hook(c, True, 2)
            self.assertEqual(send.await_args.args[2], "baby_in_crib")

    async def test_an_old_note_is_not_shown_as_the_latest(self):
        now = time.time()
        camevents.add(self.db, "cry", "80%", now - 2 * 86400)    # two nights ago; the screens show only a clock time
        camevents.add(self.db, "motion", "9", now - 600)
        last = self.view()["last"]
        self.assertEqual((last["cry"], last["motion"]["ts"]), (None, int(now - 600)))

    async def test_pausing_stops_a_listen_and_the_meter_at_once(self):
        async def slow(*_):
            await asyncio.sleep(30)
        self.w.aside("listen", slow)
        with mock.patch.object(camera, "sound_stream", slow):
            self.w.meter.ping(camera.get(self.db))
            await asyncio.sleep(0)
            self.assertTrue(self.w.meter.running)
            camera.save(self.db, paused="1")
            await self.w.tick()
            await asyncio.sleep(0.05)
        self.assertEqual((self.w.reason, self.w.meter.running, self.w._jobs["listen"].done()), ("paused", False, True))


@unittest.skipUnless(camera.FFMPEG, "ffmpeg is not installed here")
class RealFfmpegTests(unittest.IsolatedAsyncioTestCase):
    def cam(self, fake):
        return {**camera.DEFAULTS, "on": "1", "host": "127.0.0.1", "user": "u", "pass": "p", "rtsp": "/ch0", "rtsp_port": str(fake.port), "meter": "1"}

    async def test_only_the_sound_is_asked_for_and_its_loudness_is_right(self):
        async with FakeCamera(tone(0.3)) as fake:
            pcm = await camera.listen(self.cam(fake), seconds=1)
            self.assertEqual(fake.asked, [["audio"]])            # used to pull the whole video as well, and throw it away
        self.assertAlmostEqual(len(pcm) / 32000, 1, delta=0.2)
        self.assertAlmostEqual(camera.peak_db(pcm), -10.6, delta=1)

    async def test_a_camera_that_will_not_send_its_sound_alone_is_asked_for_everything(self):
        async with FakeCamera(tone(0.3), only_together=True) as fake:
            self.assertTrue(await camera.listen(self.cam(fake), seconds=1))
            self.assertEqual(fake.asked, [["audio"], ["audio", "video"]])

    async def test_a_camera_without_sound_is_quickly_and_quietly_none(self):
        async with FakeCamera(None, clip()) as fake:
            self.assertEqual(await asyncio.wait_for(camera.sound_stream(self.cam(fake), camera.PCM, 32000), 10), (None, b""))

    async def test_a_picture_comes_out_of_the_stream(self):
        async with FakeCamera(tone(0.1), clip()) as fake:
            got = await camera.rtsp_snapshot(self.cam(fake))
        self.assertEqual(got[:2], b"\xff\xd8")

    async def test_the_meter_follows_the_sound_and_lets_go_of_the_camera(self):
        db = DB(":memory:")
        self.addCleanup(db.close)
        async with FakeCamera(tone(0.05)) as fake:
            c = self.cam(fake)
            camera.save(db, **c)
            w = camwatch.Watcher(db)
            w.meter.ping(c)
            for _ in range(60):
                await asyncio.sleep(0.1)
                if w.meter.db is not None:
                    break
            self.assertAlmostEqual(w.meter.db, -29.2, delta=1.5)  # a 0.05 tone, measured from the camera's own G.711 sound
            self.assertEqual((fake.asked, fake.open), ([["audio"]], 1))
            w.meter.stop()
            for _ in range(30):
                await asyncio.sleep(0.1)
                if not fake.open:
                    break
            self.assertEqual((fake.open, w.meter.running), (0, False))

    async def test_ffmpeg_does_not_outlive_a_request_nobody_waits_for(self):
        made, real = [], asyncio.create_subprocess_exec

        async def spy(*a, **k):
            made.append(await real(*a, **k))
            return made[-1]
        async with FakeCamera(tone(0.1)) as fake:
            with mock.patch.object(camera.asyncio, "create_subprocess_exec", spy):
                with self.assertRaises(asyncio.TimeoutError):
                    await asyncio.wait_for(camera.listen(self.cam(fake), seconds=20), 0.7)
        self.assertEqual([p.returncode is not None for p in made], [True])   # used to keep running, one more with every try


if __name__ == "__main__":
    unittest.main()
