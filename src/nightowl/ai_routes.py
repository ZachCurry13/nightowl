"""Routes for the local AI setup card: state, find, choose, install, test, and a check on real nights."""
import asyncio
import datetime as dt
import json
import time

from aiohttp import web

from . import ai_setup, ai_updates, recap, stats
from .compare_routes import _compare, ai_choice
from .webcommon import CFG, db_of, json_body, require_admin

PULLER = web.AppKey("puller")


def _bad(err: Exception):
    raise web.HTTPBadRequest(text=str(err)) from None


async def state_get(request):
    require_admin(request, write=False)
    db, url = db_of(request), None
    url, model = ai_choice(db, request.app[CFG])
    models, vram = None, None
    if url:
        models = await ai_setup.models_of(url)
        vram = await ai_setup.gpu_gb(url)
        if vram:   # a loaded model tells us the card's memory; remember it for when nothing is loaded
            await asyncio.to_thread(db.set_meta, "ai_gpu_gb", str(vram))
    saved = db.get_meta("ai_gpu_gb")
    vram = vram if vram else (float(saved) if saved else None)
    have = {m["name"].split(":latest")[0] for m in models or []}
    catalog = [{"name": n, "label": label, "size_gb": gb, "note": note, "installed": n in have,
                "fit": ai_setup.fit_of(gb, vram)} for n, label, gb, note in ai_setup.CATALOG]
    return web.json_response({"url": url, "model": model, "reachable": models is not None, "installed": models or [], "gpu_gb": vram,
                              "backup": db.get_meta("ai_backup") or "", "catalog": catalog, "catalog_date": ai_setup.CATALOG_DATE, "pull": request.app[PULLER].state})


async def find_post(request):
    require_admin(request)
    body = await json_body(request)
    typed = []
    if body.get("url"):
        try:
            typed = [ai_setup.clean_url(body["url"])]
        except ValueError as err:
            _bad(err)
    return web.json_response({"found": await ai_setup.discover(typed)})


async def choose_post(request):
    require_admin(request)
    body, db = await json_body(request), db_of(request)
    try:
        url, model = ai_setup.clean_url(body.get("url")), ai_setup.clean_model(body.get("model"))
    except ValueError as err:
        _bad(err)
    await asyncio.to_thread(db.set_meta, "ai_url", url)
    await asyncio.to_thread(db.set_meta, "ai_model", model)
    return web.json_response({"url": url, "model": model})


async def install_post(request):
    require_admin(request)
    body, db = await json_body(request), db_of(request)
    if body.get("confirm") is not True:
        raise web.HTTPBadRequest(text="Downloads must be confirmed.")
    url, _ = ai_choice(db, request.app[CFG])
    try:
        request.app[PULLER].start(ai_setup.clean_url(body.get("url") or url), ai_setup.clean_model(body.get("model")))
    except ValueError as err:
        _bad(err)
    return web.json_response(request.app[PULLER].state)


async def test_post(request):
    require_admin(request)
    url, model = ai_choice(db_of(request), request.app[CFG])
    if not (url and model):
        raise web.HTTPBadRequest(text="Choose a server and a model first.")
    return web.json_response(await ai_setup.test(url, model))


async def check_post(request):
    """Run the explanation on up to three of the last two weeks' real nights and report plain problems. Nothing leaves the network."""
    require_admin(request)
    cfg, db = request.app[CFG], db_of(request)
    url, model = ai_choice(db, cfg)
    if not (url and model) or db.get_meta("compare_on") != "1":
        raise web.HTTPBadRequest(text="Choose a model and switch the comparison on first.")
    today, out = stats.current_night(time.time(), cfg.tz), []
    for back in range(1, 15):
        day = today - dt.timedelta(days=back)
        result = await asyncio.to_thread(_compare, request, day)
        if not result or not result["enough"]:
            continue
        start = time.monotonic()
        try:
            text = await recap.explain(url, model, result)
            out.append({"date": day.isoformat(), "text": text, "problems": recap.problems(text, result), "seconds": round(time.monotonic() - start, 1)})
        except Exception as err:   # report it, keep checking the rest
            out.append({"date": day.isoformat(), "text": "", "problems": [f"failed: {type(err).__name__}"], "seconds": 0})
        if len(out) == 3:
            break
    return web.json_response({"nights": out})


async def update_check_post(request):
    require_admin(request)
    url, model = ai_choice(db_of(request), request.app[CFG])
    if not (url and model):
        raise web.HTTPBadRequest(text="Choose a server and a model first.")
    return web.json_response(await ai_updates.check(url, model))


async def update_post(request):
    """Keep a copy of the current version, then download the newer one. Nothing is switched or deleted."""
    require_admin(request)
    body, db = await json_body(request), db_of(request)
    if body.get("confirm") is not True:
        raise web.HTTPBadRequest(text="Updates must be confirmed.")
    url, model = ai_choice(db, request.app[CFG])
    if not (url and model):
        raise web.HTTPBadRequest(text="Choose a server and a model first.")
    backup = ai_updates.backup_name(model)
    try:
        request.app[PULLER].check_free()
        await ai_updates.copy(url, model, backup)
        request.app[PULLER].start(url, model)
    except ValueError as err:
        _bad(err)
    await asyncio.to_thread(db.set_meta, "ai_backup", backup)
    return web.json_response(request.app[PULLER].state)


async def rollback_post(request):
    """Go back to the kept copy of the old version."""
    require_admin(request)
    db = db_of(request)
    backup = db.get_meta("ai_backup")
    if not backup:
        raise web.HTTPBadRequest(text="No earlier version was kept.")
    await asyncio.to_thread(db.set_meta, "ai_model", backup)
    return web.json_response({"model": backup})


ROUTES = [web.get("/api/ai/state", state_get), web.post("/api/ai/find", find_post), web.post("/api/ai/choose", choose_post),
          web.post("/api/ai/install", install_post), web.post("/api/ai/test", test_post), web.post("/api/ai/check", check_post),
          web.post("/api/ai/update-check", update_check_post), web.post("/api/ai/update", update_post), web.post("/api/ai/rollback", rollback_post)]
