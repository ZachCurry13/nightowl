"""Starts the collector and the dashboard in one process."""
import asyncio
import logging
import os
import signal
import sys
import time

from aiohttp import web

from . import config, reports, restarts
from .backfill import run_backfill
from .collector import Collector, Status
from .db import DB
from .owlet import Reader, TokenFileError, TokenStore
from .logstore import DBLogHandler
from .autobackup import AutoBackup
from .events import Eventer
from .morning import Morning
from .mqtt import Publisher
from .nudges import Nudger
from .push_routes import push_key
from .sound_routes import PLAYER
from .cam_routes import CAM
from .web import make_app
from .webcommon import NEST

log = logging.getLogger("nightowl")


def open_storage(cfg, status: Status):
    """Return (db, can_write). A folder we cannot write to turns the collector off
    but keeps the dashboard up on whatever is already stored."""
    path = os.path.join(cfg.data_dir, "nightowl.db")
    bad = [d for d in (cfg.data_dir, cfg.config_dir) if not os.access(d, os.W_OK)]
    if not bad:
        return DB(path), True
    log.error("%s not writable by user %d, group %d: new readings cannot be saved and "
              "the Owlet login cannot be remembered. Fix the folder permissions or set "
              "the container user. Running read-only.", " and ".join(bad), os.getuid(), os.getgid())
    status.detail = "A mounted folder is not writable"
    return (DB(path, read_only=True) if os.path.exists(path) else None), False


async def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    try:
        cfg = config.load()
    except config.ConfigError as err:
        log.error("Bad settings: %s", err)
        return 2
    status = Status(state="disabled")
    started = time.time()
    db, can_write = open_storage(cfg, status)
    if db and can_write:
        restarts.record(db, started)
    if db and can_write:  # keep recent logs for problem reports, with secrets scrubbed
        logging.getLogger().addHandler(DBLogHandler(db, [cfg.owlet_email, cfg.owlet_password, cfg.web_password]))
        running = db.running_test(started)
        status.fast_until = running["end_ts"] if running else 0  # a signal test survives a restart

    reader = collector = None
    store = TokenStore(os.path.join(cfg.config_dir, "tokens.json"))
    if can_write and not cfg.owlet_ready:
        status.detail = "OWLET_EMAIL and OWLET_PASSWORD are not set"
        log.error("%s; collector is off.", status.detail)
    elif can_write:
        try:
            store.load()
            reader = Reader(cfg.region, cfg.owlet_email, cfg.owlet_password, store, cfg.sock_number)
            collector = Collector(cfg.poll_seconds, reader, db, status,
                                  tz=cfg.tz, on_fail=lambda: reports.maybe_auto_report(cfg, db, status, started))
        except TokenFileError as err:
            status.detail = str(err)
            log.error("%s Collector is off.", err)
    if not cfg.web_ready:
        log.error("NIGHTOWL_USERNAME and NIGHTOWL_PASSWORD are not set; the dashboard stays locked.")
    elif len(cfg.web_password) < 12:
        log.warning("NIGHTOWL_PASSWORD is shorter than 12 characters; use a longer one before exposing this online.")

    app = make_app(cfg, db, status, started)
    runner = web.AppRunner(app, access_log=None, shutdown_timeout=2)   # a phone that is listening to the camera must not hold up a restart or an update
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", cfg.port).start()
    log.info("NightOwl running: poll every %d s, dashboard on port %d", cfg.poll_seconds, cfg.port)

    stop = asyncio.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        asyncio.get_running_loop().add_signal_handler(sig, stop.set)
    task = asyncio.create_task(collector.run()) if collector else None
    extras = []
    if db and can_write:
        nudger = Nudger(db, status, push_key=lambda: push_key(app), tz=cfg.tz)
        app[CAM].notify = nudger.notify
        extras = [asyncio.create_task(c.run()) for c in (nudger, Morning(db, nudger, cfg.tz), Eventer(db), app[PLAYER], app[CAM], app[NEST], AutoBackup(db, cfg))]
    if db and cfg.mqtt_host:
        extras.append(asyncio.create_task(Publisher(cfg, db).run()))
    history = asyncio.create_task(run_backfill(cfg, reader, db, status)) if collector and cfg.backfill else None
    await stop.wait()
    for t in (task, history, *extras):
        if t:
            t.cancel()
    if reader:
        await reader.close()
    await runner.cleanup()
    if db:
        db.close()
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
