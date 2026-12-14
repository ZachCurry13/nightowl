"""Poll loop, token file and web server, all with fakes."""
import asyncio
import os
import stat
import sys
import tempfile
import unittest
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from aiohttp.test_utils import TestClient, TestServer  # noqa: E402

from nightowl import collector as col  # noqa: E402
from nightowl.config import Config  # noqa: E402
from nightowl.db import DB  # noqa: E402
from nightowl.owlet import TokenFileError, TokenStore  # noqa: E402
from nightowl.web import make_app
from tests.helpers import sign_in  # noqa: E402
from owletapi.exceptions import (  # noqa: E402
    OwletAuthenticationError, OwletConnectionError, OwletCredentialsError, OwletRateLimitError,
)

NOW = 10_000.0


class FakeReader:
    def __init__(self, *results):
        self.results, self.forgot = list(results), 0

    async def read(self):
        r = self.results.pop(0)
        if isinstance(r, BaseException):
            raise r
        return r

    async def forget_login(self):
        self.forgot += 1


def row(age=5, **kw):
    return {"ts": int(NOW - age), "hr": 120.0, "sleep": 8, "alerts": "", **kw}


class CollectorTests(unittest.IsolatedAsyncioTestCase):
    def make(self, *results):
        self.db, self.reader, self.st = DB(":memory:"), FakeReader(*results), col.Status()
        self.addCleanup(self.db.close)
        return col.Collector(60, self.reader, self.db, self.st, now=lambda: NOW)

    async def test_fresh_reading_is_stored_once(self):
        c = self.make(row(), row())
        await c.step()
        await c.step()  # same cloud time again
        self.assertEqual(self.st.state, "ok")
        self.assertEqual(len(self.db.between(0, 99999)), 1)

    async def test_old_or_untimed_reading_is_not_stored(self):
        c = self.make(row(age=500), {**row(), "ts": None})
        await c.step()
        self.assertEqual(self.st.state, "stale")
        await c.step()
        self.assertEqual(self.db.latest(), None)

    async def test_property_shapes_are_kept_and_a_broken_probe_never_stops_polling(self):
        c = self.make(row(), row())
        self.reader.property_probe = lambda: [{"name": "SLEEP_SUMMARY", "type": "string", "chars": 40, "keys": ["start", "end"], "updated": ""}]
        await c.step()
        self.assertIn("SLEEP_SUMMARY", self.db.get_meta("property_probe"))
        def boom():
            raise RuntimeError("x")
        self.reader.property_probe = boom
        await c.step()
        self.assertEqual(self.st.state, "ok")

    async def test_rate_limit_honors_retry_after(self):
        c = self.make(OwletRateLimitError("x", retry_after=900))
        self.assertGreaterEqual(await c.step(), 900)

    async def test_rejected_login_waits_an_hour(self):
        c = self.make(OwletCredentialsError("bad"))
        self.assertEqual(await c.step(), col.LOGIN_WAIT)
        self.assertEqual(self.st.state, "login_rejected")

    async def test_expired_login_retries_once_then_waits(self):
        c = self.make(OwletAuthenticationError("expired"), OwletAuthenticationError("expired"))
        self.assertEqual(await c.step(), 60)
        self.assertEqual(self.reader.forgot, 1)
        self.assertEqual(await c.step(), col.LOGIN_WAIT)
        self.assertEqual(self.reader.forgot, 1)

    async def test_errors_back_off_and_recover(self):
        c = self.make(OwletConnectionError("x"), OwletConnectionError("x"), row())
        d1, d2 = await c.step(), await c.step()
        self.assertGreater(d2, d1)
        await c.step()
        self.assertEqual(self.st.failures, 0)

    def test_next_delay_bounds(self):
        self.assertAlmostEqual(col.next_delay(60, 0, rnd=lambda: 0.5), 60)
        self.assertLessEqual(col.next_delay(60, 20, rnd=lambda: 1.0), col.MAX_BACKOFF * 1.1)
        self.assertGreaterEqual(col.next_delay(60, 0, rnd=lambda: 0.0), 54)


