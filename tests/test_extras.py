"""Notes, what changed, skin check, export/import, nudges, MQTT, sock choice. Fakes only; sockets on loopback."""
import asyncio
import datetime as dt
import os
import shutil
import subprocess
import sys
import time
import unittest
from unittest import mock
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from aiohttp.test_utils import TestClient, TestServer  # noqa: E402

from nightowl import changes, mqtt, notes, nudges, skin, stats  # noqa: E402
from nightowl import collector as col  # noqa: E402
from nightowl import config  # noqa: E402
from nightowl.config import Config  # noqa: E402
from nightowl.db import DB  # noqa: E402
from nightowl.web import make_app  # noqa: E402
from tests.helpers import WRITE, sign_in  # noqa: E402

UTC = ZoneInfo("UTC")
TODAY = stats.current_night(time.time(), UTC)


def seed(db, days_back, hours=4, hr=120.0, bed=21):
    start = stats.night_window(TODAY - dt.timedelta(days=days_back), UTC)[0] + (bed - 12) * 3600
    db.insert_many([{"ts": start + i * 30, "hr": hr, "ox": 97.0, "sleep": 8, "movement": 1, "bp": 4, "skin": 33, "battery": 80, "charging": 0} for i in range(hours * 120)])


class PureTests(unittest.TestCase):
    def setUp(self):
        self.db = DB(":memory:")
        self.addCleanup(self.db.close)

    def test_notes_save_replace_clear_and_validate(self):
        got = notes.save(self.db, "2026-12-01", ["Teething", "teething", " sick "], "ear pulling")
        self.assertEqual(got["2026-12-01"], {"tags": ["teething", "sick"], "note": "ear pulling"})
        notes.save(self.db, "2026-12-01", [], "")
        self.assertEqual(notes.get(self.db, "2026-12-01", "2026-12-31"), {})
        for bad in (("nope", [], ""), ("2026-12-01", "x", "")):
            with self.assertRaises(ValueError):
                notes.save(self.db, *bad)

    def test_changes_need_enough_nights_then_flag_big_shifts(self):
        seed(self.db, 1)
        self.assertFalse(changes.compare(self.db, TODAY, UTC)["enough"])
        for d in range(0, 7):
            seed(self.db, d, hr=118.0, bed=21)
        for d in range(7, 14):
            seed(self.db, d, hr=128.0, bed=20)
        out = changes.compare(self.db, TODAY, UTC)
        self.assertTrue(out["enough"])
        by = {i["key"]: i for i in out["items"]}
        self.assertTrue(by["avg_hr"]["notable"] and by["avg_hr"]["diff"] < 0)
        self.assertTrue(by["bed_min"]["notable"])

    def test_skin_units_match_a_thermometer(self):
        self.assertEqual(skin.matches(37, 98.6), ["celsius"])
        self.assertEqual(skin.matches(986, 98.6), ["fahrenheit_tenths"])
        self.assertEqual(skin.matches(10, 98.6), [])

    def test_nudge_rules(self):
        now = 10_000
        self.assertEqual(nudges.due(None, now), {})
        self.assertEqual(nudges.due({"ts": now, "battery": 15, "charging": 1}, now), {})           # on the dock: quiet
        self.assertEqual(set(nudges.due({"ts": now, "battery": 15, "charging": 0}, now)), {"battery"})
        self.assertEqual(set(nudges.due({"ts": now - 3600, "battery": 90, "charging": 0}, now)), {"silent"})
        for bad in ("ftp://x", "http://169.254.169.254/x", "https://user:pw@x.com/t", "nonsense"):
            with self.assertRaises(ValueError, msg=bad):
                nudges.clean_url(bad)

    def test_mqtt_packets(self):
        self.assertEqual(mqtt.publish_packet("a/b", "hi")[:2], bytes([0x30, 7]))
        self.assertEqual(mqtt.connect_packet("c")[0], 0x10)
        self.assertEqual(len(mqtt.discovery("p")), len(mqtt.FIELDS) + 1)   # plus the asleep sensor

    def test_config_for_sock_and_mqtt(self):
        base = {"NIGHTOWL_USERNAME": "u", "NIGHTOWL_PASSWORD": "p"}
        c = config.load({**base, "OWLET_SOCK": "2", "NIGHTOWL_MQTT_HOST": "192.168.1.9", "NIGHTOWL_MQTT_PREFIX": "baby/room"})
        self.assertEqual((c.sock_number, c.mqtt_host, c.mqtt_prefix, c.mqtt_port), (2, "192.168.1.9", "baby/room", 1883))
        with self.assertRaises(config.ConfigError):
            config.load({**base, "NIGHTOWL_MQTT_PREFIX": "bad prefix!"})


class AsyncTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.db = DB(":memory:")
        seed(self.db, 1)
        cfg = Config("me@example.com", "pw", "world", 60, "/x", UTC, 8080, "u", "p")
        self.client = TestClient(TestServer(make_app(cfg, self.db, col.Status(), 1.0)))
        await self.client.start_server()
        await sign_in(self.client)

    async def asyncTearDown(self):
        await self.client.close()
        self.db.close()

    async def test_notes_routes(self):
        d = (TODAY - dt.timedelta(days=1)).isoformat()
        r = await self.client.post("/api/notes", json={"date": d, "tags": ["sick"], "note": "x"}, headers=WRITE)
        self.assertEqual(r.status, 200)
        got = await (await self.client.get(f"/api/notes?from={d}&to={d}")).json()
        self.assertEqual(got[d]["tags"], ["sick"])
        self.assertEqual((await self.client.post("/api/notes", json={"date": "bad"}, headers=WRITE)).status, 400)
        self.assertEqual((await self.client.post("/api/notes", json={"date": d})).status, 403)

    async def test_export_import_and_backup(self):
        text = await (await self.client.get("/api/export/readings.csv")).text()
        self.assertEqual(text.splitlines()[0].split(",")[0], "ts")
        other = DB(":memory:")
        cfg = Config("me@example.com", "pw", "world", 60, "/x", UTC, 8080, "u", "p")
        c2 = TestClient(TestServer(make_app(cfg, other, col.Status(), 1.0)))
        await c2.start_server()
        await sign_in(c2)
        r = await (await c2.post("/api/import/readings", data=text.encode(), headers=WRITE)).json()
        self.assertEqual(r["added"], r["read"])
        again = await (await c2.post("/api/import/readings", data=text.encode(), headers=WRITE)).json()
        self.assertEqual(again["added"], 0)                                           # merging twice adds nothing
        self.assertEqual((await c2.post("/api/import/readings", data=b"nonsense", headers=WRITE)).status, 400)
        await c2.close()
        other.close()
        self.assertTrue((await (await self.client.get("/api/export/backup.db")).read()).startswith(b"SQLite format 3"))

    async def test_skin_check_and_unit(self):
        self.assertEqual((await self.client.post("/api/skin", json={"fahrenheit": 91.4}, headers=WRITE)).status, 400)   # no recent worn reading
        self.db.insert_many([{"ts": int(time.time()), "hr": 120.0, "skin": 33}])
        r = await (await self.client.post("/api/skin", json={"fahrenheit": 91.4}, headers=WRITE)).json()   # 33 C = 91.4 F
        self.assertEqual(r["matches"], ["celsius"])
        self.assertEqual((await (await self.client.post("/api/skin", json={"unit": "celsius"}, headers=WRITE)).json())["unit"], "celsius")
        self.assertTrue((await (await self.client.get("/api/skin")).json())["confirmed"])
        self.assertEqual((await self.client.post("/api/skin", json={"unit": "kelvin"}, headers=WRITE)).status, 400)

    async def test_nudge_settings_hide_the_address_and_send_once(self):
        r = await self.client.post("/api/nudges", json={"on": True}, headers=WRITE)
        self.assertEqual(r.status, 200)                                               # the bell and phones need no address
        s = await (await self.client.post("/api/nudges", json={"url": "https://ntfy.example.com/secret-topic", "on": True, "battery": 25}, headers=WRITE)).json()
        self.assertNotIn("secret-topic", str(s))
        self.assertEqual((await self.client.post("/api/nudges", json={"battery": 1}, headers=WRITE)).status, 400)
        self.db.insert_many([{"ts": int(time.time()), "hr": None, "battery": 10, "charging": 0}])
        sent = []

        async def fake_send(url, message, urgent=False):
            sent.append((url, message))
        with mock.patch.object(nudges, "send", fake_send):
            n = nudges.Nudger(self.db)
            self.assertEqual(await n.tick(), ["battery"])
            self.assertEqual(await n.tick(), [])                                      # not repeated
        self.assertEqual(len(sent), 1)
        self.assertNotIn("heart", sent[0][1].lower())

    async def test_mqtt_publish_to_a_local_fake_broker(self):
        got = []

        async def broker(reader, writer):
            await reader.readexactly(2)
            data = await reader.read(4096)
            got.append(data)
            writer.write(b"\x20\x02\x00\x00")
            await writer.drain()
            got.append(await reader.read(4096))
            writer.close()

        server = await asyncio.start_server(broker, "127.0.0.1", 0)
        port = server.sockets[0].getsockname()[1]
        await mqtt.publish("127.0.0.1", port, "", "", [("nightowl/state", '{"hr": 1}', True)])
        await asyncio.sleep(0.2)
        server.close()
        self.assertIn(b"nightowl/state", got[1])
        with self.assertRaises(ValueError):
            await mqtt.publish("8.8.8.8", 1883, "", "", [])                           # not on your own network


class WebPushTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        import tempfile
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = DB(":memory:")
        cfg = Config("me@example.com", "pw", "world", 60, self.tmp.name, UTC, 8080, "u", "p")
        self.client = TestClient(TestServer(make_app(cfg, self.db, col.Status(), 1.0)))
        await self.client.start_server()
        await sign_in(self.client)

    async def asyncTearDown(self):
        await self.client.close()
        self.db.close()

    def phone(self):
        from cryptography.hazmat.primitives.asymmetric import ec
        from nightowl import webpush as w
        key, auth = ec.generate_private_key(ec.SECP256R1()), os.urandom(16)
        return key, auth, {"endpoint": "https://fcm.googleapis.com/fcm/send/abc", "keys": {"p256dh": w.b64(w.public_bytes(key)), "auth": w.b64(auth)}}

    def test_encryption_round_trip_and_vapid(self):
        from nightowl import webpush as w
        key, auth, _ = self.phone()
        self.assertEqual(w.decrypt(w.encrypt(b"hello", w.public_bytes(key), auth), key, auth), b"hello")
        with self.assertRaises(ValueError):
            w.encrypt(b"x" * 4000, w.public_bytes(key), auth)
        header = w.vapid_header(w.load_or_make_key(self.tmp.name), "https://fcm.googleapis.com/x")
        self.assertTrue(header.startswith("vapid t=") and ", k=" in header)
        self.assertEqual(oct(os.stat(os.path.join(self.tmp.name, "vapid.pem")).st_mode & 0o777), "0o600")

    def test_only_browser_push_services_are_allowed(self):
        from nightowl import webpush as w
        for ok in ("https://fcm.googleapis.com/x", "https://web.push.apple.com/x", "https://updates.push.services.mozilla.com/x"):
            self.assertTrue(w.allowed_endpoint(ok), ok)
        for bad in ("http://fcm.googleapis.com/x", "https://evil.example.com/x", "https://fcm.googleapis.com.evil.com/x", "https://u:p@fcm.googleapis.com/x", "https://127.0.0.1/x"):
            self.assertFalse(w.allowed_endpoint(bad), bad)

    async def test_subscribe_test_and_bell(self):
        state = await (await self.client.get("/api/push/state")).json()
        self.assertTrue(state["key"])
        _, _, sub = self.phone()
        self.assertEqual((await self.client.post("/api/push/subscribe", json=sub)).status, 403)         # needs the header
        self.assertEqual((await self.client.post("/api/push/subscribe", json=sub, headers=WRITE)).status, 200)
        bad = {**sub, "endpoint": "https://evil.example.com/x"}
        self.assertEqual((await self.client.post("/api/push/subscribe", json=bad, headers=WRITE)).status, 400)
        calls = []

        async def fake(key, s, message, urgent, ttl):
            calls.append(message)
            return 410 if len(calls) == 2 else 201
        with mock.patch("nightowl.webpush.send", fake):
            self.assertEqual((await (await self.client.post("/api/push/test", json={}, headers=WRITE)).json())["sent"], 1)
            self.assertEqual((await (await self.client.post("/api/push/test", json={}, headers=WRITE)).json())["gone"], 1)   # unsubscribed phone is forgotten
        self.assertEqual((await (await self.client.get("/api/push/state")).json())["phones"], 0)
        self.db.run("INSERT INTO notices (ts, kind, text) VALUES (1, 'battery', 'Low')")
        self.assertEqual((await (await self.client.get("/api/notices")).json())["unseen"], 1)
        await self.client.post("/api/notices/seen", json={}, headers=WRITE)
        self.assertEqual((await (await self.client.get("/api/notices")).json())["unseen"], 0)

    async def test_a_crying_message_wakes_an_idle_phone_and_a_battery_message_waits(self):
        import json
        from nightowl import webpush as w
        key, auth, sub = self.phone()
        await self.client.post("/api/push/subscribe", json=sub, headers=WRITE)
        posted = []

        class Session:   # stands in for the browser maker's push service
            status, content = 201, mock.Mock(read=mock.AsyncMock(return_value=b""))

            def __init__(self, **_):
                pass

            async def __aenter__(self):
                return self

            async def __aexit__(self, *_):
                return False

            def post(self, url, data, headers):
                posted.append((headers["Urgency"], headers["TTL"], json.loads(w.decrypt(data, key, auth))))
                return Session()
        nudger = nudges.Nudger(self.db, push_key=lambda: w.load_or_make_key(self.tmp.name))
        with mock.patch.object(w.aiohttp, "ClientSession", Session):
            await nudger.notify("cry", "Crying heard on the camera. Take a look.", True)
            await nudger.notify("battery", "Sock battery is 9%.")
        self.assertEqual([(u, t, m["tag"]) for u, t, m in posted], [("high", "600", "cry"), ("normal", "3600", "battery")])
        self.assertIn("ZachCurry13/nightowl", w.SUBJECT)   # the contact address the push services see must be this project's

    async def test_service_worker_is_public_and_nudger_writes_a_bell_notice(self):
        anon = TestClient(TestServer(make_app(Config("me@example.com", "pw", "world", 60, self.tmp.name, UTC, 8080, "u", "p"), self.db, col.Status(), 1.0)))
        await anon.start_server()
        r = await anon.get("/sw.js")
        self.assertEqual(r.status, 200)
        from nightowl import __version__
        body = await r.text()
        self.assertIn(f'const V = "{__version__}"', body)                                                  # the release number is put in
        self.assertNotIn("{{VERSION}}", body)
        self.assertIn('addEventListener("fetch"', body)
        self.assertIn("goes straight to the network", body)                                                # /api and everything unlisted is left alone
        self.assertNotIn('cache.put("/api', body)
        await anon.close()
        self.db.set_meta("nudge_on", "1")
        self.db.insert_many([{"ts": int(time.time()), "hr": None, "battery": 5, "charging": 0}])
        self.assertEqual(await nudges.Nudger(self.db).tick(), ["battery"])
        self.assertEqual(self.db.rows("SELECT kind FROM notices")[0]["kind"], "battery")


class ServiceWorkerBehaviorTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "needs node")
    def test_offline_copy_logic_with_a_fake_cache_and_network(self):
        out = subprocess.run(["node", os.path.join(os.path.dirname(__file__), "sw_behavior.mjs")], capture_output=True, text=True, timeout=60)
        self.assertEqual((out.returncode, out.stdout.strip()), (0, "ok"), out.stderr)


class PipLogicTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "needs node")
    def test_floating_window_drawing_with_a_fake_canvas(self):
        out = subprocess.run(["node", os.path.join(os.path.dirname(__file__), "pip_logic.mjs")], capture_output=True, text=True, timeout=60)
        self.assertEqual((out.returncode, out.stdout.strip()), (0, "ok"), out.stderr)


class SettingsLayoutTests(unittest.TestCase):
    def test_settings_pieces_are_wired(self):
        base = os.path.join(os.path.dirname(__file__), "..", "src", "nightowl", "static")
        read = lambda n: open(os.path.join(base, n), encoding="utf-8").read()
        for name in ("export function fold", "export function field", "export function saveOnChange", "export function toast"):
            self.assertIn(name, read("fold.js"))
        dev = read("device.js")
        for needle in ("tabs-bar", "nightowl-settings-section", "fold(aiCard", "dots"):
            self.assertIn(needle, dev)
        self.assertIn("saveOnChange(save", read("nudgecard.js"))
        self.assertIn(".fold.open .fold-body", read("parts.css"))


