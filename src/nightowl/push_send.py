"""Send one message to every subscribed phone; forget phones that have unsubscribed."""
import asyncio
import logging

from . import webpush

log = logging.getLogger("nightowl")


async def push_all(key, db, message: dict, urgent: bool = False, ttl: int = 3600) -> dict:
    subs = await asyncio.to_thread(db.rows, "SELECT id, endpoint, p256dh, auth FROM push_subs")
    done = {"sent": 0, "gone": 0, "failed": 0}

    async def one(sub) -> None:
        try:
            status = await webpush.send(key, sub, message, urgent, ttl)
        except Exception as err:   # one phone failing never stops the others
            log.warning("push failed: %s", type(err).__name__)
            done["failed"] += 1
            return
        if status in (404, 410):
            await asyncio.to_thread(db.run, "DELETE FROM push_subs WHERE id = ?", (sub["id"],))
            done["gone"] += 1
        else:
            done["sent" if status < 300 else "failed"] += 1
    await asyncio.gather(*(one(s) for s in subs))   # all at once: one slow phone service does not make the other phones wait
    return done
