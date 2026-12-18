"""Month review and share links. Fakes only."""
import datetime as dt
import os
import sys
import unittest
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from aiohttp.test_utils import TestClient, TestServer  # noqa: E402

from nightowl import __version__  # noqa: E402
from nightowl import collector as col  # noqa: E402
from nightowl import review, share_routes, shares, stats  # noqa: E402
from nightowl.config import Config  # noqa: E402
from nightowl.db import DB  # noqa: E402
from nightowl.web import make_app  # noqa: E402
from tests.helpers import sign_in  # noqa: E402

UTC = ZoneInfo("UTC")
WRITE = {"X-NightOwl": "1"}


def seed_night(db, day, hours=3.0, hr=120.0, move=2, bed_hour=21):
    start = stats.night_window(day, UTC)[0] + (bed_hour - 12) * 3600
    db.insert_many([{"ts": start + i * 30, "hr": hr, "ox": 97.0, "sleep": 8, "movement": move, "bp": 4}
                    for i in range(int(hours * 120))])


class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.db = DB(":memory:")
        self.addCleanup(self.db.close)

    def test_month_helpers(self):
        self.assertEqual(len(review.month_days(2028, 2)), 29)
        self.assertEqual(review.month_days(2026, 12)[-1], dt.date(2026, 12, 31))
        for bad in ("2026-13", "26-01", "2026", "x-y"):
            with self.assertRaises(ValueError, msg=bad):
                review.parse_month(bad)

    def test_too_few_nights_gives_no_review(self):
        seed_night(self.db, dt.date(2026, 11, 3))
        seed_night(self.db, dt.date(2026, 11, 4), hours=0.2)   # under an hour: not counted
        out = review.month_review(self.db, 2026, 11, UTC)
        self.assertEqual((out["nights_used"], out["enough"]), (1, False))
        self.assertNotIn("avg_hr", out)

    def test_review_facts(self):
        for d, (hrs, hr, move) in {3: (3, 120, 4), 4: (5, 110, 1), 5: (4, 100, 3)}.items():
            seed_night(self.db, dt.date(2026, 11, d), hours=hrs, hr=hr, move=move)
        seed_night(self.db, dt.date(2026, 10, 20), hr=130)             # previous month
        out = review.month_review(self.db, 2026, 11, UTC)
        self.assertEqual((out["nights_used"], out["enough"]), (3, True))
        self.assertEqual(out["longest"]["date"], "2026-11-04")
        self.assertEqual(out["shortest"]["date"], "2026-11-03")
        self.assertEqual((out["calmest"]["date"], out["toughest"]["date"]), ("2026-11-04", "2026-11-03"))
        self.assertAlmostEqual(out["avg_hr"], 110)
        self.assertAlmostEqual(out["hr_change"], -20)
        self.assertEqual(out["bed_median"], 9 * 60)                    # 9 PM is 540 minutes after noon
        self.assertAlmostEqual(out["bed_spread_min"], 0)

    def test_january_looks_back_to_december(self):
        seed_night(self.db, dt.date(2025, 12, 5), hr=90)
        for d in (3, 4, 5):
            seed_night(self.db, dt.date(2026, 1, d), hr=100)
        self.assertAlmostEqual(review.month_review(self.db, 2026, 1, UTC)["hr_change"], 10)


class ShareTests(unittest.TestCase):
    def setUp(self):
        self.db = DB(":memory:")
        self.addCleanup(self.db.close)

    def test_only_a_hash_is_stored(self):
        _, token = shares.create(self.db, "review", "t", {"a": 1}, 7, now=1000)
        stored = str(self.db.rows("SELECT * FROM shares"))
        self.assertNotIn(token, stored)
        self.assertEqual(shares.lookup(self.db, token, now=1001)["data"], {"a": 1})
        self.assertIsNone(shares.lookup(self.db, token + "x", now=1001))

    def test_expiry_revoke_and_never(self):
        sid, token = shares.create(self.db, "review", "t", {}, 1, now=1000)
        self.assertIsNotNone(shares.lookup(self.db, token, now=1000 + 86399))
        self.assertIsNone(shares.lookup(self.db, token, now=1000 + 86400))
        _, forever = shares.create(self.db, "review", "t", {}, 0, now=1000)
        self.assertIsNotNone(shares.lookup(self.db, forever, now=10**10))
        sid2, tok2 = shares.create(self.db, "review", "t", {}, 7, now=1000)
        self.assertTrue(shares.revoke(self.db, sid2))
        self.assertFalse(shares.revoke(self.db, sid2))
        self.assertIsNone(shares.lookup(self.db, tok2, now=1001))
        self.assertEqual(len(shares.active(self.db, now=1001)), 2)   # the revoked one is gone

    def test_bad_inputs_and_thinning(self):
        for kind, days in (("night", 3), ("other", 7)):
            with self.assertRaises(shares.ShareError):
                shares.create(self.db, kind, "t", {"series": []}, days)
        series = [{"t": i} for i in range(5000)]
        _, token = shares.create(self.db, "night", "t", {"series": series}, 7)
        self.assertLessEqual(len(shares.lookup(self.db, token)["data"]["series"]), 600)


class ShareWebTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        share_routes._misses.clear()
        self.db = DB(":memory:")
        for d in (3, 4, 5):
            seed_night(self.db, dt.date(2026, 11, d))
        cfg = Config("me@example.com", "pw", "world", 60, "/x", UTC, 8080, "u", "p")
        self.client = TestClient(TestServer(make_app(cfg, self.db, col.Status(), 1.0)))
        await self.client.start_server()
        await sign_in(self.client)
        self.anon = TestClient(self.client.server)      # a visitor with no login

    async def asyncTearDown(self):
        await self.client.close()
        self.db.close()

    async def make(self, **body):
        r = await self.client.post("/api/shares", json=body, headers=WRITE)
        return r

    async def test_share_flow_without_login(self):
        r = await self.make(kind="review", month="2026-11", days=7)
        path = (await r.json())["path"]
        page = await self.anon.get(path)                           # no login needed
        self.assertEqual(page.status, 200)
        self.assertIn("noindex", page.headers["X-Robots-Tag"])
        self.assertIn(f"/static/v/{__version__}/share.js", await page.text())   # per-release address, so a CDN cannot serve an old copy
        base = f"/static/v/{__version__}/"
        self.assertEqual((await self.anon.get(base + "nightcards.js")).status, 200)
        self.assertEqual((await self.anon.get(base + "app.js")).status, 401)    # still only the share page's files
        data = await (await self.anon.get(path + "/data")).json()
        self.assertEqual((data["kind"], data["data"]["nights_used"]), ("review", 3))
        for name in ("share.js", "nightcards.js", "nightchart.js"):
            self.assertEqual((await self.anon.get("/static/" + name)).status, 200)
        self.assertEqual((await self.anon.get("/api/status")).status, 401)   # nothing else opens up
        self.assertEqual((await self.anon.get("/api/shares")).status, 401)
        listing = await (await self.client.get("/api/shares")).json()
        self.assertNotIn(path.split("/")[-1], str(listing))
        await self.client.post(f"/api/shares/{listing[0]['id']}/revoke", headers=WRITE)
        self.assertEqual((await self.anon.get(path + "/data")).status, 404)

    async def test_night_share_keeps_only_safe_fields(self):
        r = await self.make(kind="night", date="2026-11-03", days=1)
        path = (await r.json())["path"]
        point = (await (await self.anon.get(path + "/data")).json())["data"]["series"][0]
        self.assertEqual(set(point), set(share_routes.KEEP))        # no body-position code (until labeled) or signal

    async def test_night_share_carries_skin_unit_and_hides_position_until_labeled(self):
        self.db.set_meta("skin_unit", "fahrenheit")
        path = (await (await self.make(kind="night", date="2026-11-03", days=1)).json())["path"]
        data = (await (await self.anon.get(path + "/data")).json())["data"]
        self.assertEqual((data["skin_unit"], data["bp_labels"]), ("fahrenheit", {}))
        self.assertNotIn("bp", data["series"][0])
        self.db.set_meta("bp_labels", '{"4": "back"}')
        path = (await (await self.make(kind="night", date="2026-11-03", days=1)).json())["path"]
        data = (await (await self.anon.get(path + "/data")).json())["data"]
        self.assertEqual(data["bp_labels"], {"4": "back"})
        self.assertIn("bp", data["series"][0])

    async def test_creating_needs_login_header_and_good_input(self):
        self.assertEqual((await self.anon.post("/api/shares", json={}, headers=WRITE)).status, 401)
        self.assertEqual((await self.client.post("/api/shares", json={"kind": "review", "month": "2026-11"})).status, 403)
        self.assertEqual((await self.make(kind="review", month="2026-13", days=7)).status, 400)
        self.assertEqual((await self.make(kind="review", month="2026-01", days=7)).status, 400)   # no data
        self.assertEqual((await self.make(kind="night", date="nope", days=7)).status, 400)
        self.assertEqual((await self.make(kind="night", date="2026-11-03", days=5)).status, 400)

    async def test_wrong_codes_are_slowed_then_blocked(self):
        for _ in range(share_routes.MISS_LIMIT):
            share_routes._misses.setdefault("127.0.0.1", []).append(__import__("time").time())
        self.assertEqual((await self.anon.get("/s/whatever/data")).status, 429)

    async def test_review_endpoint(self):
        out = await (await self.client.get("/api/review?month=2026-11")).json()
        self.assertTrue(out["enough"])
        self.assertEqual((await self.client.get("/api/review?month=bad")).status, 400)


if __name__ == "__main__":
    unittest.main()
