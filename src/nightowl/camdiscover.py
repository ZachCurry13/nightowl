"""Find ONVIF cameras on the local network with the standard WS-Discovery probe (UDP multicast).
It only works when the container shares the host's network (network_mode: host); otherwise it finds nothing and says so."""
import asyncio
import re
import socket
import uuid

from . import recap

PROBE = ('<?xml version="1.0" encoding="UTF-8"?><e:Envelope xmlns:e="http://www.w3.org/2003/05/soap-envelope" '
         'xmlns:w="http://schemas.xmlsoap.org/ws/2004/08/addressing" xmlns:d="http://schemas.xmlsoap.org/ws/2005/04/discovery" '
         'xmlns:dn="http://www.onvif.org/ver10/network/wsdl"><e:Header><w:MessageID>uuid:{id}</w:MessageID>'
         '<w:To>urn:schemas-xmlsoap-org:ws:2005:04:discovery</w:To><w:Action>http://schemas.xmlsoap.org/ws/2005/04/discovery/Probe</w:Action></e:Header>'
         '<e:Body><d:Probe><d:Types>dn:NetworkVideoTransmitter</d:Types></d:Probe></e:Body></e:Envelope>')
GROUP = ("239.255.255.250", 3702)
LISTEN = 2.5     # seconds
MAX_REPLIES = 40


def parse(data: bytes) -> dict | None:
    """{"host", "name"} from one reply, or None if it has no usable address."""
    text = data[:20000].decode("utf-8", "replace")
    m = re.search(r"https?://([0-9]{1,3}(?:\.[0-9]{1,3}){3})[:/]", text)
    if not m or not recap.is_local(f"http://{m.group(1)}"):
        return None
    name = re.search(r"onvif://www\.onvif\.org/name/([A-Za-z0-9_.%\-]{1,40})", text)
    return {"host": m.group(1), "name": name.group(1).replace("_", " ") if name else "Camera"}


def _listen() -> list[dict]:
    found: dict[str, dict] = {}
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.settimeout(0.5)
        s.sendto(PROBE.format(id=uuid.uuid4()).encode(), GROUP)
        loops = int(LISTEN / 0.5)
        for _ in range(loops):
            try:
                data, _ = s.recvfrom(65535)
            except socket.timeout:
                continue
            cam = parse(data)
            if cam and len(found) < MAX_REPLIES:
                found.setdefault(cam["host"], cam)
    return list(found.values())


async def find() -> list[dict]:
    try:
        return await asyncio.to_thread(_listen)
    except OSError:
        return []
