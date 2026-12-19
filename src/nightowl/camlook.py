"""Ask the local AI server (Ollama, found by the AI setup) what one picture shows. The picture goes only to an address on your own network."""
import base64
import json

import aiohttp

from . import recap
from .webcommon import read_limited

ASK = "Describe this baby monitor picture in one short sentence: is a baby in the crib, are the eyes open or closed, is anyone else in the room?"
LIMIT = 200_000


async def look(url: str, model: str, jpeg: bytes) -> str:
    if not recap.is_local(url):
        raise ValueError("The AI server must be on your own network")
    body = {"model": model, "prompt": ASK, "images": [base64.b64encode(jpeg).decode()], "stream": False, "keep_alive": "2m", "options": {"num_predict": 60}}
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=120)) as s, s.post(url + "/api/generate", json=body) as r:
        raw = await read_limited(r.content, LIMIT)
        if r.status != 200:
            raise RuntimeError(f"The AI server answered {r.status}")
    return " ".join(str(json.loads(raw).get("response", "")).split())[:200]
