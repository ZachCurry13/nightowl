"""Models that can read pictures: finding them on the AI server, switching the position check on only with one that is there, and comparing them on one picture. A pretend AI server on this computer."""
import os
import sys
import time
import unittest
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from aiohttp import web  # noqa: E402
from aiohttp.test_utils import TestClient, TestServer  # noqa: E402

from nightowl import camera, cammodels  # noqa: E402
from nightowl import collector as col  # noqa: E402
from nightowl.config import Config  # noqa: E402
from nightowl.db import DB  # noqa: E402
from nightowl.web import make_app  # noqa: E402
from nightowl.webcommon import CAM  # noqa: E402
from tests.helpers import WRITE, sign_in  # noqa: E402

GIB = 2**30


class FakeAI:
    """has: model name -> what /api/show says it can do (None: a server too old to say). says: model name -> its answer to every question."""

    def __init__(self, has, says=None):
        self.has, self.says, self.asked = has, says or {}, []
        app = web.Application(client_max_size=2**22)
        app.add_routes([web.get("/api/tags", self.tags), web.post("/api/show", self.show), web.post("/api/generate", self.generate)])
        self.server = TestServer(app)

    async def tags(self, _):
        return web.json_response({"models": [{"name": n, "size": 2 * GIB} for n in self.has]})

    async def show(self, request):
        can = self.has[(await request.json())["model"]]
        return web.json_response({"license": "x" * 300_000, **({} if can is None else {"capabilities": can})})

    async def generate(self, request):
        body = await request.json()
        self.asked.append((body["model"], body["images"][0]))
        if body["model"] not in {cammodels.plain(n) for n in self.has}:
            return web.json_response({"error": "model not found"}, status=404)
        return web.json_response({"response": self.says.get(body["model"], "yes")})


class ModelTests(unittest.IsolatedAsyncioTestCase):
    async def start(self, has, says=None):
        self.db = DB(":memory:")
        self.addCleanup(self.db.close)
        self.ai = FakeAI(has, says)
        await self.ai.server.start_server()
        self.addAsyncCleanup(self.ai.server.close)
        app = make_app(Config("", "", "world", 60, "/x", ZoneInfo("UTC"), 8080, "u", "p"), self.db, col.Status(state="ok"), 1.0)
        self.w, self.page = app[CAM], TestClient(TestServer(app))
        await self.page.start_server()
        self.addAsyncCleanup(self.page.close)
        await sign_in(self.page)
        self.db.set_meta("ai_url", f"http://127.0.0.1:{self.ai.server.port}")
        camera.save(self.db, on="1", host="127.0.0.1:1", snap="/image.jpg")
        self.w.jpeg, self.w.ts = b"\xff\xd8one", time.time()

    async def post(self, path, body):
        r = await self.page.post(path, json=body, headers=WRITE)
        return r.status, (await r.json() if r.status == 200 else await r.text())

    async def models(self):
        return await (await self.page.get("/api/camera/models")).json()

    async def test_the_list_says_what_is_there_and_leaves_out_models_that_only_read_text(self):
        await self.start({"gemma3:4b": ["completion", "vision"], "llama3.2:latest": ["completion"], "llava:7b": ["vision"], "moondream:latest": None})
        got = await self.models()
        self.assertEqual({m["name"]: m["installed"] for m in got["models"]}, {"moondream": True, "qwen3-vl:2b-instruct": False, "qwen3-vl:4b-instruct": False, "gemma3:4b": True, "llava:7b": True})
        self.assertEqual((got["server"], got["reachable"], got["model"], got["works"]), (True, True, "moondream", True))
        self.db.set_meta("ai_url", "http://127.0.0.1:1")
        got = await self.models()
        self.assertEqual((got["reachable"], got["works"], len(got["models"])), (False, False, 4))

    async def test_it_is_only_switched_on_with_a_model_that_is_there(self):
        await self.start({"llama3.2:latest": ["completion"]})
        status, text = await self.post("/api/camera/settings", {"ai": True})
        self.assertEqual((status, camera.get(self.db)["ai"]), (400, "0"))
        self.assertIn("Install a model", text)
        self.ai.has["gemma3:4b"] = ["vision"]
        status, got = await self.post("/api/camera/settings", {"ai": True})
        self.assertEqual((status, got["ai"], got["ai_model"]), (200, True, "gemma3:4b"))   # moondream was chosen, but this one is there
        self.ai.has["moondream:latest"] = ["vision"]
        self.assertEqual((await self.post("/api/camera/settings", {"ai": True}))[1]["ai_model"], "gemma3:4b")   # and it stays chosen
        self.db.set_meta("ai_url", "http://127.0.0.1:1")
        self.assertEqual((await self.post("/api/camera/settings", {"ai": True}))[0], 200)   # the AI server is only off for the moment
        self.db.set_meta("ai_url", "")
        self.assertIn("Choose an AI server", (await self.post("/api/camera/settings", {"ai": True}))[1])
        self.assertEqual((await self.post("/api/camera/settings", {"ai_model": "x; rm"}))[0], 400)

    async def test_every_model_is_asked_about_the_same_picture(self):
        await self.start({"moondream:latest": ["vision"], "gemma3:4b": ["vision"]}, {"moondream": "On its side", "gemma3:4b": "Yes, on the back"})
        self.assertEqual((await self.page.get("/api/camera/tested")).status, 404)
        status, got = await self.post("/api/camera/picturecheck", {"model": "moondream"})
        self.assertEqual((status, got["answers"]), (200, [["Baby in the crib", "unclear"], ["Position", "side"]]))
        self.w.jpeg = b"\xff\xd8two"   # the camera has moved on
        got = (await self.post("/api/camera/picturecheck", {"model": "gemma3:4b", "same": True}))[1]
        self.assertEqual((got["model"], got["answers"]), ("gemma3:4b", [["Baby in the crib", "yes"], ["Position", "back"]]))
        self.assertEqual(len({picture for _, picture in self.ai.asked}), 1)
        self.assertEqual(await (await self.page.get("/api/camera/tested")).read(), b"\xff\xd8one")
        status, text = await self.post("/api/camera/picturecheck", {"model": "gone", "same": True})
        self.assertEqual(status, 400)
        self.assertIn('the model "gone" is not installed', text)


if __name__ == "__main__":
    unittest.main()
