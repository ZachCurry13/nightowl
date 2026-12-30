"""Live video at home: the camera's own H.264 passed on, only over the home network, only when switched on, and never kept running for nobody. A pretend camera on this computer; needs ffmpeg."""
import asyncio
import os
import sys
import time
import unittest
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from aiohttp.test_utils import TestClient, TestServer  # noqa: E402

from nightowl import camera  # noqa: E402
from nightowl import collector as col  # noqa: E402
from nightowl.config import Config  # noqa: E402
from nightowl.db import DB  # noqa: E402
from nightowl.web import make_app  # noqa: E402
from nightowl.webcommon import CAM  # noqa: E402
from tests.fake_rtsp import FakeCamera, clip, tone  # noqa: E402
from tests.helpers import WRITE, sign_in  # noqa: E402

TUNNEL = {"CF-Connecting-IP": "203.0.113.9"}


@unittest.skipUnless(camera.FFMPEG, "ffmpeg is not installed here")
class LiveVideoTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        cls.video = clip()

    async def asyncSetUp(self):
        self.db = DB(":memory:")
        self.addCleanup(self.db.close)
        app = make_app(Config("", "", "world", 60, "/x", ZoneInfo("UTC"), 8080, "u", "p"), self.db, col.Status(state="ok"), 1.0)
        self.w, server = app[CAM], TestServer(app)
        await server.start_server()
        self.addAsyncCleanup(server.close)
        self.page, self.phone = TestClient(server), TestClient(server)
        self.addAsyncCleanup(self.page.close)
        self.addAsyncCleanup(self.phone.close)
        await sign_in(self.page)
        self.cam = FakeCamera(tone(0.05), self.video)
        await self.cam.__aenter__()
        self.addAsyncCleanup(self.cam.__aexit__)
        camera.save(self.db, on="1", live="1", host="127.0.0.1", rtsp="/live", rtsp_port=str(self.cam.port), rtsp_transport="tcp")

    async def nobody(self):
        for _ in range(50):
            if not self.w.viewers:
                return True
            await asyncio.sleep(0.1)
        return False

    async def test_the_cameras_own_video_arrives_in_small_pieces(self):
        began, got = time.monotonic(), b""
        async with self.page.get("/api/camera/live") as r:
            self.assertEqual((r.status, r.headers["Content-Type"]), (200, "video/mp4"))
            while got.count(b"moof") < 20:
                got += await asyncio.wait_for(r.content.readany(), 10)
            self.assertEqual(self.w.viewers, 1)
        self.assertLess(time.monotonic() - began, 8)
        self.assertEqual(got[4:8], b"ftyp")
        sps = next(u for u in self.video[0] if u[0] & 31 == 7)
        self.assertIn(b"avcC\x01" + sps[1:4], got)   # what the page reads to know the kind of video
        self.assertIn(sps, got)                      # the camera's own, not encoded again
        self.assertTrue(await self.nobody())         # the page is closed: the camera is let go
        self.assertEqual(self.cam.sent["audio"], 0)  # and its sound was never asked for

    async def test_only_when_switched_on_and_only_at_home(self):
        self.assertTrue((await (await self.page.get("/api/camera")).json())["live"])
        for headers in (TUNNEL, {"Host": "nightowl.example.com"}):
            self.assertFalse((await (await self.page.get("/api/camera", headers=headers)).json())["live"])
            self.assertEqual((await self.page.get("/api/camera/live", headers=headers)).status, 404)
        self.assertEqual((await self.phone.get("/api/camera/live")).status, 401)
        r = await self.page.post("/api/camera/settings", json={"live": False}, headers=WRITE)
        self.assertEqual(((await r.json())["live_on"], (await self.page.get("/api/camera/live")).status), (False, 404))
        self.assertEqual(camera.DEFAULTS["live"], "0")
        self.assertEqual(self.cam.asked, [])

    async def test_a_page_from_the_outside_address_may_read_the_stream_with_its_pass(self):
        outside = {"Host": "nightowl.example.com", "Origin": "https://nightowl.example.com", **TUNNEL, **WRITE}
        await self.page.post("/api/home", json={"url": "http://192.168.1.20:8099"}, headers=outside)
        token = (await (await self.page.post("/api/home/pass", json={}, headers=outside)).json())["token"]
        async with self.phone.get("/api/camera/live", headers={"Host": "192.168.1.20:8099", "Origin": outside["Origin"], "Authorization": f"Bearer {token}"}) as r:
            self.assertEqual((r.status, r.headers.get("Access-Control-Allow-Origin")), (200, outside["Origin"]))

    async def test_it_ends_with_the_sign_in(self):
        async with self.page.get("/api/camera/live") as r:
            await r.content.readany()
            await self.page.post("/api/session/signout-all", json={}, headers=WRITE)
            async with asyncio.timeout(10):
                while await r.content.readany():
                    pass
        self.assertTrue(await self.nobody())

    async def test_two_at_most_and_it_stops_when_the_camera_is_paused(self):
        self.w.viewers = 2
        self.assertEqual((await self.page.get("/api/camera/live")).status, 429)
        self.w.viewers = 0
        async with self.page.get("/api/camera/live") as r:
            await r.content.readany()
            await self.page.post("/api/camera/settings", json={"paused": True}, headers=WRITE)
            while await asyncio.wait_for(r.content.readany(), 10):
                pass
        self.assertTrue(await self.nobody())
        self.assertEqual((await self.page.get("/api/camera/live")).status, 404)


if __name__ == "__main__":
    unittest.main()
