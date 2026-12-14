"""Optional plain-words explanation from a model running on your own network (Ollama).
Off unless NIGHTOWL_OLLAMA_URL is set and the switch is on. The model gets only a few numbers and the reference
ranges, never a name, birthdate, readings or log lines. Addresses outside your own network are refused."""
import ipaddress
import json
from urllib.parse import urlsplit

import aiohttp

TIMEOUT, MAX_BYTES = 60, 20000
PRIVATE_SUFFIXES = (".local", ".lan", ".internal", ".home.arpa")


def is_local(url: str) -> bool:
    try:
        parts = urlsplit(url)
        host = parts.hostname or ""
    except ValueError:
        return False
    if parts.scheme not in ("http", "https") or not host:
        return False
    try:
        ip = ipaddress.ip_address(host)
        return ip.is_private or ip.is_loopback
    except ValueError:
        return "." not in host or host.endswith(PRIVATE_SUFFIXES)   # a bare name like "ollama" is a container or LAN name


def prompt(result: dict) -> str:
    lines = [f"- {i['metric']}: {i['value']} {i['unit']} (usual range {i['low']} to {i['high']}; {i['status']} the range)" for i in result["items"]]
    return ("You explain a baby sleep monitor's numbers to a parent in 2 or 3 calm, plain sentences. Use only the numbers below. "
            "Do not diagnose, do not give medical advice, do not invent numbers. End by saying a doctor is the right person for worries.\n"
            f"Baby age: {result['age_months']} months. Last night while asleep:\n" + "\n".join(lines))


async def explain(url: str, model: str, result: dict) -> str:
    if not is_local(url):
        raise ValueError("The AI address must be on your own network")
    body = {"model": model, "prompt": prompt(result), "stream": False}
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=TIMEOUT)) as s:
        async with s.post(url.rstrip("/") + "/api/generate", json=body) as r:
            if r.status != 200:
                raise ValueError(f"The AI server answered {r.status}")
            raw = await r.content.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("The AI answer was too large")
    return str(json.loads(raw).get("response", "")).strip()[:1200]
