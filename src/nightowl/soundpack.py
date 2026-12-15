"""Free nature sounds from Wikimedia Commons, fetched only when you tap Get. Nothing is bundled in NightOwl.
The list below was checked by hand on CHECKED (license, author, link, size, and that each file is plain PCM WAV); Commons can change or remove a file,
so a failed download is reported plainly. Only CC0 and CC BY files are listed; the app shows each author and license. This is not legal advice.
A downloaded recording is turned into a quiet mono loop with its ends blended, so a speaker can play it for ten minutes without a gap; the original is not kept."""
import array
import asyncio
import itertools
import logging
import os
import tempfile
import wave
from urllib.parse import quote, urlsplit

import aiohttp

from . import __version__, noise

log = logging.getLogger("nightowl")
CHECKED = "2026-12-14"
HOSTS, SCHEMES = {"upload.wikimedia.org"}, {"https"}
MAX_DOWNLOAD = 60 * 1024 * 1024
OUT_RATE = 24000      # Hz of the finished loop; a smaller original keeps its own rate
LOOP_SECONDS = 600
FADE_S = 2
PACK = [
    {"id": "rain-leaves", "name": "Rain on leaves", "title": "Rain on leaves (Gravity Sound).wav", "author": "Gravity Sound", "license": "CC BY 4.0", "license_url": "https://creativecommons.org/licenses/by/4.0/",
     "url": "https://upload.wikimedia.org/wikipedia/commons/9/92/Rain_on_leaves_%28Gravity_Sound%29.wav", "size": 22257052},
    {"id": "rain-drops", "name": "Rain drops", "title": "Rain drops (Gravity Sound).wav", "author": "Gravity Sound", "license": "CC BY 4.0", "license_url": "https://creativecommons.org/licenses/by/4.0/",
     "url": "https://upload.wikimedia.org/wikipedia/commons/6/6b/Rain_drops_%28Gravity_Sound%29.wav", "size": 20784862},
    {"id": "forest-wind", "name": "Wind in the forest", "title": "Wind in forest (Gravity Sound).wav", "author": "Gravity Sound", "license": "CC BY 4.0", "license_url": "https://creativecommons.org/licenses/by/4.0/",
     "url": "https://upload.wikimedia.org/wikipedia/commons/4/47/Wind_in_forest_%28Gravity_Sound%29.wav", "size": 13778554},
    {"id": "forest", "name": "Forest ambience", "title": "Forest ambience (Gravity Sound).wav", "author": "Gravity Sound", "license": "CC BY 4.0", "license_url": "https://creativecommons.org/licenses/by/4.0/",
     "url": "https://upload.wikimedia.org/wikipedia/commons/b/be/Forest_ambience_%28Gravity_Sound%29.wav", "size": 8744482},
    {"id": "stream", "name": "Stream", "title": "433589 jackthemurray stream-river-water-up-close.wav", "author": "jackthemurray", "license": "CC0", "license_url": "https://creativecommons.org/publicdomain/zero/1.0/",
     "url": "https://upload.wikimedia.org/wikipedia/commons/5/54/433589_jackthemurray_stream-river-water-up-close.wav", "size": 19841038},
    {"id": "trickle", "name": "Water trickle", "title": "363120 fractalstudios water-trickle.wav", "author": "FractalStudios", "license": "CC0", "license_url": "https://creativecommons.org/publicdomain/zero/1.0/",
     "url": "https://upload.wikimedia.org/wikipedia/commons/a/a6/363120_fractalstudios_water-trickle.wav", "size": 5833216},
]


def get(pack_id: str) -> dict | None:
    return next((p for p in PACK if p["id"] == pack_id), None)


def path_for(folder: str, pack_id: str) -> str:
    return os.path.join(folder, f"pack-{pack_id}.wav")


def installed(folder: str) -> set[str]:
    return {p["id"] for p in PACK if os.path.exists(path_for(folder, p["id"]))}


