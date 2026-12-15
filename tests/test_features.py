"""Signal tests, insights, logs, reports, fast polling. Fakes only."""
import json
import logging
import os
import sys
import unittest
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from aiohttp.test_utils import TestClient, TestServer  # noqa: E402

from nightowl import collector as col  # noqa: E402
from nightowl import insights, logstore, reports, signal_test, stats  # noqa: E402
from nightowl.config import Config  # noqa: E402
from nightowl.db import DB  # noqa: E402
from nightowl.web import make_app  # noqa: E402
from tests.helpers import sign_in  # noqa: E402

UTC = ZoneInfo("UTC")
NOW = 1_800_000_000


def rows_every(start, count, step=30, **kw):
    return [{"ts": start + i * step, "signal": 40.0, "hr": 120.0, "sleep": 8, "bp": 4, **kw} for i in range(count)]


class SignalTestTests(unittest.TestCase):
    def setUp(self):
        self.db, self.status = DB(":memory:"), col.Status()
        self.addCleanup(self.db.close)

    def test_location_is_validated(self):
        self.assertEqual(signal_test.clean_location("  Living   room "), "Living room")
        for bad in ("", "   ", "<script>", "x" * 41, "-dash"):
            with self.assertRaises(signal_test.TestError, msg=bad):
                signal_test.clean_location(bad)

    def test_start_stop_and_one_at_a_time(self):
        tid = signal_test.start(self.db, self.status, "Nursery", 10, NOW)
        self.assertEqual(self.status.fast_until, NOW + 600)
        with self.assertRaises(signal_test.TestError):
            signal_test.start(self.db, self.status, "Den", 10, NOW + 5)
        with self.assertRaises(signal_test.TestError):
            signal_test.start(self.db, self.status, "Den", 7, NOW + 700)  # not an allowed length
        self.assertTrue(signal_test.stop(self.db, self.status, NOW + 100))
        self.assertEqual(self.status.fast_until, 0)
        self.assertIsNone(self.db.running_test(NOW + 101))
        self.assertEqual(self.db.list_tests()[0]["id"], tid)

    def test_result_counts_dropouts_and_coverage(self):
        good = signal_test.result(rows_every(NOW, 21), NOW, NOW + 600)
        self.assertEqual((good["dropouts"], good["coverage_pct"], good["avg"]), (0, 100, 40.0))
        gap = rows_every(NOW, 6) + rows_every(NOW + 450, 5)  # a 300 s hole after the sixth reading
        bad = signal_test.result(gap, NOW, NOW + 600)
        self.assertEqual(bad["dropouts"], 1)
        self.assertLess(bad["coverage_pct"], 60)

    def test_compare_prefers_fewer_dropouts_then_signal(self):
        def t(place, drops, avg):
            return {"valid": True, "location": place, "start": 0, "end": 3600, "dropouts": drops, "avg": avg, "min": avg - 5}
        out = signal_test.compare([t("Living room", 3, 50.0), t("Nursery", 0, 35.0), t("nursery", 0, 37.0)])
        self.assertEqual(out["best"], "Nursery")
        self.assertEqual(out["spots"][0]["tests"], 2)  # same spot, different capitalization
        self.assertIsNone(signal_test.compare([t("Only", 0, 40.0)])["best"])  # nothing to compare against
        self.assertEqual(signal_test.compare([{**t("X", 0, 1), "valid": False}])["spots"], [])

    def test_describe_marks_short_tests_invalid(self):
        self.db.insert_many([{"ts": NOW + i * 30, "signal": 40.0} for i in range(3)])
        tid = signal_test.start(self.db, self.status, "Den", 5, NOW)
        out = signal_test.describe(self.db, self.db.list_tests()[0], NOW + 200)
        self.assertEqual((out["id"], out["running"], out["valid"]), (tid, True, False))


