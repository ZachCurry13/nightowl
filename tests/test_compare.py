"""Compare to typical ranges, and the local-only AI explanation. Fakes only; no real network."""
import datetime as dt
import os
import sys
import unittest
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from aiohttp import web  # noqa: E402
from aiohttp.test_utils import TestClient, TestServer  # noqa: E402

from nightowl import collector as col  # noqa: E402
from nightowl import norms, recap, stats  # noqa: E402
from nightowl.config import Config  # noqa: E402
from nightowl.db import DB  # noqa: E402
from nightowl.web import make_app  # noqa: E402
from tests.helpers import WRITE, sign_in  # noqa: E402

UTC = ZoneInfo("UTC")
DAY = dt.date(2026, 11, 20)


class NormsTests(unittest.TestCase):
    def test_age_and_birthdate_checks(self):
        today = dt.date(2026, 12, 14)
        self.assertEqual(norms.age_months(dt.date(2026, 6, 14), today), 6.0)
        for bad in ("2027-01-01", "2010-01-01", "nope"):
            with self.assertRaises(ValueError):
                norms.parse_birthdate(bad, today)

    def test_compare_status_and_age_band(self):
        s = {"asleep_min": 300, "avg_hr_asleep": 120.0, "avg_ox_asleep": 97.0}
        hr = norms.compare(s, 5)["items"][0]
        self.assertEqual((hr["low"], hr["high"], hr["status"]), (75, 160, "inside"))
        self.assertEqual(norms.compare({**s, "avg_hr_asleep": 170.0}, 2)["items"][0]["status"], "above")
        self.assertEqual(norms.compare({**s, "avg_ox_asleep": 90.0}, 5)["items"][1]["status"], "below")
        self.assertFalse(norms.compare({**s, "asleep_min": 10}, 5)["enough"])

    def test_ai_address_must_be_local(self):
        for ok in ("http://127.0.0.1:11434", "http://192.168.1.5:11434", "http://ollama:11434", "http://box.local:11434"):
            self.assertTrue(recap.is_local(ok), ok)
        for bad in ("http://8.8.8.8", "https://api.example.com", "ftp://127.0.0.1", "http://", "nonsense"):
            self.assertFalse(recap.is_local(bad), bad)


class CompareRouteTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.db = DB(":memory:")
        start = stats.night_window(DAY, UTC)[0] + 9 * 3600
        self.db.insert_many([{"ts": start + i * 30, "hr": 120.0, "ox": 97.0, "sleep": 8, "movement": 1, "bp": 4} for i in range(600)])
        self.seen = []

        async def generate(request):
            self.seen.append(await request.json())
            return web.json_response({"response": "He slept well."})

        fake = web.Application()
        fake.add_routes([web.post("/api/generate", generate)])
        self.ai = TestServer(fake)
        await self.ai.start_server()
        cfg = Config("me@example.com", "pw", "world", 60, "/x", UTC, 8080, "u", "p",
                     ollama_url=f"http://127.0.0.1:{self.ai.port}", ollama_model="tiny")
        self.client = TestClient(TestServer(make_app(cfg, self.db, col.Status(), 1.0)))
        await self.client.start_server()
        await sign_in(self.client)

    async def asyncTearDown(self):
        await self.client.close()
        await self.ai.close()
        self.db.close()

    async def get(self):
        return await (await self.client.get(f"/api/compare?date={DAY}")).json()

    async def test_off_by_default_then_on_with_birthdate(self):
        self.assertEqual(await self.get(), {"on": False, "result": None})
        bad = await self.client.post("/api/compare/settings", json={"birthdate": "2099-01-01"}, headers=WRITE)
        self.assertEqual(bad.status, 400)
        self.assertEqual((await self.client.post("/api/compare/settings", json={"on": True})).status, 403)   # needs the header
        s = await (await self.client.post("/api/compare/settings", json={"on": True, "birthdate": "2026-06-01"}, headers=WRITE)).json()
        self.assertTrue(s["on"] and s["ai_available"] and not s["ai"])
        out = (await self.get())["result"]
        self.assertTrue(out["enough"])
        self.assertEqual(out["items"][0]["status"], "inside")

    async def test_status_shows_version(self):
        from nightowl import __version__
        self.assertEqual((await (await self.client.get("/api/status")).json())["version"], __version__)

    async def test_needs_login(self):
        anon = TestClient(self.client.server)
        self.assertEqual((await anon.get("/api/compare")).status, 401)
        self.assertEqual((await anon.get("/api/compare/settings")).status, 401)

    async def test_ai_is_off_until_switched_on_and_gets_only_numbers(self):
        await self.client.post("/api/compare/settings", json={"on": True, "birthdate": "2026-06-01"}, headers=WRITE)
        r = await self.client.post(f"/api/compare/explain?date={DAY}", json={}, headers=WRITE)
        self.assertEqual(r.status, 400)
        self.assertEqual(self.seen, [])
        await self.client.post("/api/compare/settings", json={"ai": True}, headers=WRITE)
        r = await self.client.post(f"/api/compare/explain?date={DAY}", json={}, headers=WRITE)
        self.assertEqual((r.status, (await r.json())["text"]), (200, "He slept well."))
        sent = self.seen[0]["prompt"]
        self.assertNotIn("2026-06-01", sent)
        self.assertNotIn("me@example.com", sent)
        self.assertIn("120", sent)

