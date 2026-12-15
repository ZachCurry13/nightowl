"""Routes for night notes, what changed, the skin-unit check and data export/import."""
import asyncio
import csv
import datetime as dt
import io
import time

from aiohttp import web

from . import changes, notes, rhythm, skin, stats
from .db import COLUMNS
from .webcommon import CFG, db_of, json_body, read_limited, require_admin

MAX_IMPORT = 20 * 1024 * 1024


def _bad(err: Exception):
    raise web.HTTPBadRequest(text=str(err)) from None


async def notes_get(request):
    require_admin(request, write=False)
    q = request.query
    try:
        dt.date.fromisoformat(q.get("from", "")), dt.date.fromisoformat(q.get("to", ""))
    except ValueError:
        _bad(ValueError("from and to must be YYYY-MM-DD"))
    return web.json_response(await asyncio.to_thread(notes.get, db_of(request), q["from"], q["to"]))


async def notes_post(request):
    require_admin(request)
    body = await json_body(request)
    try:
        return web.json_response(await asyncio.to_thread(notes.save, db_of(request), body.get("date"), body.get("tags", []), body.get("note", "")))
    except (ValueError, TypeError) as err:
        _bad(err)


async def rhythm_get(request):
    require_admin(request, write=False)
    cfg = request.app[CFG]
    return web.json_response(await asyncio.to_thread(rhythm.summary, db_of(request), stats.current_night(time.time(), cfg.tz), cfg.tz))


async def changes_get(request):
    require_admin(request, write=False)
    cfg = request.app[CFG]
    return web.json_response(await asyncio.to_thread(changes.compare, db_of(request), stats.current_night(time.time(), cfg.tz), cfg.tz))


async def skin_get(request):
    require_admin(request, write=False)
    db = db_of(request)
    return web.json_response({"unit": db.get_meta("skin_unit") or "celsius", "confirmed": db.get_meta("skin_confirmed") == "1"})


async def skin_post(request):
    """Body: {"fahrenheit": 98.4}. Compares the newest worn reading with the thermometer; {"unit": "..."} saves a choice."""
    require_admin(request)
    body, db = await json_body(request), db_of(request)
    if "unit" in body:
        if body["unit"] not in skin.UNITS:
            _bad(ValueError("unknown unit"))
        await asyncio.to_thread(db.set_meta, "skin_unit", body["unit"])
        await asyncio.to_thread(db.set_meta, "skin_confirmed", "1")
        return web.json_response({"unit": body["unit"]})
    try:
        thermometer = float(body.get("fahrenheit"))
    except (TypeError, ValueError):
        _bad(ValueError("fahrenheit must be a number"))
    now = int(time.time())
    rows = await asyncio.to_thread(lambda: [r for r in db.between(now - 7200, now + 1) if r["skin"] is not None and r["hr"] is not None])
    if not rows:
        _bad(ValueError("No worn skin reading in the last two hours. Put the sock on and try again."))
    raw = rows[-1]["skin"]
    return web.json_response({"raw": raw, "matches": skin.matches(raw, thermometer), "as_celsius_f": skin.to_f(raw, "celsius")})


async def export_csv(request):
    require_admin(request, write=False)
    db = db_of(request)

    def build() -> str:
        out = io.StringIO()
        w = csv.writer(out)
        w.writerow(COLUMNS)
        for r in db.between(0, 2**31):
            w.writerow([r[c] for c in COLUMNS])
        return out.getvalue()

    text = await asyncio.to_thread(build)
    return web.Response(text=text, content_type="text/csv", headers={"Content-Disposition": 'attachment; filename="nightowl-readings.csv"'})


async def import_csv(request):
    """Merge readings from a CSV made by the export. Existing times are kept; nothing is replaced or deleted."""
    require_admin(request)
    raw = await read_limited(request.content, MAX_IMPORT)
    if len(raw) > MAX_IMPORT:
        _bad(ValueError("File is over 20 MB"))
    try:
        reader = csv.DictReader(io.StringIO(raw.decode("utf-8")))
        if "ts" not in (reader.fieldnames or []):
            raise ValueError("Not a NightOwl export (no ts column)")
        rows = []
        for line in reader:
            row = {c: (None if line.get(c) in (None, "") else line[c]) for c in COLUMNS}
            row["ts"] = int(row["ts"])
            for c in COLUMNS:
                if c not in ("ts", "alerts", "src", "raw") and row[c] is not None:
                    row[c] = float(row[c])
            row["alerts"], row["src"] = row["alerts"] or "", "import"
            rows.append(row)
    except (ValueError, UnicodeDecodeError, KeyError) as err:
        _bad(ValueError(f"Could not read that file: {err}"))
    added = await asyncio.to_thread(db_of(request).insert_many, rows)
    return web.json_response({"read": len(rows), "added": added})


async def backup(request):
    """A consistent copy of the whole database (readings, notes, settings, share and key hashes)."""
    require_admin(request, write=False)
    data = await asyncio.to_thread(db_of(request).backup_bytes)
    return web.Response(body=data, content_type="application/octet-stream", headers={"Content-Disposition": 'attachment; filename="nightowl-backup.db"'})


ROUTES = [web.get("/api/notes", notes_get), web.post("/api/notes", notes_post), web.get("/api/changes", changes_get), web.get("/api/rhythm", rhythm_get),
          web.get("/api/skin", skin_get), web.post("/api/skin", skin_post),
          web.get("/api/export/readings.csv", export_csv), web.post("/api/import/readings", import_csv), web.get("/api/export/backup.db", backup)]
