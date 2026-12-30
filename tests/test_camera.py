"""Camera: address checks, picture probing against a fake local camera, motion maths, discovery replies, stored events. No real network."""
import asyncio
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from aiohttp import web  # noqa: E402
from aiohttp.test_utils import TestServer  # noqa: E402

from nightowl import camdiscover, camera, camevents  # noqa: E402
from nightowl.db import DB  # noqa: E402

JPEG = b"\xff\xd8\xff\xe0" + b"x" * 100


def fake_camera():
    async def image(request):
        want = "Basic cm9vdDpzZWNyZXQ="   # root:secret
        if request.headers.get("Authorization") != want:
            raise web.HTTPUnauthorized()
        return web.Response(body=JPEG, content_type="image/jpeg")
    app = web.Application()
    app.add_routes([web.get("/x/ch0.jpg", image)])
    return app


async def stream_none():
    return None


class CameraTests(unittest.IsolatedAsyncioTestCase):
    def test_host_must_be_local_and_clean(self):
        self.assertEqual(camera.clean_host("http://192.168.1.30/"), "192.168.1.30")
        self.assertEqual(camera.clean_host("192.168.1.30:8080"), "192.168.1.30:8080")
        for bad in ("8.8.8.8", "evil.com", "192.168.1.30;rm -rf", "", "a b"):
            with self.assertRaises(ValueError):
                camera.clean_host(bad)

    def test_rtsp_url_encodes_the_login(self):
        url = camera.rtsp_url({"user": "a@b", "pass": "p/w:1", "host": "192.168.1.30", "rtsp": "/ch0"})
        self.assertEqual(url, "rtsp://a%40b:p%2Fw%3A1@192.168.1.30:554/ch0")

    def test_discovery_reply_gives_a_local_address_and_name(self):
        reply = b"<d:XAddrs>http://192.168.1.30:80/onvif/device_service</d:XAddrs><d:Scopes>onvif://www.onvif.org/name/Nursery_Cam</d:Scopes>"
        self.assertEqual(camdiscover.parse(reply), {"host": "192.168.1.30", "name": "Nursery Cam"})
        self.assertIsNone(camdiscover.parse(b"<d:XAddrs>http://8.8.8.8/x</d:XAddrs>"))

    async def test_probe_finds_the_picture_and_reports_a_wrong_password(self):
        async with TestServer(fake_camera()) as srv:
            host = f"127.0.0.1:{srv.port}"
            with mock.patch.object(camera, "FFMPEG", None):
                ok = await camera.probe({**camera.DEFAULTS, "host": host, "user": "root", "pass": "secret"})
                bad = await camera.probe({**camera.DEFAULTS, "host": host, "user": "root", "pass": "nope"})
        self.assertEqual((ok["snap"], ok["jpeg"]), ("/x/ch0.jpg", JPEG))
        self.assertIn("password", bad["error"])

    async def test_a_login_refused_on_the_web_page_does_not_stop_the_stream_search(self):
        async def web_says_no(c, path):
            raise PermissionError

        async def stream_works(c, seconds=0):
            return JPEG if c["rtsp"] == "/ch0" else None
        with mock.patch.object(camera, "FFMPEG", "/usr/bin/ffmpeg"), mock.patch.object(camera, "http_snapshot", web_says_no), mock.patch.object(camera, "rtsp_snapshot", stream_works):
            got = await camera.probe({**camera.DEFAULTS, "host": "127.0.0.1:1", "user": "thingino", "pass": "x"})
            self.assertEqual((got["snap"], got["rtsp"], got["jpeg"]), ("", "/ch0", JPEG))
        with mock.patch.object(camera, "FFMPEG", "/usr/bin/ffmpeg"), mock.patch.object(camera, "http_snapshot", web_says_no), mock.patch.object(camera, "rtsp_snapshot", lambda c, seconds=0: stream_none()):
            got = await camera.probe({**camera.DEFAULTS, "host": "127.0.0.1:1", "user": "root", "pass": "bad"})
            self.assertIn("different login", got["error"])

    def test_ffmpeg_complaints_become_plain_words(self):
        for said, want in ((b"Server returned 401 Unauthorized", "login refused"), (b"method DESCRIBE failed: 404 Not Found", "no stream at that address"),
                           (b"Connection reset by peer", "connection dropped"), (b"Connection timed out", "no answer"), (b"", "no picture came back")):
            self.assertEqual(camera.plain(said), want, said)

    async def test_a_failed_probe_says_what_each_try_returned(self):
        async def nothing_on_web(c, path):
            return None

        async def dropped(c, seconds=0):
            raise RuntimeError("connection dropped")
        with mock.patch.object(camera, "FFMPEG", "/usr/bin/ffmpeg"), mock.patch.object(camera, "http_snapshot", nothing_on_web), mock.patch.object(camera, "rtsp_snapshot", dropped):
            got = await camera.probe({**camera.DEFAULTS, "host": "127.0.0.1:1", "user": "thingino", "pass": "x"})
        self.assertIn("stream /ch0 by TCP: connection dropped", got["error"])
        self.assertIn("What happened", got["error"])

    def test_events_are_kept_and_pruned(self):
        db = DB(":memory:")
        self.addCleanup(db.close)
        camevents.add(db, "motion", "9", 1000)
        camevents.add(db, "look", "x" * 500, 100000000)
        self.assertEqual(len(camevents.between(db, 0, 2**31)[1]["value"]), 300)
        camevents.prune(db, 100000000 + 1)
        self.assertEqual([e["kind"] for e in camevents.between(db, 0, 2**31)], ["look"])
        self.assertEqual(camevents.last(db, "look")["ts"], 100000000)