class InsightTests(unittest.TestCase):
    def test_sleep_window_needs_a_long_unbroken_run(self):
        short = rows_every(NOW, 20)                                   # 10 minutes of sleep
        self.assertIsNone(stats.sleep_window(short))
        long = rows_every(NOW, 60) + rows_every(NOW + 5000, 5)        # 30 minutes, a hole, then a stub
        self.assertEqual(stats.sleep_window(long), (NOW, NOW + 59 * 30))

    def test_start_of_sleep_suggests_the_common_code(self):
        db = DB(":memory:")
        self.addCleanup(db.close)
        day = stats.current_night(NOW, UTC)
        start = stats.night_window(day, UTC)[0] + 8 * 3600
        db.insert_many(rows_every(start, 80, bp=4))
        got = insights.start_of_sleep_codes(db, day, UTC)
        self.assertEqual((got["suggestion"], got["nights"]), (4, 1))
        db2 = DB(":memory:")
        self.addCleanup(db2.close)
        db2.insert_many(rows_every(start, 80, hr=None, bp=7))        # not worn: ignored
        self.assertIsNone(insights.start_of_sleep_codes(db2, day, UTC)["suggestion"])

    def test_recent_codes_are_the_last_minutes_without_vitals(self):
        db = DB(":memory:")
        self.addCleanup(db.close)
        db.insert_many(rows_every(1000, 200, step=60, bp=4))
        got = insights.recent_codes(db, 1000 + 199 * 60, minutes=10)
        self.assertEqual(len(got), 11)
        self.assertEqual(got[-1][:2], [1000 + 199 * 60, 4])
        self.assertTrue(all(len(r) == 4 for r in got))

    def test_labels_are_checked_and_kept(self):
        db = DB(":memory:")
        self.addCleanup(db.close)
        self.assertEqual(insights.set_label(db, 4, "back"), {"4": "back"})
        self.assertEqual(insights.get_labels(db), {"4": "back"})
        with self.assertRaises(ValueError):
            insights.set_label(db, 4, "sideways")
        with self.assertRaises(ValueError):
            insights.set_label(db, "x", "back")

    def test_baseline_needs_enough_samples(self):
        db = DB(":memory:")
        self.addCleanup(db.close)
        day = stats.current_night(NOW, UTC)
        prev = stats.night_window(day - __import__("datetime").timedelta(days=1), UTC)[0] + 9 * 3600
        db.insert_many(rows_every(prev, 100, step=30))                 # about 50 minutes in one hour
        band = insights.baseline(db, day, UTC)
        self.assertTrue(band and all(b["lo"] <= b["hi"] for b in band))
        self.assertEqual(insights.baseline(DB(":memory:"), day, UTC), [])


class LogAndReportTests(unittest.TestCase):
    def setUp(self):
        self.db, self.status = DB(":memory:"), col.Status(state="ok")
        self.addCleanup(self.db.close)
        self.cfg = Config("me@example.com", "hunter2-secret", "world", 60, "/x", UTC, 8080, "u", "p")

    def test_scrub_hides_secrets_emails_and_tokens(self):
        text = logstore.scrub("login me@example.com hunter2-secret AAAAAAAAAAAAAAAAAAAAAAAAAAAA ok", ["hunter2-secret"])
        self.assertNotIn("hunter2", text)
        self.assertNotIn("me@example.com", text)
        self.assertNotIn("AAAA", text)
        self.assertIn("ok", text)

    def test_handler_stores_app_lines_and_warnings_only(self):
        import logging
        h = logstore.DBLogHandler(self.db, ["hunter2-secret"])
        mk = lambda name, lvl, msg: logging.LogRecord(name, lvl, "f", 1, msg, None, None)
        h.emit(mk("nightowl", logging.INFO, "started hunter2-secret"))
        h.emit(mk("aiohttp.access", logging.INFO, "GET / 200"))
        h.emit(mk("owletapi", logging.WARNING, "slow"))
        logs = self.db.recent_logs()
        self.assertEqual([x["msg"] for x in logs], ["started [hidden]", "slow"])

    def test_report_has_no_secrets_and_auto_reports_dedupe(self):
        self.db.add_log(NOW, "WARNING", "poll failed")
        rid = reports.create(self.cfg, self.db, self.status, NOW - 60, note="it is slow")
        text = json.dumps(self.db.get_report(rid))
        for secret in ("me@example.com", "hunter2-secret"):
            self.assertNotIn(secret, text)
        self.assertIn("poll failed", text)
        self.status.failures, self.status.state = 5, "error"
        reports.maybe_auto_report(self.cfg, self.db, self.status, NOW)
        reports.maybe_auto_report(self.cfg, self.db, self.status, NOW)
        auto = [r for r in self.db.list_reports() if r["kind"].startswith("auto")]
        self.assertEqual((len(auto), auto[0]["count"]), (1, 2))
        self.assertTrue(self.db.clear_report(auto[0]["id"]))
        self.assertFalse(self.db.clear_report(auto[0]["id"]))          # already cleared
        self.assertFalse([r for r in self.db.list_reports() if r["kind"].startswith("auto")])
        self.assertTrue(self.db.list_reports(include_cleared=True))

    def test_few_failures_open_no_report(self):
        self.status.failures = 4
        reports.maybe_auto_report(self.cfg, self.db, self.status, NOW)
        self.assertEqual(self.db.list_reports(), [])


