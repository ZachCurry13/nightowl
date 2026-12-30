"""Room temperature from a Nest thermostat, through Google's Device Access. Off until someone connects it with a Google project of their own.
NightOwl only asks Google for the list of thermostats; nothing about the baby is sent. The permission Google gives is kept in nest.json in the config folder, which only the account that runs
NightOwl can read: never in the database or its backups, never in the log or a report, and never sent to the page."""
import asyncio
import json
import logging
import re
import time
from urllib.parse import parse_qs, unquote, urlencode, urlsplit

import aiohttp

from .owlet import TokenFileError
from .webcommon import read_limited

log = logging.getLogger("nightowl")
TOKEN, API = "https://www.googleapis.com/oauth2/v4/token", "https://smartdevicemanagement.googleapis.com/v1/enterprises"
ASK = "https://nestservices.google.com/partnerconnections"   # opened by the person, never by NightOwl
BACK = "https://www.google.com"      # where Google sends them afterward, with the code in the address
EVERY, SLOWEST = 300, 3600           # seconds between looks; after failures twice as long each time, up to the slowest
LIMIT = 256 * 1024
PROJECT, CLIENT = re.compile(r"[0-9A-Za-z-]{8,64}"), re.compile(r"[0-9A-Za-z_-]{6,120}\.apps\.googleusercontent\.com")
CODE, NAME = re.compile(r"[\w/.~+-]{10,1024}"), re.compile(r"enterprises/[0-9A-Za-z-]{8,64}/devices/[\w-]{4,400}")
PASS = re.compile(r"[\x21-\x7e]{10,4096}")
TOLD = {"invalid_grant": "Google does not accept the permission any more. Give it again.", "invalid_client": "Google does not know this client ID with this client secret.",
        "unauthorized_client": "Google does not know this client ID with this client secret.", "redirect_uri_mismatch": f"In the Google project the redirect address must be exactly {BACK}"}


class NestError(Exception):
    """What went wrong, in plain words for the person."""


def _thermostat(d) -> dict | None:
    """One thermostat from Google's list, only with checked values; None for anything else."""
    try:
        if d["type"] != "sdm.devices.types.THERMOSTAT" or not NAME.fullmatch(d["name"]):
            return None
        trait = lambda name, key: d.get("traits", {}).get(f"sdm.devices.traits.{name}", {}).get(key)  # noqa: E731
        rooms = [r.get("displayName") for r in d.get("parentRelations") or []]
        label = next((t for t in (trait("Info", "customName"), *rooms) if isinstance(t, str) and t.strip()), "Thermostat")
        c = trait("Temperature", "ambientTemperatureCelsius")
        known = isinstance(c, (int, float)) and -30 <= c <= 60 and trait("Connectivity", "status") != "OFFLINE"   # an unreachable thermostat still has its old number
        return {"name": d["name"], "label": "".join(ch for ch in label if ch.isprintable()).strip()[:60], "f": round(c * 9 / 5 + 32, 1) if known else None}
    except (AttributeError, KeyError, TypeError):
        return None