if __name__ == "__main__":
    unittest.main()


class PauseTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        from tests.test_sound import row
        self.db = DB(":memory:")
        self.addCleanup(self.db.close)
        self.row = row

    def reading(self, ts, charging):
        self.db.insert_many([{**self.row(ts, 1, hr=130, charging=charging), "skin": None, "ox10": None, "base_on": 1, "bp": None, "signal": None,
                              "sock_conn": None, "alerts": "", "src": "live", "raw": None}])

    def test_docked_means_the_newest_reading_is_charging_and_not_ancient(self):
        from nightowl import camwatch
        self.assertFalse(camwatch.docked(self.db, 10_000))          # no readings at all
        self.reading(9_000, 1)
        self.assertTrue(camwatch.docked(self.db, 10_000))
        self.assertFalse(camwatch.docked(self.db, 9_000 + camwatch.DOCK_MAX + 1))
        self.reading(9_500, 0)
        self.assertFalse(camwatch.docked(self.db, 10_000))          # back on his foot

    async def test_a_paused_camera_fetches_nothing_and_resumes_by_itself(self):
        from nightowl import camwatch
        camera.save(self.db, on="1", host="127.0.0.1:1", user="", **{"pass": ""}, snap="/image.jpg")
        w = camwatch.Watcher(self.db)
        calls = []

        async def fake_snapshot(c):
            calls.append(1)
            return JPEG
        with mock.patch.object(camera, "snapshot", fake_snapshot), mock.patch.object(camera, "FFMPEG", None):
            camera.save(self.db, paused="1")
            await w.tick()
            self.assertEqual((calls, w.reason, w.jpeg), ([], "paused", None))
            camera.save(self.db, paused="0", charger_pause="1")
            import time
            self.reading(int(time.time()) - 60, 1)
            await w.tick()
            self.assertEqual((calls, w.reason), ([], "charger"))
            self.reading(int(time.time()) - 30, 0)                    # sock back on his foot
            w.watch_until = time.time() + 60                          # a page is looking
            await w.tick()
            self.assertEqual((len(calls), w.reason, w.jpeg), (1, "", JPEG))

    async def test_a_camera_that_does_not_answer_is_described_in_plain_words(self):
        from nightowl import camwatch
        camera.save(self.db, on="1", host="127.0.0.1:1", snap="/image.jpg")
        w = camwatch.Watcher(self.db)
        self.assertIsNone(await w.for_viewer())                 # nothing listens on that port
        self.assertEqual(w.error, "No picture: the camera did not answer")

    async def test_pictures_are_only_taken_when_a_page_looks_or_something_needs_one(self):
        import time
        from nightowl import camwatch
        camera.save(self.db, on="1", host="127.0.0.1:1", snap="/image.jpg", motion="1", ai="0")
        w = camwatch.Watcher(self.db)
        calls = []

        async def fake_snapshot(c):
            calls.append(1)
            return JPEG

        async def events_work(c, now):
            w.events_ok = True

        async def no_compare(jpeg, now, c, note=True):
            pass
        mock.patch.object(w, "_motion", no_compare).start()
        self.addCleanup(mock.patch.stopall)
        with mock.patch.object(camera, "snapshot", fake_snapshot), mock.patch.object(camera, "FFMPEG", "/usr/bin/ffmpeg"), mock.patch.object(w, "_onvif", events_work):
            await w.tick()
            self.assertEqual((calls, w.motion_source), ([], "camera"))      # the camera's own events cover movement: no picture needed
            self.assertEqual(await w.for_viewer(), JPEG)                     # a page asks: one is taken at once
            self.assertEqual(await w.for_viewer(), JPEG)
            self.assertEqual(len(calls), 1)                                  # and a recent one is reused
            w.ts -= 10
            await w.tick()                                                   # the page looked a moment ago, so pictures keep coming
            self.assertEqual(len(calls), 2)
            w.watch_until = 0
            w.ts -= 10
            await w.tick()
            self.assertEqual(len(calls), 2)                                  # nobody is looking any more
        camera.save(self.db, onvif="0")
        with mock.patch.object(camera, "snapshot", fake_snapshot), mock.patch.object(camera, "FFMPEG", "/usr/bin/ffmpeg"):
            w.ts -= 10
            await w.tick()
            self.assertEqual((len(calls), w.motion_source), (3, "pictures")) # without camera events, movement needs pictures


class PositionTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.db = DB(":memory:")
        self.addCleanup(self.db.close)

    def test_the_answer_is_cut_down_to_one_word(self):
        from nightowl import camlook
        for said, want in (("Back.", "back"), ("The baby is lying face down", "stomach"), ("on his side, face up", "side"), ("There is no baby", "empty"), ("a teddy bear", "unclear"), ("", "unclear"),
                           ("The baby is inside the crib, lying on its back", "back"), ("A dark background", "unclear")):   # "inside" is not a side, "background" is not a back
            self.assertEqual(camlook.word(said), want, said)

    def test_camera_word_is_lined_up_with_the_nearest_sock_code(self):
        import zoneinfo
        from nightowl import camposes
        from tests.test_features import rows_every
        self.db.insert_many([*rows_every(1000, 1, bp=6), *rows_every(1050, 1, bp=4), *rows_every(5000, 1, bp=9, charging=1)])
        for ts in (1040, 1041, 1042):
            camevents.add(self.db, "pose", "back", ts)    # nearest reading is 1050 (code 4)
        camevents.add(self.db, "pose", "side", 5000)      # only a charging reading is near: no pairing
        camevents.add(self.db, "pose", "back", 100000)    # no reading near
        got = camposes.learned(self.db, 1100, zoneinfo.ZoneInfo("UTC"))["feet"]
        self.assertEqual([(c["code"], c["label"], c["agree"], c["of"]) for f in got for c in f["codes"]], [(4, "back", 3, 3)])

    async def test_webhook_needs_two_matching_checks_and_never_leaves_the_network(self):
        from nightowl import camhook, camwatch
        got = []

        async def hook(request):
            got.append((request.headers.get("X-API-KEY"), await request.json()))
            return web.json_response({})
        app = web.Application()
        app.add_routes([web.post("/h", hook)])
        async with TestServer(app) as server:
            url = str(server.make_url("/h"))
            camera.save(self.db, hook=url, hook_key="k")
            c = camera.get(self.db)
            w = camwatch.Watcher(self.db)
            await w._hook(c, True, 10)
            self.assertEqual(got, [])                   # one check is not enough
            await w._hook(c, True, 20)
            await w._hook(c, True, 30)                  # already told: no repeat
            await w._hook(c, False, 40)
            await w._hook(c, False, 50)
            self.assertEqual([(k, b["event"]) for k, b in got], [("k", "baby_in_crib"), ("k", "crib_empty")])
        with self.assertRaises(ValueError):
            camhook.clean_url("https://example.com/h")
        self.assertEqual(camhook.clean_url(""), "")


