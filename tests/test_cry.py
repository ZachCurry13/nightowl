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
        self.assertEqual(cry.patches(PCM).shape[1:], (96, 64))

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
        await self.listen(0.9, 1700)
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
        self.assertIn("Crying detection failed", self.w.error)

    def test_the_limit_is_kept_between_10_and_95(self):
        self.assertEqual([camcry.threshold({"cry_thr": v}) for v in ("50", "5", "99", "", "x", "70")], [50, 10, 95, 50, 50, 70])

    async def test_listening_with_crying_on_uses_one_recording_for_loudness_and_crying(self):
        async def listen(c, seconds=3):
            return PCM
        with mock.patch.object(camera, "listen", listen), mock.patch.object(cry, "score", return_value=0.0), mock.patch.object(camera, "loudest", side_effect=AssertionError("second recording")):
            await self.w._sound(self.c, 1000, True)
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
            camera.save(db, rtsp="/ch0", host="127.0.0.1:1", user="a", **{"pass": "b"})

            async def listen(c, seconds=3):
                return PCM
            with mock.patch.object(camera, "listen", listen), mock.patch.object(camera, "FFMPEG", "ffmpeg"), mock.patch.object(cry, "available", return_value=True), mock.patch.object(cry, "score", return_value=0.42):
                r = await client.post("/api/camera/crytest", json={}, headers=h)
                self.assertEqual((await r.json())["score"], 42)
            with mock.patch.object(camera, "listen", side_effect=asyncio.TimeoutError), mock.patch.object(camera, "FFMPEG", "ffmpeg"), mock.patch.object(cry, "available", return_value=True):
                self.assertEqual((await client.post("/api/camera/crytest", json={}, headers=h)).status, 502)
            await client.close()


if __name__ == "__main__":
    unittest.main()
