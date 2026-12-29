"""Access keys: made when signed in, used without a login, limited by scope. Fakes only."""
import os
import sys
import unittest
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from aiohttp.test_utils import TestClient, TestServer  # noqa: E402

from nightowl import collector as col  # noqa: E402
from nightowl import keys, reports  # noqa: E402
from nightowl.config import Config  # noqa: E402
from nightowl.db import DB  # noqa: E402
from nightowl.web import make_app  # noqa: E402
from tests.helpers import WRITE, sign_in  # noqa: E402

UTC = ZoneInfo("UTC")


class KeyStoreTests(unittest.TestCase):
    def setUp(self):
        self.db = DB(":memory:")
        self.addCleanup(self.db.close)

    def test_only_a_hash_is_stored_and_lookup_works(self):
        kid, key = keys.create(self.db, "Claude", ["summaries"], 7, now=1000)
        self.assertNotIn(key, str(self.db.rows("SELECT * FROM api_keys")))
        self.assertEqual(keys.lookup(self.db, key, now=1001)["scopes"], ["diagnostics", "summaries"])
        self.assertIsNone(keys.lookup(self.db, key + "x", now=1001))

    def test_expiry_revoke_and_bad_input(self):
        kid, key = keys.create(self.db, "a", [], 1, now=1000)
        self.assertIsNone(keys.lookup(self.db, key, now=1000 + 86400))      # expired
        kid, key = keys.create(self.db, "b", [], 30, now=1000)
        self.assertTrue(keys.revoke(self.db, kid))
        self.assertIsNone(keys.lookup(self.db, key, now=1001))
        for args in (("c", ["nope"], 30), ("c", [], 5)):
            with self.assertRaises(ValueError):
                keys.create(self.db, *args)


class KeyRouteTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.db = DB(":memory:")
        cfg = Config("me@example.com", "owlet-secret-pw", "world", 60, "/x", UTC, 8080, "u", "p")
        self.client = TestClient(TestServer(make_app(cfg, self.db, col.Status(), 1.0)))
        await self.client.start_server()
        self.anon = TestClient(self.client.server)
        await sign_in(self.client)
        self.rid = reports.create(cfg, self.db, col.Status(), 1.0, "slow chart")

    async def asyncTearDown(self):
        await self.anon.close()
        await self.client.close()
        self.db.close()

    async def make(self, scopes=()):
        r = await self.client.post("/api/keys", json={"name": "Claude", "scopes": list(scopes), "days": 7}, headers=WRITE)
        self.assertEqual(r.status, 200)
        return (await r.json())["key"]

    def bearer(self, key):
        return {"Authorization": f"Bearer {key}"}

    async def test_making_keys_needs_a_login_and_header(self):
        self.assertEqual((await self.anon.post("/api/keys", json={}, headers=WRITE)).status, 401)
        self.assertEqual((await self.client.post("/api/keys", json={"days": 7})).status, 403)
        self.assertEqual((await self.anon.get("/api/keys")).status, 401)

    async def test_diagnostics_with_key_and_no_secrets(self):
        key = await self.make()
        r = await self.anon.get("/api/access/diagnostics", headers=self.bearer(key))
        self.assertEqual(r.status, 200)
        text = await r.text()
        self.assertIn("slow chart", text)
        self.assertIn("pre_waking", text)
        for secret in ("owlet-secret-pw", "me@example.com", key):
            self.assertNotIn(secret, text)
        self.assertEqual((await self.anon.get("/api/access/diagnostics")).status, 401)
        self.assertEqual((await self.anon.get("/api/access/diagnostics", headers=self.bearer("nok_wrong"))).status, 401)

    async def test_diagnostics_carry_body_position_and_property_shapes(self):
        self.db.set_meta("property_probe", '[{"name": "SLEEP_SUMMARY", "keys": ["start"]}]')
        d = await (await self.anon.get("/api/access/diagnostics", headers=self.bearer(await self.make()))).json()
        self.assertEqual(set(d["body_position"]), {"start_of_sleep", "by_code", "labels", "labels_by_foot", "learned_from_camera", "recent_codes", "by_code_and_foot"})
        self.assertEqual(d["owlet_properties"][0]["name"], "SLEEP_SUMMARY")

    async def test_key_cannot_open_the_dashboard_or_change_things(self):
        h = self.bearer(await self.make(["summaries", "clear"]))
        for path in ("/api/night", "/api/reports", "/api/keys", "/api/shares"):
            self.assertEqual((await self.anon.get(path, headers=h)).status, 401, path)
        self.assertEqual((await self.anon.post("/api/keys", json={"days": 7}, headers={**h, **WRITE})).status, 401)

    async def test_scopes(self):
        plain = self.bearer(await self.make())
        self.assertEqual((await self.anon.get("/api/access/summaries", headers=plain)).status, 403)
        self.assertEqual((await self.anon.get("/api/access/rhythm", headers=plain)).status, 403)
        self.assertEqual((await self.anon.post(f"/api/access/reports/{self.rid}/clear", headers=plain)).status, 403)
        full = self.bearer(await self.make(["summaries", "clear"]))
        self.assertEqual((await self.anon.get("/api/access/summaries?days=3", headers=full)).status, 200)
        self.assertEqual(set(await (await self.anon.get("/api/access/rhythm", headers=full)).json()), {"rhythm", "changes"})
        r = await self.anon.post(f"/api/access/reports/{self.rid}/clear", headers=full)
        self.assertEqual((await r.json()), {"cleared": True})
        self.assertEqual(self.db.get_report(self.rid)["status"], "cleared")

    async def test_revoked_key_stops_working_and_wrong_keys_lock_out(self):
        key = await self.make()
        kid = (await (await self.client.get("/api/keys")).json())[0]["id"]
        self.assertTrue((await (await self.client.post(f"/api/keys/{kid}/revoke", headers=WRITE)).json())["revoked"])
        self.assertEqual((await self.anon.get("/api/access/diagnostics", headers=self.bearer(key))).status, 401)
        codes = [(await self.anon.get("/api/access/diagnostics", headers=self.bearer("nok_x"))).status for _ in range(6)]
        self.assertEqual(codes[-1], 429)