@unittest.skipUnless(camera.FFMPEG, "ffmpeg is not installed here")
class SoundTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        from nightowl import cam_routes
        from nightowl.webcommon import DBK
        self.db = DB(":memory:")
        self.addCleanup(self.db.close)
        no_sign_in = mock.patch("nightowl.camstream.may_stay", lambda request: True)   # this small app has none; test_camlive has
        no_sign_in.start()
        self.addCleanup(no_sign_in.stop)
        app = web.Application()
        app[DBK] = self.db
        cam_routes.install(app, self.db)
        app.add_routes(cam_routes.ROUTES)
        self.w = app[cam_routes.CAM]
        self.server = TestServer(app)
        await self.server.start_server()
        self.addAsyncCleanup(self.server.close)
        self.url = str(self.server.make_url("/api/camera/sound"))

    async def get(self):
        import aiohttp
        async with aiohttp.ClientSession() as s, s.get(self.url) as r:
            return r.status, (await r.content.read(2000) if r.status == 200 else b""), r.headers.get("Content-Type")

    async def test_no_sound_without_a_stream_address_or_while_paused(self):
        camera.save(self.db, on="1", host="127.0.0.1:1", snap="/image.jpg")
        self.assertEqual((await self.get())[0], 404)
        camera.save(self.db, rtsp="/live")
        self.w.reason = "paused"
        self.assertEqual((await self.get())[0], 404)

    async def test_sound_is_an_mp3_stream_and_the_listener_limit_holds(self):
        camera.save(self.db, on="1", host="127.0.0.1:1", rtsp="/live")
        with mock.patch.object(camera, "sound_input", lambda c, everything=False: ["-f", "lavfi", "-i", "sine=frequency=440:duration=2"]):
            status, body, kind = await self.get()
            self.assertEqual((status, kind), (200, "audio/mpeg"))
            self.assertTrue(body[:3] == b"ID3" or body[:1] == b"\xff", body[:4])
            for _ in range(50):   # the first request is still winding down in the background
                if not self.w.listeners:
                    break
                await asyncio.sleep(0.1)
            self.assertEqual(self.w.listeners, 0)
            self.w.listeners = 2
            self.assertEqual((await self.get())[0], 429)
            self.w.listeners = 0


    async def test_a_phone_that_dropped_off_the_network_does_not_keep_its_place(self):
        from nightowl import camstream
        camera.save(self.db, on="1", host="127.0.0.1:1", rtsp="/live")
        with mock.patch.object(camera, "sound_input", lambda c, everything=False: ["-f", "lavfi", "-i", "sine=frequency=440:duration=36000"]), mock.patch.object(camstream, "SEND_S", 0.3):
            reader, writer = await asyncio.open_connection("127.0.0.1", self.server.port, limit=1024)
            writer.write(b"GET /api/camera/sound HTTP/1.1\r\nHost: x\r\n\r\n")   # asks for the sound, then never takes it
            for _ in range(100):
                await asyncio.sleep(0.1)
                if self.w.listeners:
                    break
            self.assertEqual(self.w.listeners, 1)
            for _ in range(200):
                await asyncio.sleep(0.1)
                if not self.w.listeners:
                    break
            self.assertEqual(self.w.listeners, 0)
            writer.close()


