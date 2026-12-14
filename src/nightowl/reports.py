"""Problem reports: a bundle of status, counts and recent logs, plus an optional note.

The bundle holds no passwords, tokens, email, address, or readings. Repeated failures
open a report automatically (one open report per kind, with a counter).
"""
import json
import platform
import sys
import time

import aiohttp

from . import __version__
from .logstore import scrub

AUTO_AFTER = 5  # consecutive failed polls before a report opens by itself
CLIENT_KEYS = ("tab", "ua", "screen", "theme", "page_version")


def clean_client(raw) -> dict:
    """Details the page sends about itself (which tab, browser, screen size, recent script errors).
    Only known keys, short text, scrubbed of anything token-like; anything else is ignored."""
    if not isinstance(raw, dict):
        return {}
    out = {k: scrub(str(raw[k]), [])[:200] for k in CLIENT_KEYS if k in raw}
    errors = raw.get("errors")
    if isinstance(errors, list):
        out["errors"] = [scrub(str(e), [])[:300] for e in errors[:5]]
    if isinstance(raw.get("online"), bool):
        out["online"] = raw["online"]
    return out


def build_bundle(cfg, db, status, started: float, now: float | None = None, client: dict | None = None) -> dict:
    now = time.time() if now is None else now
    counts = {src: n for src, n in db._conn.execute("SELECT src, COUNT(*) FROM readings GROUP BY src")} if db else {}
    return {
        "app_version": __version__, "created_utc": int(now), "uptime_s": int(now - started),
        "python": sys.version.split()[0], "aiohttp": aiohttp.__version__, "platform": platform.system(),
        "status": {"state": status.state, "detail": status.detail, "failures": status.failures,
                   "backfill": status.backfill, "device": status.device},
        "settings": {"poll_seconds": cfg.poll_seconds, "region": cfg.region, "theme": cfg.theme,
                     "backfill": cfg.backfill, "backfill_since_set": cfg.backfill_since is not None},
        "storage": {"readings_by_source": counts, "backfill_done": db.get_meta("backfill_done") if db else None,
                    "backfill_end": db.get_meta("backfill_end") if db else None},
        "log_levels_last_24h": db.log_level_counts(now - 86400) if db else {},
        "recent_log": db.recent_logs(200) if db else [],
        "client": client or {},
    }


def create(cfg, db, status, started: float, note: str = "", kind: str = "manual", client: dict | None = None) -> int:
    bundle = json.dumps(build_bundle(cfg, db, status, started, client=client), default=str)
    now = int(time.time())
    existing = db.open_report_of_kind(kind) if kind != "manual" else None
    if existing:
        db.bump_report(existing, bundle, now)
        return existing
    return db.add_report(kind, note.strip()[:1000], bundle, now)


def maybe_auto_report(cfg, db, status, started: float) -> None:
    """Called after each failed poll."""
    if db and not db.read_only and status.failures >= AUTO_AFTER:
        create(cfg, db, status, started, kind=f"auto:{status.state}")
