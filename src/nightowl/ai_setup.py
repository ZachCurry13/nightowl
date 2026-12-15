"""Local AI setup: find Ollama on your own network, see which models fit, install one, test it.
Everything here talks only to addresses on your own network (recap.is_local), with timeouts and size limits."""
import asyncio
import json
import logging
import re
import time
from urllib.parse import urlsplit

import aiohttp

from . import recap
from .webcommon import read_limited

log = logging.getLogger("nightowl")
PORTS, NAMES = (11434, 30068), ("ollama", "host.docker.internal", "127.0.0.1")
HEADROOM_GB = 1.5   # spare graphics memory a model needs beyond its file size to run fast
LIMIT = 200_000
# Hand-written list, small to large. Sizes and notes were copied from another project's list reviewed on CATALOG_DATE
# and not rechecked here. This job (two or three plain sentences) needs only a small model.
CATALOG_DATE = "2026-09-24"
CATALOG = (
    ("qwen2.5:3b", "Qwen 2.5 3B", 1.9, "quick; fine on a processor"),
    ("llama3.2", "Llama 3.2 3B", 2.0, "quick; fine on a processor"),
    ("gemma3:4b", "Gemma 3 4B", 3.3, "a bit more careful"),
    ("qwen2.5:7b", "Qwen 2.5 7B", 4.7, "careful; wants a graphics card"),
    ("llama3.1:8b", "Llama 3.1 8B", 4.9, "careful; wants a graphics card"),
)
MODEL_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/-]{0,79}")


def clean_model(name) -> str:
    name = str(name or "").strip()
    if not MODEL_RE.fullmatch(name):
        raise ValueError("That is not a valid model name")
    return name


def clean_url(text) -> str:
    parts = urlsplit(str(text or "").strip())
    if parts.scheme not in ("http", "https") or not parts.hostname or parts.path not in ("", "/") or parts.query:
        raise ValueError("Use an address like http://192.168.1.20:11434")
    url = f"{parts.scheme}://{parts.netloc}"
    if not recap.is_local(url):
        raise ValueError("The AI address must be on your own network")
    return url


def fit_of(size_gb: float, vram_gb: float | None) -> str:
    if vram_gb is None:
        return "unknown"
    return "fits" if size_gb + HEADROOM_GB <= vram_gb else "tight" if size_gb <= vram_gb else "too_big"


def gateway() -> str | None:
    """The container's default gateway (where the host usually is), read from the kernel's route table."""
    try:
        for line in open("/proc/net/route", encoding="ascii").read().splitlines()[1:]:
            f = line.split()
            if f[1] == "00000000":
                return ".".join(str(b) for b in bytes.fromhex(f[2])[::-1])
    except (OSError, ValueError, IndexError):
        pass
    return None


def candidates(extra: list[str]) -> list[str]:
    hosts = [*NAMES, *([gateway()] if gateway() else [])]
    urls = [*extra, *(f"http://{h}:{p}" for h in hosts for p in PORTS)]
    return list(dict.fromkeys(u for u in urls if u and recap.is_local(u)))


async def _get(session, url):
    async with session.get(url) as r:
        raw = await read_limited(r.content, LIMIT)
        if r.status != 200 or len(raw) > LIMIT:
            raise ValueError(f"bad answer {r.status}")
        return json.loads(raw)


def _session(total: float = 2):
    return aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=total))


async def models_of(url: str) -> list[dict] | None:
    """Installed models, or None when the server does not answer."""
    try:
        async with _session() as s:
            tags = await _get(s, url + "/api/tags")
        return [{"name": str(m.get("name", ""))[:80], "size_gb": round(m.get("size", 0) / 2**30, 1)} for m in tags.get("models", [])[:100]]
    except Exception:  # any failure means "not there": refused, timed out, not Ollama
        return None


async def discover(extra: list[str]) -> list[dict]:
    found = await asyncio.gather(*(models_of(u) for u in candidates(extra)))
    return [{"url": u, "models": m} for u, m in zip(candidates(extra), found) if m is not None]


async def gpu_gb(url: str) -> float | None:
    """Graphics memory in use by the largest loaded model (0 means processor only); None when nothing is loaded."""
    try:
        async with _session() as s:
            ps = await _get(s, url + "/api/ps")
        loaded = [m for m in ps.get("models", []) if isinstance(m, dict)]
        return round(max(m.get("size_vram", 0) for m in loaded) / 2**30, 1) if loaded else None
    except Exception:
        return None


async def test(url: str, model: str) -> dict:
    """One tiny question: does it answer, how fast, and does it sit on the graphics card."""
    body = {"model": model, "prompt": "Reply with the single word: ready", "stream": False, "keep_alive": "20s", "options": {"num_predict": 16}}
    start = time.monotonic()
    try:
        async with _session(120) as s, s.post(url + "/api/generate", json=body) as r:
            raw = await read_limited(r.content, LIMIT)
            if r.status != 200:
                return {"ok": False, "error": f"The AI server answered {r.status}: {raw[:120].decode(errors='replace')}"}
            answer = str(json.loads(raw).get("response", "")).strip()[:80]
    except Exception as err:
        return {"ok": False, "error": f"No answer: {type(err).__name__}"}
    return {"ok": bool(answer), "seconds": round(time.monotonic() - start, 1), "answer": answer, "gpu_gb": await gpu_gb(url)}


class Puller:
    """One background download at a time, with progress the page can poll."""
    def __init__(self):
        self.state: dict = {}
        self.task = None

    def check_free(self) -> None:
        if self.task and not self.task.done():
            raise ValueError("A download is already running")

    def start(self, url: str, model: str) -> None:
        self.check_free()
        self.state = {"model": model, "status": "starting", "total": 0, "completed": 0, "error": "", "done": False}
        self.task = asyncio.create_task(self._run(url, model))

    async def _run(self, url: str, model: str) -> None:
        try:
            timeout = aiohttp.ClientTimeout(total=7200, sock_read=300)
            async with aiohttp.ClientSession(timeout=timeout) as s, s.post(url + "/api/pull", json={"model": model, "stream": True}) as r:
                if r.status != 200:
                    raise ValueError(f"The AI server answered {r.status}")
                async for line in r.content:
                    d = json.loads(line)
                    if d.get("error"):
                        raise ValueError(str(d["error"])[:200])
                    self.state.update(status=str(d.get("status", ""))[:60], total=d.get("total", self.state["total"]), completed=d.get("completed", self.state["completed"]))
            self.state["status"] = "done"
        except Exception as err:
            log.warning("model download failed: %s", type(err).__name__)
            self.state["error"] = str(err)[:200] or type(err).__name__
        self.state["done"] = True
