"""Share links: a frozen copy of one night or one month, behind a long random code.

Only a hash of the code is stored, so a leaked database does not leak working links.
A link can expire and can be revoked. It shows its snapshot and nothing else.
"""
import hashlib
import json
import secrets
import time

DAYS = (1, 7, 30, 0)   # 0 means never expires
MAX_POINTS = 600


class ShareError(ValueError):
    pass


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _thin(series: list[dict]) -> list[dict]:
    step = max(1, -(-len(series) // MAX_POINTS))
    return series[::step]


def create(db, kind: str, title: str, snapshot: dict, days: int, now: float | None = None) -> tuple[int, str]:
    if days not in DAYS:
        raise ShareError(f"days must be one of {', '.join(map(str, DAYS))}")
    if kind not in ("night", "review"):
        raise ShareError("kind must be night or review")
    now = int(time.time() if now is None else now)
    if kind == "night":
        snapshot = {**snapshot, "series": _thin(snapshot["series"])}
    token = secrets.token_urlsafe(24)
    cur = db.run("INSERT INTO shares (token_hash, kind, title, created, expires, snapshot) VALUES (?, ?, ?, ?, ?, ?)",
                 (_hash(token), kind, title[:80], now, now + days * 86400 if days else None, json.dumps(snapshot)))
    return cur.lastrowid, token


def lookup(db, token: str, now: float | None = None) -> dict | None:
    """The share for this code, or None when unknown, revoked or expired."""
    now = time.time() if now is None else now
    rows = db.rows("SELECT * FROM shares WHERE token_hash = ?", (_hash(token),))
    if not rows or rows[0]["revoked"] or (rows[0]["expires"] is not None and rows[0]["expires"] <= now):
        return None
    return {"kind": rows[0]["kind"], "title": rows[0]["title"], "created": rows[0]["created"], "data": json.loads(rows[0]["snapshot"])}


def active(db, now: float | None = None) -> list[dict]:
    now = time.time() if now is None else now
    return db.rows("SELECT id, kind, title, created, expires FROM shares WHERE revoked = 0 AND (expires IS NULL OR expires > ?) ORDER BY id DESC", (now,))


def revoke(db, share_id: int) -> bool:
    return db.run("UPDATE shares SET revoked = 1 WHERE id = ? AND revoked = 0", (share_id,)).rowcount == 1