class TokenStoreTests(unittest.TestCase):
    def test_save_load_private_and_damaged_file_refused(self):
        with tempfile.TemporaryDirectory() as d:
            s = TokenStore(os.path.join(d, "tokens.json"))
            self.assertEqual(s.load(), {})
            s.save({"refresh": "r"})
            self.assertEqual(s.load(), {"refresh": "r"})
            self.assertEqual(stat.S_IMODE(os.stat(s.path).st_mode), 0o600)
            with open(s.path, "w") as f:
                f.write("{broken")
            with self.assertRaises(TokenFileError):
                s.load()
            self.assertIn("{broken", open(s.path).read())  # not overwritten


def cfg(web_user="u", web_pw="p"):
    return Config("", "", "world", 60, "/nowhere", ZoneInfo("UTC"), 8080, web_user, web_pw)


class WebTests(unittest.IsolatedAsyncioTestCase):
    async def client(self, config=None, db=True, signed=True):
        self.db = DB(":memory:") if db else None
        if self.db:
            self.addCleanup(self.db.close)
        app = make_app(config or cfg(), self.db, col.Status(state="ok"))
        c = TestClient(TestServer(app))
        await c.start_server()
        self.addAsyncCleanup(c.close)
        if signed and (config or cfg()).web_ready:
            await sign_in(c)
        return c

    async def test_healthz_is_open_and_minimal(self):
        c = await self.client()
        r = await c.get("/healthz")
        self.assertEqual((r.status, await r.text()), (200, "ok"))

    async def test_login_required(self):
        c = await self.client(signed=False)
        r = await c.get("/api/status")
        self.assertEqual((r.status, (await r.json())["error"]), (401, "login required"))
        r = await c.get("/", allow_redirects=False)
        self.assertEqual((r.status, r.headers["Location"]), (302, "/login"))
        self.assertEqual((await c.get("/api/status", headers={"Authorization": "Basic dTpw"})).status, 401)  # old Basic login is gone
        c.session.cookie_jar.update_cookies({"nightowl": "forged"})
        self.assertEqual((await c.get("/api/status")).status, 401)

    async def test_locked_without_dashboard_password(self):
        c = await self.client(cfg("", ""))
        self.assertEqual((await c.get("/api/status")).status, 503)
        self.assertEqual((await c.get("/login")).status, 503)
        self.assertEqual((await c.get("/healthz")).status, 200)

    async def test_api_routes(self):
        c = await self.client()
        self.db.insert({"ts": 1_700_000_000, "hr": 110.0, "ox": 98.0, "sleep": 15})
        s = await (await c.get("/api/status")).json()
        self.assertEqual(s["latest"]["sleep_name"], "deep")
        t = await (await c.get("/api/trends?days=3")).json()
        self.assertEqual(len(t), 3)
        self.assertEqual((await c.get("/api/night?date=nope")).status, 400)
        n = await (await c.get("/api/night?date=2023-11-14")).json()
        self.assertEqual(n["summary"]["readings"], 1)

    async def test_page_theme_manifest_and_icons(self):
        c = await self.client()
        html = await (await c.get("/")).text()
        self.assertIn("/themes/v/", html)
        self.assertIn("/night.css", html)
        self.assertNotIn("{{", html)
        m = await (await c.get("/manifest.webmanifest")).json()
        self.assertEqual(m["display"], "standalone")
        self.assertEqual(m["theme_color"], "#0f1424")
        for url in ["/themes/night.css", "/static/app.js", "/static/charts.js", "/static/icon-192.png"]:
            self.assertEqual((await c.get(url)).status, 200, url)
        self.assertEqual((await c.get("/themes/../README.md")).status, 404)
        anon = await self.client(signed=False)
        for url, want in {"/themes/night.css": 200, "/themes/day.css": 200, "/static/login.js": 200, "/themes/redlight.css": 401,
                          "/static/app.js": 401, "/manifest.webmanifest": 401, "/static/index.html": 401}.items():
            self.assertEqual((await anon.get(url)).status, want, url)

    async def test_no_storage_is_503_not_crash(self):
        c = await self.client(db=False)
        self.assertEqual((await c.get("/api/status")).status, 503)


if __name__ == "__main__":
    unittest.main()
