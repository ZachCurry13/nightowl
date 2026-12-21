import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from nightowl import estimate, marks, scoring  # noqa: E402
from nightowl.db import DB  # noqa: E402

T0 = 2_000_000


def row(i, sleep, hr=100, mv=1, bp=2):
    return dict(ts=T0 + i * 60, hr=hr, ox=98, sleep=sleep, movement=mv, battery=80, charging=0, base_on=1, bp=bp, src="live")


class MarkTests(unittest.TestCase):
    def setUp(self):
        self.db = DB(":memory:")

    def test_add_back_date_and_undo(self):
        marks.add(self.db, "asleep", "", 5, T0)
        marks.add(self.db, "position", "tummy", 0, T0 + 60)
        got = marks.recent(self.db)
        self.assertEqual([(m["kind"], m["value"]) for m in got], [("position", "tummy"), ("asleep", "")])
        self.assertEqual(marks.between(self.db, 0, T0 + 10**6)[0]["ts"], T0 - 300)
        self.assertTrue(marks.undo(self.db))
        self.assertEqual(len(marks.recent(self.db)), 1)

    def test_bad_marks_are_refused(self):
        for args in (("nap", "", 0), ("position", "upside down", 0), ("woke", "", 7)):
            with self.assertRaises(ValueError):
                marks.add(self.db, *args, T0)
        self.assertEqual(marks.recent(self.db), [])

    def test_each_change_bumps_the_chart_cache_key(self):
        marks.add(self.db, "woke", "", 0, T0)
        first = self.db.get_meta("marks_rev")
        self.assertTrue(first)


LV = (100.0, 140.0)   # asleep 100, awake 140: low means 116 or less


class EstimateTests(unittest.TestCase):
    def test_a_calm_low_heart_rate_overrides_an_awake_flag_only_after_a_while(self):
        rows = [row(i, 1, hr=105, mv=2) for i in range(6)]
        self.assertEqual(estimate.label_rows(rows, LV), ["asleep"] * 6)
        short = [row(i, 1, hr=105, mv=2) for i in range(4)]
        self.assertEqual(estimate.label_rows(short, LV), [None] * 4)

    def test_movement_means_awake_even_if_the_sock_says_asleep(self):
        rows = [row(i, 15, hr=100, mv=40) for i in range(4)]
        self.assertEqual(estimate.label_rows(rows, LV), ["awake"] * 4)

    def test_high_heart_rate_while_the_sock_says_awake_stays_awake(self):
        self.assertEqual(estimate.label_rows([row(i, 1, hr=135, mv=2) for i in range(6)], LV), ["awake"] * 6)

    def test_one_restless_reading_is_not_a_waking(self):
        rows = [row(i, 15, hr=100, mv=1) for i in range(5)] + [row(5, 1, hr=130, mv=30)] + [row(6 + i, 15, hr=100, mv=1) for i in range(5)]
        got = estimate.label_rows(rows, LV)
        self.assertEqual(got[5], None)
        self.assertEqual(got[0], "asleep")

    def test_without_known_levels_the_sock_flag_still_needs_calm(self):
        self.assertEqual(estimate.label_rows([row(i, 15, mv=1) for i in range(4)], None), ["asleep"] * 4)
        self.assertEqual(estimate.label_rows([row(i, 1, mv=1) for i in range(8)], None), ["awake"] * 8)


class ScoringTests(unittest.TestCase):
    def test_lag_to_agree_and_position_codes(self):
        db = DB(":memory:")
        db.insert_many([row(i, 1, hr=105, mv=1, bp=4) for i in range(5)] + [row(5 + i, 15, hr=100, mv=1, bp=4) for i in range(30)])
        marks.add(db, "asleep", "", 0, T0)
        marks.add(db, "position", "left side", 0, T0 + 600)
        got = scoring.scores(db, T0 + 3600)
        self.assertEqual(got["sleep"]["sock"]["asleep"], {"marks": 1, "agreed": 1, "median_lag_min": 5.0})
        self.assertEqual(got["position_codes"]["left side"], {"4": 4})


if __name__ == "__main__":
    unittest.main()


class FeedingFootTest(unittest.TestCase):
    def test_feeding_is_awake_until_done(self):
        import tempfile, pathlib
        from nightowl import feeding, marks
        from nightowl.db import DB
        with tempfile.TemporaryDirectory() as d:
            db = DB(str(pathlib.Path(d) / "x.db"))
            rows = [{"ts": 1000 + 60 * i, "sleep": 15} for i in range(30)]
            marks.add(db, "feeding", "", 0, 1000 + 60 * 5)
            marks.add(db, "fed", "", 0, 1000 + 60 * 10)
            out = feeding.apply(db, rows)
            self.assertEqual([r["sleep"] for r in out[:4]], [15] * 4)
            self.assertEqual({r["sleep"] for r in out[5:11]}, {1})
            self.assertEqual({r["sleep"] for r in out[12:]}, {15})
            self.assertEqual(rows[6]["sleep"], 15)   # the input is not changed

    def test_every_total_counts_a_feeding_the_same_way(self):
        import datetime as dt
        from nightowl import changes, liveinfo, marks, review, stats
        from nightowl.db import DB
        db, tz, today = DB(":memory:"), dt.timezone.utc, dt.date(2026, 12, 14)
        self.addCleanup(db.close)
        for back in range(14):   # two weeks of nights, five hours asleep by the sock, with one feeding noted by hand in each
            t0 = stats.night_window(today - dt.timedelta(days=back), tz)[0] + 9 * 3600
            db.insert_many([{"ts": t0 + 60 * i, "hr": 120, "ox": 98, "sleep": 15, "movement": 1, "charging": 0} for i in range(301)])
            marks.add(db, "feeding", "", 0, t0 + 3600)
            marks.add(db, "fed", "", 0, t0 + 3600 + 30 * 60)
        want = stats.night(db, today, tz)["summary"]["asleep_min"]
        self.assertAlmostEqual(want, 300 - 31, delta=1)
        self.assertEqual(stats.trends(db, 1, today, tz)[0]["asleep_min"], want)
        self.assertEqual(review.month_review(db, 2026, 12, tz)["longest"]["value"], want)                      # these three used to count the feeding as sleep
        self.assertEqual(next(i for i in changes.compare(db, today, tz)["items"] if i["key"] == "asleep_min")["now"], want)
        self.assertEqual(liveinfo.last_night(db, stats.night_window(today, tz)[1] + 60, tz)["asleep_min"], want)

    def test_foot_tap_wins(self):
        import datetime as dt, tempfile, pathlib
        from nightowl import insights, marks, stats
        from nightowl.db import DB
        with tempfile.TemporaryDirectory() as d:
            db = DB(str(pathlib.Path(d) / "x.db"))
            tz, day = dt.timezone.utc, dt.date(2026, 12, 14)
            date_rule = insights.foot_of(db, day, tz)
            other = "right" if date_rule == "left" else "left"
            db.run("INSERT INTO marks (ts, kind, value) VALUES (?, 'foot', ?)", (stats.night_window(day, tz)[0] + 3600, other))
            self.assertEqual(insights.foot_of(db, day, tz), other)
            with self.assertRaises(ValueError):
                marks.add(db, "foot", "up", 0, 1.0)
