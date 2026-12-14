"""Login sessions and the failed-login lockout. Both live in memory.

A restart signs everyone out, which also means a changed password takes effect at once.
Only a hash of each session cookie is kept, and sessions can be revoked on the server.
"""
import hashlib
import secrets
import time

MAX_SESSIONS = 50
MAX_FAILS, WINDOW, LOCK = 5, 900, 900     # 5 wrong passwords in 15 minutes locks that address for 15 minutes
GLOBAL_FAILS = 100                        # across all addresses; slows a spread-out guessing attack
MAX_TRACKED = 5000


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class Sessions:
    def __init__(self, days: int):
        self.ttl, self._live = days * 86400, {}

    def create(self, now: float | None = None) -> str:
        now = time.time() if now is None else now
        self._live = {h: exp for h, exp in self._live.items() if exp > now}
        while len(self._live) >= MAX_SESSIONS:
            self._live.pop(min(self._live, key=self._live.get))   # drop the oldest
        token = secrets.token_urlsafe(32)
        self._live[_hash(token)] = now + self.ttl
        return token

    def valid(self, token: str | None, now: float | None = None) -> bool:
        if not token:
            return False
        exp = self._live.get(_hash(token))
        return exp is not None and exp > (time.time() if now is None else now)

    def revoke(self, token: str | None) -> None:
        if token:
            self._live.pop(_hash(token), None)


class LoginGuard:
    def __init__(self):
        self._fails: dict[str, list[float]] = {}
        self._all: list[float] = []

    def _recent(self, items: list[float], now: float) -> list[float]:
        return [t for t in items if now - t < WINDOW]

    def retry_after(self, who: str, now: float | None = None) -> int:
        """Seconds until this address may try again; 0 means go ahead."""
        now = time.time() if now is None else now
        mine = self._recent(self._fails.get(who, []), now)
        if len(self._recent(self._all, now)) >= GLOBAL_FAILS:
            return WINDOW
        return max(0, int(LOCK - (now - mine[-1]))) if len(mine) >= MAX_FAILS else 0

    def fail(self, who: str, now: float | None = None) -> None:
        now = time.time() if now is None else now
        self._fails[who] = self._recent(self._fails.get(who, []), now) + [now]
        self._all = self._recent(self._all, now) + [now]
        while len(self._fails) > MAX_TRACKED:
            self._fails.pop(next(iter(self._fails)))

    def ok(self, who: str) -> None:
        self._fails.pop(who, None)