def fake_onvif(password="secret", motion_replies=1):
    """A pretend camera: checks the hashed login, hands out an event address, then reports motion once."""
    import base64
    import hashlib
    import re as _re
    state = {"pulls": 0, "bad_login": 0}
    NOTE = ('<tt:NotificationMessage xmlns:tt="http://www.onvif.org/ver10/schema" xmlns:wsnt="http://docs.oasis-open.org/wsn/b-2"><wsnt:Topic>tns1:VideoSource/MotionAlarm</wsnt:Topic>'
            '<wsnt:Message><tt:Message><tt:Data><tt:SimpleItem Name="State" Value="{v}"/></tt:Data></tt:Message></wsnt:Message></tt:NotificationMessage>')

    async def handler(request):
        text = (await request.read()).decode()
        user = _re.search(r"<Username>(.*?)</Username>", text)
        dig, nonce, made = (_re.search(f"<{t}[^>]*>(.*?)</{t}>", text) for t in ("Password", "Nonce", "Created"))
        ok = bool(user and dig and nonce and made and base64.b64encode(hashlib.sha1(base64.b64decode(nonce.group(1)) + made.group(1).encode() + password.encode()).digest()).decode() == dig.group(1))
        if not ok:
            state["bad_login"] += 1
            return web.Response(status=401)
        if "GetProfiles" in text:
            body = '<trt:GetProfilesResponse xmlns:trt="m" xmlns:tt="t"><trt:Profiles token="Profile_0" fixed="true"/><trt:Profiles token="Profile_1" fixed="true"/></trt:GetProfilesResponse>'
        elif "GetStreamUri" in text:
            n = "Profile_0" if "Profile_0" in text else "Profile_1"
            body = f'<trt:GetStreamUriResponse xmlns:trt="m" xmlns:tt="t"><trt:MediaUri><tt:Uri>rtsp://10.9.9.9:8554/{"main" if n == "Profile_0" else "sub"}</tt:Uri></trt:MediaUri></trt:GetStreamUriResponse>'
        elif "GetServices" in text:
            body = f'<tds:GetServicesResponse xmlns:tds="d"><tds:Service><tds:Namespace>http://www.onvif.org/ver10/events/wsdl</tds:Namespace><tds:XAddr>http://10.9.9.9/onvif/ev</tds:XAddr></tds:Service></tds:GetServicesResponse>'
        elif "CreatePullPointSubscription" in text:
            body = "<x:Resp xmlns:x='e'><x:SubscriptionReference><a:Address xmlns:a='w'>http://10.9.9.9/onvif/sub1</a:Address></x:SubscriptionReference></x:Resp>"
        else:
            state["pulls"] += 1
            body = "<x:PullMessagesResponse xmlns:x='e'>" + (NOTE.format(v="false") + NOTE.format(v="true") if state["pulls"] <= motion_replies else "") + "</x:PullMessagesResponse>"
        return web.Response(text=f'<s:Envelope xmlns:s="http://www.w3.org/2003/05/soap-envelope"><s:Body>{body}</s:Body></s:Envelope>', content_type="application/soap+xml")
    app = web.Application()
    app.add_routes([web.post("/{tail:.*}", handler)])
    return app, state