class FakeReader:
    async def read(self):
        return {"ts": 1_999_999_990, "hr": 1.0, "alerts": ""}


class FastPollTests(unittest.IsolatedAsyncioTestCase):
    async def test_polls_at_the_fast_rate_only_during_a_test(self):
        db, st = DB(":memory:"), col.Status()
        self.addCleanup(db.close)
        c = col.Collector(60, FakeReader(), db, st, now=lambda: 2_000_000_000.0)
        slow = await c.step()
        st.fast_until = 2_000_000_100.0
        fast = await c.step()
        self.assertGreater(slow, 50)
        self.assertLessEqual(fast, 33)
        st.fast_until = 1_999_999_999.0
        self.assertGreater(await c.step(), 50)

    async def test_failure_hook_runs_and_cannot_break_polling(self):
        class Boom:
            async def read(self):
                raise RuntimeError("x")
        calls = []
        def hook():
            calls.append(1)
            raise ValueError("hook broke")
        c = col.Collector(60, Boom(), DB(":memory:"), col.Status(), on_fail=hook)
        self.assertGreater(await c.step(), 0)
        self.assertEqual(calls, [1])


WRITE = {"X-NightOwl": "1"}


class ApiTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.db, self.status = DB(":memory:"), col.Status(state="ok")
        cfg = Config("me@example.com", "pw", "world", 60, "/x", UTC, 8080, "u", "p")
        self.client = TestClient(TestServer(make_app(cfg, self.db, self.status, 1.0)))
        await self.client.start_server()
        await sign_in(self.client)

    async def asyncTearDown(self):
        await self.client.close()
        self.db.close()

    async def test_changes_need_the_custom_header(self):
        r = await self.client.post("/api/tests", json={"location": "Nursery", "minutes": 10})
        self.assertEqual(r.status, 403)

    async def test_signal_test_flow(self):
        r = await self.client.post("/api/tests", json={"location": "Nursery", "minutes": 10}, headers=WRITE)
        self.assertEqual(r.status, 200)
        self.assertGreater(self.status.fast_until, 0)
        again = await self.client.post("/api/tests", json={"location": "Den", "minutes": 10}, headers=WRITE)
        self.assertEqual(again.status, 400)
        bad = await self.client.post("/api/tests", json={"location": "<b>", "minutes": 10}, headers=WRITE)
        self.assertEqual(bad.status, 400)
        data = await (await self.client.get("/api/tests")).json()
        self.assertTrue(data["tests"][0]["running"])
        stopped = await (await self.client.post("/api/tests/stop", headers=WRITE)).json()
        self.assertTrue(stopped["stopped"])

    async def test_position_and_night_extras(self):
        r = await self.client.post("/api/position", json={"code": 4, "label": "back"}, headers=WRITE)
        self.assertEqual((await r.json())["labels"], {"4": "back"})
        bad = await self.client.post("/api/position", json={"code": 4, "label": "nope"}, headers=WRITE)
        self.assertEqual(bad.status, 400)
        night = await (await self.client.get("/api/night?date=2026-12-01")).json()
        self.assertEqual(night["bp_labels"], {"4": "back"})
        self.assertIn("band", night)
        pos = await (await self.client.get("/api/position")).json()
        self.assertEqual(pos["labels"], {"4": "back"})

    async def test_report_download_and_clear(self):
        r = await self.client.post("/api/reports", json={"note": "chart looks wrong"}, headers=WRITE)
        rid = (await r.json())["id"]
        dl = await self.client.get(f"/api/reports/{rid}")
        self.assertIn("attachment", dl.headers["Content-Disposition"])
        body = await dl.json()
        self.assertEqual((body["note"], body["status"]), ("chart looks wrong", "open"))
        self.assertIn("app_version", body["bundle"])
        done = await (await self.client.post(f"/api/reports/{rid}/clear", headers=WRITE)).json()
        self.assertTrue(done["cleared"])
        self.assertEqual(await (await self.client.get("/api/reports")).json(), [])
        self.assertEqual((await self.client.get("/api/reports/999")).status, 404)
        self.assertEqual((await self.client.get("/api/reports/abc")).status, 400)

    async def test_trends_carry_bedtime_fields(self):
        data = await (await self.client.get("/api/trends?days=2")).json()
        self.assertIn("bed_min", data[0])


