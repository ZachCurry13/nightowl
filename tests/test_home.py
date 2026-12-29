"""At home, straight to the server: who may read what with a pass, what a page elsewhere learns, and which addresses are accepted. Loopback only; made-up addresses and names."""
import os
import sys
import time
import unittest
from unittest import mock
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from aiohttp.test_utils import TestClient, TestServer  # noqa: E402

from nightowl import collector as col  # noqa: E402
from nightowl import home  # noqa: E402
from nightowl.config import Config  # noqa: E402
from nightowl.db import DB  # noqa: E402
from nightowl.web import make_app  # noqa: E402
from tests.helpers import WRITE, sign_in  # noqa: E402

AWAY = {"Host": "nightowl.example.com", "Origin": "https://nightowl.example.com", "CF-Connecting-IP": "203.0.113.9", **WRITE}   # as it arrives through a tunnel
ADDRESS = "http://192.168.1.20:8099"
AT_HOME = {"Host": "192.168.1.20:8099", "Origin": "https://nightowl.example.com"}


class HomeTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.db = DB(":memory:")
        self.addCleanup(self.db.close)
        self.app = make_app(Config("", "", "world", 60, "/x", ZoneInfo("UTC"), 8080, "u", "p"), self.db, col.Status(state="ok"), 1.0)
        server = TestServer(self.app)
        await server.start_server()
        self.addAsyncCleanup(server.close)
        self.page, self.phone = TestClient(server), TestClient(server)   # the signed-in page at the outside address; the same phone asking at the home address, where no cookie goes along
        self.addAsyncCleanup(self.page.close)
        self.addAsyncCleanup(self.phone.close)
        await sign_in(self.page)
        r = await self.page.post("/api/home", json={"url": ADDRESS + "/"}, headers=AWAY)
        self.assertEqual((r.status, (await r.json())["url"]), (200, ADDRESS))

    async def ask(self):
        r = await self.page.post("/api/home/pass", json={}, headers=AWAY)
        self.assertEqual(r.status, 200)
        return await r.json()

    async def read(self, path, token, **headers):
        return await self.phone.get(path, headers={**AT_HOME, "Authorization": f"Bearer {token}", **headers})

    async def test_a_page_recognizes_the_server_and_reads_with_its_pass(self):
        p = await self.ask()
        self.assertEqual(p["url"], ADDRESS)
        r = await self.phone.get(f"/api/home/hello?n={p['nonce']}", headers=AT_HOME)
        self.assertEqual(((await r.json())["proof"], r.headers["Access-Control-Allow-Origin"]), (p["proof"], AT_HOME["Origin"]))
        r = await self.phone.options("/api/status", headers={**AT_HOME, "Access-Control-Request-Method": "GET", "Access-Control-Request-Headers": "authorization"})
        self.assertEqual((r.status, r.headers["Access-Control-Allow-Origin"], r.headers["Access-Control-Allow-Headers"]), (204, AT_HOME["Origin"], "Authorization"))
        r = await self.read("/api/status", p["token"])
        self.assertEqual((r.status, r.headers["Access-Control-Allow-Origin"], r.headers["Vary"].split(", ")[-1]), (200, AT_HOME["Origin"], "Origin"))
        self.assertEqual({(await self.read(path, p["token"])).status for path in ("/api/night", "/api/marks", "/api/notices", "/api/skin", "/api/camera", "/api/camera/level")}, {200})
        self.assertNotIn("Access-Control-Allow-Credentials", r.headers)

    async def test_a_pass_is_for_reading_these_things_only(self):
        token = (await self.ask())["token"]
        for path in ("/api/people", "/api/me", "/api/logs", "/api/keys", "/api/home", "/api/backup", "/api/device", "/"):
            r = await self.phone.get(path, headers={**AT_HOME, "Authorization": f"Bearer {token}"}, allow_redirects=False)
            self.assertIn(r.status, (302, 401, 404), path)
            self.assertNotIn("Access-Control-Allow-Origin", r.headers)
        for path in ("/api/marks", "/api/camera/settings", "/api/home/pass"):   # a change is refused as from any other site
            r = await self.phone.post(path, json={}, headers={**AT_HOME, **WRITE, "Authorization": f"Bearer {token}"})
            self.assertEqual(r.status, 403, path)

    async def test_nothing_of_this_works_through_the_tunnel(self):
        p = await self.ask()
        outside = [{"Host": "nightowl.example.com"}, {"CF-Connecting-IP": "203.0.113.9"}, {"X-Forwarded-For": "203.0.113.9"}, {"Forwarded": "for=203.0.113.9"}]
        for h in outside:
            self.assertEqual((await self.read("/api/status", p["token"], **h)).status, 401, h)
            r = await self.phone.get(f"/api/home/hello?n={p['nonce']}", headers={**AT_HOME, **h})   # otherwise someone could fetch the right answer here and pretend to be this server
            self.assertEqual(r.status, 404, h)
            self.assertNotIn("Access-Control-Allow-Origin", r.headers)

    async def test_other_pages_get_no_answer_they_can_read(self):
        p = await self.ask()
        for origin in ("https://evil.example", "null", "http://nightowl.example.com"):
            r = await self.read("/api/status", p["token"], Origin=origin)
            self.assertNotIn("Access-Control-Allow-Origin", r.headers)
            r = await self.phone.options("/api/status", headers={**AT_HOME, "Origin": origin})
            self.assertEqual(r.status, 403)

    async def test_the_pass_ends_with_the_sign_in_and_with_time(self):
        p = await self.ask()
        with mock.patch.object(home.time, "time", lambda: p["ends"] - 1):
            self.assertEqual((await self.read("/api/status", p["token"])).status, 200)
        with mock.patch.object(home.time, "time", lambda: p["ends"] + 1):
            self.assertEqual((await self.read("/api/status", p["token"])).status, 401)
        await self.page.post("/api/logout", json={}, headers=AWAY)
        r = await self.read("/api/status", p["token"])
        self.assertEqual((r.status, r.headers["Access-Control-Allow-Origin"]), (401, AT_HOME["Origin"]))   # readable, so the page knows to ask for another

    async def test_a_made_up_or_changed_pass_is_refused(self):
        sign_in_key, ends, mac = (await self.ask())["token"].split(".")
        later = str(int(ends) + 9999)
        for token in ("", ".", "..", "a.b.c", f"{sign_in_key}.{later}.{mac}", f"{'0' * 64}.{ends}.{mac}", f"{sign_in_key}.{ends}.", f"{sign_in_key}.{ends}.{'0' * 64}", "\u00e9.1.\u00e9"):
            self.assertEqual((await self.read("/api/status", token)).status, 401, token)
        self.assertEqual((await self.phone.post("/api/home/pass", json={}, headers=AWAY)).status, 401)   # only a signed-in page gets one

    async def test_only_the_main_page_names_the_home_address(self):
        for path, client, names in (("/", self.page, True), ("/login", self.phone, False), ("/join", self.phone, False), ("/api/status", self.page, False)):
            r = await client.get(path, headers={"Host": "nightowl.example.com"})
            self.assertEqual(ADDRESS in r.headers["Content-Security-Policy"], names, path)
        self.assertIn(f"connect-src 'self' {ADDRESS};", (await self.page.get("/")).headers["Content-Security-Policy"])

    async def test_the_home_address_is_noticed_when_the_page_is_opened_there(self):
        self.db.set_meta("home_url", "")
        for host in ("nightowl.example.com", "localhost:8099", "127.0.0.1:8099"):
            await self.page.get("/", headers={"Host": host})
        self.assertEqual((await (await self.page.get("/api/home", headers=AWAY)).json()), {"url": "", "seen": "", "here": False})
        r = await self.page.get("/", headers={"Host": "192.168.1.20:8099"})
        self.assertIn(ADDRESS, r.headers["Content-Security-Policy"])
        self.assertEqual((await (await self.page.get("/api/home", headers={"Host": "192.168.1.20:8099"})).json()), {"url": "", "seen": ADDRESS, "here": True})
        self.assertEqual((await self.ask())["url"], "")   # noticed is not switched on

    def test_which_addresses_are_accepted(self):
        for text, want in (("192.168.1.20:8099", ADDRESS), (" HTTP://192.168.1.20:8099/night?x=1 ", ADDRESS), ("https://nas.local", "https://nas.local"), ("http://[fd00::5]:8099", "http://[fd00::5]:8099"), ("", ""), ("nas:8099", "http://nas:8099")):
            self.assertEqual(home.clean(text), want)
        for text in ("https://nightowl.example.com", "http://8.8.8.8", "ftp://192.168.1.20", "http://192.168.1.20 http://evil.example", "http://user@192.168.1.20", "javascript:alert(1)", "192.168.1.20;script-src *", "http://[::", "http://"):
            with self.assertRaises(ValueError, msg=text):
                home.clean(text)

    async def test_a_new_start_ends_every_pass(self):
        p = await self.ask()
        self.app[home.HOME]._secret = b"another start"
        self.assertEqual((await self.read("/api/status", p["token"])).status, 401)
        self.assertGreater((await self.ask())["ends"], time.time())


if __name__ == "__main__":
    unittest.main()
