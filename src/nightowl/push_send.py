"""Send one message to every subscribed phone; forget phones that have unsubscribed."""
import asyncio
import logging

from . import webpush

log = logging.getLogger("nightowl")


async def push_all(key, db, message: dict) -> dict:
    subs = await asyncio.to_thread(db.rows, "SELECT id, endpoint, p256dh, auth FROM push_subs")
    done = {"sent": 0, "gone": 0, "failed": 0}
    for sub in subs:
        try:
            status = await webpush.send(key, sub, message)
        except Exception as err:   # one phone failing never stops the others
            log.warning("push failed: %s", type(err).__name__)
            done["failed"] += 1
            continue
        if status in (404, 410):
            await asyncio.to_thread(db.run, "DELETE FROM push_subs WHERE id = ?", (sub["id"],))
            done["gone"] += 1
        elif status < 300:
            done["sent"] += 1
        else:
            done["failed"] += 1
    return done
