"""Login, sessions, lockout, headers and limits. Fakes only; the 1-second delay after a wrong password is skipped."""
import os
import sys
import threading
import unittest
from unittest import mock
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from aiohttp.test_utils import TestClient, TestServer  # noqa: E402

from nightowl import collector as col  # noqa: E402
from nightowl import sessions  # noqa: E402
from nightowl.config import Config  # noqa: E402
from nightowl.db import DB  # noqa: E402
from nightowl.web import make_app  # noqa: E402
from tests.helpers import WRITE, sign_in  # noqa: E402


async def no_wait(_):
    return None


def config(**kw):
    return Config("", "", "world", 60, "/x", ZoneInfo("UTC"), 8080, "u", "correct horse battery", **kw)


class SessionUnitTests(unittest.TestCase):
    def test_create_valid_expire_revoke(self):
        s = sessions.Sessions(days=1)
        t = s.create(now=1000)
        self.assertTrue(s.valid(t, now=1000 + 86399))
        self.assertFalse(s.valid(t, now=1000 + 86400))
        t2 = s.create(now=1000)
        s.revoke(t2)
        self.assertFalse(s.valid(t2, now=1001))
        self.assertFalse(s.valid(None) or s.valid("") or s.valid("nope"))
        self.assertNotIn(t, str(s._live))            # only hashes are kept

    def test_tokens_are_long_and_unique_and_capped(self):
        s = sessions.Sessions(days=1)
        toks = [s.create(now=1000 + i) for i in range(sessions.MAX_SESSIONS + 10)]
        self.assertTrue(all(len(t) >= 40 for t in toks))
        self.assertEqual(len(set(toks)), len(toks))
        self.assertEqual(len(s._live), sessions.MAX_SESSIONS)
        self.assertFalse(s.valid(toks[0], now=1100))   # the oldest was dropped
        self.assertTrue(s.valid(toks[-1], now=1100))

    def test_signed_out_stays_out_when_someone_signs_in_at_that_moment(self):
        db, out = DB(":memory:"), []
        self.addCleanup(db.close)
        s, run = sessions.Sessions(30, db, "fp"), db.run
        gone = s.create(person=1)

        def slow(sql, args=()):
            if sql.startswith("INSERT INTO sessions ") and not out:   # someone else's sign-in is being written, and now person 1 is signed out
                out.append(threading.Thread(target=s.clear, args=(1,)))
                out[0].start()
                out[0].join(0.3)
            return run(sql, args)
        with mock.patch.object(db, "run", slow):
            other = s.create(person=2)
            out[0].join()
        for now in (s, sessions.Sessions(30, db, "fp")):   # right away, and after a restart
            self.assertEqual((now.valid(gone), now.person(other)), (False, 2))

    def test_lockout_window_and_reset(self):
        g = sessions.LoginGuard()
        for i in range(sessions.MAX_FAILS):
            self.assertEqual(g.retry_after("a", now=100 + i), 0)
            g.fail("a", now=100 + i)
        self.assertGreater(g.retry_after("a", now=110), 0)
        self.assertEqual(g.retry_after("b", now=110), 0)                       # another address is fine
        self.assertEqual(g.retry_after("a", now=100 + sessions.LOCK + 10), 0)  # the lock ends
        g.ok("a")
        self.assertEqual(g.retry_after("a", now=110), 0)

    def test_global_cap_slows_spread_out_guessing(self):
        g = sessions.LoginGuard()
        for i in range(sessions.GLOBAL_FAILS):
            g.fail(f"ip{i}", now=100)
        self.assertGreater(g.retry_after("brand-new", now=101), 0)
        self.assertEqual(g.retry_after("brand-new", now=100 + sessions.WINDOW + 1), 0)


class WebSecurityTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        patcher = mock.patch("nightowl.auth.asyncio.sleep", no_wait)
        patcher.start()
        self.addCleanup(patcher.stop)

    async def make(self, **kw):
        db = DB(":memory:")
        self.addCleanup(db.close)
        c = TestClient(TestServer(make_app(config(**kw), db, col.Status(state="ok"), 1.0)))
        await c.start_server()
        self.addAsyncCleanup(c.close)
        return c

    async def login(self, c, user="u", pw="correct horse battery", headers=WRITE):
        return await c.post("/api/login", json={"username": user, "password": pw}, headers=headers)

    async def test_cookie_flags_http_and_https(self):
        r = await self.login(await self.make())
        morsel = r.cookies["nightowl"]
        self.assertTrue(morsel["httponly"])
        self.assertEqual(morsel["samesite"], "Lax")   # Strict hid the cookie when a link or notification opened NightOwl, which showed the sign-in page
        self.assertFalse(morsel["secure"])
        self.assertNotIn("Strict-Transport-Security", r.headers)
        r = await self.login(await self.make(https=True))
        morsel = r.cookies["__Host-nightowl"]
        self.assertTrue(morsel["secure"] and morsel["httponly"])
        self.assertEqual(morsel["path"], "/")
        self.assertIn("max-age", r.headers["Strict-Transport-Security"])

    async def test_wrong_logins_and_lockout(self):
        c = await self.make()
        for user, pw in (("u", "nope"), ("x", "correct horse battery"), ("", "")):
            self.assertEqual((await self.login(c, user, pw)).status, 401)
        for _ in range(sessions.MAX_FAILS):
            await self.login(c, "u", "nope")
        locked = await self.login(c)                         # even the right password waits out the lock
        self.assertEqual(locked.status, 429)
        self.assertIn("Retry-After", locked.headers)
        self.assertEqual((await c.get("/api/status")).status, 401)

    async def test_forged_proxy_header_does_not_dodge_the_lock(self):
        c = await self.make()                                 # proxy headers are not trusted by default
        for i in range(sessions.MAX_FAILS):
            await c.post("/api/login", json={"username": "u", "password": "no"}, headers={**WRITE, "X-Forwarded-For": f"9.9.9.{i}"})
        r = await c.post("/api/login", json={"username": "u", "password": "no"}, headers={**WRITE, "X-Forwarded-For": "1.2.3.4"})
        self.assertEqual(r.status, 429)
        c2 = await self.make(trust_proxy=True)                # behind a proxy, each client address counts separately
        for _ in range(sessions.MAX_FAILS):
            await c2.post("/api/login", json={"username": "u", "password": "no"}, headers={**WRITE, "X-Forwarded-For": "5.5.5.5"})
        other = await c2.post("/api/login", json={"username": "u", "password": "correct horse battery"}, headers={**WRITE, "X-Forwarded-For": "6.6.6.6"})
        self.assertEqual(other.status, 200)

    async def test_login_needs_header_and_same_origin(self):
        c = await self.make()
        self.assertEqual((await self.login(c, headers={})).status, 403)
        r = await self.login(c, headers={**WRITE, "Origin": "http://evil.example"})
        self.assertEqual(r.status, 403)
        host = f"{c.server.host}:{c.server.port}"
        self.assertEqual((await self.login(c, headers={**WRITE, "Origin": f"http://{host}"})).status, 200)

    async def test_logout_revokes_the_session(self):
        c = await self.make()
        await self.login(c)
        token = c.session.cookie_jar.filter_cookies(c.make_url("/"))["nightowl"].value
        self.assertEqual((await c.get("/api/status")).status, 200)
        self.assertEqual((await c.post("/api/logout")).status, 403)             # needs the header
        self.assertEqual((await c.post("/api/logout", headers=WRITE)).status, 200)
        self.assertEqual((await c.get("/api/status")).status, 401)
        c.session.cookie_jar.update_cookies({"nightowl": token})                 # replaying the old cookie fails
        self.assertEqual((await c.get("/api/status")).status, 401)

    async def test_pages_and_redirects(self):
        c = await self.make()
        page = await c.get("/login")
        self.assertEqual(page.status, 200)
        text = await page.text()
        self.assertIn("autocomplete=\"current-password\"", text)
        self.assertNotIn("{{", text)
        await self.login(c)
        r = await c.get("/login", allow_redirects=False)
        self.assertEqual((r.status, r.headers["Location"]), (302, "/"))

    async def test_security_headers_everywhere(self):
        c = await self.make()
        for path in ("/login", "/api/status", "/healthz", "/static/login.js", "/nope"):
            r = await c.get(path)
            h = r.headers
            self.assertIn("script-src 'self'", h["Content-Security-Policy"], path)
            self.assertIn("frame-ancestors 'none'", h["Content-Security-Policy"], path)
            self.assertEqual((h["X-Content-Type-Options"], h["X-Frame-Options"], h["Referrer-Policy"]), ("nosniff", "DENY", "no-referrer"), path)
        self.assertEqual((await c.get("/api/status")).headers["Cache-Control"], "no-store")

    async def test_large_bodies_are_refused(self):
        c = await self.make()
        r = await c.post("/api/login", data=b"x" * 200_000, headers=WRITE)
        self.assertEqual(r.status, 413)

    async def test_no_inline_script_in_pages(self):
        import re
        base = os.path.join(os.path.dirname(__file__), "..", "src", "nightowl", "static")
        for name in ("index.html", "login.html", "share.html"):
            html = open(os.path.join(base, name), encoding="utf-8").read()
            for tag in re.findall(r"<script\b[^>]*>", html):
                self.assertIn("src=", tag, f"inline script in {name}")
            self.assertNotRegex(html, r"\son\w+=", name)       # no inline event handlers

    async def test_unlocked_only_with_a_password_set(self):
        c = await self.make()
        await sign_in(c, "u", "correct horse battery")
        self.assertEqual((await c.get("/api/status")).status, 200)


if __name__ == "__main__":
    unittest.main()
