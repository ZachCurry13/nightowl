"""One optional outgoing webhook: tells another system (for example a UniFi Protect alarm trigger) when a baby is in the crib or the crib is empty.
Only an address on your own network is accepted. The message carries no health values. Timeout and size limit on the call."""
import aiohttp

from . import recap
from .webcommon import read_limited

EVENTS = ("baby_in_crib", "crib_empty")


def clean_url(text) -> str:
    url = str(text or "").strip()
    if url and not (recap.is_local(url) and len(url) <= 300):
        raise ValueError("The webhook address must start with http:// or https:// and be on your own network")
    return url


async def send(url: str, key: str, event: str, now: float) -> None:
    if event not in EVENTS or not recap.is_local(url):
        raise ValueError("not sent")
    headers = {"X-API-KEY": key} if key else {}
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as s, s.post(url, json={"event": event, "at": int(now)}, headers=headers) as r:
        await read_limited(r.content, 20_000)
        if r.status >= 300:
            raise RuntimeError(f"The webhook answered {r.status}")
