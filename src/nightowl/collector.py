"""The poll loop. Gentle by design: errors slow it down, bad logins stop it for an hour."""
import asyncio
import json
import logging
import random
import time
from dataclasses import dataclass

from owletapi.exceptions import (
    OwletAuthenticationError, OwletCredentialsError, OwletError, OwletRateLimitError,
)

from .owlet import age_seconds

log = logging.getLogger("nightowl")
STALE_AFTER = 120      # seconds; an older cloud reading is not stored
MAX_BACKOFF = 900      # longest wait after repeated errors
LOGIN_WAIT = 3600      # wait after the login is rejected; never hammer sign-in
READ_TIMEOUT = 90      # whole poll, several requests
FAST = 30              # poll interval during a signal test (the lowest the settings allow)


def next_delay(base: float, failures: int, retry_after: float | None = None,
               rnd=random.random) -> float:
    """Seconds to wait: the interval, doubled per failure, plus/minus 10% jitter."""
    if retry_after:
        return max(retry_after, base)
    delay = base if failures == 0 else min(base * 2 ** failures, MAX_BACKOFF)
    return delay * (0.9 + 0.2 * rnd())


@dataclass
class Status:
    state: str = "starting"     # ok, stale, error, login_rejected, disabled
    detail: str = ""
    last_ok: float | None = None
    failures: int = 0
    backfill: str = ""     # progress text while past readings are being imported
    fast_until: float = 0  # during a signal test, poll at the fastest allowed rate until this time
    device: dict | None = None


class Collector:
    def __init__(self, base: int, reader, db, status: Status, now=time.time, on_fail=None):
        self.base, self.reader, self.db, self.status, self.now = base, reader, db, status, now
        self.on_fail = on_fail
        self._relogged = False
        self._probe = ""

    def _fail(self, state: str, detail: str, wait: float) -> float:
        self.status.failures += 1
        self.status.state, self.status.detail = state, detail
        log.warning("poll failed (%s): %s; next try in %.0f s", state, detail, wait)
        if self.on_fail:
            try:
                self.on_fail()
            except Exception:  # reporting must never stop polling
                log.exception("could not open an automatic report")
        return wait

    async def _remember_properties(self) -> None:
        """Keep the shape of the sock's properties (names only) so we can see what Owlet offers; never stops polling."""
        probe = getattr(self.reader, "property_probe", None)
        try:
            text = json.dumps(probe()) if probe else ""
            if text and text != self._probe and self.db and not self.db.read_only:
                await asyncio.to_thread(self.db.set_meta, "property_probe", text)
                self._probe = text
        except Exception:
            log.exception("could not record the property list")

    async def step(self) -> float:
        """One poll. Returns how many seconds to wait before the next."""
        st = self.status
        try:
            row = await asyncio.wait_for(self.reader.read(), READ_TIMEOUT)
            age = age_seconds(row, self.now())
            if age is None or age > STALE_AFTER:
                st.state, st.detail, st.failures = "stale", "Owlet has no recent reading", 0
            else:
                await asyncio.to_thread(self.db.insert, row)
                st.state, st.detail, st.failures, st.last_ok = "ok", "", 0, self.now()
            self._relogged = False
            st.device = getattr(self.reader, "info", None)
            await self._remember_properties()
            return next_delay(min(self.base, FAST) if self.now() < st.fast_until else self.base, 0)
        except OwletRateLimitError as err:
            return self._fail("error", "Owlet asked us to slow down",
                              next_delay(self.base, st.failures + 1, err.retry_after))
        except OwletCredentialsError:
            return self._fail("login_rejected", "Owlet rejected the email or password",
                              LOGIN_WAIT)
        except OwletAuthenticationError as err:
            if not self._relogged:  # saved login expired: sign in once with the password
                self._relogged = True
                await self.reader.forget_login()
                return self._fail("error", f"{err}; signing in again", self.base)
            return self._fail("login_rejected", str(err), LOGIN_WAIT)
        except OwletError as err:
            return self._fail("error", f"{type(err).__name__}: {err}",
                              next_delay(self.base, st.failures + 1))
        except Exception as err:  # keep polling through anything else
            return self._fail("error", type(err).__name__,
                              next_delay(self.base, st.failures + 1))

    async def run(self) -> None:
        while True:
            await asyncio.sleep(await self.step())
