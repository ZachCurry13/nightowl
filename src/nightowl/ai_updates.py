"""Model update check. Nothing here runs by itself: you press Check, then Update, and a copy of the old version is kept first.
The only outside address is Ollama's public model library, and only the model's name is sent to it."""
import hashlib
import re

import aiohttp

from .webcommon import read_limited

REGISTRY = "https://registry.ollama.ai"
LIMIT = 1 << 20


def backup_name(model: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]", "-", model.split("/")[-1]) + "-nightowl-backup"


async def local_digest(url: str, model: str) -> str | None:
    from .ai_setup import _get, _session
    try:
        async with _session() as s:
            tags = await _get(s, url + "/api/tags")
    except Exception:
        return None
    want = model if ":" in model else model + ":latest"
    return next((str(m.get("digest", "")).removeprefix("sha256:") for m in tags.get("models", []) if m.get("name") == want), None)


async def remote_digest(model: str) -> str:
    """The library's current version of a model: the sha256 of its manifest, which is what Ollama stores."""
    repo, _, tag = model.partition(":")
    repo = repo if "/" in repo else "library/" + repo
    headers = {"Accept": "application/vnd.docker.distribution.manifest.v2+json"}
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=20)) as s, s.get(f"{REGISTRY}/v2/{repo}/manifests/{tag or 'latest'}", headers=headers) as r:
        raw = await read_limited(r.content, LIMIT)
        if r.status != 200 or len(raw) > LIMIT:
            raise ValueError(f"The model library answered {r.status} for {model}")
    return hashlib.sha256(raw).hexdigest()


async def check(url: str, model: str) -> dict:
    have = await local_digest(url, model)
    if have is None:
        return {"ok": False, "error": "That model is not installed on the server."}
    try:
        latest = await remote_digest(model)
    except (aiohttp.ClientError, ValueError, TimeoutError) as err:
        return {"ok": False, "error": str(err)[:160] or type(err).__name__}
    return {"ok": True, "newer": latest != have}


async def copy(url: str, source: str, destination: str) -> None:
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=30)) as s, s.post(url + "/api/copy", json={"source": source, "destination": destination}) as r:
        if r.status != 200:
            raise ValueError(f"The AI server answered {r.status} when keeping a copy of the old version")
