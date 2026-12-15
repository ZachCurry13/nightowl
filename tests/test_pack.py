"""Free sounds: the checked list, the safe download, the loop maker, and the routes. A local fake server stands in for Wikimedia; no real network."""
import asyncio
import io
import math
import os
import struct
import sys
import tempfile
import unittest
import wave
from unittest import mock
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from aiohttp import web  # noqa: E402
from aiohttp.test_utils import TestClient, TestServer  # noqa: E402

from nightowl import collector as col  # noqa: E402
from nightowl import noise, sound, soundpack  # noqa: E402
from nightowl.config import Config  # noqa: E402
from nightowl.db import DB  # noqa: E402
from nightowl.web import make_app  # noqa: E402
from tests.helpers import WRITE, sign_in  # noqa: E402

UTC = ZoneInfo("UTC")


def wav_bytes(seconds=6, rate=44100, channels=2, width=3, tone=300):
    """A made-up recording: a tone plus a little noise, as raw PCM of the given width."""
    out, n = bytearray(), int(seconds * rate)
    for i in range(n):
        v = int(0.3 * math.sin(2 * math.pi * tone * i / rate) * 32767) + (i * 7919 % 2001 - 1000)
        for _ in range(channels):
            if width == 1:
                out += bytes([(v >> 8) + 128])
            else:
                out += (v << (8 * (width - 2))).to_bytes(width, "little", signed=True)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(channels), w.setsampwidth(width), w.setframerate(rate)
        w.writeframes(bytes(out))
    return buf.getvalue()


def read_wav(path):
    with wave.open(path) as w:
        return (w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()), w.readframes(w.getnframes())


class ListTests(unittest.TestCase):
    def test_every_entry_is_complete_https_on_the_allowed_host_and_openly_licensed(self):
        ids = [p["id"] for p in soundpack.PACK]
        self.assertEqual(len(ids), len(set(ids)))
        for p in soundpack.PACK:
            self.assertTrue(p["url"].startswith("https://upload.wikimedia.org/") and "?" not in p["url"], p["id"])
            self.assertIn(p["license"], ("CC0", "CC BY 4.0"))
            self.assertTrue(p["author"] and p["name"] and p["size"] > 100000 and p["license_url"].startswith("https://creativecommons.org/"))
            self.assertRegex(p["id"], r"^[a-z0-9-]+$")


class RetireTests(unittest.TestCase):
    def test_a_sound_taken_off_the_list_is_deleted_and_not_left_chosen(self):
        db = DB(":memory:")
        with tempfile.TemporaryDirectory() as d:
            for name in ("pack-stream.wav", "pack-rain-drops.wav", "pink.wav"):
                open(os.path.join(d, name), "wb").write(b"x")
            db.set_meta("sound_name", "pack-rain-drops")
            self.assertEqual(soundpack.retire(d, db), ["rain-drops"])
            self.assertEqual(sorted(os.listdir(d)), ["pack-stream.wav", "pink.wav"])
            self.assertEqual(db.get_meta("sound_name"), "pink")
            self.assertEqual(soundpack.retire(os.path.join(d, "nothing"), db), [])


class ConvertTests(unittest.TestCase):
    def convert(self, data, **patch):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(soundpack, "LOOP_SECONDS", 20), mock.patch.object(soundpack, "FADE_S", 1):
            src, dest = os.path.join(d, "a.wav"), os.path.join(d, "b.wav")
            open(src, "wb").write(data)
            soundpack.convert(src, dest)
            return read_wav(dest)

    def test_24_bit_stereo_44k_becomes_a_quiet_mono_24k_loop(self):
        (ch, width, rate, frames), raw = self.convert(wav_bytes(6, 44100, 2, 3))
        self.assertEqual((ch, width, rate), (1, 2, 24000))
        self.assertAlmostEqual(frames / rate, 20, delta=5)       # a whole number of loops, about the wanted length
        samples = struct.unpack(f"<{len(raw) // 2}h", raw)
        self.assertTrue(0.05 < math.sqrt(sum(x * x for x in samples[:24000]) / 24000) / 32767 < 0.2)   # about -16 dB: quiet, not silent
        self.assertLess(max(abs(x) for x in samples), 32767)

    def test_other_widths_and_a_low_rate_are_read(self):
        for kwargs in ({"width": 2, "channels": 1, "rate": 16000}, {"width": 1, "channels": 2, "rate": 22050}, {"width": 4, "channels": 1, "rate": 48000}):
            (ch, width, rate, _), raw = self.convert(wav_bytes(6, **kwargs))
            self.assertEqual((ch, width, rate), (1, 2, min(kwargs["rate"], 24000)))
            self.assertTrue(any(raw))

    def test_unreadable_files_are_refused_plainly(self):
        float_wav = bytearray(wav_bytes(6, 22050, 1, 2))
        float_wav[20:22] = struct.pack("<H", 3)                 # format 3 = floating point
        for data in (b"not a wav at all", wav_bytes(2, 22050, 1, 2), bytes(float_wav)):
            with self.assertRaises(ValueError):
                self.convert(data)


class DownloadTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.good = wav_bytes(3, 22050, 1, 2)
        app = web.Application()
        app.router.add_get("/ok.wav", lambda r: web.Response(body=self.good))
        app.router.add_get("/html", lambda r: web.Response(body=b"<html>" + b"x" * len(self.good)))
        app.router.add_get("/gone", lambda r: web.Response(status=404))
        app.router.add_get("/moved", lambda r: web.HTTPFound("/ok.wav"))
        app.router.add_get("/huge", lambda r: web.Response(body=self.good * 3))
        self.server = TestServer(app)
        await self.server.start_server()
        self.addAsyncCleanup(self.server.close)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        for patch in (mock.patch.object(soundpack, "HOSTS", {"127.0.0.1"}), mock.patch.object(soundpack, "SCHEMES", {"http"})):
            patch.start()
            self.addCleanup(patch.stop)

    def item(self, path, size=None):
        return {"id": "t", "url": f"http://127.0.0.1:{self.server.port}{path}", "size": size or len(self.good)}

    async def test_a_matching_file_is_saved(self):
        dest = os.path.join(self.tmp.name, "x")
        await soundpack.fetch(self.item("/ok.wav"), dest)
        self.assertEqual(open(dest, "rb").read(), self.good)

    async def test_everything_else_is_refused(self):
        for path in ("/html", "/gone", "/moved", "/huge"):
            with self.assertRaises(ValueError, msg=path):
                await soundpack.fetch(self.item(path), os.path.join(self.tmp.name, "x"))

    async def test_other_hosts_and_schemes_are_refused_before_any_request(self):
        for url in ("https://example.com/a.wav", "http://169.254.169.254/a.wav", "file:///etc/passwd"):
            with self.assertRaises(ValueError, msg=url):
                await soundpack.fetch({"url": url, "size": 10}, os.path.join(self.tmp.name, "x"))


class RouteTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = DB(":memory:")
        cfg = Config("me@example.com", "pw", "world", 60, self.tmp.name, UTC, 8080, "u", "p", data_dir=self.tmp.name)
        self.client = TestClient(TestServer(make_app(cfg, self.db, col.Status(), 1.0)))
        await self.client.start_server()
        await sign_in(self.client)
        self.wav = wav_bytes(6, 22050, 1, 2)

        async def fake_fetch(item, dest):
            open(dest, "wb").write(self.wav)
        patch = mock.patch.object(soundpack, "fetch", fake_fetch)
        patch.start()
        self.addCleanup(patch.stop)

    async def asyncTearDown(self):
        await self.client.close()
        self.db.close()

    async def wait_installed(self, pack_id):
        for _ in range(100):
            state = await (await self.client.get("/api/sound")).json()
            if next(p for p in state["pack"] if p["id"] == pack_id)["installed"]:
                return state
            await asyncio.sleep(0.1)
        self.fail("never installed")

    async def test_install_pick_serve_and_remove(self):
        self.assertEqual((await self.client.post("/api/sound/pack", json={"id": "stream"})).status, 403)          # needs the header
        self.assertEqual((await self.client.post("/api/sound/pack", json={"id": "../x"}, headers=WRITE)).status, 400)
        r = await self.client.post("/api/sound/pack", json={"id": "stream"}, headers=WRITE)
        self.assertEqual(r.status, 200)
        state = await self.wait_installed("stream")
        self.assertEqual(state["sounds"]["pack-stream"], "Stream")
        self.assertEqual(state["pack_checked"], soundpack.CHECKED)
        self.assertEqual([n for n in os.listdir(os.path.join(self.tmp.name, "sounds")) if n.endswith(".dl")], [])   # the raw download is not kept
        r = await self.client.post("/api/sound", json={"name": "pack-stream"}, headers=WRITE)
        self.assertEqual((await r.json())["name"], "pack-stream")
        self.assertEqual((await self.client.post("/api/sound", json={"name": "pack-trickle"}, headers=WRITE)).status, 400)   # not downloaded
        r = await self.client.get("/api/sound/file/pack-stream.wav")
        self.assertEqual((r.status, r.headers["Content-Type"]), (200, "audio/wav"))
        self.assertEqual((await self.client.get("/api/sound/file/pack-trickle.wav")).status, 404)
        r = await self.client.post("/api/sound/pack/remove", json={"id": "stream"}, headers=WRITE)
        state = await r.json()
        self.assertEqual((state["name"], "pack-stream" in state["sounds"]), ("pink", False))             # back to the default

    async def test_a_failed_download_is_reported_not_hidden(self):
        async def broken(item, dest):
            raise ValueError("Wikimedia answered 404; the file may have moved")
        with mock.patch.object(soundpack, "fetch", broken):
            await self.client.post("/api/sound/pack", json={"id": "trickle"}, headers=WRITE)
            for _ in range(50):
                job = next(p for p in (await (await self.client.get("/api/sound")).json())["pack"] if p["id"] == "trickle")["job"]
                if job and job["state"] == "error":
                    break
                await asyncio.sleep(0.1)
        self.assertEqual(job["text"], "Wikimedia answered 404; the file may have moved")


if __name__ == "__main__":
    unittest.main()
