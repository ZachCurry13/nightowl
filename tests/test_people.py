"""Own sign-ins: joining with a link, who may do what, choices per person, and what is left after someone is removed. Made-up names; a cheap password hash, so it runs fast."""
import asyncio
import json
import os
import sys
import unittest
from unittest import mock
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from aiohttp.test_utils import TestClient, TestServer  # noqa: E402

from nightowl import collector as col  # noqa: E402
from nightowl import keys, people, sessions  # noqa: E402
from nightowl.config import Config  # noqa: E402
from nightowl.db import DB  # noqa: E402
from nightowl.web import make_app  # noqa: E402
from tests.helpers import WRITE, sign_in  # noqa: E402

PASSWORD, THEIRS = "correct horse battery", "a long password"
CHEAP = (2, 8, 1)


async def no_wait(_):
    return None


class PeopleTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        for p in (mock.patch("nightowl.auth.asyncio.sleep", no_wait), mock.patch.object(people, "COST", CHEAP), mock.patch.object(people, "NOBODY", people.NOBODY.replace("16384$8$5", "2$8$1"))):
            p.start()
            self.addCleanup(p.stop)
        self.db = DB(":memory:")
        self.addCleanup(self.db.close)
        self.app_server = await self.server()
        self.owner = await self.phone()
        await sign_in(self.owner, "parent", PASSWORD)

    async def server(self):
        cfg = Config("", "", "world", 60, "/x", ZoneInfo("UTC"), 8080, "parent", PASSWORD)
        server = TestServer(make_app(cfg, self.db, col.Status(state="ok"), 1.0))
        await server.start_server()
        self.addAsyncCleanup(server.close)
        return server

    async def phone(self, server=None):
        """A browser with its own cookies."""
        c = TestClient(server or self.app_server)
        self.addAsyncCleanup(c.close)
        return c

    async def post(self, phone, path, body=None, want=200):
        r = await phone.post(path, json=body or {}, headers=WRITE)
        self.assertEqual(r.status, want, await r.text())
        return await r.json() if want == 200 else await r.text()

    async def get(self, phone, path):
        r = await phone.get(path)
        self.assertEqual(r.status, 200, await r.text())
        return await r.json()

    async def joined(self, name="Sam", password=THEIRS):
        token = (await self.post(self.owner, "/api/people/invite"))["token"]
        phone = await self.phone()
        await self.post(phone, "/api/join", {"token": token, "name": name, "password": password})
        return phone, token

    async def test_a_link_lets_one_person_in_once(self):
        sam, token = await self.joined(" Sam ")
        me = await self.get(sam, "/api/me")
        self.assertEqual((me["name"], me["owner"], me["keep"]), ("Sam", False, True))
        again = await self.phone()
        self.assertIn("does not work any more", await self.post(again, "/api/join", {"token": token, "name": "Kim", "password": THEIRS}, want=400))
        self.assertEqual((await again.get("/api/me")).status, 401)
        await sign_in(await self.phone(), "sam", THEIRS)   # the case of the name does not matter
        self.assertEqual((await again.post("/api/login", json={"username": "sam", "password": PASSWORD}, headers=WRITE)).status, 401)
        self.assertEqual((await self.get(self.owner, "/api/me"))["owner"], True)
        self.assertNotIn(THEIRS, str(self.db.rows("SELECT * FROM people")))
        self.assertNotIn(token, str(self.db.rows("SELECT * FROM invites")))

    async def test_a_refused_name_or_password_does_not_use_up_the_link(self):
        await self.joined("Sam")
        token = (await self.post(self.owner, "/api/people/invite"))["token"]
        phone = await self.phone()
        for name, password, why in (("PARENT", THEIRS, "taken"), ("sAM", THEIRS, "taken"), ("Kim", "short", "at least 10"), ("kimberley kim", "Kimberley Kim", "cannot be the name"), ("  ", THEIRS, "1 to 40"), ("a\u202eb", THEIRS, "1 to 40")):
            self.assertIn(why, await self.post(phone, "/api/join", {"token": token, "name": name, "password": password}, want=400))
        await self.post(phone, "/api/join", {"token": token, "name": "Kim", "password": THEIRS})

    async def test_links_end_and_can_be_canceled_and_guessing_is_locked_out(self):
        token, ends = people.invite(self.db, now=1000)
        self.assertEqual((ends, people.invited(self.db, token, now=ends - 1), people.invited(self.db, token, now=ends)), (1000 + 86400, True, False))
        with self.assertRaises(people.PeopleError):
            people.join(self.db, token, "Sam", THEIRS, "parent", now=ends)
        token = (await self.post(self.owner, "/api/people/invite"))["token"]
        await self.post(self.owner, "/api/people/cancel")
        phone = await self.phone()
        for guess in (token, "a", "b", "c", "\ud800"):
            await self.post(phone, "/api/join", {"token": guess, "name": "Kim", "password": THEIRS}, want=400)
        await self.post(phone, "/api/join", {"token": "d", "name": "Kim", "password": THEIRS}, want=429)
        self.assertEqual((await phone.post("/api/login", json={"username": "parent", "password": PASSWORD}, headers=WRITE)).status, 429)   # the same lock as for passwords

    async def test_only_the_server_account_lets_in_and_removes(self):
        sam, _ = await self.joined()
        kim, _ = await self.joined("Kim")
        ids = {p["name"]: p["id"] for p in (await self.get(sam, "/api/people"))["people"]}
        self.assertEqual(list(ids), ["parent", "Sam", "Kim"])
        for path in ("/api/people/invite", "/api/people/cancel", f"/api/people/{ids['Kim']}/remove", "/api/me/keep"):
            await self.post(sam, path, want=403)
        await self.post(self.owner, "/api/people/0/remove", want=400)
        stranger = await self.phone()
        for path in ("/api/me", "/api/people"):
            self.assertEqual((await stranger.get(path)).status, 401)

    async def test_a_removed_person_is_out_at_once_and_stays_out(self):
        sam, _ = await self.joined()
        kim, _ = await self.joined("Kim")
        for phone, name in ((self.owner, "mine"), (sam, "sams"), (kim, "kims")):
            who = (await self.get(phone, "/api/me"))["id"]
            self.db.run("INSERT INTO push_subs (endpoint, p256dh, auth, created) VALUES (?, 'x', 'y', 1)", (name,))
            self.db.run("INSERT INTO push_people (endpoint, person) VALUES (?, ?)", (name, who))
        await self.post(sam, "/api/me/choices", {"key": "nightowl-theme", "value": "day"})
        number = (await self.get(sam, "/api/me"))["id"]
        await self.post(self.owner, f"/api/people/{number}/remove")
        self.assertEqual((await sam.get("/api/status")).status, 401)
        self.assertEqual((await kim.get("/api/status")).status, 200)
        self.assertEqual([r["endpoint"] for r in self.db.rows("SELECT endpoint FROM push_subs ORDER BY id")], ["mine", "kims"])   # no more notifications on their phone
        self.assertEqual(people.choices(self.db, number), {})
        self.assertEqual((await sam.post("/api/login", json={"username": "Sam", "password": THEIRS}, headers=WRITE)).status, 401)
        self.assertIsNone(sessions.Sessions(30, self.db, self.db.get_meta("sessions_fp")).person("x"))
        self.assertEqual({r["person"] for r in self.db.rows("SELECT person FROM session_people WHERE h IN (SELECT h FROM sessions)")}, {(await self.get(kim, "/api/me"))["id"]})
        new, _ = await self.joined("Sam")
        self.assertNotEqual((await self.get(new, "/api/me"))["id"], number)   # a number is never used again

    async def test_someone_removed_while_signing_in_does_not_get_in(self):
        await self.joined()
        check, loop, phone = people.check, asyncio.get_running_loop(), await self.phone()

        def removed_meanwhile(*args):
            person = check(*args)   # the password is right, and at this moment they are removed
            asyncio.run_coroutine_threadsafe(self.post(self.owner, f"/api/people/{person}/remove"), loop).result(10)
            return person
        with mock.patch.object(people, "check", removed_meanwhile):
            self.assertEqual((await phone.post("/api/login", json={"username": "Sam", "password": THEIRS}, headers=WRITE)).status, 401)
        self.assertEqual((await phone.get("/api/status")).status, 401)
        self.assertEqual(self.db.rows("SELECT h FROM session_people WHERE h IN (SELECT h FROM sessions)"), [])

    async def test_everyone_is_still_themselves_after_a_restart(self):
        sam, _ = await self.joined()
        cookie = {c.key: c.value for c in sam.session.cookie_jar}
        after = await self.phone(await self.server())
        r = await after.get("/api/me", cookies=cookie)
        self.assertEqual(((await r.json())["name"], r.status), ("Sam", 200))

    async def test_choices_are_kept_per_person(self):
        sam, _ = await self.joined()
        kim, _ = await self.joined("Kim")
        await self.post(sam, "/api/me/choices", {"key": "nightowl-cam-view", "value": '{"z":2}'})
        await self.post(kim, "/api/me/choices", {"key": "nightowl-cam-view", "value": '{"z":3}'})
        self.assertEqual((await self.get(sam, "/api/me"))["choices"], {"nightowl-cam-view": '{"z":2}'})
        for key, value in (("nightowl-saved-v1", "x"), ("nightowl-theme", "x" * 21), ("", "")):
            await self.post(sam, "/api/me/choices", {"key": key, "value": value}, want=400)
        mine = {"key": "nightowl-theme", "value": "day"}   # number 0 may still be shared, so nothing is kept until that is switched on
        await self.post(self.owner, "/api/me/choices", mine, want=409)
        await self.post(self.owner, "/api/me/keep", {"on": True})
        await self.post(self.owner, "/api/me/choices", mine)
        self.assertEqual((await self.get(self.owner, "/api/me"))["choices"], {"nightowl-theme": "day"})
        await self.post(self.owner, "/api/me/keep", {"on": False})
        self.assertEqual((await self.get(self.owner, "/api/me"))["choices"], {})

    async def test_changing_a_password(self):
        sam, _ = await self.joined()
        tablet = await self.phone()
        await sign_in(tablet, "Sam", THEIRS)
        self.assertIn("not your password", await self.post(sam, "/api/me/password", {"old": "wrong", "new": "another long one"}, want=400))
        await self.post(sam, "/api/me/password", {"old": THEIRS, "new": "another long one"})
        self.assertEqual(((await sam.get("/api/me")).status, (await tablet.get("/api/me")).status), (200, 401))   # this phone goes on, the others sign in again
        await sign_in(tablet, "Sam", "another long one")
        await self.post(self.owner, "/api/me/password", {"old": PASSWORD, "new": "another long one"}, want=400)   # that one is in the server's settings

    async def test_signing_out_everywhere_is_for_your_own_devices(self):
        sam, _ = await self.joined()
        tablet = await self.phone()
        await sign_in(tablet, "Sam", THEIRS)
        await self.post(sam, "/api/session/signout-all")
        self.assertEqual([(await p.get("/api/me")).status for p in (sam, tablet, self.owner)], [401, 401, 200])
        await sign_in(sam, "Sam", THEIRS)
        await self.post(self.owner, "/api/session/signout-all")   # the server account ends everyone's
        self.assertEqual([(await p.get("/api/me")).status for p in (sam, self.owner)], [401, 401])

    async def test_a_name_that_does_not_exist_is_checked_like_one_that_does(self):
        await self.joined()
        with mock.patch.object(people, "_scrypt", wraps=people._scrypt) as work:
            for name in ("Sam", "nobody", "parent"):
                work.reset_mock()
                self.assertIsNone(people.check(self.db, name, "wrong"))
                self.assertEqual(work.call_count, 1, name)

    async def test_a_crowd_of_guesses_does_not_get_past_the_limit_together(self):
        with mock.patch.object(people, "check", wraps=people.check) as check:
            answers = await asyncio.gather(*[(await self.phone()).post("/api/login", json={"username": "sam", "password": f"guess {i}"}, headers=WRITE) for i in range(20)])
        self.assertEqual((check.call_count, sorted({r.status for r in answers})), (sessions.MAX_FAILS, [401, 429]))

    async def test_names_and_hashes_stay_out_of_what_can_be_sent_to_others(self):
        await self.joined("Samantha")
        _, key = keys.create(self.db, "test", [], 1)
        with self.assertLogs("nightowl", "INFO") as log:
            await self.joined("Kimberley")
        text = await (await (await self.phone()).get("/api/access/diagnostics", headers={"Authorization": f"Bearer {key}"})).text()
        for secret in ("Samantha", "Kimberley", "2$8$1", "nightowl-cam-view"):
            self.assertNotIn(secret, text + str(log.output))
        self.assertIn("recent_log", json.loads(text))


if __name__ == "__main__":
    unittest.main()
