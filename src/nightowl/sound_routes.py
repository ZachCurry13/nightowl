"""Routes for the nursery sound: settings, a test, stop, an uploaded file, and the sound files themselves.
The speaker cannot sign in, so /sound/<secret>/<file> is open to anyone who has the secret in the address. It serves only the sound files."""
import asyncio
import hmac
import logging
import os

from aiohttp import web

from . import noise, sound, soundpack
from .webcommon import db_of, json_body, require_admin

log = logging.getLogger("nightowl")
PLAYER = web.AppKey("sound_player")
MAGIC = {"wav": (b"RIFF",), "mp3": (b"ID3", b"\xff\xfb", b"\xff\xf3", b"\xff\xf2"), "ogg": (b"OggS",)}


def state_of(request) -> dict:
    p, db, found = request.app[PLAYER], db_of(request), request.app[PLAYER].custom()
    have = soundpack.installed(p.folder)
    return {**sound.get(db), "playing": p.playing, "error": p.error, "custom": bool(found), "custom_ext": found[0].rsplit(".", 1)[1] if found else "",
            "sounds": {**noise.SOUNDS, **{f"pack-{i['id']}": i["name"] for i in soundpack.PACK if i["id"] in have}},
            "pack": soundpack.listing(p.folder, p.jobs), "pack_checked": soundpack.CHECKED}


async def sound_get(request):
    require_admin(request, write=False)
    return web.json_response(await asyncio.to_thread(state_of, request))


async def sound_post(request):
    require_admin(request)
    body, db, p = await json_body(request), db_of(request), request.app[PLAYER]
    try:
        changes = await asyncio.to_thread(lambda: sound.clean(body, sound.get(db), bool(p.custom()), soundpack.installed(p.folder)))
    except ValueError as err:
        raise web.HTTPBadRequest(text=str(err)) from None
    for k, v in changes.items():
        await asyncio.to_thread(db.set_meta, f"sound_{k}", v)
    if changes.get("name") in noise.SOUNDS:
        asyncio.create_task(_prepare(p, changes["name"]))   # make the file now so the first night does not wait for it
    return web.json_response(await asyncio.to_thread(state_of, request))


async def _prepare(p, name):
    try:
        await p.file_for(name)
    except Exception:
        pass


async def sound_test(request):
    require_admin(request)
    try:
        await request.app[PLAYER].test()
    except (ValueError, sound.cast.CastError) as err:
        log.warning("sound test failed: %s", err)   # 424, not 502: a proxy such as Cloudflare replaces a 502 with its own page and hides this message
        raise web.HTTPFailedDependency(text=str(err)) from None
    return web.json_response({"playing": True, "seconds": 10})


async def sound_stop(request):
    require_admin(request)
    s = await asyncio.to_thread(sound.get, db_of(request))
    if s["speaker"]:
        await request.app[PLAYER].halt(s)
    return web.json_response({"playing": False})


async def sound_upload(request):
    """Your own file (wav, mp3, ogg or m4a, up to 25 MB). The file's type is checked by its first bytes, not its name."""
    require_admin(request)
    ext = request.query.get("ext", "")
    if ext not in sound.CUSTOM_TYPES:
        raise web.HTTPBadRequest(text="Use a wav, mp3, ogg or m4a file")
    p, size, first = request.app[PLAYER], 0, b""
    os.makedirs(p.folder, exist_ok=True)
    tmp = os.path.join(p.folder, "upload.part")
    try:
        with open(tmp, "wb") as f:
            async for chunk in request.content.iter_chunked(65536):
                first, size = first or chunk[:12], size + len(chunk)
                if size > sound.MAX_CUSTOM:
                    raise web.HTTPRequestEntityTooLarge(max_size=sound.MAX_CUSTOM, actual_size=size, text="File is over 25 MB")
                f.write(chunk)
        if not size or not (first[4:8] == b"ftyp" if ext == "m4a" else first.startswith(MAGIC[ext])):
            raise web.HTTPBadRequest(text=f"That does not look like a {ext} file")
        for other in sound.CUSTOM_TYPES:
            if other != ext and os.path.exists(os.path.join(p.folder, f"custom.{other}")):
                os.remove(os.path.join(p.folder, f"custom.{other}"))
        os.replace(tmp, os.path.join(p.folder, f"custom.{ext}"))
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    return web.json_response({"saved": True, "size": size})


async def _file(request, name: str):
    base, _, ext = name.rpartition(".")
    p = request.app[PLAYER]
    try:
        if base not in noise.SOUNDS and base != "custom" and not base.startswith("pack-"):
            raise ValueError
        path, mime = await p.file_for(base)
        if path.rsplit(".", 1)[1] != ext:
            raise ValueError
    except ValueError:
        raise web.HTTPNotFound() from None
    return web.FileResponse(path, headers={"Content-Type": mime, "Access-Control-Allow-Origin": "*", "Cross-Origin-Resource-Policy": "cross-origin"})


async def sound_file_open(request):   # for the speaker: the secret is in the address
    if not hmac.compare_digest(request.match_info["token"], await asyncio.to_thread(sound.token, db_of(request))):
        raise web.HTTPNotFound()
    return await _file(request, request.match_info["name"])


async def sound_file_preview(request):   # for this page: signed in instead
    return await _file(request, request.match_info["name"])


ROUTES = [web.get("/api/sound", sound_get), web.post("/api/sound", sound_post), web.post("/api/sound/test", sound_test), web.post("/api/sound/stop", sound_stop),
          web.post("/api/sound/upload", sound_upload), web.get("/api/sound/file/{name}", sound_file_preview), web.get("/sound/{token}/{name}", sound_file_open)]


def install(app: web.Application, cfg, db) -> None:
    app[PLAYER] = sound.SoundPlayer(db, os.path.join(cfg.config_dir, "sounds"))
