"""Models that can read pictures, for the camera's position check: which ones your own AI server has, which ones it could get, and what each of them says about one and the same picture."""
import asyncio
import json
import time

import aiohttp
from aiohttp import web

from . import ai_setup, camera, camlook
from .ai_routes import PULLER
from .webcommon import CAM, db_of, json_body, read_limited, require_admin

# A short hand-written list, small to large: names and sizes as ollama.com listed them on CATALOG_DATE. Which one is best on a crib at night has not been measured, so the page offers a comparison.
CATALOG_DATE = "2026-12-28"
CATALOG = (("moondream", "Moondream", 1.7), ("qwen3-vl:2b-instruct", "Qwen3-VL 2B", 1.9), ("qwen3-vl:4b-instruct", "Qwen3-VL 4B", 3.3), ("gemma3:4b", "Gemma 3 4B", 3.4))
KNOWN = {name for name, _, _ in CATALOG}
SHOW_MAX = 2_000_000   # what a model can do comes with its license and template
SAME_FOR = 15 * 60     # seconds one picture stays good for asking the next model about it
_reads: dict[tuple[str, str], bool] = {}   # (server, model) -> can read pictures; that never changes


def plain(name: str) -> str:
    return name.removesuffix(":latest")


async def _can_read(url: str, name: str) -> bool:
    if (url, name) not in _reads:
        try:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=5)) as s, s.post(url + "/api/show", json={"model": name}) as r:
                can = json.loads(await read_limited(r.content, SHOW_MAX)).get("capabilities")
        except Exception:  # noqa: BLE001  (no answer: the list below decides, this time)
            can = None
        if not isinstance(can, list):   # also a server too old to say
            return plain(name) in KNOWN
        _reads[url, name] = "vision" in can
    return _reads[url, name]


async def readers(url: str) -> list[dict] | None:
    """The installed models that can read pictures, or None when the AI server does not answer."""
    have = await ai_setup.models_of(url)
    if have is None:
        return None
    can = await asyncio.gather(*(_can_read(url, m["name"]) for m in have))
    return [{"name": plain(m["name"]), "size_gb": m["size_gb"]} for m, ok in zip(have, can) if ok]


async def pick(url: str, model: str) -> str:
    """The model to use when the position check is switched on: the chosen one, or else one that is already there. ValueError when there is nothing to use."""
    if not url:
        raise ValueError("Choose an AI server first: Settings, Insights, AI setup.")
    have = await readers(url)
    names = [m["name"] for m in have or []]
    if have is None or plain(model) in names:   # a server that is off right now: the check itself says so
        return model
    if not names:
        raise ValueError("Install a model that can read pictures first.")
    return next((n for n, _, _ in CATALOG if n in names), names[0])


async def models(request):
    require_admin(request, write=False)
    db, w = db_of(request), request.app[CAM]
    c, url = await asyncio.to_thread(camera.get, db), await asyncio.to_thread(w.ai)
    have = await readers(url) if url else None
    there = {m["name"]: m["size_gb"] for m in have or []}
    rows = [{"name": n, "label": label, "size_gb": there.get(n, gb), "installed": n in there} for n, label, gb in CATALOG]
    rows += [{"name": n, "label": n, "size_gb": gb, "installed": True} for n, gb in there.items() if n not in KNOWN]
    return web.json_response({"server": bool(url), "reachable": have is not None, "model": plain(c["ai_model"]), "works": plain(c["ai_model"]) in there, "models": rows, "date": CATALOG_DATE,
                              "pull": request.app[PULLER].state})


async def check(request):
    """The Picture check: the picture the camera shows now goes to the AI server on your own network and the answers come back. "same" asks another model about the picture before. Nothing is saved."""
    require_admin(request)
    body, db, w = await json_body(request), db_of(request), request.app[CAM]
    c, url = await asyncio.to_thread(camera.get, db), await asyncio.to_thread(w.ai)
    if not url:
        raise web.HTTPBadRequest(text="No AI server is chosen yet (Settings, Insights, AI setup).")
    try:
        model = ai_setup.clean_model(body.get("model") or c["ai_model"])
    except ValueError as err:
        raise web.HTTPBadRequest(text=str(err)) from None
    started = time.time()
    if not (body.get("same") is True and w.tested and started - w.tested[0] < SAME_FOR):
        jpeg = await w.for_viewer()
        if jpeg is None:
            raise web.HTTPBadRequest(text="The camera has no picture right now.")
        w.tested = (started, jpeg)
    try:
        answers = await camlook.describe(url, model, w.tested[1], c["look_more"] == "1")
    except Exception as err:  # noqa: BLE001
        raise web.HTTPBadRequest(text=f"The check did not work: {camlook.why(err, model)}") from None
    return web.json_response({"answers": answers, "model": model, "seconds": round(time.time() - started, 1)})


async def tested(request):
    """The picture of the last Picture check, so the answers can be judged. It is only ever in memory."""
    require_admin(request, write=False)
    got = request.app[CAM].tested
    if not got:
        raise web.HTTPNotFound(text="No picture was checked yet.")
    return web.Response(body=got[1], content_type="image/jpeg", headers={"Cache-Control": "no-store"})


ROUTES = [web.get("/api/camera/models", models), web.post("/api/camera/picturecheck", check), web.get("/api/camera/tested", tested)]
