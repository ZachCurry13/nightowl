"""Guided position test, field activity and the foot rule. Fakes only."""
import datetime as dt
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from nightowl import fieldactivity, insights, notes, positiontest as pt  # noqa: E402
from nightowl.db import DB  # noqa: E402


class Status:
    fast_until = 0


def reading(ts, bp, **vit):
    return {"ts": ts, "hr": 120.0, "bp": bp, "sleep": 8, "raw": json.dumps({"bp": bp, "hr": 120, **vit})}


class PositionTestTests(unittest.TestCase):
    def setUp(self):
        self.db = DB(":memory:")
        self.addCleanup(self.db.close)
        self.st = Status()

    def test_start_validates_and_turns_fast_polling_on_and_off(self):
        with self.assertRaises(pt.TestError):
            pt.start(self.db, self.st, "middle", 90, 1000)
        with self.assertRaises(pt.TestError):
            pt.start(self.db, self.st, "left", 5, 1000)
        pt.start(self.db, self.st, "left", 90, 1000)
        self.assertGreater(self.st.fast_until, 1000)
        with self.assertRaises(pt.TestError):
            pt.start(self.db, self.st, "left", 90, 1001)       # already running
        self.assertTrue(pt.finish(self.db, self.st, 1100))
        self.assertEqual(self.st.fast_until, 0)

    def test_ready_waits_for_each_step_to_finish(self):
        pt.start(self.db, self.st, "right", 60, 1000)
        pt.ready(self.db, 1010)
        with self.assertRaises(pt.TestError):
            pt.ready(self.db, 1030)                             # step one still running
        run = pt.ready(self.db, 1080)
        self.assertEqual([s["start"] for s in run["steps"][:3]], [1010, 1080, None])

    def test_a_clear_code_and_the_time_it_changed_are_found(self):
        pt.start(self.db, self.st, "left", 180, 1000)
        pt.ready(self.db, 1100)
        rows = [reading(1090, 4, mv=0), reading(1105, 4, mv=0)] + [reading(1150 + 30 * i, 7, mv=3) for i in range(6)]
        self.db.insert_many([{**r} for r in rows])
        s = pt.analyze(self.db, pt.runs(self.db)[-1])["steps"][0]
        self.assertEqual((s["top"], s["clear"], s["code_before"]), (7, True, 4))      # first 45 s ignored
        self.assertEqual(s["code_changed_after_s"], 50)
        self.assertEqual(s["fields_changed_after_s"].get("mv"), 50)
        self.assertNotIn("hr", s["fields_changed_after_s"])

    def test_a_mixed_step_is_not_called_clear(self):
        pt.start(self.db, self.st, "left", 180, 1000)
        pt.ready(self.db, 1100)
        self.db.insert_many([reading(1150 + i * 30, c) for i, c in enumerate([1, 4, 1, 4, 11, 4])])
        self.assertFalse(pt.analyze(self.db, pt.runs(self.db)[-1])["steps"][0]["clear"])

    def test_moving_readings_and_too_few_readings_do_not_count(self):
        pt.start(self.db, self.st, "left", 180, 1000)
        pt.ready(self.db, 1100)
        self.db.insert_many([{**reading(1150 + i * 30, 1), "movement": 40} for i in range(4)] + [reading(1290, 6), reading(1300, 6)])
        s = pt.analyze(self.db, pt.runs(self.db)[-1])["steps"][0]
        self.assertEqual((s["codes"], s["moving"], s["clear"]), ({"6": 2}, 4, False))   # code 1 was movement; two calm readings are too few

    def test_the_same_position_twice_is_compared(self):
        pt.start(self.db, self.st, "right", 120, 1000)
        run = pt.runs(self.db)[-1]
        for i, name in ((0, "On the back"), (5, "On his back again")):
            run["steps"][i]["start"] = 1000 + 1000 * i
        pt._save(self.db, [run])
        self.db.insert_many([reading(1050 + 20 * i, 4) for i in range(6)] + [reading(6050 + 20 * i, 4) for i in range(6)])
        self.assertEqual(pt.analyze(self.db, pt.runs(self.db)[-1])["repeats"], {"On the back": [4, 4]})


class ActivityAndFootTests(unittest.TestCase):
    def test_field_activity_tells_moving_from_constant_fields(self):
        db = DB(":memory:")
        self.addCleanup(db.close)
        db.insert_many([reading(1000 + i * 30, 4, hw=2, st=i // 2) for i in range(10)])
        a = fieldactivity.activity(db, 1000 + 9 * 30, hours=1)
        self.assertEqual(a["median_gap_s"], 30)
        self.assertEqual(a["fields"]["hw"]["changed_share"], 0)
        self.assertGreater(a["fields"]["st"]["changed_share"], 0.3)

    def test_foot_follows_the_date_unless_a_tag_says_otherwise(self):
        db = DB(":memory:")
        self.addCleanup(db.close)
        odd, even = dt.date(2026, 12, 14), dt.date(2026, 12, 15)   # the night is named by its evening; its morning date decides
        self.assertEqual((insights.foot_of(db, odd), insights.foot_of(db, even)), ("left", "right"))
        notes.save(db, odd.isoformat(), ["right foot"], "")
        self.assertEqual(insights.foot_of(db, odd), "right")


if __name__ == "__main__":
    unittest.main()