class OnvifTests(unittest.IsolatedAsyncioTestCase):
    async def test_subscribe_and_pull_use_the_hashed_login_and_only_the_configured_camera(self):
        from nightowl import camonvif
        app, state = fake_onvif()
        async with TestServer(app) as srv:
            c = {**camera.DEFAULTS, "host": f"127.0.0.1:{srv.port}", "user": "thingino", "pass": "secret"}
            sub = await camonvif.subscribe(c)      # the fake camera names 10.9.9.9, which must never be contacted
            self.assertEqual(sub, "/onvif/sub1")
            first = await camonvif.pull(c, sub)
            second = await camonvif.pull(c, sub)
            with self.assertRaises(PermissionError):
                await camonvif.subscribe({**c, "pass": "wrong"})
        self.assertTrue(camonvif.motion_started(first))
        self.assertFalse(camonvif.motion_started(second))
        self.assertEqual(state["bad_login"], 1)

    async def test_the_camera_is_asked_where_its_streams_are_and_only_its_own_host_is_used(self):
        from nightowl import camonvif
        app, _ = fake_onvif()
        async with TestServer(app) as srv:
            c = {**camera.DEFAULTS, "host": f"127.0.0.1:{srv.port}", "user": "thingino", "pass": "secret"}
            self.assertEqual(await camonvif.stream_addresses(c), [("/main", 8554), ("/sub", 8554)])
            tried = []

            async def fake_rtsp(cc, seconds=0):
                tried.append((cc["rtsp"], cc["rtsp_port"], cc["rtsp_transport"]))
                if cc["rtsp_transport"] == "udp":
                    return JPEG
                raise RuntimeError("connection dropped")
            with mock.patch.object(camera, "FFMPEG", "/usr/bin/ffmpeg"), mock.patch.object(camera, "http_snapshot", mock.AsyncMock(return_value=None)), mock.patch.object(camera, "rtsp_snapshot", fake_rtsp):
                got = await camera.probe(c)
        self.assertEqual(tried[:2], [("/main", "8554", "tcp"), ("/main", "8554", "udp")])   # what the camera said comes first, TCP then UDP
        self.assertEqual((got["rtsp"], got["rtsp_port"], got["rtsp_transport"], got["rtsp_small"]), ("/main", "8554", "udp", "/sub"))

    def test_the_stream_address_uses_the_saved_port_and_transport(self):
        c = {**camera.DEFAULTS, "host": "10.1.1.5:80", "user": "u", "pass": "p w", "rtsp": "/main", "rtsp_port": "8554", "rtsp_transport": "udp"}
        self.assertEqual(camera.rtsp_url(c), "rtsp://u:p%20w@10.1.1.5:8554/main")
        self.assertEqual((camera.transport(c), camera.transport(camera.DEFAULTS)), ("udp", "tcp"))

    async def test_watcher_uses_camera_events_then_falls_back_to_pictures(self):
        from nightowl import camwatch
        db = DB(":memory:")
        self.addCleanup(db.close)
        app, _ = fake_onvif()
        async with TestServer(app) as srv:
            camera.save(db, on="1", host=f"127.0.0.1:{srv.port}", user="thingino", **{"pass": "secret"}, snap="/image.jpg")
            w = camwatch.Watcher(db)
            with mock.patch.object(camera, "snapshot", mock.AsyncMock(return_value=JPEG)):
                await w.tick()
                self.assertEqual((w.motion_source, camevents.last(db, "motion")["value"]), ("camera", "camera"))
                camera.save(db, **{"pass": "wrong"})
                w._sub = ""
                await w.tick()
                self.assertEqual((w.motion_source, w.motion_error), ("pictures", "wrong login for events"))


class ConnectTests(unittest.IsolatedAsyncioTestCase):
    async def test_connect_adds_and_switches_on_the_camera_in_one_step(self):
        import aiohttp
        from nightowl import cam_routes
        from nightowl.webcommon import DBK
        db = DB(":memory:")
        self.addCleanup(db.close)
        app = web.Application()
        app[DBK] = db
        cam_routes.install(app, db)
        app.add_routes(cam_routes.ROUTES)
        async with TestServer(fake_camera()) as cam, TestServer(app) as srv, aiohttp.ClientSession() as s:
            host = f"127.0.0.1:{cam.port}"
            body = {"host": host, "user": "root", "pass": "secret"}
            with mock.patch.object(camera, "FFMPEG", None):
                bad = await s.post(str(srv.make_url("/api/camera/connect")), json={**body, "pass": "nope"}, headers={"X-NightOwl": "1"})
                self.assertEqual((bad.status, camera.get(db)["on"]), (400, "0"))
                ok = await s.post(str(srv.make_url("/api/camera/connect")), json=body, headers={"X-NightOwl": "1"})
        self.assertEqual(ok.status, 200)
        c = camera.get(db)
        self.assertEqual((c["on"], c["host"], c["snap"]), ("1", host, "/x/ch0.jpg"))