class RhythmTests(unittest.TestCase):
    def night(self, db, days_back, wakes_at=(), bed_h=21):
        """Sleeps from bed_h to 6 am with awake stretches (20 min) starting at each hour offset in wakes_at."""
        start = stats.night_window(TODAY - dt.timedelta(days=days_back), UTC)[0]
        t0, t1 = start + (bed_h - 12) * 3600, start + 18 * 3600
        rows = []
        for ts in range(t0, t1, 30):
            awake = any(start + w * 3600 <= ts < start + w * 3600 + 1200 for w in wakes_at)
            rows.append({"ts": ts, "hr": 120.0, "ox": 97.0, "sleep": 1 if awake else 8, "movement": 1, "skin": 33, "battery": 80, "charging": 0})
        db.insert_many(rows)

    def test_needs_enough_nights(self):
        from nightowl import rhythm
        db = DB(":memory:")
        self.addCleanup(db.close)
        self.night(db, 1)
        self.assertFalse(rhythm.summary(db, TODAY, UTC)["enough"])

    def test_finds_the_usual_bedtime_and_the_repeating_wakeups(self):
        from nightowl import rhythm
        db = DB(":memory:")
        self.addCleanup(db.close)
        for d in range(1, 9):
            self.night(db, d, wakes_at=(15.0,) if d % 4 else (15.0, 11.5))   # 3 am every night, 11:30 pm on two
        r = rhythm.summary(db, TODAY, UTC)
        self.assertTrue(r["enough"])
        self.assertEqual(r["bed_median"], 9 * 60)                              # 9 pm is 9 hours after noon
        self.assertAlmostEqual([w["minutes"] for w in r["usual_wakes"]][-1], 15 * 60, delta=1)
        self.assertEqual(r["usual_wakes"][-1]["nights"], 8)
        self.assertNotIn(11.5 * 60, [w["minutes"] for w in r["usual_wakes"]])  # only on 2 of 8 nights: not usual

    def test_short_awake_blips_and_missing_readings_do_not_count(self):
        from nightowl import rhythm
        db = DB(":memory:")
        self.addCleanup(db.close)
        start = stats.night_window(TODAY - dt.timedelta(days=1), UTC)[0]
        rows = [{"ts": start + 9 * 3600 + i * 30, "sleep": 8, "hr": 120.0} for i in range(0, 2400) if not (1200 <= i < 1220)]   # a 10 min hole, sock off
        self.assertEqual(rhythm.wakeups(rows), [])


class UpdateTests(unittest.IsolatedAsyncioTestCase):
    async def test_pages_use_per_release_file_addresses(self):
        from nightowl import __version__
        db = DB(":memory:")
        cfg = Config("me@example.com", "pw", "world", 60, "/x", UTC, 8080, "u", "p")
        client = TestClient(TestServer(make_app(cfg, db, col.Status(), 1.0)))
        await client.start_server()
        path = f"/static/v/{__version__}/app.js"
        self.assertEqual((await client.get(path, allow_redirects=False)).status, 401)       # not public
        await sign_in(client)
        page = await (await client.get("/")).text()
        self.assertIn(f'src="{path}"', page)
        self.assertIn(f'name="nightowl-version" content="{__version__}"', page)
        self.assertNotIn('"/static/app.js"', page)
        self.assertIn(f'href="/themes/v/{__version__}/', page)
        r = await client.get(path)
        self.assertEqual((r.status, r.headers["Cache-Control"]), (200, "no-cache"))
        self.assertEqual((await client.get("/static/v/0.0.0/app.js")).status, 404)           # only the running version
        await client.close()
        db.close()
