"""At home, straight to the server. The page from the outside address asks this same server at its address on the home network, so pictures, sound and numbers do not travel over the internet and back.
A browser never sends a sign-in to another address, so the page gets a pass for there: for reading only, only for what comes straight over the home network, and over as soon as the sign-in is."""
import hashlib
import hmac
import re
import secrets
import time

from aiohttp import web

from . import recap

HOME = web.AppKey("home")
PASS_S = 12 * 3600
HELLO = "/api/home/hello"
READS = frozenset({"/api/status", "/api/night", "/api/marks", "/api/notices", "/api/skin",
                   "/api/camera", "/api/camera/level", "/api/camera/picture", "/api/camera/sound", "/api/camera/live"})   # all a pass opens
PASSED_ON = ("Forwarded", "Via", "X-Forwarded-For", "X-Forwarded-Host", "X-Real-IP", "CF-Connecting-IP", "CF-Ray")   # what a proxy or tunnel adds
ADDRESS = re.compile(r"(https?://)?(\[[0-9a-f:]+\]|[a-z0-9.-]{1,100})(:[0-9]{1,5})?(?=/|$)")


class Home:
    def __init__(self):
        self._secret = secrets.token_bytes(32)   # new at every start: a pass never outlives the server that gave it, and pages simply ask for another
        self.origins = set()   # the addresses of pages that got a pass: only they may read the answers

    def sign(self, *parts: str) -> str:
        return hmac.new(self._secret, "\n".join(parts).encode(errors="replace"), hashlib.sha256).hexdigest()

    def give(self, sign_in: str, now: float) -> tuple[str, int]:
        ends = int(now) + PASS_S
        return f"{sign_in}.{ends}.{self.sign('pass', sign_in, str(ends))}", ends

    def takes(self, token: str, sessions, now: float) -> bool:
        sign_in, ends, mac = (token.split(".") + ["", ""])[:3]
        return hmac.compare_digest(mac.encode(errors="replace"), self.sign("pass", sign_in, ends).encode()) and int(ends) > now and sessions.lives(sign_in)


def clean(text: str) -> str:
    """The address as scheme, name and port; ValueError when it is not one on a home network."""
    if not text.strip():
        return ""
    m = ADDRESS.match(text.strip().lower())
    url = f"{m[1] or 'http://'}{m[2]}{m[3] or ''}" if m else ""
    if not recap.is_local(url):
        raise ValueError("That is not an address on a home network. It usually looks like http://192.168.1.20:8099.")
    return url


def direct(request: web.Request) -> bool:
    """Straight over the home network: asked for at a home address, and nothing in between passed it on."""
    return recap.is_local(f"http://{request.host}") and not any(h in request.headers for h in PASSED_ON)


def _known(request: web.Request) -> bool:
    return request.headers.get("Origin") in request.app[HOME].origins and direct(request)


def may_read(request: web.Request, sessions) -> bool:
    token = request.headers.get("Authorization", "")
    return (request.method == "GET" and request.path in READS and token.startswith("Bearer ") and direct(request)
            and request.app[HOME].takes(token[7:200], sessions, time.time()))


def knock(request: web.Request) -> web.Response | None:
    """Before it sends a pass along, a browser asks whether that page may."""
    if request.method == "OPTIONS" and request.path in READS and _known(request):
        return web.Response(status=204, headers={"Access-Control-Allow-Headers": "Authorization", "Access-Control-Allow-Methods": "GET", "Access-Control-Max-Age": "7200"})
    return None


async def _readable(request: web.Request, response) -> None:
    """Runs just before any answer goes out: that page may read this one."""
    if (request.path in READS or request.path == HELLO) and _known(request):
        response.headers["Access-Control-Allow-Origin"] = request.headers["Origin"]
        response.headers.add("Vary", "Origin")


def install(app: web.Application) -> None:
    app[HOME] = Home()
    app.on_response_prepare.append(_readable)