class SmallStreamTests(unittest.IsolatedAsyncioTestCase):
    def test_the_smaller_stream_is_pulled_only_when_chosen_and_known(self):
        c = {**camera.DEFAULTS, "host": "10.1.1.5", "user": "u", "pass": "p", "rtsp": "/ch0", "rtsp_small": "/ch1"}
        self.assertEqual(camera.stream_path(c), "/ch0")
        self.assertTrue(camera.rtsp_url({**c, "stream": "small"}).endswith(":554/ch1"))
        self.assertEqual(camera.stream_path({**c, "stream": "small", "rtsp_small": ""}), "/ch0")   # chosen but not known: stay on the main one

    async def test_choosing_it_asks_the_camera_for_its_other_stream(self):
        import aiohttp
        from nightowl import cam_routes
        from nightowl.webcommon import DBK
        db = DB(":memory:")
        self.addCleanup(db.close)
        app = web.Application()
        app[DBK] = db
        cam_routes.install(app, db)
        app.add_routes(cam_routes.ROUTES)
        onvif, _ = fake_onvif()
        async with TestServer(onvif) as cam, TestServer(app) as srv, aiohttp.ClientSession() as s:
            camera.save(db, on="1", host=f"127.0.0.1:{cam.port}", user="thingino", **{"pass": "secret"}, snap="/image.jpg", rtsp="/main", rtsp_port="8554")
            post = lambda body: s.post(str(srv.make_url("/api/camera/settings")), json=body, headers={"X-NightOwl": "1"})   # noqa: E731
            ok = await post({"small": True})
            self.assertEqual(ok.status, 200)
            c = camera.get(db)
            self.assertEqual((c["stream"], c["rtsp_small"]), ("small", "/sub"))
            self.assertEqual((await post({"small": False})).status, 200)
            self.assertEqual(camera.get(db)["stream"], "main")
            camera.save(db, rtsp_small="", **{"pass": "wrong"})   # a wrong login: the camera lists nothing, so there is no smaller stream to find
            self.assertEqual((await post({"small": True})).status, 400)


class SenseTests(unittest.IsolatedAsyncioTestCase):
    def test_a_small_patch_that_changes_counts_by_share_not_just_average(self):
        from nightowl import camsense
        a = bytes([100] * 2304)
        b = bytes([100] * 2250 + [200] * 54)   # a baby-sized patch (2%) moved a lot
        mean, share = camsense.measure(a, b)
        self.assertLess(mean, 3)                                   # the old whole-picture average would call this nothing at the middle setting
        self.assertGreaterEqual(share, 2)
        self.assertGreaterEqual(camsense.ratio(mean, share, 5), 1)  # highest sensitivity sees it
        self.assertLess(camsense.ratio(mean, share, 1), 1)          # lowest does not
        self.assertEqual(camsense.measure(a, a), (0.0, 0.0))

    def test_the_area_is_checked_before_it_reaches_ffmpeg(self):
        from nightowl import camsense
        self.assertEqual(camsense.clean_area("2,0.5,0.25"), "2.0,0.5,0.25")
        for bad in ("", "1", "1,0.5,0.5", "9,0.5,0.5", "2,2,0.5", "2;rm,0,0", "a,b,c", None):
            self.assertEqual(camsense.clean_area(bad), "")
            self.assertEqual(camsense.crop(bad), "")
        self.assertIn("crop=iw/2.0:ih/2.0", camsense.crop("2,0.5,0.25"))
        self.assertEqual((camsense.level("9"), camsense.level("x"), camsense.level(5)), (3, 3, 5))

    async def test_scores_are_recorded_and_the_test_speeds_up_picture_checks(self):
        import time
        from nightowl import camwatch
        with tempfile.TemporaryDirectory() as d:
            db = DB(f"{d}/t.db")
            camera.save(db, on="1", host="127.0.0.1:1", snap="/image.jpg", motion="0", sens="5")
            w = camwatch.Watcher(db)
            frames = iter([bytes([100] * 2304), bytes([100] * 2250 + [200] * 54)])

            async def fake_snapshot(c):
                return JPEG

            async def fake_tiny(jpeg, area=""):
                return next(frames)
            with mock.patch.object(camera, "snapshot", fake_snapshot), mock.patch.object(camera, "tiny", fake_tiny), mock.patch.object(camera, "FFMPEG", "/usr/bin/ffmpeg"):
                await w.tick()
                self.assertEqual(len(w.scores), 0)                    # nobody is testing and movement is off: no pictures compared
                w.test_until = time.time() + 30
                await w.tick()
                w.ts -= 10
                await w.tick()
            self.assertEqual(len(w.scores), 1)
            self.assertTrue(w.scores[0][3])                           # seen at the highest sensitivity
            self.assertEqual(camevents.last(db, "motion"), None)      # and motion watching is off, so nothing was noted


