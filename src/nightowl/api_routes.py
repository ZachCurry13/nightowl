"""Routes for signal tests, device info, body-position labels, reports and logs."""
import asyncio
import json
import time

from aiohttp import web

from . import insights, reports, signal_test, stats
from .webcommon import CFG, STARTED, STATUS, db_of, json_body, require_admin


def _fail(err: Exception):
    raise web.HTTPBadRequest(text=str(err)) from None


async def tests_get(request):
    db, now = db_of(request), time.time()

    def work():
        tests = [signal_test.describe(db, t, now) for t in db.list_tests()]
        return {"tests": tests, **signal_test.compare(tests), "durations": signal_test.DURATIONS}

    return web.json_response(await asyncio.to_thread(work))


async def tests_post(request):
    require_admin(request)
    body = await json_body(request)
    try:
        minutes = int(body.get("minutes", 10))
        test_id = await asyncio.to_thread(signal_test.start, db_of(request), request.app[STATUS], body.get("location"), minutes, time.time())
    except (ValueError, TypeError) as err:  # TestError is a ValueError
        _fail(err)
    return web.json_response({"id": test_id})


async def tests_stop(request):
    require_admin(request)
    return web.json_response({"stopped": await asyncio.to_thread(signal_test.stop, db_of(request), request.app[STATUS], time.time())})


async def device_get(request):
    db, st, now = db_of(request), request.app[STATUS], time.time()
    rows = await asyncio.to_thread(db.between, int(now) - 48 * 3600, int(now) + 1)
    step = max(1, len(rows) // 300)
    sampled = rows[::step]
    latest = await asyncio.to_thread(db.latest)
    return web.json_response({
        "device": st.device, "latest": latest, "latest_age": None if latest is None else round(now - latest["ts"]),
        "battery": [{"t": r["ts"], "v": r["battery"]} for r in sampled if r["battery"] is not None],
        "signal": [{"t": r["ts"], "v": r["signal"]} for r in sampled if r["signal"] is not None],
    })


async def position_get(request):
    db, cfg, now = db_of(request), request.app[CFG], time.time()
    today = stats.current_night(now, cfg.tz)
    data = await asyncio.to_thread(insights.start_of_sleep_codes, db, today, cfg.tz)
    totals = await asyncio.to_thread(db.bp_counts, int(now) - 30 * 86400)
    return web.json_response({**data, "labels": insights.get_labels(db), "by_foot": {f: insights.get_labels(db, f) for f in ("left", "right")}, "totals": {str(k): v for k, v in sorted(totals.items())}})


async def position_post(request):
    require_admin(request)
    body = await json_body(request)
    try:
        labels = insights.set_label(db_of(request), body.get("code"), body.get("label"), body.get("foot"))
    except (ValueError, TypeError) as err:
        _fail(err)
    return web.json_response({"labels": labels})


async def reports_get(request):
    require_admin(request, write=False)
    return web.json_response(await asyncio.to_thread(db_of(request).list_reports, request.query.get("all") == "1"))


async def reports_post(request):
    require_admin(request)
    body = await json_body(request)
    app = request.app
    report_id = await asyncio.to_thread(reports.create, app[CFG], db_of(request), app[STATUS], app[STARTED],
                                        str(body.get("note", "")), "manual", reports.clean_client(body.get("client")))
    return web.json_response({"id": report_id})


async def report_download(request):
    require_admin(request, write=False)
    try:
        rid = int(request.match_info["id"])
    except ValueError:
        raise web.HTTPBadRequest(text="Bad id.") from None
    row = await asyncio.to_thread(db_of(request).get_report, rid)
    if not row:
        raise web.HTTPNotFound(text="No such report.")
    body = {k: row[k] for k in ("id", "ts", "kind", "note", "status", "count")} | {"bundle": json.loads(row["bundle"])}
    return web.Response(text=json.dumps(body, indent=2), content_type="application/json",
                        headers={"Content-Disposition": f'attachment; filename="nightowl-report-{rid}.json"'})


async def report_clear(request):
    require_admin(request)
    try:
        rid = int(request.match_info["id"])
    except ValueError:
        raise web.HTTPBadRequest(text="Bad id.") from None
    return web.json_response({"cleared": await asyncio.to_thread(db_of(request).clear_report, rid)})


async def logs_get(request):
    require_admin(request, write=False)
    try:
        n = min(max(int(request.query.get("n", "100")), 1), 500)
    except ValueError:
        raise web.HTTPBadRequest(text="n must be a number.") from None
    return web.json_response(await asyncio.to_thread(db_of(request).recent_logs, n))


ROUTES = [
    web.get("/api/tests", tests_get), web.post("/api/tests", tests_post), web.post("/api/tests/stop", tests_stop),
    web.get("/api/device", device_get),
    web.get("/api/position", position_get), web.post("/api/position", position_post),
    web.get("/api/reports", reports_get), web.post("/api/reports", reports_post),
    web.get("/api/reports/{id}", report_download), web.post("/api/reports/{id}/clear", report_clear),
    web.get("/api/logs", logs_get),
]