class Nest:
    def __init__(self, db, store):
        self.db, self.store, self.saved, self.error = db, store, {}, ""
        self.found: list[dict] = []          # the thermostats of the last look
        self.token, self.until = "", 0.0     # Google's short-lived pass, and when it ends
        self.wake, self.busy = asyncio.Event(), asyncio.Lock()
        try:
            self.saved = store.load()
        except TokenFileError as err:
            self.error = str(err)

    @property
    def connected(self) -> bool:
        return bool(self.saved.get("refresh"))

    def _keep(self, new: dict) -> None:
        try:
            self.store.load()   # a damaged file is never replaced
            self.store.save(new)
        except TokenFileError as err:
            raise NestError(str(err)) from None
        except OSError:
            raise NestError("The config folder is not writable, so this cannot be saved.") from None
        self.saved = new

    async def set_project(self, project: str, client: str, secret: str) -> None:
        project, client, secret = (str(v or "").strip() for v in (project, client, secret))
        if not PROJECT.fullmatch(project):
            raise NestError("The Project ID is the long code with dashes from the Device Access page.")
        if not CLIENT.fullmatch(client):
            raise NestError("The client ID ends in .apps.googleusercontent.com")
        if not re.fullmatch(r"[\x21-\x7e]{8,200}", secret):
            raise NestError("The client secret is missing or not complete.")
        await self._start_over({"project": project, "client": client, "secret": secret})

    async def forget(self) -> None:
        await self._start_over({})

    async def _start_over(self, saved: dict) -> None:
        async with self.busy:   # not while a look is under way, which could write the old permission back
            await asyncio.to_thread(self._keep, saved)
            self.found, self.token, self.until, self.error = [], "", 0.0, ""

    def link(self) -> str:
        """Google's own permission page for this project."""
        q = {"redirect_uri": BACK, "access_type": "offline", "prompt": "consent", "client_id": self.saved["client"], "response_type": "code", "scope": "https://www.googleapis.com/auth/sdm.service"}
        return f"{ASK}/{self.saved['project']}/auth?{urlencode(q)}"

    async def _call(self, method: str, url: str, **kw) -> tuple[int, dict]:
        try:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=15)) as s, s.request(method, url, allow_redirects=False, **kw) as r:
                raw, status = await read_limited(r.content, LIMIT), r.status
        except (aiohttp.ClientError, TimeoutError, OSError):
            raise NestError("Google did not answer.") from None
        try:
            data = json.loads(raw)
        except ValueError:
            data = None
        if not isinstance(data, dict):
            raise NestError(f"Google's answer makes no sense (status {status}).")
        return status, data

    async def _get_pass(self, **grant) -> dict:
        s = self.saved
        status, d = await self._call("POST", TOKEN, data={"client_id": s["client"], "client_secret": s["secret"], **grant})
        if status != 200 or not PASS.fullmatch(str(d.get("access_token"))):
            raise NestError(TOLD.get(str(d.get("error")), f"Google refused (status {status}, {str(d.get('error'))[:60]})."))
        lasts = d.get("expires_in")
        self.token, self.until = d["access_token"], time.time() + (lasts if isinstance(lasts, (int, float)) else 600) - 60
        return d

    async def connect(self, pasted: str) -> None:
        """Trade the code in the address Google ended on for a lasting permission."""
        text = str(pasted or "").strip()
        code = parse_qs(urlsplit(text).query).get("code", [""])[0] if "://" in text else unquote(text)
        if "error=access_denied" in text:
            raise NestError("Google says the permission was not given.")
        if not CODE.fullmatch(code):
            raise NestError("That address has no code in it. Copy the whole address of the page Google ended on; it has code= in it.")
        async with self.busy:
            try:
                d = await self._get_pass(grant_type="authorization_code", code=code, redirect_uri=BACK)
            except NestError as err:
                raise NestError("That code was used already or is too old. Open Google's page again." if str(err) == TOLD["invalid_grant"] else str(err)) from None
            if not PASS.fullmatch(str(d.get("refresh_token"))):
                raise NestError("Google gave no lasting permission. Open Google's page again.")
            await asyncio.to_thread(self._keep, {**self.saved, "refresh": d["refresh_token"]})

    async def choose(self, name: str) -> None:
        async with self.busy:
            if name not in [t["name"] for t in self.found]:
                raise NestError("That thermostat is not in the list.")
            await asyncio.to_thread(self._keep, {**self.saved, "device": name})

    async def _look(self) -> None:
        async with self.busy:
            if not self.connected:
                return
            if time.time() >= self.until:
                await self._get_pass(grant_type="refresh_token", refresh_token=self.saved["refresh"])
            status, d = await self._call("GET", f"{API}/{self.saved['project']}/devices", headers={"Authorization": f"Bearer {self.token}"})
            if status != 200:
                self.until = 0.0   # ask with a fresh pass next time
                said = d.get("error")
                raise NestError(f"Google refused (status {status}): {str(said.get('message') if isinstance(said, dict) else said)[:200]}")
            self.found = [t for t in map(_thermostat, d.get("devices") or []) if t]
            if not self.found:
                raise NestError("Google lists no thermostat. Was it ticked on the permission page?")
            if not self.saved.get("device"):   # the only one, or the only one in a nursery; otherwise the person picks
                fits = self.found if len(self.found) == 1 else [t for t in self.found if re.search("nursery|baby", t["label"], re.I)]
                if len(fits) != 1:
                    raise NestError("There is more than one thermostat. Pick one.")
                await asyncio.to_thread(self._keep, {**self.saved, "device": fits[0]["name"]})
            mine = next((t for t in self.found if t["name"] == self.saved["device"]), None)
            if not mine or mine["f"] is None:
                raise NestError("The thermostat is offline or gives no temperature." if mine else "Google does not list the chosen thermostat any more. Pick another one.")
            await asyncio.to_thread(self.db.run, "INSERT OR REPLACE INTO room_temps (ts, f) VALUES (?, ?)", (int(time.time()), mine["f"]))

    async def look(self) -> bool:
        """Ask Google once and keep the chosen thermostat's temperature. False when that did not work: `error` says why, and the log gets a line when that changes."""
        try:
            await self._look()
            error = ""
        except Exception as err:   # keep going through anything
            error = str(err) if isinstance(err, NestError) else f"Something went wrong ({type(err).__name__})."
        if error != self.error:
            log.log(logging.WARNING if error else logging.INFO, "nest thermostat: %s", error or "works again")
        self.error = error
        return not error

    async def run(self) -> None:
        fails = 0
        while True:
            self.wake.clear()
            wait = None   # nothing connected: sleep until someone does
            if self.connected:
                fails = 0 if await self.look() else fails + 1
                wait = min(EVERY * 2 ** fails, SLOWEST)
            try:
                await asyncio.wait_for(self.wake.wait(), wait)
            except TimeoutError:
                pass