class GapTests(unittest.IsolatedAsyncioTestCase):
    def test_only_known_spacings_are_accepted(self):
        from nightowl import camsense
        self.assertEqual([camsense.gap(v) for v in (5, "30", "7", "x", None, 120, 3600)], [5, 30, 60, 60, 60, 120, 60])

    async def test_movement_notes_follow_the_chosen_spacing_and_sound_stays_at_a_minute(self):
        from nightowl import camwatch
        with tempfile.TemporaryDirectory() as d:
            db = DB(f"{d}/t.db")
            w = camwatch.Watcher(db)
            for t in (1000, 1006, 1012):
                await w._note("motion", "x", t, 5)                  # every 5 s: all three
            self.assertEqual(len(camevents.between(db, 0, 5000)), 3)
            await w._note("motion", "x", 1020, 60)                  # one minute needed since the last note
            self.assertEqual(len(camevents.between(db, 0, 5000)), 3)
            await w._note("motion", "x", 1080, 60)
            self.assertEqual(len(camevents.between(db, 0, 5000)), 4)
            await w._note("sound", "x", 1081)
            await w._note("sound", "x", 1100)                       # sound keeps the one-a-minute limit
            self.assertEqual(len([e for e in camevents.between(db, 0, 5000) if e["kind"] == "sound"]), 1)


class DescribeTests(unittest.IsolatedAsyncioTestCase):
    def test_answers_are_cut_down_to_a_few_plain_words(self):
        from nightowl import camlook
        self.assertEqual([camlook.yesno(t) for t in ("Yes.", "No, there is not", "I am not sure", "Yes, a baby; no toys")], ["yes", "no", "unclear", "yes"])
        self.assertEqual([camlook.blanket(t) for t in ("over his face", "Covering his body", "It is off him", "tucked up to the chest", "hm", "covering his body, not his face")],
                         ["over the face or head", "covering the baby", "off the baby", "covering the baby", "unclear", "covering the baby"])

    async def test_describe_asks_the_extra_questions_only_when_told_to(self):
        from nightowl import camlook
        asked = []

        async def fake_ask(url, model, jpeg, prompt, words=12):
            asked.append(prompt)
            return "yes" if "Is there a baby" in prompt else "back" if "one word" in prompt else "no"
        with mock.patch.object(camlook, "ask", fake_ask):
            few = await camlook.describe("http://127.0.0.1:1", "m", b"x", False)
            self.assertEqual(few, [["Baby in the crib", "yes"], ["Position", "back"]])
            self.assertEqual(len(asked), 2)
            more = await camlook.describe("http://127.0.0.1:1", "m", b"x", True)
        self.assertEqual([r[0] for r in more], ["Baby in the crib", "Position", "Face covered", "Blanket", "Anything else in the crib"])
        self.assertEqual(more[2][1], "no")

    async def test_a_server_that_is_not_on_your_network_is_refused(self):
        from nightowl import camlook
        with self.assertRaises(ValueError):
            await camlook.ask("http://8.8.8.8:11434", "m", b"x", "q")
