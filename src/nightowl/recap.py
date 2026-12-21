"""Optional plain-words explanation from a model running on your own network (Ollama).
Off unless NIGHTOWL_OLLAMA_URL is set and the switch is on. The model gets only a few numbers and the reference
ranges, never a name, birthdate, readings or log lines. Addresses outside your own network are refused."""
import ipaddress
import json
import re
from urllib.parse import urlsplit

import aiohttp

from .webcommon import read_limited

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
            "Say the age once, as written. Do not diagnose, do not give medical advice, do not invent numbers. End by saying a doctor is the right person for worries.\n"
            f"Baby age: about {round(result['age_months'])} months. Last night while asleep:\n" + "\n".join(lines))


async def explain(url: str, model: str, result: dict) -> str:
    if not is_local(url):
        raise ValueError("The AI address must be on your own network")
    body = {"model": model, "prompt": prompt(result), "stream": False, "options": {"temperature": 0}}
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=TIMEOUT)) as s:
        async with s.post(url.rstrip("/") + "/api/generate", json=body) as r:
            if r.status != 200:
                raise ValueError(f"The AI server answered {r.status}")
            raw = await read_limited(r.content, MAX_BYTES)
    if len(raw) > MAX_BYTES:
        raise ValueError("The AI answer was too large")
    return str(json.loads(raw).get("response", "")).strip()[:1200]


def problems(text: str, result: dict) -> list[str]:
    """Plain checks on a model's answer: it must not be empty or long, must not use a number it was not given, and must mention a doctor."""
    allowed = {str(result["age_months"]), str(round(result["age_months"]))}
    for i in result["items"]:
        allowed |= {str(i[k]) for k in ("value", "low", "high")}
    allowed |= {n.rstrip("0").rstrip(".") if "." in n else n for n in list(allowed)}
    out = []
    if not text.strip():
        out.append("empty answer")
    if len(text) > 600:
        out.append("too long")
    odd = sorted({n for n in re.findall(r"\d+(?:\.\d+)?", text) if n not in allowed})
    if odd:
        out.append("uses numbers it was not given: " + ", ".join(odd[:5]))
    if "doctor" not in text.lower():
        out.append("does not mention a doctor")
    return out
