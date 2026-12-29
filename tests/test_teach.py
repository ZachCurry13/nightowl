"""The camera teaches the sock: what the AI (or a person) said about a picture is counted next to the sock's position code, for each foot, and nothing gets a name by itself."""
import datetime as dt
import os
import sys
import time
import unittest
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from aiohttp.test_utils import TestClient, TestServer  # noqa: E402

from nightowl import camevents, camposes, insights, marks, stats  # noqa: E402
from nightowl import collector as col  # noqa: E402
from nightowl.config import Config  # noqa: E402
from nightowl.db import DB  # noqa: E402
from nightowl.web import make_app  # noqa: E402
from nightowl.webcommon import CAM  # noqa: E402
from tests.helpers import WRITE, sign_in  # noqa: E402
from tests.test_features import rows_every  # noqa: E402

UTC = ZoneInfo("UTC")
NOW = time.time()
NIGHT = stats.current_night(NOW, UTC)


def evening(back: int) -> int:   # 22:00 on the night that many nights ago
    return stats.night_window(NIGHT - dt.timedelta(days=back), UTC)[0] + 10 * 3600


class Base(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.db = DB(":memory:")
        self.addCleanup(self.db.close)

    def night(self, back, foot, code, word, checks=15, start=0, **sock):
        """A calm stretch with one sock code, and a check by the camera every 2 minutes that says `word`."""
        t = evening(back) + start * 60
        self.db.run("INSERT INTO marks (ts, kind, value) VALUES (?, 'foot', ?)", (evening(back) - 60, foot))
        self.db.insert_many(rows_every(t, checks * 2, step=60, bp=code, **sock))
        for i in range(checks):
            camevents.add(self.db, "pose", word, t + i * 120 + 7)
        return [t + i * 120 + 7 for i in range(checks)]

    def code(self, foot, code):
        got = {f["foot"]: {c["code"]: c for c in f["codes"]} for f in camposes.learned(self.db, NOW, UTC)["feet"]}
        return got.get(foot, {}).get(code)


class LearningTests(Base):
    def test_a_name_is_offered_after_enough_checks_nights_and_looks(self):
        first = self.night(5, "left", 4, "back")
        self.assertEqual((self.code("left", 4)["agree"], self.code("left", 4)["of"], self.code("left", 4)["needs"]), (15, 15, "needs more"))
        self.night(5, "left", 4, "back", start=60)
        self.assertEqual(self.code("left", 4)["needs"], "needs another night")
        self.night(3, "left", 4, "back")
        self.assertEqual(self.code("left", 4)["needs"], 'answer "Is this right?" 3 more times when the camera says "back"')
        for ts in first[:3]:
            marks.put(self.db, "position", "back", ts)
        got = camposes.learned(self.db, NOW, UTC)
        self.assertEqual((got["asked"], got["right"], got["feet"][0]["foot"], got["feet"][0]["nights"]), (3, 3, "left", 2))
        self.assertEqual(self.code("left", 4), {"code": 4, "used": None, "label": "back", "agree": 45, "of": 45, "own": False, "needs": ""})
        self.assertIsNone(self.code("right", 4))   # the other foot is counted apart

    def test_a_camera_that_always_says_back_teaches_nothing_but_your_own_answers_do(self):
        side = self.night(5, "left", 9, "back")
        self.night(3, "left", 9, "back")
        for ts in self.night(3, "left", 4, "back", start=60)[:3]:
            marks.put(self.db, "position", "back", ts)
        self.night(3, "left", 6, "back", start=120)
        self.night(1, "left", 6, "back")
        self.assertEqual(self.code("left", 6)["needs"], "")
        self.assertEqual(self.code("left", 9)["needs"], "")   # convincing, and wrong
        for ts in side[:2]:
            marks.put(self.db, "position", "left side", ts)
        self.assertEqual(self.code("left", 9)["needs"], "your own answers say something else")
        self.assertIn('right 3 of the 5 times', self.code("left", 6)["needs"])   # so its other answers do not count for much either
        marks.put(self.db, "position", "left side", side[2])
        got = self.code("left", 9)
        self.assertEqual((got["label"], got["agree"], got["of"], got["own"], got["needs"]), ("left side", 3, 3, True, ""))

    def test_left_or_right_comes_from_you_and_mixed_answers_stay_a_side(self):
        seen = self.night(5, "right", 5, "side")
        self.night(3, "right", 5, "side")
        marks.put(self.db, "position", "right side", seen[0])
        self.assertEqual((self.code("right", 5)["label"], self.code("right", 5)["agree"]), ("right side", 30))
        marks.put(self.db, "position", "left side", seen[1])
        self.assertEqual(self.code("right", 5)["label"], "side")

    def test_only_a_calm_worn_sock_and_a_lying_baby_count(self):
        self.night(5, "left", 1, "back", movement=40)
        self.night(5, "left", 7, "back", start=60, hr=None)
        self.night(5, "left", 6, "back", start=120, charging=1)
        self.night(5, "left", 8, "empty", start=180)
        held = self.night(5, "left", 10, "back", start=240, checks=4)
        for ts in held:
            marks.put(self.db, "position", "held", ts)
        self.assertEqual(camposes.learned(self.db, NOW, UTC), {"feet": [], "asked": 0, "right": 0})

    def test_names_can_differ_per_foot(self):
        db = self.db
        insights.set_label(db, 4, "back")
        insights.set_label(db, 4, "left side", "left")
        self.assertEqual((insights.get_labels(db), insights.get_labels(db, "left"), insights.get_labels(db, "right")), ({"4": "back"}, {"4": "left side"}, {"4": "back"}))
        insights.set_label(db, 4, "", "left")   # not used for the left foot any more; the right one keeps its name
        self.assertEqual((insights.get_labels(db, "left"), insights.get_labels(db, "right")), ({}, {"4": "back"}))
        insights.set_label(db, 4, "tummy")      # for both feet: nothing said before is left over
        self.assertEqual((insights.get_labels(db, "left"), insights.get_labels(db, "right")), ({"4": "tummy"}, {"4": "tummy"}))
        insights.set_label(db, 4, "")
        self.assertEqual(insights.get_labels(db, "right"), {})
        with self.assertRaises(ValueError):
            insights.set_label(db, 4, "back", "hand")


class PageTests(Base):
    async def asyncSetUp(self):
        app = make_app(Config("", "", "world", 60, "/x", UTC, 8080, "u", "p"), self.db, col.Status(state="ok"), 1.0)
        self.w, self.page = app[CAM], TestClient(TestServer(app))
        await self.page.start_server()
        self.addAsyncCleanup(self.page.close)
        await sign_in(self.page)

    async def get(self, path):
        return await (await self.page.get(path)).json()

    async def test_you_answer_about_the_picture_the_camera_was_asked_about(self):
        seen = self.night(1, "left", 4, "side", checks=4)[-1]
        self.assertNotIn("last", await self.get("/api/camera/positions"))
        self.w.looked = (seen, b"\xff\xd8pic", "side")
        self.assertEqual((await self.get("/api/camera/positions"))["last"], {"ts": seen, "word": "side", "answer": None})
        self.assertEqual(await (await self.page.get(f"/api/camera/looked?ts={seen}")).read(), b"\xff\xd8pic")
        self.assertEqual((await self.page.get(f"/api/camera/looked?ts={seen - 120}")).status, 404)   # a newer picture must not stand in for the one that was asked about
        for said in ("left side", "right side"):   # changed your mind
            r = await self.page.post("/api/camera/answer", json={"ts": seen, "position": said}, headers=WRITE)
            self.assertEqual((r.status, (await r.json())["last"]["answer"]), (200, said))
        self.assertEqual([m for m in marks.recent(self.db) if m["kind"] == "position"], [{"ts": seen, "kind": "position", "value": "right side"}])
        for bad in ({"ts": seen, "position": "upside down"}, {"ts": 5, "position": "back"}, {"position": "back"}):
            self.assertEqual((await self.page.post("/api/camera/answer", json=bad, headers=WRITE)).status, 400)

    async def test_the_screens_follow_the_names_of_the_foot_the_sock_was_on(self):
        self.night(1, "left", 4, "back", checks=3)
        self.night(0, "right", 4, "back", checks=3)
        now = int(time.time())
        self.db.run("INSERT INTO marks (ts, kind, value) VALUES (?, 'foot', 'right')", (now,))
        self.db.insert_many(rows_every(now - 60, 2, step=60, bp=4))
        self.assertIsNone((await self.get("/api/status"))["position"])
        r = await self.page.post("/api/position", json={"code": 4, "label": "right side", "foot": "right"}, headers=WRITE)
        self.assertEqual(r.status, 200)
        day = lambda back: (NIGHT - dt.timedelta(days=back)).isoformat()  # noqa: E731
        self.assertEqual([(await self.get(f"/api/night?date={day(n)}"))["bp_labels"] for n in (1, 0)], [{}, {"4": "right side"}])
        self.assertEqual((await self.get("/api/status"))["position"], "right side")
        self.assertEqual((await self.get("/api/position"))["by_foot"], {"left": {}, "right": {"4": "right side"}})


if __name__ == "__main__":
    unittest.main()
