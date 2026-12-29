"""Ask the local AI server (Ollama, found by the AI setup) how the baby lies in one picture. The picture goes only to an address on your own network.
The answer is cut down to one word; how good it is on a real nursery picture has not been measured."""
import base64
import json
import re

import aiohttp

from . import recap
from .webcommon import read_limited

ASK = "This is a baby monitor picture of a crib. Answer with one word only: back (face up), stomach (face down), side, or empty (no baby in the crib)."
LIMIT = 200_000
WORDS = {"back": "back", "face up": "back", "face-up": "back", "supine": "back", "stomach": "stomach", "belly": "stomach", "face down": "stomach", "face-down": "stomach",
         "prone": "stomach", "side": "side", "empty": "empty", "no baby": "empty", "nobody": "empty"}


def word(text: str) -> str:
    """The earliest position word in the answer, or 'unclear'. Whole words only: "inside the crib" says nothing about a side."""
    hits = [(m.start(), v) for k, v in WORDS.items() if (m := re.search(rf"\b{k}\b", text.lower()))]
    return min(hits)[1] if hits else "unclear"


def why(err: Exception, model: str) -> str:
    """What went wrong with the AI server, in plain words."""
    if isinstance(err, TimeoutError):
        return "the AI server took too long to answer."
    if isinstance(err, LookupError):
        return f'the model "{model}" is not installed on the AI server. Settings, Camera, Position check can install one.'
    if isinstance(err, json.JSONDecodeError):
        return "the AI server sent an answer that could not be read."
    return f"{err}." if isinstance(err, (RuntimeError, ValueError)) else "the AI server could not be reached."


async def ask(url: str, model: str, jpeg: bytes, prompt: str, words: int = 12) -> str:
    if not recap.is_local(url):
        raise ValueError("The AI server must be on your own network")
    body = {"model": model, "prompt": prompt, "images": [base64.b64encode(jpeg).decode()], "stream": False, "keep_alive": "2m", "options": {"num_predict": words}}
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=120)) as s, s.post(url + "/api/generate", json=body) as r:
        raw = await read_limited(r.content, LIMIT)
        if r.status == 404:   # Ollama's answer for a model it does not have
            raise LookupError(model)
        if r.status != 200:
            raise RuntimeError(f"the AI server answered {r.status}")
    return str(json.loads(raw).get("response", ""))


async def pose(url: str, model: str, jpeg: bytes) -> str:
    return word(await ask(url, model, jpeg, ASK))


def yesno(text: str) -> str:
    """'yes', 'no' or 'unclear', from the first yes or no in the answer."""
    low = " " + re.sub(r"[^a-z]+", " ", text.lower()) + " "
    hits = [(low.index(k), v) for k, v in ((" yes ", "yes"), (" no ", "no")) if k in low]
    return min(hits)[1] if hits else "unclear"


def blanket(text: str) -> str:
    low = text.lower()
    if re.search(r"\b(face|head)\b", re.sub(r"\bnot\b[^,.;]*", "", low)):   # "not over the face" is not a covered face
        return "over the face or head"
    if any(k in low for k in ("off", "none", "no blanket", "not covered", "uncovered")):
        return "off the baby"
    if any(k in low for k in ("chest", "up to", "covering", "covered", "tucked", "body")):
        return "covering the baby"
    return "unclear"


BABY = "This is a baby monitor picture of a crib. Is there a baby in the crib? Answer yes or no."
FACE = "This is a baby monitor picture of a crib with a baby. Is the baby's face covered by a blanket or anything else? Answer yes or no."
COVER = "This is a baby monitor picture of a crib with a baby. Where is the blanket? Answer in a few words: over the face, covering the body, or off the baby."
OTHER = "This is a baby monitor picture of a crib. Is there anything else lying in the crib besides the baby and a blanket, such as a toy? Answer yes or no."


async def describe(url: str, model: str, jpeg: bytes, more: bool) -> list[list[str]]:
    """Several short questions about one picture, for the Picture check test. [[label, answer], ...]; nothing is saved. Each answer is a guess."""
    out = [["Baby in the crib", yesno(await ask(url, model, jpeg, BABY, 6))], ["Position", word(await ask(url, model, jpeg, ASK))]]
    if more:
        out += [["Face covered", yesno(await ask(url, model, jpeg, FACE, 6))], ["Blanket", blanket(await ask(url, model, jpeg, COVER, 14))],
                ["Anything else in the crib", yesno(await ask(url, model, jpeg, OTHER, 6))]]
    return out
