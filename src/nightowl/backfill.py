"""One-time import of past readings from Owlet's stored history.

Read-only and gentle: pages of 100, one second apart, a hard page limit, and it resumes
where it stopped. Only values older than the first live reading are imported, so a
value is never counted twice. Owlet's history is sparse; this is not a full recording.
"""
import asyncio
import json
import logging
import time

from owletapi.const import VITALS_3
from owletapi.exceptions import OwletError
from owletapi.sock import decode, parse_timestamp

from .owlet import row_from_props

log = logging.getLogger("nightowl")
MAX_PAGES = 300


def _epoch(stamp: str) -> int | None:
    when = parse_timestamp(stamp)
    return None if when is None else int(when.timestamp())


def history_row(point: dict) -> dict | None:
    """A stored value from Owlet's history as a reading row; None if unusable."""
    ts, raw = _epoch(point.get("created_at")), point.get("value")
    try:
        vitals = json.loads(raw)
    except (TypeError, ValueError):
        return None
    if ts is None or not isinstance(vitals, dict):
        return None
    props = {desc: decode(kind, desc, vitals[key])
             for kind, names in VITALS_3.items() for desc, key in names.items() if key in vitals}
    return {**row_from_props(props, ts, raw), "src": "history"}


async def import_history(fetch, db, *, before: int, since: int | None = None, end: str = "",
                         max_pages: int = MAX_PAGES, pause: float = 1.0, sleep=asyncio.sleep,
                         progress=lambda n: None) -> tuple[int, bool]:
    """Page backward from `end` (newest first when empty). Returns (values added, finished).
    finished is False only when the page limit stopped it; the next run resumes from the saved cursor."""
    added = 0
    for _ in range(max_pages):
        points = await fetch(f"?filter[created_at_end_date]={end}" if end else "")
        stamps = [p["created_at"] for p in points if p.get("created_at")]
        if not stamps:
            return added, True
        oldest = min(stamps)
        if end and oldest >= end:  # no progress: nothing older
            return added, True
        rows = [r for p in points if (r := history_row(p)) and r["ts"] < before
                and (since is None or r["ts"] >= since)]
        added += await asyncio.to_thread(db.insert_many, rows)
        end = oldest
        await asyncio.to_thread(db.set_meta, "backfill_end", end)
        progress(added)
        if since is not None and (_epoch(oldest) or 0) < since:
            return added, True
        await sleep(pause)
    return added, False


async def run_backfill(cfg, reader, db, status, sleep=asyncio.sleep) -> None:
    """Runs once per database; waits for the live login to be ready first."""
    if await asyncio.to_thread(db.get_meta, "backfill_done") == "1":
        return
    while not reader.ready:
        await sleep(30)
    before = await asyncio.to_thread(db.first_live_ts) or int(time.time()) - 120
    end = await asyncio.to_thread(db.get_meta, "backfill_end") or ""
    try:
        added, finished = await import_history(
            reader.history, db, before=before, since=cfg.backfill_since, end=end,
            progress=lambda n: setattr(status, "backfill", f"importing history: {n} values so far"))
    except Exception as err:  # live polling must never depend on this
        log.warning("history import stopped (%s); it resumes at the next start", type(err).__name__ if not isinstance(err, OwletError) else err)
        added, finished = 0, False
    status.backfill = ""
    if finished:
        await asyncio.to_thread(db.set_meta, "backfill_done", "1")
    log.info("history import %s: %d values added", "finished" if finished else "paused", added)
