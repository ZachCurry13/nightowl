import asyncio
import hashlib
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from nightowl import camcry, camera, camevents, camwatch, cry  # noqa: E402
from nightowl.db import DB  # noqa: E402

PCM = b"\0\0" * 48000   # three seconds of silence at 16 kHz
needs_model = unittest.skipUnless(cry.available(), "needs onnxruntime and numpy")


class ModelTests(unittest.TestCase):
    def test_the_model_file_is_the_one_that_was_checked(self):
        with open(cry.MODEL, "rb") as f:
            self.assertEqual(hashlib.sha256(f.read()).hexdigest(), cry.SHA256)

    @needs_model
    def test_silence_scores_near_zero_and_short_clips_do_not_crash(self):
        self.assertLess(cry.score(PCM), 0.05)
        self.assertLess(cry.score(b"\0\0" * 100), 0.05)
        self.assertEqual(cry.patches(PCM).shape, (6, 96, 64))   # as many as YAMNet itself makes of three seconds: the end of the clip counts too
        self.assertEqual(cry.patches(bytes(31200)).shape, (1, 96, 64))

    @needs_model
    def test_a_beep_is_not_crying(self):
        import numpy as np
        t = np.arange(48000) / 16000
        self.assertLess(cry.score((np.sin(2 * np.pi * 1000 * t) * 16000).astype("<i2").tobytes()), 0.1)

    def test_peak_db(self):
        import array
        self.assertAlmostEqual(camera.peak_db(array.array("h", [0, 16384, -3]).tobytes()), -6.02, places=1)
        self.assertIsNone(camera.peak_db(b""))


class WatchTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = DB(f"{self.tmp.name}/t.db")
        self.w = camwatch.Watcher(self.db)
        self.sent = []

        async def notify(kind, message, alert=False):
            self.sent.append((kind, message, alert))
        self.w.notify = notify
        self.c = {**camera.DEFAULTS, "cry": "1", "cry_push": "1"}

    def tearDown(self):
        self.tmp.cleanup()

    async def listen(self, score, now):
        with mock.patch.object(cry, "score", return_value=score):
            await camcry.check(self.w, self.c, PCM, now)
        await asyncio.gather(*self.w._jobs.values())   # the notification goes out beside the listening

    async def test_a_dot_for_every_minute_of_crying_and_a_notification_only_after_two_listens(self):
        await self.listen(0.2, 1000)
        await self.listen(0.8, 1020)                                   # one listen above the limit: a dot, no notification yet
        self.assertEqual([e["kind"] for e in camevents.between(self.db, 0, 9999)], ["cry"])
        self.assertEqual(self.sent, [])
        await self.listen(0.9, 1040)                                   # two in a row: notification; the dot waits for its minute
        self.assertEqual(self.sent, [("cry", "Crying heard on the camera. Take a look.", True)])
        await self.listen(0.9, 1060)
        await self.listen(0.9, 1100)                                   # still crying: no second notification within ten minutes
        self.assertEqual(len(self.sent), 1)
        await self.listen(0.9, 1680)
        await self.listen(0.9, 1700)                                   # ten minutes later, and two in a row again
        self.assertEqual(len(self.sent), 2)

    async def test_a_quiet_listen_breaks_the_run_and_the_switch_stops_notifications(self):
        await self.listen(0.8, 1000)
        await self.listen(0.1, 1020)
        await self.listen(0.8, 1040)
        self.assertEqual(self.sent, [])
        self.c["cry_push"] = "0"
        await self.listen(0.8, 1060)
        self.assertEqual(self.sent, [])

    async def test_a_model_that_cannot_run_notes_nothing_and_an_error_is_shown_not_raised(self):
        await self.listen(None, 1000)
        self.assertEqual(camevents.between(self.db, 0, 9999), [])
        with mock.patch.object(cry, "score", side_effect=RuntimeError("x")):
            await camcry.check(self.w, self.c, PCM, 1020)
        self.assertIn("Crying detection failed", self.w.trouble["cry"])
        self.assertEqual(self.w.error, "")                             # it is not a problem with the picture, so it must not hide the picture
        await self.listen(0.1, 1040)
        self.assertEqual(self.w.trouble, {})                           # and it clears once it works again

    async def test_two_listens_far_apart_are_not_in_a_row(self):
        await self.listen(0.8, 1000)
        await self.listen(0.8, 1000 + 3 * 3600)                        # the camera was paused in between
        self.assertEqual(self.sent, [])
        await self.listen(0.8, 1000 + 3 * 3600 + 20)
        self.assertEqual(len(self.sent), 1)

    async def test_a_slow_push_service_does_not_hold_up_the_listening(self):
        async def slow(kind, message, alert=False):
            await asyncio.sleep(30)
        self.w.notify = slow
        with mock.patch.object(cry, "score", return_value=0.9):
            await asyncio.wait_for(camcry.check(self.w, self.c, PCM, 1000), 2)
            await asyncio.wait_for(camcry.check(self.w, self.c, PCM, 1020), 2)
        self.w.stop_jobs()

    def test_the_limit_is_kept_between_10_and_95(self):
        self.assertEqual([camcry.threshold({"cry_thr": v}) for v in ("50", "5", "99", "", "x", "70", [1], None)], [50, 10, 95, 30, 30, 70, 30, 30])

    async def test_listening_with_crying_on_uses_one_recording_for_loudness_and_crying(self):
        async def listen(c, seconds=3):
            return PCM
        with mock.patch.object(camera, "listen", listen), mock.patch.object(cry, "score", return_value=0.0) as score:
            await self.w._sound(self.c, 1000, False)
            score.assert_not_called()                                  # crying detection is off
            await self.w._sound(self.c, 1020, True)
        self.assertEqual(self.w.cry_last[1], 0.0)


