"""Result cache, compression, static revalidation, and the phone-copy wiring. Fakes only."""
import datetime as dt
import gzip
import json
import os
import re
import sys
import unittest
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from aiohttp.test_utils import TestClient, TestServer  # noqa: E402

from nightowl import cache as cache_mod  # noqa: E402
from nightowl import collector as col  # noqa: E402
from nightowl import stats  # noqa: E402
from nightowl.config import Config  # noqa: E402
from nightowl.db import DB  # noqa: E402
from nightowl.web import make_app  # noqa: E402
from tests.helpers import WRITE, sign_in  # noqa: E402
from tests.test_share import seed_night  # noqa: E402

UTC = ZoneInfo("UTC")
STATIC = os.path.join(os.path.dirname(__file__), "..", "src", "nightowl", "static")


class ResultCacheTests(unittest.TestCase):
    def setUp(self):
        self.db, self.cache, self.calls = DB(":memory:"), cache_mod.ResultCache(size=3), []
        self.addCleanup(self.db.close)

    def get(self, key="k", start=0, end=10**10, extra=""):
        def compute():
            self.calls.append(1)
            return {"n": len(self.calls)}
        return json.loads(self.cache.get_json(self.db, key, start, end, compute, extra))

    def test_hit_then_new_reading_in_span_recomputes(self):
        self.db.insert({"ts": 1000, "hr": 100.0})
        self.assertEqual((self.get(), self.get()), ({"n": 1}, {"n": 1}))
        self.assertEqual((self.cache.hits, self.cache.misses), (1, 1))
        self.db.insert({"ts": 2000, "hr": 101.0})
        self.assertEqual(self.get(), {"n": 2})

    def test_reading_outside_the_span_keeps_the_entry(self):
        self.db.insert({"ts": 1000, "hr": 100.0})
        self.get(start=0, end=5000)
        self.db.insert({"ts": 9000, "hr": 100.0})           # a newer reading elsewhere
        self.assertEqual(self.get(start=0, end=5000), {"n": 1})

    def test_imported_older_row_inside_span_recomputes(self):
        self.db.insert({"ts": 5000, "hr": 100.0})
        self.get()
        self.db.insert({"ts": 1000, "hr": 100.0, "src": "history"})   # same newest time, one more row
        self.assertEqual(self.get(), {"n": 2})

    def test_extra_value_and_size_cap(self):
        self.get(extra="a")
        self.assertEqual(self.get(extra="b"), {"n": 2})      # e.g. position labels changed
        for k in "wxyz":
            self.get(key=k)
        self.assertLessEqual(len(self.cache._d), 3)
        self.assertEqual(self.get(key="w"), {"n": 7})        # the oldest was dropped, so it is recomputed


class WebCacheTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.db = DB(":memory:")
        for d in (3, 4, 5):
            seed_night(self.db, dt.date(2026, 11, d))
        cfg = Config("", "", "world", 60, "/x", UTC, 8080, "u", "p")
        self.app = make_app(cfg, self.db, col.Status(), 1.0)
        self.client = TestClient(TestServer(self.app))
        await self.client.start_server()
        await sign_in(self.client)

    async def asyncTearDown(self):
        await self.client.close()
        self.db.close()

    async def test_endpoints_hit_the_cache_and_give_identical_answers(self):
        c = self.app[cache_mod.CACHE]
        for url in ("/api/night?date=2026-11-04", "/api/trends?days=5", "/api/review?month=2026-11"):
            first = await (await self.client.get(url)).text()
            hits = c.hits
            self.assertEqual(await (await self.client.get(url)).text(), first, url)
            self.assertEqual(c.hits, hits + 1, url)

    async def test_new_reading_for_that_night_shows_up(self):
        url = "/api/night?date=2026-11-04"
        before = (await (await self.client.get(url)).json())["summary"]["readings"]
        start = stats.night_window(dt.date(2026, 11, 4), UTC)[0]
        self.db.insert({"ts": start + 5, "hr": 111.0, "ox": 97.0, "sleep": 8})
        self.assertEqual((await (await self.client.get(url)).json())["summary"]["readings"], before + 1)

    async def test_label_change_shows_up_in_a_cached_night(self):
        url = "/api/night?date=2026-11-04"
        await self.client.get(url)
        await self.client.post("/api/position", json={"code": 4, "label": "back"}, headers=WRITE)
        self.assertEqual((await (await self.client.get(url)).json())["bp_labels"], {"4": "back"})

    async def test_compression_only_on_gets(self):
        r = await self.client.get("/api/trends?days=30", headers={"Accept-Encoding": "gzip"}, auto_decompress=False)
        self.assertEqual(r.headers.get("Content-Encoding"), "gzip")
        self.assertEqual(len(json.loads(gzip.decompress(await r.read()))), 30)
        r = await self.client.post("/api/shares", json={"kind": "review", "month": "2026-11", "days": 1},
                                   headers={**WRITE, "Accept-Encoding": "gzip"}, auto_decompress=False)
        self.assertNotIn("Content-Encoding", r.headers)     # a response holding a new share link is never compressed

    async def test_static_files_revalidate_and_answer_304(self):
        r = await self.client.get("/static/app.js")
        self.assertEqual(r.headers["Cache-Control"], "no-cache")
        tag = r.headers["ETag"]
        again = await self.client.get("/static/app.js", headers={"If-None-Match": tag})
        self.assertEqual(again.status, 304)
        self.assertEqual((await self.client.get("/api/trends?days=2")).headers["Cache-Control"], "no-store")


class PhoneCopyWiringTests(unittest.TestCase):
    """The browser code cannot run here, so check that the saved-copy key and its wipes are wired up."""

    def read(self, name):
        return open(os.path.join(STATIC, name), encoding="utf-8").read()

    def test_login_page_wipes_the_same_key_store_uses(self):
        key = re.search(r'KEY = "([^"]+)"', self.read("store.js")).group(1)
        self.assertIn(f'localStorage.removeItem("{key}")', self.read("login.js"))

    def test_signed_out_and_401_wipe_the_copy(self):
        self.assertRegex(self.read("nav.js"), r"signOut = async \(\) => \{ saved\.clear\(\)")
        self.assertRegex(self.read("api.js"), r"status === 401\) \{ saved\.clear\(\)")

    def test_copy_expires_and_is_never_shared(self):
        self.assertIn("MAX_AGE = 24 * 3600 * 1000", self.read("store.js"))
        for public in ("share.js", "slides.js", "charts.js", "readout.js", "format.js"):
            self.assertNotIn("store.js", self.read(public), public)


if __name__ == "__main__":
    unittest.main()
