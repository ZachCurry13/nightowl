import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from nightowl import liveinfo, prewake  # noqa: E402
from nightowl.db import DB  # noqa: E402

START = 1_000_000


def row(i, sleep, hr=110, mv=2):
    return dict(ts=START + i * 60, hr=hr, ox=98, sleep=sleep, movement=mv, battery=80, charging=0, base_on=1, bp=1, src="live")


class PreWakeTests(unittest.TestCase):
    def setUp(self):
        self.db = DB(":memory:")

    def test_lists_the_lead_up_to_a_waking(self):
        rows = [row(i, 15, mv=2) for i in range(60)] + [row(60 + i, 8, hr=130, mv=40) for i in range(10)] + [row(70 + i, 1, hr=140, mv=80) for i in range(6)] + [row(76, 15)]
        self.db.insert_many(rows)
        got = prewake.summary(self.db, START + 80 * 60)
        self.assertEqual(len(got), 1)
        w = got[0]
        self.assertEqual((w["start"], w["awake_min"]), (START + 70 * 60, 5))
        self.assertEqual(w["before"]["movement"], 2)
        self.assertEqual(w["lead"][0][0], -30 * 60)
        self.assertEqual(w["lead"][-1][2], 40)   # movement just before he woke

    def test_a_sock_put_on_awake_is_not_a_waking(self):
        self.db.insert_many([row(i, 1) for i in range(20)] + [row(20 + i, 15) for i in range(5)] + [row(25 + i, 1) for i in range(5)])
        self.assertEqual(prewake.summary(self.db, START + 40 * 60), [])

    def test_waking_count_is_unchanged(self):
        rows = [row(i, 15) for i in range(10)] + [row(10 + i, 1) for i in range(5)] + [row(15, 15)]
        self.assertEqual(liveinfo.wakings(rows), 1)
        self.assertEqual(len(liveinfo.waking_spans(rows)), 1)


if __name__ == "__main__":
    unittest.main()
