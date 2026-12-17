"""Local AI setup: finding a server, fit labels, install with progress, test, check on nights. A fake server on loopback only."""
import asyncio
import datetime as dt
import json
import os
import sys
import unittest
from unittest import mock
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from aiohttp import web  # noqa: E402
from aiohttp.test_utils import TestClient, TestServer  # noqa: E402

from nightowl import ai_setup, ai_updates, recap, stats  # noqa: E402
from nightowl import collector as col  # noqa: E402
from nightowl.config import Config  # noqa: E402
from nightowl.db import DB  # noqa: E402
from nightowl.web import make_app  # noqa: E402
from tests.helpers import WRITE, sign_in  # noqa: E402

UTC = ZoneInfo("UTC")
DAY = stats.current_night(__import__("time").time(), UTC) - dt.timedelta(days=1)
GIB = 2**30


class PureTests(unittest.TestCase):
    def test_fit_needs_the_size_plus_spare_room(self):
        self.assertEqual(ai_setup.fit_of(4.7, 8), "fits")
        self.assertEqual(ai_setup.fit_of(4.7, 5.5), "tight")     # fits by file size alone, not with working room
        self.assertEqual(ai_setup.fit_of(4.7, 4), "too_big")
        self.assertEqual(ai_setup.fit_of(4.7, None), "unknown")

    def test_input_checks(self):
        self.assertEqual(ai_setup.clean_url("http://192.168.1.5:11434/"), "http://192.168.1.5:11434")
        for bad in ("http://8.8.8.8:11434", "http://x.example.com", "http://192.168.1.5/path", "file:///etc", "", None):
            with self.assertRaises(ValueError, msg=str(bad)):
                ai_setup.clean_url(bad)
        for bad in ("", "a b", "x;rm -rf", "-x", "a" * 90):
            with self.assertRaises(ValueError, msg=bad):
                ai_setup.clean_model(bad)
        self.assertEqual(ai_setup.clean_model("qwen2.5:7b"), "qwen2.5:7b")

    def test_answer_problems(self):
        result = {"age_months": 6.4, "items": [{"value": 119.0, "low": 75, "high": 160}]}
        good = "At 6.4 months his sleeping heart rate of 119 sat inside 75 to 160. A doctor is the right person for worries."
        self.assertEqual(recap.problems(good, result), [])
        bad = recap.problems("His heart rate of 142 is fine.", result)
        self.assertTrue(any("142" in p for p in bad) and any("doctor" in p for p in bad))
        self.assertIn("empty answer", recap.problems("", result))


class FakeOllama:
    def __init__(self):
        self.loaded = []
        app = web.Application()
        app.add_routes([web.get("/api/tags", self.tags), web.get("/api/ps", self.ps), web.post("/api/generate", self.generate), web.post("/api/pull", self.pull), web.post("/api/copy", self.copy)])
        self.copies = []
        self.server = TestServer(app)

    async def tags(self, request):
        return web.json_response({"models": [{"name": "llama3.2:latest", "size": 2 * GIB, "digest": "sha256:old"}]})

    async def copy(self, request):
        self.copies.append(await request.json())
        return web.Response(status=200)

    async def ps(self, request):
        return web.json_response({"models": self.loaded})

    async def generate(self, request):
        body = await request.json()
        self.loaded = [{"name": body["model"], "size": 2 * GIB, "size_vram": 8 * GIB}]
        text = "ready" if "ready" in body["prompt"] else "At 6.4 months his heart rate was 119, inside 75 to 160. A doctor is the right person for worries."
        return web.json_response({"response": text})

    async def pull(self, request):
        resp = web.StreamResponse()
        await resp.prepare(request)
        for done in (10, 100):
            await resp.write((json.dumps({"status": "pulling", "total": 100, "completed": done}) + "\n").encode())
        await resp.write(b'{"status": "success"}\n')
        return resp

    @property
    def url(self):
        return f"http://127.0.0.1:{self.server.port}"


class SetupRouteTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.fake = FakeOllama()
        await self.fake.server.start_server()
        self.db = DB(":memory:")
        start = stats.night_window(DAY, UTC)[0] + 9 * 3600
        self.db.insert_many([{"ts": start + i * 30, "hr": 119.0, "ox": 97.0, "sleep": 8, "movement": 1, "bp": 4} for i in range(600)])
        self.db.set_meta("compare_on", "1")
        self.db.set_meta("compare_birthdate", str(DAY - dt.timedelta(days=195)))   # always 6.4 months, as the fake answer says
        cfg = Config("me@example.com", "pw", "world", 60, "/x", UTC, 8080, "u", "p")
        self.client = TestClient(TestServer(make_app(cfg, self.db, col.Status(), 1.0)))
        await self.client.start_server()
        await sign_in(self.client)
        self.patches = [mock.patch.object(ai_setup, "NAMES", ()), mock.patch.object(ai_setup, "gateway", lambda: None)]   # no DNS, no real network
        for p in self.patches:
            p.start()

    async def asyncTearDown(self):
        for p in self.patches:
            p.stop()
        await self.client.close()
        await self.fake.server.close()
        self.db.close()

    async def post(self, path, **body):
        return await self.client.post(path, json=body, headers=WRITE)

    async def test_find_choose_test_and_state(self):
        found = (await (await self.post("/api/ai/find", url=self.fake.url)).json())["found"]
        self.assertEqual(found[0]["url"], self.fake.url)
        self.assertEqual(found[0]["models"][0]["name"], "llama3.2:latest")
        self.assertEqual((await self.post("/api/ai/choose", url="http://8.8.8.8", model="x")).status, 400)
        self.assertEqual((await self.post("/api/ai/choose", url=self.fake.url, model="llama3.2")).status, 200)
        t = await (await self.post("/api/ai/test")).json()
        self.assertTrue(t["ok"] and t["gpu_gb"] == 8.0)
        s = await (await self.client.get("/api/ai/state")).json()
        self.assertEqual((s["model"], s["reachable"], s["gpu_gb"]), ("llama3.2", True, 8.0))
        fits = {c["name"]: c["fit"] for c in s["catalog"]}
        self.assertEqual((fits["qwen2.5:3b"], fits["llama3.1:8b"]), ("fits", "too_big" if 4.9 + 1.5 > 8 else "fits"))
        self.assertTrue(next(c for c in s["catalog"] if c["name"] == "llama3.2")["installed"])

    async def test_install_needs_confirm_and_reports_progress(self):
        await self.post("/api/ai/choose", url=self.fake.url, model="llama3.2")
        self.assertEqual((await self.post("/api/ai/install", model="qwen2.5:3b")).status, 400)         # no confirm
        self.assertEqual((await self.post("/api/ai/install", model="bad name", confirm=True)).status, 400)
        self.assertEqual((await self.post("/api/ai/install", model="qwen2.5:3b", confirm=True)).status, 200)
        for _ in range(50):
            pull = (await (await self.client.get("/api/ai/state")).json())["pull"]
            if pull["done"]:
                break
            await asyncio.sleep(0.05)
        self.assertEqual((pull["done"], pull["error"], pull["completed"]), (True, "", 100))

    async def test_check_on_real_nights_and_chosen_model_is_used_for_explain(self):
        await self.post("/api/ai/choose", url=self.fake.url, model="llama3.2")
        await self.post("/api/compare/settings", on=True, ai=True)
        out = (await (await self.post("/api/ai/check")).json())["nights"]
        self.assertEqual(out[0]["problems"], [])
        r = await self.post(f"/api/compare/explain?date={DAY}")
        self.assertEqual(r.status, 200)

    async def test_update_check_keeps_a_copy_and_can_go_back(self):
        await self.post("/api/ai/choose", url=self.fake.url, model="llama3.2")
        with mock.patch.object(ai_updates, "remote_digest", mock.AsyncMock(return_value="new")):
            self.assertEqual(await (await self.post("/api/ai/update-check")).json(), {"ok": True, "newer": True})
        with mock.patch.object(ai_updates, "remote_digest", mock.AsyncMock(return_value="old")):
            self.assertFalse((await (await self.post("/api/ai/update-check")).json())["newer"])
        self.assertEqual((await self.post("/api/ai/update")).status, 400)                    # needs confirm
        self.assertEqual((await self.post("/api/ai/rollback")).status, 400)                  # nothing kept yet
        self.assertEqual((await self.post("/api/ai/update", confirm=True)).status, 200)
        self.assertEqual(self.fake.copies, [{"source": "llama3.2", "destination": "llama3.2-nightowl-backup"}])
        self.assertEqual((await (await self.post("/api/ai/rollback")).json())["model"], "llama3.2-nightowl-backup")
        self.assertEqual((await (await self.client.get("/api/ai/state")).json())["model"], "llama3.2-nightowl-backup")

    async def test_needs_login(self):
        anon = TestClient(self.client.server)
        self.assertEqual((await anon.get("/api/ai/state")).status, 401)
        await anon.close()
