"""Login sessions and the failed-login lockout.

Only a hash of each session cookie is kept, and sessions can be revoked on the server. Each belongs to a person (people.py); 0 is the account from the settings file.
With "stay signed in" on (the default) the hashes are also saved in the database, so an update or restart does not sign you out;
a changed web password still signs everyone out, and the lockout counters stay in memory.
"""
import hashlib
import secrets
import threading
import time

MAX_SESSIONS = 50
MAX_FAILS, WINDOW, LOCK = 5, 900, 900     # 5 wrong passwords in 15 minutes locks that address for 15 minutes
GLOBAL_FAILS = 100                        # across all addresses; slows a spread-out guessing attack
MAX_TRACKED = 5000


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class Sessions:
    def __init__(self, days: int, db=None, fingerprint: str = ""):
        self.ttl, self._live, self._who, self.db = days * 86400, {}, {}, db
        self._changing = threading.Lock()   # signing in writes the whole list again: at the same moment, a sign-in that was just ended would come back
        if db is not None and not db.read_only:
            if db.get_meta("sessions_fp") != fingerprint:   # the web password (or user) changed: nobody stays signed in
                db.run("DELETE FROM sessions")
                db.set_meta("sessions_fp", fingerprint)
            db.run("DELETE FROM session_people WHERE h NOT IN (SELECT h FROM sessions)")
            self._live = {r["h"]: r["exp"] for r in db.rows("SELECT h, exp FROM sessions WHERE exp > ?", (time.time(),))}
            self._who = {r["h"]: r["person"] for r in db.rows("SELECT h, person FROM session_people")}

    def _keeps(self) -> bool:
        return self.db is not None and not self.db.read_only and self.db.get_meta("stay_on") != "0"

    def days(self) -> int:
        return int(self.db.get_meta("stay_days") or self.ttl // 86400) if self.db is not None else self.ttl // 86400

    def create(self, now: float | None = None, person: int = 0) -> str:
        now, token = time.time() if now is None else now, secrets.token_urlsafe(32)
        with self._changing:
            self._live = {h: exp for h, exp in self._live.items() if exp > now}
            while len(self._live) >= MAX_SESSIONS:
                self._live.pop(min(self._live, key=self._live.get))   # drop the oldest
            self._live[_hash(token)] = now + self.days() * 86400
            self._who = {h: p for h, p in {**self._who, _hash(token): person}.items() if h in self._live}
            if self._keeps():
                if person:   # before the sign-in itself: one without its person would be taken for number 0
                    self.db.run("INSERT INTO session_people (h, person) VALUES (?, ?)", (_hash(token), person))
                self.db.run("DELETE FROM sessions")
                for h, exp in self._live.items():
                    self.db.run("INSERT INTO sessions (h, exp) VALUES (?, ?)", (h, exp))
        return token

    def lives(self, key: str, now: float | None = None) -> bool:
        return self._live.get(key, 0) > (time.time() if now is None else now)

    def valid(self, token: str | None, now: float | None = None) -> bool:
        return bool(token) and self.lives(_hash(token), now)

    def key(self, token: str | None) -> str | None:
        """What a valid sign-in is kept under here. It cannot be turned back into the cookie."""
        return _hash(token) if self.valid(token) else None

    def person(self, token: str | None) -> int | None:
        """Whose sign-in this is; None when it is not valid."""
        return self._who.get(_hash(token), 0) if self.valid(token) else None

    def revoke(self, token: str | None) -> None:
        if token:
            with self._changing:
                self._live.pop(_hash(token), None)
                if self.db is not None and not self.db.read_only:
                    self.db.run("DELETE FROM sessions WHERE h = ?", (_hash(token),))

    def clear(self, person: int = 0) -> None:
        """Sign one person out on every device; number 0 stands for everyone."""
        with self._changing:
            self._live = {h: exp for h, exp in self._live.items() if person and self._who.get(h, 0) != person}
            if self.db is not None and not self.db.read_only:
                self.db.run("DELETE FROM sessions WHERE ? = 0 OR h IN (SELECT h FROM session_people WHERE person = ?)", (person, person))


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
