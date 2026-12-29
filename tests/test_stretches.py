import datetime as dt
import unittest

from nightowl import rhythm, stats, stretches
from nightowl.db import DB

HOLE = "hole"


def rows(pattern):
    """pattern: list of (sleep_code, minutes); one reading a minute, none in a HOLE."""
    out, t = [], 1_700_000_000
    for code, mins in pattern:
        for _ in range(mins):
            if code != HOLE:
                out.append({"ts": t, "sleep": code})
            t += 60
    return out


class StretchTest(unittest.TestCase):
    def test_cut_at_waking(self):
        r = stretches.of(rows([(15, 120), (1, 10), (8, 60)]))
        self.assertEqual(r["count"], 2)
        self.assertAlmostEqual(r["avg_min"], 89.5, delta=1.5)
        self.assertAlmostEqual(r["longest_min"], 119, delta=1.5)

    def test_short_blip_does_not_cut(self):
        self.assertEqual(stretches.of(rows([(15, 60), (1, 2), (15, 60)]))["count"], 1)

    def test_no_sleep(self):
        self.assertIsNone(stretches.of(rows([(1, 60)])))

    def test_wakings_and_awake_minutes(self):
        r = stretches.of(rows([(15, 120), (1, 10), (8, 60)]))
        self.assertEqual((r["wakings"], r["breaks"]), (1, 0))
        self.assertAlmostEqual(r["awake_min"], 10, delta=3)


class NoReadingTest(unittest.TestCase):
    """3 hours asleep, something for a while, 2 h 15 m asleep: the longest stretch is 3 hours unless the baby was seen asleep all along."""
    def night(self, *middle):
        return stretches.of(rows([(1, 20), (8, 180), *middle, (15, 135), (1, 10), (8, 60)]))

    def test_sleep_on_both_sides_of_a_gap_is_not_one_stretch(self):
        for name, middle in {"no sleep state (sock off or charging)": [(0, 35)], "no value at all": [(None, 35)], "no readings": [(HOLE, 35)], "awake and no state in turns": [(1, 2), (0, 1)] * 11 + [(1, 2)]}.items():
            with self.subTest(name):
                r = self.night(*middle)
                self.assertAlmostEqual(r["longest_min"], 180, delta=1)   # it used to say 5 h 15 m
                self.assertEqual((r["count"], r["wakings"], r["breaks"]), (3, 1, 1))

    def test_the_longest_stretch_says_when_it_was(self):
        start = 1_700_000_000 + 20 * 60
        for middle in [(1, 35)], [(0, 35)], [(HOLE, 35)]:
            a, b = self.night(*middle)["longest"]
            self.assertEqual(a, start)
            self.assertAlmostEqual(b, start + 180 * 60, delta=60)
        a, b = stretches.of(rows([(8, 60), (0, 30), (8, 150)]))["longest"]
        self.assertEqual(a, 1_700_000_000 + 90 * 60)                     # the later one, when that is the longest

    def test_a_short_hiccup_does_not_cut(self):
        for middle in [(0, 5)], [(HOLE, 4)], [(1, 2)]:
            r = self.night(*middle)
            self.assertEqual((r["count"], r["breaks"]), (2, 0))
            self.assertAlmostEqual(r["longest_min"], 315, delta=5)

    def test_the_stretches_still_add_up_to_the_time_asleep(self):
        for middle in [(1, 35)], [(0, 35)], [(HOLE, 35)], [(0, 3), (1, 2), (HOLE, 9), (8, 1), (HOLE, 7)]:
            night = rows([(8, 180), *middle, (15, 135)])
            r = stretches.of(night)
            self.assertAlmostEqual(r["avg_min"] * r["count"], stats.asleep_minutes(night), delta=0.5)

    def test_the_trends_page_uses_the_same_rule(self):
        tz, db = dt.timezone.utc, DB(":memory:")
        for i in range(rhythm.MIN_NIGHTS):
            evening = int(dt.datetime(2026, 12, 1 + i, 20, tzinfo=tz).timestamp())
            db.insert_many([{**r, "ts": evening + r["ts"] - 1_700_000_000, "src": "live"} for r in rows([(8, 180), (0, 35), (15, 135)])])
        self.assertAlmostEqual(rhythm.summary(db, dt.date(2026, 12, 4), tz)["longest_median"], 180, delta=1)


if __name__ == "__main__":
    unittest.main()