class RouteTests(unittest.IsolatedAsyncioTestCase):
    async def test_settings_and_the_test_listen(self):
        from aiohttp.test_utils import TestClient, TestServer
        from nightowl import collector as col
        from nightowl.config import Config
        from nightowl.web import make_app
        from zoneinfo import ZoneInfo
        with tempfile.TemporaryDirectory() as d:
            db = DB(f"{d}/t.db")
            client = TestClient(TestServer(make_app(Config("me@example.com", "pw", "world", 60, d, ZoneInfo("UTC"), 8080, "u", "p"), db, col.Status(), 1.0)))
            await client.start_server()
            h = {"X-NightOwl": "1"}
            await client.post("/api/login", json={"username": "u", "password": "p"}, headers=h)
            r = await client.post("/api/camera/settings", json={"cry": True, "cry_push": True, "cry_thr": 3}, headers=h)
            self.assertEqual(r.status, 200)
            st = await (await client.get("/api/camera")).json()
            self.assertEqual((st["cry"], st["cry_push"], st["cry_thr"]), (True, True, 10))
            camera.save(db, on="1", rtsp="/ch0", host="127.0.0.1:1", user="a", **{"pass": "b"})
            loudest = b"\x00\x80" * 48000                              # every sample at the very limit: 0 dB

            async def press(sound, score):
                with mock.patch.object(camera, "listen", mock.AsyncMock(**sound)), mock.patch.object(camera, "FFMPEG", "ffmpeg"), mock.patch.object(cry, "available", return_value=True), mock.patch.object(cry, "score", return_value=score):
                    r = await client.post("/api/camera/crytest", json={}, headers=h)
                    return r.status, (await r.json() if r.status == 200 else await r.text())
            heard = (await press({"return_value": PCM}, 0.42))[1]
            self.assertEqual((heard["score"], heard["loud"] < heard["need"]), (42, True))              # silence is below what crying needs, so the page can say so
            self.assertEqual((await press({"return_value": loudest}, 0.9))[1]["loud"], 0)              # it used to say -99 for the loudest sound there is
            self.assertEqual((await press({"side_effect": asyncio.TimeoutError}, 0.1)), (502, "The camera did not answer."))
            self.assertEqual((await press({"return_value": b""}, 0.1)), (502, "The camera sent no sound."))
            self.assertIn("could not be loaded", (await press({"return_value": PCM}, None))[1])        # not "the camera sent no sound"
            await client.post("/api/camera/settings", json={"paused": True}, headers=h)
            self.assertEqual((await press({"return_value": PCM}, 0.4))[0], 400)                        # paused means nothing is fetched
            self.assertEqual((await client.post("/api/camera/settings", json={"cry_thr": "abc"}, headers=h)).status, 200)
            await client.close()


if __name__ == "__main__":
    unittest.main()
