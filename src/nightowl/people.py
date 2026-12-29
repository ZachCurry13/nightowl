"""Own sign-ins. Everyone sees the same baby and the same nights; what differs is the name, the password and how the screens look.
Number 0 is the account from the settings file: it always exists, and only it lets others in or removes them.
Of a password only a salted hash is kept, and of an invitation too."""
import hashlib
import hmac
import secrets
import sqlite3
import threading
import time
import unicodedata

OWNER = 0
MAX_PEOPLE, MAX_INVITES, INVITE_S = 10, 5, 24 * 3600
MIN_PASSWORD, MAX_PASSWORD, MAX_NAME = 10, 200, 40
COST = (2 ** 14, 8, 5)   # scrypt: 16 MB and about a fifth of a second for every guess
NOBODY = f"{COST[0]}${COST[1]}${COST[2]}${'0' * 32}${'0' * 64}"
GONE = "This link does not work any more. It works once, for 24 hours. Ask for a new one."
CHOICES = {"nightowl-cam-view": 500, "nightowl-fullscreen": 2000, "nightowl-bedside-v1": 12000, "nightowl-theme": 20}   # what follows a person from phone to phone, and how long it may be
_joining = threading.Lock()   # a name is looked up and then taken: nobody may come in between


class PeopleError(ValueError):
    """The text can be shown as it is."""


class WrongSecret(PeopleError):
    """A link or a password that is not right: counts as a wrong password at sign-in."""


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def _scrypt(password: str, salt: str, n: int, r: int, p: int) -> str:
    return hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=n, r=r, p=p, maxmem=128 * n * r + 2 ** 20, dklen=32).hex()


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    return "$".join([*map(str, COST), salt, _scrypt(password, salt, *COST)])


def _matches(password: str, stored: str) -> bool:
    n, r, p, salt, want = stored.split("$")
    return hmac.compare_digest(_scrypt(password, salt, int(n), int(r), int(p)), want)


def name_key(name: str) -> str:
    """Anna, anna and " Anna " are the same person."""
    return unicodedata.normalize("NFKC", name).strip().casefold()


def check(db, name: str, password: str) -> int | None:
    """The number of the person with this name and password. A name that does not exist takes just as long, so the time says nothing about who is here."""
    try:
        found = db.rows("SELECT id, pw FROM people WHERE nk = ?", (name_key(name),)) if db is not None else []
    except sqlite3.OperationalError:   # a file from before this table that can only be read
        found = []
    ok = _matches(password, found[0]["pw"] if found else NOBODY)
    return found[0]["id"] if found and ok else None


def everyone(db) -> list[dict]:
    return db.rows("SELECT id, name, created FROM people ORDER BY id")


def name_of(db, person: int) -> str | None:
    found = db.rows("SELECT name FROM people WHERE id = ?", (person,))
    return found[0]["name"] if found else None


# ---- invitations ----
def open_invites(db, now: float) -> list[int]:
    """When each open invitation ends."""
    return [r["exp"] for r in db.rows("SELECT exp FROM invites WHERE exp > ? ORDER BY exp", (int(now),))]


def invite(db, now: float | None = None) -> tuple[str, int]:
    """The secret part of a new link, and when it ends."""
    now = int(time.time() if now is None else now)
    db.run("DELETE FROM invites WHERE exp <= ?", (now,))
    if len(open_invites(db, now)) >= MAX_INVITES:
        raise PeopleError(f"There are {MAX_INVITES} open links already. Cancel them first.")
    if len(everyone(db)) >= MAX_PEOPLE:
        raise PeopleError(f"{MAX_PEOPLE} people is the most NightOwl takes.")
    token = secrets.token_urlsafe(24)
    db.run("INSERT INTO invites (h, exp) VALUES (?, ?)", (_digest(token), now + INVITE_S))
    return token, now + INVITE_S


def invited(db, token: str, now: float | None = None) -> bool:
    return bool(db.rows("SELECT 1 FROM invites WHERE h = ? AND exp > ?", (_digest(token), int(time.time() if now is None else now))))


def _good_password(name: str, password: str) -> None:
    if not MIN_PASSWORD <= len(password) <= MAX_PASSWORD:
        raise PeopleError(f"The password needs at least {MIN_PASSWORD} characters.")
    if name_key(password) == name_key(name):
        raise PeopleError("The password cannot be the name.")


def join(db, token: str, name: str, password: str, owner_name: str, now: float | None = None) -> int:
    """Use up an invitation: the new person's number. A name or password that is refused leaves the invitation as it was."""
    now, name = time.time() if now is None else now, " ".join(unicodedata.normalize("NFKC", name).split())
    if not 1 <= len(name) <= MAX_NAME or not name.isprintable():
        raise PeopleError(f"The name needs 1 to {MAX_NAME} characters.")
    _good_password(name, password)
    if not invited(db, token, now):   # before the slow part
        raise WrongSecret(GONE)
    pw = hash_password(password)
    with _joining:
        if name_key(name) == name_key(owner_name) or db.rows("SELECT 1 FROM people WHERE nk = ?", (name_key(name),)):
            raise PeopleError("That name is taken. Pick another one.")
        if len(everyone(db)) >= MAX_PEOPLE:
            raise PeopleError(f"{MAX_PEOPLE} people is the most NightOwl takes.")
        if db.run("DELETE FROM invites WHERE h = ? AND exp > ?", (_digest(token), int(now))).rowcount != 1:
            raise WrongSecret(GONE)
        return db.run("INSERT INTO people (name, nk, pw, created) VALUES (?, ?, ?, ?)", (name, name_key(name), pw, int(now))).lastrowid


def change_password(db, person: int, old: str, new: str) -> None:
    found = db.rows("SELECT name, pw FROM people WHERE id = ?", (person,))
    if found:
        _good_password(found[0]["name"], new)
    if not found or not _matches(old, found[0]["pw"]):
        raise WrongSecret("That is not your password now.")
    db.run("UPDATE people SET pw = ? WHERE id = ?", (hash_password(new), person))


def remove(db, person: int) -> bool:
    """Take a person away with everything that is theirs. The caller also ends their sign-ins (Sessions.clear)."""
    db.run("DELETE FROM push_subs WHERE endpoint IN (SELECT endpoint FROM push_people WHERE person = ?)", (person,))
    for table in ("push_people", "choices"):
        db.run(f"DELETE FROM {table} WHERE person = ?", (person,))
    return db.run("DELETE FROM people WHERE id = ?", (person,)).rowcount == 1


# ---- how the screens look ----
def keeps(db, person: int) -> bool:
    """Whether this person's choices are kept here. For number 0 that is switched on by hand: until everyone has a name of their own it is often shared, and then one phone would change the look of the others."""
    return person != OWNER or db.get_meta("owner_keep") == "1"


def choices(db, person: int) -> dict:
    return {r["k"]: r["v"] for r in db.rows("SELECT k, v FROM choices WHERE person = ?", (person,))}


def choose(db, person: int, key: str, value: str) -> None:
    if key not in CHOICES or len(value) > CHOICES[key]:
        raise PeopleError("Not a choice NightOwl keeps.")
    db.run("INSERT OR REPLACE INTO choices (person, k, v) VALUES (?, ?, ?)", (person, key, value))
