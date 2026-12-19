import unittest

from nightowl import stretches


def rows(pattern):
    """pattern: list of (sleep_code, minutes); one reading a minute."""
    out, t = [], 1_700_000_000
    for code, mins in pattern:
        for _ in range(mins):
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


if __name__ == "__main__":
    unittest.main()


class ExtrasTest(unittest.TestCase):
    def test_wakings_and_awake_minutes(self):
        r = stretches.of(rows([(15, 120), (1, 10), (8, 60)]))
        self.assertEqual(r["wakings"], 1)
        self.assertAlmostEqual(r["awake_min"], 10, delta=3)
