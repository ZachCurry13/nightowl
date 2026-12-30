"""Room temperature from a Nest thermostat, against a pretend Google on this computer: connecting, picking, looking, and everything that can go wrong. Nothing here reaches the real one."""
import json
import os
import stat
import sys
import tempfile
import time
import unittest
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from aiohttp import web  # noqa: E402
from aiohttp.test_utils import TestClient, TestServer  # noqa: E402

from nightowl import collector as col  # noqa: E402
from nightowl import nest, room, stats  # noqa: E402
from nightowl.config import Config  # noqa: E402
from nightowl.db import DB  # noqa: E402
from nightowl.web import make_app  # noqa: E402
from nightowl.webcommon import NEST  # noqa: E402
from tests.helpers import WRITE, sign_in  # noqa: E402

UTC = ZoneInfo("UTC")
PROJECT, CLIENT, SECRET = "11111111-2222-3333-4444-555555555555", "123456-made-up.apps.googleusercontent.com", "made-up-client-secret"
ENDED = "https://www.google.com/?code=4%2F0made-up_code.x&scope=https://www.googleapis.com/auth/sdm.service"


def thermostat(n, label, c=21.0, room_name="Hallway", online=True, **other):
    return {"name": f"enterprises/{PROJECT}/devices/device-{n}", "type": "sdm.devices.types.THERMOSTAT", "parentRelations": [{"displayName": room_name}],
            "traits": {"sdm.devices.traits.Info": {"customName": label}, "sdm.devices.traits.Temperature": {"ambientTemperatureCelsius": c},
                       "sdm.devices.traits.Connectivity": {"status": "ONLINE" if online else "OFFLINE"}}, **other}


class Google:
    """The two pages NightOwl asks. gone: the permission was taken back."""

    def __init__(self):
        self.devices, self.asked, self.passes, self.gone, self.broken = [thermostat(1, "")], [], 0, False, None
        app = web.Application()
        app.add_routes([web.post("/token", self.token), web.get("/v1/{project}/devices", self.list)])
        self.server = TestServer(app)

    async def token(self, request):
        f = dict(await request.post())
        self.asked.append(f["grant_type"])
        if (f["client_id"], f["client_secret"]) != (CLIENT, SECRET):
            return web.json_response({"error": "invalid_client"}, status=401)
        if f["grant_type"] == "authorization_code" and (f["code"], f["redirect_uri"]) != ("4/0made-up_code.x", "https://www.google.com"):
            return web.json_response({"error": "invalid_grant"}, status=400)
        if f["grant_type"] == "refresh_token" and (self.gone or f["refresh_token"] != "1//made-up-permission"):
            return web.json_response({"error": "invalid_grant"}, status=400)
        self.passes += 1
        return web.json_response({"access_token": f"made-up-pass-{self.passes}", "expires_in": 3599, **({"refresh_token": "1//made-up-permission"} if f["grant_type"] == "authorization_code" else {})})

    async def list(self, request):
        self.asked.append("list")
        if self.broken is not None:
            return web.Response(status=self.broken[0], text=self.broken[1])
        if request.headers["Authorization"] != f"Bearer made-up-pass-{self.passes}" or request.match_info["project"] != PROJECT:
            return web.json_response({"error": {"code": 401, "message": f"Not for enterprises/{PROJECT}"}}, status=401)
        return web.json_response({"devices": self.devices})


class NestTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.file, self.google, self.db = os.path.join(tmp.name, "nest.json"), Google(), DB(":memory:")
        self.addCleanup(self.db.close)
        await self.google.server.start_server()
        self.addAsyncCleanup(self.google.server.close)
        for name, path in (("TOKEN", "/token"), ("API", "/v1")):
            self.addCleanup(setattr, nest, name, getattr(nest, name))
            setattr(nest, name, str(self.google.server.make_url(path)))
        self.cfg = Config("", "", "world", 60, tmp.name, UTC, 8080, "u", "p")
        await self.start()

    async def start(self):
        app = make_app(self.cfg, self.db, col.Status(state="ok"), 1.0)
        self.nest, self.page = app[NEST], TestClient(TestServer(app))
        await self.page.start_server()
        self.addAsyncCleanup(self.page.close)
        await sign_in(self.page)

    async def post(self, **body):
        r = await self.page.post("/api/nest", json=body, headers=WRITE)
        return (r.status, await r.json() if r.status == 200 else await r.text())

    async def get(self, path="/api/nest"):
        return await (await self.page.get(path)).json()

    async def connect(self):
        await self.post(project=PROJECT, client=CLIENT, secret=SECRET)
        return await self.post(address=ENDED)

    async def test_from_nothing_to_the_temperature_on_the_live_page(self):
        self.assertEqual(await self.get(), {"project": "", "client": "", "ready": False, "connected": False, "link": "", "devices": [], "device": "", "error": "", "lost": False, "f": None, "age": None})
        status, v = await self.post(project=f" {PROJECT} ", client=CLIENT, secret=SECRET)
        self.assertEqual((status, v["ready"], v["connected"], self.google.asked), (200, True, False, []))
        self.assertTrue(v["link"].startswith(f"https://nestservices.google.com/partnerconnections/{PROJECT}/auth?redirect_uri=https%3A%2F%2Fwww.google.com&access_type=offline&prompt=consent&client_id={CLIENT}&"))
        status, v = await self.post(address=ENDED)
        self.assertEqual((status, v["connected"], v["devices"][0]["label"], v["f"], v["error"]), (200, True, "Hallway", 69.8, ""))   # the only one is picked by itself
        self.assertEqual((await self.get("/api/status"))["room"], "Room 70°F at the thermostat")
        self.assertEqual(self.google.asked, ["authorization_code", "list"])
        self.assertEqual(stat.S_IMODE(os.stat(self.file).st_mode), 0o600)

    async def test_secrets_stay_out_of_answers_the_database_and_diagnostics(self):
        await self.connect()
        self.google.broken = (403, json.dumps({"error": {"message": f"Not allowed on enterprises/{PROJECT}"}}))
        with self.assertLogs("nightowl", "WARNING"):
            self.assertFalse(await self.nest.look())
        key = (await (await self.page.post("/api/keys", json={"days": 7, "scopes": []}, headers=WRITE)).json())["key"]
        r = await self.page.get("/api/access/diagnostics", headers={"Authorization": f"Bearer {key}"})
        said = await r.text()
        self.assertEqual((r.status, json.loads(said)["nest"]["connected"]), (200, True))
        everything = said + json.dumps(await self.get()) + json.dumps(await self.get("/api/status"))
        for hidden in (SECRET, "made-up-permission", "made-up-pass"):
            self.assertNotIn(hidden, everything)
            self.assertNotIn(hidden.encode(), self.db.backup_bytes())
        self.assertNotIn(PROJECT, said)

    async def test_wrong_codes_are_refused_with_a_reason_and_change_nothing(self):
        self.assertEqual((await self.page.post("/api/nest", json={"forget": True})).status, 403)   # another website cannot do this
        for bad, why in (({"project": "x/../y", "client": CLIENT, "secret": SECRET}, "Project ID"), ({"project": PROJECT, "client": "me@example.com", "secret": SECRET}, "client ID"),
                         ({"project": PROJECT, "client": CLIENT, "secret": ""}, "client secret"), ({"address": ENDED}, "three codes")):
            status, text = await self.post(**bad)
            self.assertEqual((status, why in text), (400, True), text)
        await self.post(project=PROJECT, client=CLIENT, secret=SECRET)
        for address, why in (("https://www.google.com/", "no code"), ("https://www.google.com/?error=access_denied", "not given"), ("https://www.google.com/?code=4/0too-old-code", "too old"), ("", "no code")):
            status, text = await self.post(address=address)
            self.assertEqual((status, why in text), (400, True), text)
        self.assertFalse((await self.get())["connected"])
        await self.post(project=PROJECT, client=CLIENT, secret="another-made-up-secret")
        self.assertIn("does not know this client ID", (await self.post(address=ENDED))[1])

    async def test_more_than_one_thermostat(self):
        self.google.devices = [thermostat(1, "Hallway"), thermostat(2, "Bedroom", 24.0), {"type": "sdm.devices.types.CAMERA", "name": "enterprises/x/devices/y"}, thermostat(3, "Odd", type=None), "nonsense"]
        with self.assertLogs("nightowl", "WARNING"):
            v = (await self.connect())[1]
        self.assertEqual(([d["label"] for d in v["devices"]], v["device"], v["f"], v["error"]), (["Hallway", "Bedroom"], "", None, "There is more than one thermostat. Pick one."))
        self.assertEqual((await self.post(device="enterprises/x/devices/y"))[0], 400)
        v = (await self.post(device=v["devices"][1]["name"]))[1]
        self.assertEqual((v["f"], v["error"]), (75.2, ""))
        await self.post(forget=True)
        self.google.devices[1] = thermostat(2, "", 24.0, room_name="Baby's nursery")
        self.assertEqual((await self.connect())[1]["f"], 75.2)   # the one in the nursery is picked by itself

    async def test_trouble_is_said_and_never_passes_for_a_temperature(self):
        await self.connect()
        self.db.run("UPDATE room_temps SET ts = ts - 1900")
        for change, why in ((dict(devices=[thermostat(1, "", online=False)]), "offline"), (dict(devices=[thermostat(1, "", c="warm")]), "offline"), (dict(devices=[thermostat(2, "Other")]), "Pick another one"),
                            (dict(devices=[]), "lists no thermostat"), (dict(broken=(500, "<html>")), "makes no sense"), (dict(broken=(200, '"' + "x" * 300_000 + '"')), "makes no sense"), (dict(broken=(429, '{"error": {"message": "Slow down"}}')), "Slow down")):
            vars(self.google).update({"devices": [thermostat(1, "")], "broken": None, **change})
            with self.assertLogs("nightowl", "WARNING"):
                self.assertFalse(await self.nest.look())
            self.assertIn(why, self.nest.error)
            self.assertEqual((await self.get("/api/status"))["room"], "Room: no reading from the thermostat right now")
            self.nest.error = ""
        self.google.gone, self.google.broken = True, None   # the refused look above also dropped the pass
        with self.assertLogs("nightowl", "WARNING"):
            self.assertFalse(await self.nest.look())
        self.assertIn("Give it again", self.nest.error)
        self.assertTrue((await self.get())["lost"])
        await self.google.server.close()
        with self.assertLogs("nightowl", "WARNING"):
            self.assertFalse(await self.nest.look())
        self.assertEqual(self.nest.error, "Google did not answer.")

    async def test_the_pass_is_renewed_when_it_ends_and_after_a_restart(self):
        await self.connect()
        self.assertTrue(await self.nest.look())
        self.nest.until = 0
        self.assertTrue(await self.nest.look())
        await self.start()
        self.assertTrue(await self.nest.look())
        self.assertEqual(self.google.asked, ["authorization_code", "list", "list", "refresh_token", "list", "refresh_token", "list"])

    async def test_forgetting_removes_the_permission_and_a_damaged_file_is_never_replaced(self):
        await self.connect()
        self.assertEqual((await self.post(forget=True))[1]["connected"], False)
        self.assertEqual(json.load(open(self.file)), {})
        self.assertTrue(await self.nest.look())   # nothing to ask, nothing wrong
        self.assertEqual(self.google.asked.count("list"), 1)
        with open(self.file, "w") as f:
            f.write("{half a file")
        await self.start()
        self.assertIn("nest.json is damaged", (await self.get())["error"])
        status, text = await self.post(project=PROJECT, client=CLIENT, secret=SECRET)
        self.assertEqual((status, "nest.json is damaged" in text, open(self.file).read()), (400, True, "{half a file"))

    async def test_which_temperature_a_night_shows(self):
        now, night = int(time.time()), stats.current_night(time.time(), UTC)
        start, date = stats.night_window(night, UTC)[0], night.isoformat()
        for i, f in enumerate((60.0, 68.4, 70.6, 75.0)):
            self.db.run("INSERT INTO room_temps (ts, f) VALUES (?, ?)", (start + 3600 * i, f))
        room.set_usual(self.db, 66, 67)
        self.assertEqual(room.text(self.db, date, start + 3000, start + 8000), "Room 68 to 71°F at the thermostat")   # only while the sock was on
        self.assertEqual(room.text(self.db, date, start + 100, start + 200), "Room usually 66 to 67°F")
        self.assertEqual(room.now_text(self.db, date, now, False), "Room usually 66 to 67°F")
        room.set_night(self.db, date, 72)
        self.assertEqual((room.text(self.db, date, start, now), room.now_text(self.db, date, now, True)), ("Room 72°F tonight",) * 2)   # typed by hand for this night counts first


if __name__ == "__main__":
    unittest.main()