if __name__ == "__main__":
    unittest.main()


class ReportClientTests(unittest.TestCase):
    def test_client_details_are_filtered_and_scrubbed(self):
        got = reports.clean_client({
            "tab": "night", "ua": "Mozilla/5.0 " + "word " * 80, "screen": "375x812 @3", "theme": "day", "online": True,
            "errors": ["boom at app.js:1 token AAAAAAAAAAAAAAAAAAAAAAAAAAAA ok"] * 9, "password": "hunter2", "evil": "x"})
        self.assertEqual(set(got), {"tab", "ua", "screen", "theme", "online", "errors"})   # unknown keys are dropped
        self.assertEqual(len(got["ua"]), 200)
        self.assertEqual(len(got["errors"]), 5)
        self.assertNotIn("AAAA", got["errors"][0])
        for bad in (None, "text", 5, [1]):
            self.assertEqual(reports.clean_client(bad), {})
        self.assertNotIn("online", reports.clean_client({"online": "yes"}))

    def test_report_bundle_carries_client_and_stays_secret_free(self):
        db, cfg = DB(":memory:"), Config("me@example.com", "hunter2-secret", "world", 60, "/x", UTC, 8080, "u", "p")
        self.addCleanup(db.close)
        rid = reports.create(cfg, db, col.Status(state="ok"), NOW - 5, "slow", client=reports.clean_client({"tab": "live", "errors": ["oops"]}))
        text = json.dumps(db.get_report(rid))
        self.assertIn('\\"tab\\": \\"live\\"', text)
        self.assertNotIn("hunter2", text)
        self.assertNotIn("me@example.com", text)


class FrontEndWiringTests(unittest.TestCase):
    """The browser code cannot run here; guard against the mistakes that already happened once."""
    base = os.path.join(os.path.dirname(__file__), "..", "src", "nightowl", "static")

    def test_no_leftover_login_role_checks(self):            # the login role was removed; checking it hid the Signal and report forms
        for name in sorted(os.listdir(self.base)):
            if name.endswith(".js"):
                text = open(os.path.join(self.base, name), encoding="utf-8").read()
                self.assertNotRegex(text, r"\.role\b|role\s*===", name)

    def test_report_button_and_dialog_exist(self):
        html = open(os.path.join(self.base, "index.html"), encoding="utf-8").read()
        for needle in ('id="report-btn"', 'id="report-top"', 'id="report"'):
            self.assertIn(needle, html)
        self.assertIn("Copy report", open(os.path.join(self.base, "report.js"), encoding="utf-8").read())

    def test_height_only_resize_does_not_rebuild_the_page(self):   # the phone keyboard opening wiped typed text and checkboxes
        text = open(os.path.join(self.base, "app.js"), encoding="utf-8").read()
        self.assertIn("innerWidth === lastWidth", text)


class LogWhyTests(unittest.TestCase):
    def test_an_error_line_says_what_went_wrong_and_where(self):
        db = DB(":memory:")
        log = logging.getLogger("whytest")
        log.setLevel(logging.INFO)
        log.addHandler(logstore.DBLogHandler(db, []))
        try:
            raise ConnectionResetError("peer closed")
        except ConnectionResetError:
            log.exception("Error handling request from 10.0.0.1")
        text = db.rows("SELECT msg FROM logs")[0]["msg"]
        self.assertIn("Error handling request from 10.0.0.1 [ConnectionResetError: peer closed at test_features.py:", text)


class ThemeNameTests(unittest.TestCase):
    def test_every_theme_defines_the_same_names_and_the_readme_lists_them(self):
        import re
        folder = os.path.join(os.path.dirname(__file__), "..", "themes")
        names = {f: set(re.findall(r"(--[a-z0-9-]+)\s*:", open(os.path.join(folder, f), encoding="utf-8").read()))
                 for f in os.listdir(folder) if f.endswith(".css")}
        base = names["night.css"]
        self.assertIn("--tonal-button", base)
        readme = open(os.path.join(folder, "README.md"), encoding="utf-8").read()
        for f, got in names.items():
            self.assertEqual(got, base, f)
        for name in base:
            self.assertIn(f"`{name}`", readme)
