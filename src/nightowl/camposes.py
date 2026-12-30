"""What the sock's position codes mean, learned from the camera: how the baby lay in a picture (the AI's word, or yours where you answered) next to the code the sock showed at that moment, for each foot.
It only counts and suggests. A code gets a name when someone presses "Use this"."""
import asyncio
import bisect
import time
from collections import Counter

from aiohttp import web

from . import insights, marks, stats
from .positiontest import MOVE_MAX
from .webcommon import CAM, CFG, db_of, json_body, require_admin

DAYS = 30       # as long as the camera's notes are kept
SPAN = 120      # seconds either side of a picture within which a sock reading counts
SHOWN = 3       # a code with fewer checks than this is not shown yet
# First guesses, not tested against anything: when is a name good enough to offer?
CHECKS, NIGHTS, SHARE = 20, 2, 0.8   # this many checks, from this many nights, and this share of them the same
ASKED = 3       # and you looked at this many of the camera's answers with that word: a model that says "back" to everything must not teach the sock
OWN = 3         # your own answers alone are enough from this many on, when they are all the same
WORDS = {"back": "back", "side": "side", "stomach": "tummy"}   # the AI's words that say how the baby lies


def _base(word: str) -> str:
    return "side" if word.endswith("side") else word   # the AI cannot tell left from right


def _verdict(c: dict, asked: Counter, right: Counter) -> dict:
    """The best name for one code, how many checks agree, and what is still missing before it can be used ("" when nothing is)."""
    words, own = Counter(), Counter()
    for name, into in (("all", words), ("own", own)):
        for w, n in c[name].items():
            into[_base(w)] += n
    (top, agree), of, yours = words.most_common(1)[0], sum(words.values()), False
    if own and own.most_common(1)[0][0] != top:
        needs = "your own answers say something else"
    elif agree / of < SHARE:
        needs = "they do not agree enough"
    elif of < CHECKS:
        needs = "needs more"
    elif len(c["nights"]) < NIGHTS:
        needs = "needs another night"
    elif asked[top] < ASKED:
        left = ASKED - asked[top]
        needs = f'answer "Is this right?" {left} more time{"" if left == 1 else "s"} when the camera says "{top}"'
    elif right[top] / asked[top] < SHARE:
        needs = f'the camera is too often wrong when it says "{top}": right {right[top]} of the {asked[top]} times you looked'
    else:
        needs = ""
    if needs and len(own) == 1 and sum(own.values()) >= OWN:
        (top, agree), of, yours, needs = own.most_common(1)[0], sum(own.values()), True, ""
    sides = {w for w in c["own"] if _base(w) == "side"}
    return {"label": sides.pop() if top == "side" and len(sides) == 1 else top, "agree": agree, "of": of, "own": yours, "needs": needs}


def learned(db, now: float, tz) -> dict:
    start = int(now - DAYS * 86400)
    said = {e["ts"]: WORDS[e["value"]] for e in db.rows("SELECT ts, value FROM cam_events WHERE kind = 'pose' AND ts >= ?", (start,)) if e["value"] in WORDS}
    yours = {m["ts"]: m["value"] for m in marks.between(db, start, int(now)) if m["kind"] == "position"}
    # Lying still with the sock on: a code shown while moving says nothing about a position.
    reads = db.rows("SELECT ts, bp FROM readings WHERE ts >= ? AND bp IS NOT NULL AND hr IS NOT NULL AND COALESCE(charging, 0) = 0 AND COALESCE(movement, 0) <= ? ORDER BY ts", (start - SPAN, MOVE_MAX))
    times, asked, right = [r["ts"] for r in reads], Counter(), Counter()
    feet, codes, nights = {}, {"left": {}, "right": {}}, {"left": set(), "right": set()}
    for ts in sorted({*said, *yours}):
        word = yours.get(ts) or said[ts]
        if ts in said and ts in yours and word != "held":
            asked[said[ts]] += 1
            right[said[ts]] += _base(word) == said[ts]
        i = bisect.bisect_left(times, ts)
        near = [reads[j] for j in (i - 1, i) if 0 <= j < len(reads) and abs(times[j] - ts) <= SPAN]
        if word == "held" or not near:
            continue
        night = stats.current_night(ts, tz)
        foot = feet.get(night) or feet.setdefault(night, insights.foot_of(db, night, tz))
        c = codes[foot].setdefault(int(min(near, key=lambda r: abs(r["ts"] - ts))["bp"]), {"all": Counter(), "own": Counter(), "nights": set()})
        c["all"][word] += 1
        if ts in yours:
            c["own"][word] += 1
        c["nights"].add(night)
        nights[foot].add(night)
    out = []
    for foot, found in codes.items():
        used = insights.get_labels(db, foot)
        rows = [{"code": code, "used": used.get(str(code)), **_verdict(c, asked, right)} for code, c in found.items() if sum(c["all"].values()) >= SHOWN]
        if rows:
            out.append({"foot": foot, "nights": len(nights[foot]), "codes": sorted(rows, key=lambda r: -r["of"])})
    return {"feet": out, "asked": sum(asked.values()), "right": sum(right.values())}


async def positions(request):
    db, w, now = db_of(request), request.app[CAM], time.time()
    out = await asyncio.to_thread(learned, db, now, request.app[CFG].tz)
    if w.looked:   # the last picture the AI was asked about
        ts, _, word = w.looked
        mine = [m["value"] for m in await asyncio.to_thread(marks.between, db, ts, ts) if m["kind"] == "position"]
        out["last"] = {"ts": ts, "word": word, "answer": mine[-1] if mine else None}
    return web.json_response(out)


async def looked(request):
    """That picture, for the person who says whether the AI was right. It is only ever in memory."""
    require_admin(request, write=False)
    got = request.app[CAM].looked
    if not got or request.query.get("ts") != str(got[0]):
        raise web.HTTPNotFound(text="There is a newer picture.")
    return web.Response(body=got[1], content_type="image/jpeg", headers={"Cache-Control": "no-store"})


async def answer(request):
    """How the baby really lay in a picture the AI was asked about."""
    require_admin(request)
    body, db, ts = await json_body(request), db_of(request), 0
    try:
        ts = int(body.get("ts"))
        if not await asyncio.to_thread(db.rows, "SELECT 1 FROM cam_events WHERE kind = 'pose' AND ts = ?", (ts,)):
            raise ValueError("That picture is not known any more")
        await asyncio.to_thread(marks.put, db, "position", body.get("position"), ts)
    except (ValueError, TypeError) as err:
        raise web.HTTPBadRequest(text=str(err)) from None
    return await positions(request)


ROUTES = [web.get("/api/camera/positions", positions), web.get("/api/camera/looked", looked), web.post("/api/camera/answer", answer)]
