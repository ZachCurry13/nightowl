"""The camera's own motion events over ONVIF (a standard camera protocol): ask the camera for an event subscription, then ask it every few seconds what happened.
Login is the ONVIF kind (a hashed password in the message, not sent in clear); it is the camera's stream login. Only the configured camera is ever contacted.
Asking for the stream addresses has worked with a real camera. The events are UNTESTED against one: written from the ONVIF standard and checked only against a fake."""
import base64
import hashlib
import os
import re
import time
from urllib.parse import urlsplit
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape

import aiohttp

from .webcommon import read_limited

LIMIT = 200_000
SEC = "http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-wssecurity-secext-1.0.xsd"
UTIL = "http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-wssecurity-utility-1.0.xsd"
PROFILE = "http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-username-token-profile-1.0"
EVENTS_NS = "http://www.onvif.org/ver10/events/wsdl"
MEDIA_NS = "http://www.onvif.org/ver10/media/wsdl"
DEVICE = "/onvif/device_service"


def security(user: str, password: str, now: float | None = None, nonce: bytes | None = None) -> str:
    """The ONVIF login header: password digest = base64(sha1(nonce + time + password))."""
    nonce = nonce or os.urandom(16)
    created = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now if now is not None else time.time()))
    digest = base64.b64encode(hashlib.sha1(nonce + created.encode() + password.encode()).digest()).decode()
    return (f'<Security xmlns="{SEC}"><UsernameToken><Username>{escape(user)}</Username><Password Type="{PROFILE}#PasswordDigest">{digest}</Password>'
            f'<Nonce EncodingType="{PROFILE}#Base64Binary">{base64.b64encode(nonce).decode()}</Nonce><Created xmlns="{UTIL}">{created}</Created></UsernameToken></Security>')


def envelope(c: dict, action: str, body: str) -> str:
    return ('<?xml version="1.0" encoding="utf-8"?><s:Envelope xmlns:s="http://www.w3.org/2003/05/soap-envelope" xmlns:a="http://www.w3.org/2005/08/addressing">'
            f'<s:Header><a:Action s:mustUnderstand="1">{action}</a:Action>{security(c["user"], c["pass"])}</s:Header><s:Body>{body}</s:Body></s:Envelope>')


async def _call(c: dict, path: str, action: str, body: str) -> ET.Element:
    """One ONVIF request to the configured camera. The path is used, never a host from a reply."""
    url = f"http://{c['host']}{path}"
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=8)) as s, s.post(url, data=envelope(c, action, body).encode(), headers={"Content-Type": "application/soap+xml; charset=utf-8"}) as r:
        raw = await read_limited(r.content, LIMIT)
        if r.status in (401, 403):
            raise PermissionError
        if r.status != 200 or len(raw) > LIMIT or b"<!DOCTYPE" in raw or b"<!ENTITY" in raw:
            raise RuntimeError(f"The camera answered {r.status}")
    return ET.fromstring(raw)


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _find(root: ET.Element, name: str):
    return [e for e in root.iter() if _local(e.tag) == name]


def _path(addr: str) -> str:
    p = urlsplit(addr.strip())
    return p.path + (f"?{p.query}" if p.query else "") or "/"


async def services(c: dict) -> dict[str, str]:
    """The camera's ONVIF services: namespace -> path on the camera."""
    got = await _call(c, DEVICE, "http://www.onvif.org/ver10/device/wsdl/GetServices", '<GetServices xmlns="http://www.onvif.org/ver10/device/wsdl"><IncludeCapability>false</IncludeCapability></GetServices>')
    out = {}
    for svc in _find(got, "Service"):
        ns, addr = (next((e.text for e in svc if _local(e.tag) == k), "") for k in ("Namespace", "XAddr"))
        if ns and addr:
            out[ns.strip()] = _path(addr)
    return out


async def stream_addresses(c: dict) -> list[tuple[str, int]]:
    """Where the camera says its video streams are, as (path, port), main stream first. This is what UniFi Protect and similar programs ask instead of guessing."""
    media = (await services(c)).get(MEDIA_NS, "/onvif/media_service")
    profiles = await _call(c, media, f"{MEDIA_NS}/GetProfiles", f'<GetProfiles xmlns="{MEDIA_NS}"/>')
    out: list[tuple[str, int]] = []
    for token in [e.get("token") for e in _find(profiles, "Profiles") if e.get("token")][:3]:
        got = await _call(c, media, f"{MEDIA_NS}/GetStreamUri",
                          f'<GetStreamUri xmlns="{MEDIA_NS}"><StreamSetup><Stream xmlns="http://www.onvif.org/ver10/schema">RTP-Unicast</Stream>'
                          f'<Transport xmlns="http://www.onvif.org/ver10/schema"><Protocol>RTSP</Protocol></Transport></StreamSetup><ProfileToken>{escape(token)}</ProfileToken></GetStreamUri>')
        uri = next((e.text for e in _find(got, "Uri") if e.text and e.text.strip().lower().startswith("rtsp://")), "")
        if uri:
            p = urlsplit(uri.strip())
            item = (_path(uri), p.port or 554)   # only the path and port are used; the host is always the configured camera
            if item not in out:
                out.append(item)
    return out


async def subscribe(c: dict) -> str:
    """Start an event subscription; returns the path to ask for messages."""
    events = (await services(c)).get(EVENTS_NS, "/onvif/events_service")
    made = await _call(c, events, f"{EVENTS_NS}/EventPortType/CreatePullPointSubscriptionRequest",
                       f'<CreatePullPointSubscription xmlns="{EVENTS_NS}"><InitialTerminationTime>PT1H</InitialTerminationTime></CreatePullPointSubscription>')
    ref = next((e.text for e in _find(made, "Address") if e.text and e.text.strip()), "")
    if not ref:
        raise RuntimeError("The camera gave no event address")
    return _path(ref)


async def pull(c: dict, sub: str) -> list[tuple[str, bool]]:
    """What the camera reported since the last ask: (topic, active) for each message. Active means the item says true."""
    got = await _call(c, sub, f"{EVENTS_NS}/PullPointSubscription/PullMessagesRequest",
                      f'<PullMessages xmlns="{EVENTS_NS}"><Timeout>PT1S</Timeout><MessageLimit>20</MessageLimit></PullMessages>')
    out = []
    for note in _find(got, "NotificationMessage"):
        topic = " ".join(t.text or "" for t in _find(note, "Topic"))
        values = [(i.get("Value") or "").strip().lower() for i in _find(note, "SimpleItem")]
        out.append((re.sub(r"\s+", " ", topic).strip()[:120], any(v in ("true", "1") for v in values)))
    return out


def motion_started(messages: list[tuple[str, bool]]) -> bool:
    return any(on and "motion" in topic.lower() for topic, on in messages)
