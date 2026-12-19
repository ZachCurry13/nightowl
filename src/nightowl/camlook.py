"""Ask the local AI server (Ollama, found by the AI setup) how the baby lies in one picture. The picture goes only to an address on your own network.
The answer is cut down to one word; how good it is on a real nursery picture has not been measured."""
import base64
import json

import aiohttp

from . import recap
from .webcommon import read_limited

ASK = "This is a baby monitor picture of a crib. Answer with one word only: back (face up), stomach (face down), side, or empty (no baby in the crib)."
LIMIT = 200_000
WORDS = {"back": "back", "face up": "back", "face-up": "back", "supine": "back", "stomach": "stomach", "belly": "stomach", "face down": "stomach", "face-down": "stomach",
         "prone": "stomach", "side": "side", "empty": "empty", "no baby": "empty", "nobody": "empty"}


def word(text: str) -> str:
    """The earliest position word in the answer, or 'unclear'."""
    low = text.lower()
    hits = [(low.index(k), v) for k, v in WORDS.items() if k in low]
    return min(hits)[1] if hits else "unclear"


async def pose(url: str, model: str, jpeg: bytes) -> str:
    if not recap.is_local(url):
        raise ValueError("The AI server must be on your own network")
    body = {"model": model, "prompt": ASK, "images": [base64.b64encode(jpeg).decode()], "stream": False, "keep_alive": "2m", "options": {"num_predict": 12}}
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=120)) as s, s.post(url + "/api/generate", json=body) as r:
        raw = await read_limited(r.content, LIMIT)
        if r.status != 200:
            raise RuntimeError(f"The AI server answered {r.status}")
    return word(str(json.loads(raw).get("response", "")))