def listing(folder: str, jobs: dict) -> list[dict]:
    have = installed(folder)
    return [{"id": p["id"], "name": p["name"], "author": p["author"], "license": p["license"], "license_url": p["license_url"], "size_mb": round(p["size"] / 1048576),
             "page": "https://commons.wikimedia.org/wiki/File:" + quote(p["title"].replace(" ", "_")), "installed": p["id"] in have, "job": jobs.get(p["id"])} for p in PACK]


async def fetch(item: dict, dest: str) -> None:
    """Download one listed file to dest. Only the listed host over https, no redirects, a size cap, a timeout, and the bytes must be a WAV."""
    parts = urlsplit(item["url"])
    if parts.scheme not in SCHEMES or parts.hostname not in HOSTS:
        raise ValueError("That address is not allowed")
    size, first = 0, b""
    headers = {"User-Agent": f"NightOwl/{__version__} (self-hosted baby monitor app; https://github.com/ZachCurry13/nightowl)"}
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=600, sock_read=30)) as s, s.get(item["url"], headers=headers, allow_redirects=False) as r:
        if r.status != 200:
            raise ValueError(f"Wikimedia answered {r.status}; the file may have moved")
        with open(dest, "wb") as f:
            async for chunk in r.content.iter_chunked(65536):
                first, size = first or chunk[:12], size + len(chunk)
                if size > MAX_DOWNLOAD or size > item["size"] * 1.1:
                    raise ValueError("The file is bigger than the list says, so it was dropped")
                f.write(chunk)
    if not (first[:4] == b"RIFF" and first[8:12] == b"WAVE") or size < item["size"] * 0.9:
        raise ValueError("The download is not the file the list expects, so it was dropped")


def _mono16(raw: bytes, ch: int, width: int) -> array.array:
    if width == 1:
        a = array.array("h", [(b - 128) << 8 for b in raw])
    else:   # keep the top 16 bits of each sample (16, 24 or 32 bit PCM)
        buf = bytearray(len(raw) // width * 2)
        buf[0::2], buf[1::2] = raw[width - 2::width], raw[width - 1::width]
        a = array.array("h")
        a.frombytes(bytes(buf))
        if os.sys.byteorder == "big":
            a.byteswap()
    return array.array("d", a) if ch == 1 else array.array("d", ((l + r) / 2 for l, r in zip(a[0::2], a[1::2])))   # compact arrays: a long recording is millions of samples


def convert(src: str, dest: str) -> None:
    """PCM WAV (8 to 32 bit, mono or stereo) into a quiet mono loop of about LOOP_SECONDS. Raises ValueError for anything else."""
    try:
        with wave.open(src, "rb") as w:
            ch, width, rate, frames = w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()
            if ch not in (1, 2) or width not in (1, 2, 3, 4) or rate < 8000 or frames < 5 * rate:
                raise ValueError("This WAV file is not one NightOwl can read (it must be 8 to 32 bit PCM, mono or stereo, and at least 5 seconds)")
            mono = _mono16(w.readframes(frames), ch, width)
    except (wave.Error, EOFError) as err:
        raise ValueError(f"This WAV file is not one NightOwl can read ({err})") from None
    out_rate = min(rate, OUT_RATE)
    if rate > out_rate:   # average each stretch of the original into one sample: a cheap low-pass, so no harsh aliasing
        step = rate / out_rate
        total = array.array("d", itertools.accumulate(mono, initial=0.0))
        mono = array.array("d", ((total[int((i + 1) * step)] - total[int(i * step)]) / max(1, int((i + 1) * step) - int(i * step)) for i in range(int(len(mono) / step) - 1)))
        del total
    loop = noise.to_pcm(noise.seam(mono, FADE_S * out_rate))
    noise.write_samples(loop, dest, out_rate, max(1, round(LOOP_SECONDS * out_rate / len(loop))))


async def install(item: dict, folder: str, job: dict) -> None:
    """Download, convert and save one sound. job is updated for the page; the raw download never stays on disk."""
    os.makedirs(folder, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=folder, suffix=".dl")
    os.close(fd)
    try:
        job["text"] = "Downloading…"
        await fetch(item, tmp)
        job["text"] = "Getting it ready…"
        await asyncio.to_thread(convert, tmp, path_for(folder, item["id"]))
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
