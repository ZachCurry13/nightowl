"""Access keys: a long random key someone can be given to read diagnostics (and, if allowed, nightly
totals or clearing reports) without signing in. Only a hash is stored. A key can expire and be revoked.
A key never opens the dashboard, never changes settings, and never returns raw readings."""
import hashlib
import secrets
import time

SCOPES = ("diagnostics", "summaries", "clear")   # diagnostics is always on
DAYS = (1, 7, 30, 90)
MAX_ACTIVE = 20


class AccessKeyError(ValueError):
    pass


def _hash(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def create(db, name: str, scopes, days: int, now: float | None = None) -> tuple[int, str]:
    if days not in DAYS:
        raise AccessKeyError(f"days must be one of {', '.join(map(str, DAYS))}")
    extra = [s for s in (scopes or []) if s in SCOPES and s != "diagnostics"]
    if any(s not in SCOPES for s in (scopes or [])):
        raise AccessKeyError("unknown scope")
    if len(active(db, now)) >= MAX_ACTIVE:
        raise AccessKeyError("Too many active keys; revoke one first")
    now = int(time.time() if now is None else now)
    key = "nok_" + secrets.token_urlsafe(32)
    cur = db.run("INSERT INTO api_keys (key_hash, name, scopes, created, expires) VALUES (?, ?, ?, ?, ?)",
                 (_hash(key), (name or "key").strip()[:40] or "key", ",".join(["diagnostics", *dict.fromkeys(extra)]), now, now + days * 86400))
    return cur.lastrowid, key


def lookup(db, key: str, now: float | None = None) -> dict | None:
    """The key's record (id, name, scopes list), or None when unknown, revoked or expired."""
    now = time.time() if now is None else now
    rows = db.rows("SELECT id, name, scopes, expires, revoked FROM api_keys WHERE key_hash = ?", (_hash(key),))
    if not rows or rows[0]["revoked"] or rows[0]["expires"] <= now:
        return None
    db.run("UPDATE api_keys SET last_used = ? WHERE id = ?", (int(now), rows[0]["id"]))
    return {"id": rows[0]["id"], "name": rows[0]["name"], "scopes": rows[0]["scopes"].split(",")}


def active(db, now: float | None = None) -> list[dict]:
    now = time.time() if now is None else now
    return db.rows("SELECT id, name, scopes, created, expires, last_used FROM api_keys WHERE revoked = 0 AND expires > ? ORDER BY id DESC", (now,))


def revoke(db, key_id: int) -> bool:
    return db.run("UPDATE api_keys SET revoked = 1 WHERE id = ? AND revoked = 0", (key_id,)).rowcount == 1
