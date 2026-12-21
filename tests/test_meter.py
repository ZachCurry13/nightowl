import array
import asyncio
import os
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from nightowl import camaudio, camera, camevents, camwatch  # noqa: E402
from nightowl.db import DB  # noqa: E402

SECOND = array.array("h", [1000, -1000] * 8000).tobytes()           # one second, quiet
LOUD = array.array("h", [30000, -30000] * 8000).tobytes()           # one second, very loud


class FakeProc:
    def __init__(self, chunks):
        self.chunks, self.returncode, self.killed = list(chunks), None, False
        self.stdout = self

    async def readexactly(self, n):
        if not self.chunks:
            raise asyncio.IncompleteReadError(b"", n)
        return self.chunks.pop(0)

    def kill(self):
        self.killed, self.returncode = True, -9

    async def wait(self):
        return self.returncode


class LevelTests(unittest.TestCase):
    def test_levels_of_silence_quiet_and_loud_sound(self):
        self.assertLess(camaudio.level_db(b""), -90)
        self.assertLess(camaudio.level_db(bytes(32000)), -90)
        quiet, loud = camaudio.level_db(SECOND), camaudio.level_db(LOUD)
        self.assertTrue(-35 < quiet < -29, quiet)
        self.assertTrue(-1.5 < loud < 0, loud)


class MeterTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = DB(f"{self.tmp.name}/t.db")
        self.w = camwatch.Watcher(self.db)
        self.c = {**camera.DEFAULTS, "host": "h", "user": "u", "pass": "p", "rtsp": "/ch0", "meter": "1"}

    def tearDown(self):
        self.tmp.cleanup()

    async def run_with(self, chunks):
        proc = FakeProc(chunks)
        make = mock.AsyncMock(return_value=proc)
        with mock.patch.object(camaudio.asyncio, "create_subprocess_exec", make), mock.patch.object(camera, "FFMPEG", "ffmpeg"):
            self.w.meter.until = time.time() + 60
            await self.w.meter._run(self.c)
        return proc, make

    async def test_a_connection_ends_when_the_camera_stops_and_waits_before_trying_again(self):
        proc, make = await self.run_with([SECOND, LOUD])
        self.assertTrue(make.await_args.args.count("16000") == 1 and "-i" in make.await_args.args)
        self.assertEqual(self.w.meter.error, "The camera's sound stopped.")
        self.assertGreater(self.w.meter.retry_at, time.time() + 5)
        self.assertIsNone(self.w.meter.db)
        self.assertEqual([e["kind"] for e in camevents.between(self.db, 0, time.time() + 9)], ["sound"])   # the loud second made one note
        with mock.patch.object(camaudio.asyncio, "create_task") as task:
            self.w.meter.ping(self.c)                                  # asked again right away: no new connection yet
            task.assert_not_called()

    async def test_the_connection_is_closed_when_nobody_asks_any_more(self):
        proc = FakeProc([SECOND] * 5)
        with mock.patch.object(camaudio.asyncio, "create_subprocess_exec", mock.AsyncMock(return_value=proc)), mock.patch.object(camera, "FFMPEG", "ffmpeg"):
            self.w.meter.until = time.time() - 1
            await self.w.meter._run(self.c)
        self.assertTrue(proc.killed)
        self.assertEqual((self.w.meter.error, self.w.meter.retry_at), ("", 0.0))   # that is not a failure

    async def test_an_odd_failure_is_not_repeated_every_second(self):
        with mock.patch.object(camaudio.camera, "sound_stream", mock.AsyncMock(side_effect=ValueError("odd"))):
            await self.w.meter._run(self.c)                            # ends quietly instead of dying with an unread error
        self.assertGreater(self.w.meter.retry_at, time.time() + 5)

    async def test_every_third_second_is_scored_for_crying_when_it_is_on(self):
        self.db.set_meta("cam_cry", "1")
        seen = []

        async def check(w, c, pcm, now):
            seen.append(len(pcm))
        with mock.patch.object(camaudio.cry, "available", return_value=True), mock.patch.object(camaudio.camcry, "check", check):
            await self.run_with([SECOND] * 7)
        self.assertEqual(seen, [96000, 96000])                        # after seconds 3 and 6, three seconds each


class RouteTests(unittest.IsolatedAsyncioTestCase):
    async def test_level_route_is_off_until_switched_on_and_then_reports_the_level(self):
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
            camera.save(db, on="1", host="127.0.0.1:1", rtsp="/ch0", user="a", **{"pass": "b"})
            self.assertEqual(await (await client.get("/api/camera/level")).json(), {"on": False})   # switched off by default
            await client.post("/api/camera/settings", json={"meter": True}, headers=h)
            self.assertTrue((await (await client.get("/api/camera")).json())["meter"])
            with mock.patch.object(camera, "FFMPEG", "ffmpeg"), mock.patch.object(camaudio.Meter, "ping") as ping:
                got = await (await client.get("/api/camera/level")).json()
            ping.assert_called_once()
            self.assertEqual((got["on"], got["db"], got["cry_on"], got["threshold"]), (True, None, False, 50))
            await client.close()


if __name__ == "__main__":
    unittest.main()
