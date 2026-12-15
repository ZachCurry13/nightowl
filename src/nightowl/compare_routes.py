"""Routes for the compare-to-typical option: settings (switch, birthdate, AI switch), the comparison, the AI explanation."""
import asyncio
import datetime as dt
import time

from aiohttp import web

from . import norms, recap, stats
from .webcommon import CFG, db_of, json_body, require_admin


def ai_choice(db, cfg) -> tuple[str, str]:
    """The AI server and model: the ones chosen in the app win over the environment settings."""
    return db.get_meta("ai_url") or cfg.ollama_url, db.get_meta("ai_model") or cfg.ollama_model


def _settings(request) -> dict:
    db, cfg = db_of(request), request.app[CFG]
    url, model = ai_choice(db, cfg)
    return {"on": db.get_meta("compare_on") == "1", "birthdate": db.get_meta("compare_birthdate") or "",
            "ai": db.get_meta("compare_ai") == "1", "ai_available": bool(url and model and recap.is_local(url))}


async def settings_get(request):
    require_admin(request, write=False)
    return web.json_response(await asyncio.to_thread(_settings, request))


async def settings_post(request):
    require_admin(request)
    body, db, cfg = await json_body(request), db_of(request), request.app[CFG]
    try:
        if "birthdate" in body:
            text = str(body["birthdate"]).strip()
            if text:
                norms.parse_birthdate(text, stats.current_night(time.time(), cfg.tz) + dt.timedelta(days=1))
            await asyncio.to_thread(db.set_meta, "compare_birthdate", text)
    except ValueError as err:
        raise web.HTTPBadRequest(text=str(err)) from None
    for key, meta in (("on", "compare_on"), ("ai", "compare_ai")):
        if key in body:
            await asyncio.to_thread(db.set_meta, meta, "1" if body[key] is True else "0")
    return web.json_response(await asyncio.to_thread(_settings, request))


def _compare(request, day: dt.date) -> dict | None:
    db, cfg = db_of(request), request.app[CFG]
    if db.get_meta("compare_on") != "1" or not db.get_meta("compare_birthdate"):
        return None
    birth = dt.date.fromisoformat(db.get_meta("compare_birthdate"))
    rows = db.between(*stats.night_window(day, cfg.tz))
    asleep = [r for r in rows if r["sleep"] in stats.ASLEEP]
    summary = {"asleep_min": stats.asleep_minutes(rows), "avg_hr_asleep": stats._avg(asleep, "hr"), "avg_ox_asleep": stats._avg(asleep, "ox")}
    return norms.compare(summary, norms.age_months(birth, day))


def _day(request) -> dt.date:
    try:
        return dt.date.fromisoformat(request.query["date"]) if "date" in request.query \
            else stats.current_night(time.time(), request.app[CFG].tz)
    except ValueError:
        raise web.HTTPBadRequest(text="date must be YYYY-MM-DD") from None


async def compare_get(request):
    require_admin(request, write=False)
    result = await asyncio.to_thread(_compare, request, _day(request))
    return web.json_response({"on": result is not None, "result": result})


async def explain_post(request):
    require_admin(request)
    db, cfg = db_of(request), request.app[CFG]
    url, model = ai_choice(db, cfg)
    if db.get_meta("compare_ai") != "1" or not (url and model):
        raise web.HTTPBadRequest(text="The AI explanation is switched off or not set up.")
    result = await asyncio.to_thread(_compare, request, _day(request))
    if not result or not result["enough"]:
        raise web.HTTPBadRequest(text="Not enough sleep data for that night.")
    try:
        text = await recap.explain(url, model, result)
    except (ValueError, OSError, asyncio.TimeoutError) as err:
        raise web.HTTPFailedDependency(text=f"AI explanation failed: {err}") from None
    except Exception as err:   # aiohttp client errors and bad JSON from the model server
        raise web.HTTPFailedDependency(text=f"AI explanation failed: {type(err).__name__}") from None
    return web.json_response({"text": text})


ROUTES = [web.get("/api/compare/settings", settings_get), web.post("/api/compare/settings", settings_post),
          web.get("/api/compare", compare_get), web.post("/api/compare/explain", explain_post)]
