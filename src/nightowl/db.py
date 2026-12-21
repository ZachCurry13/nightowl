"""SQLite storage: one row per reading, keyed by the cloud's reading time."""
import sqlite3
import threading

COLUMNS = ("ts", "hr", "ox", "ox10", "skin", "sleep", "movement", "battery",
           "charging", "base_on", "bp", "signal", "sock_conn", "alerts", "src", "raw")
DEFAULTS = {"alerts": "", "src": "live"}
SCHEMA = """
CREATE TABLE IF NOT EXISTS readings (
  ts INTEGER PRIMARY KEY,      -- cloud reading time, UTC epoch seconds
  hr REAL, ox REAL, ox10 REAL, skin INTEGER, sleep INTEGER, movement INTEGER,
  battery REAL, charging INTEGER, base_on INTEGER,
  bp INTEGER,                  -- raw vitals key "bp"; meaning unverified (maybe body position)
  signal REAL,                 -- sock-to-base signal strength ("rsi"); scale unverified, higher assumed stronger
  sock_conn INTEGER,           -- raw "sc" value; meaning unverified
  alerts TEXT NOT NULL DEFAULT '',   -- comma list of active alerts (unknown, so empty, for history)
  src TEXT NOT NULL DEFAULT 'live',  -- 'live' (polled) or 'history' (imported from Owlet)
  raw TEXT                            -- raw vitals text, to check meanings later
);
CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS logs (id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL, level TEXT NOT NULL, msg TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS reports (   -- problem reports: bundle is JSON; status open or cleared
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts INTEGER NOT NULL, kind TEXT NOT NULL, note TEXT NOT NULL DEFAULT '',
  status TEXT NOT NULL DEFAULT 'open', count INTEGER NOT NULL DEFAULT 1, bundle TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS shares (   -- share links: only a hash of the secret code is kept
  id INTEGER PRIMARY KEY AUTOINCREMENT, token_hash TEXT NOT NULL UNIQUE, kind TEXT NOT NULL, title TEXT NOT NULL,
  created INTEGER NOT NULL, expires INTEGER, revoked INTEGER NOT NULL DEFAULT 0, snapshot TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS api_keys (   -- access keys: only a hash of the key is kept
  id INTEGER PRIMARY KEY AUTOINCREMENT, key_hash TEXT NOT NULL UNIQUE, name TEXT NOT NULL, scopes TEXT NOT NULL,
  created INTEGER NOT NULL, expires INTEGER NOT NULL, revoked INTEGER NOT NULL DEFAULT 0, last_used INTEGER
);
CREATE TABLE IF NOT EXISTS night_notes (   -- tags and a note for one night (the date the night starts on)
  night TEXT PRIMARY KEY, tags TEXT NOT NULL DEFAULT '', note TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS push_subs (   -- phones that turned on notifications (the keys are secrets: keep them out of reports)
  id INTEGER PRIMARY KEY AUTOINCREMENT, endpoint TEXT NOT NULL UNIQUE, p256dh TEXT NOT NULL, auth TEXT NOT NULL, created INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS notices (   -- the bell: what NightOwl noticed
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts INTEGER NOT NULL, kind TEXT NOT NULL, text TEXT NOT NULL, seen INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS sessions (   -- stay-signed-in: only a hash of each login cookie, and when it ends
  h TEXT PRIMARY KEY, exp REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS marks (   -- what really happened, noted by hand: rocking, asleep, woke, body position
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts INTEGER NOT NULL, kind TEXT NOT NULL, value TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS cam_events (   -- what the camera saw or heard: motion, sound, look (a short AI description)
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts INTEGER NOT NULL, kind TEXT NOT NULL, value TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS cam_events_ts ON cam_events (ts);   -- with a note every few seconds this table grows to hundreds of thousands of rows
CREATE TABLE IF NOT EXISTS tests (   -- signal tests: one place, one time window
  id INTEGER PRIMARY KEY AUTOINCREMENT, location TEXT NOT NULL,
  start_ts INTEGER NOT NULL, end_ts INTEGER NOT NULL, stopped INTEGER NOT NULL DEFAULT 0
);
"""
_INSERT = f"INSERT OR IGNORE INTO readings ({', '.join(COLUMNS)}) VALUES ({', '.join(':' + c for c in COLUMNS)})"


def _params(row: dict) -> dict:
    return {c: row[c] if row.get(c) is not None else DEFAULTS.get(c) for c in COLUMNS}


class DB:
    """Small wrapper; one connection guarded by a lock (writes are rare)."""

    def __init__(self, path: str, read_only: bool = False):
        uri = "file::memory:" if path == ":memory:" else f"file:{path}?mode={'ro' if read_only else 'rwc'}"
        self._conn = sqlite3.connect(uri, uri=True, check_same_thread=False, timeout=10)
        self._conn.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        self.read_only, self._log_count = read_only, 0
        if not read_only:
            self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.executescript(SCHEMA)

    def insert(self, row: dict) -> bool:
        """Store a reading; False if that reading time is already stored."""
        return self.insert_many([row]) == 1

    def insert_many(self, rows: list[dict]) -> int:
        """Store readings in one transaction; returns how many were new."""
        with self._lock, self._conn:
            before = self._conn.total_changes
            self._conn.executemany(_INSERT, [_params(r) for r in rows])
            return self._conn.total_changes - before

    def latest(self) -> dict | None:
        with self._lock:
            r = self._conn.execute("SELECT * FROM readings ORDER BY ts DESC LIMIT 1").fetchone()
        return dict(r) if r else None

    def between(self, start: int, end: int) -> list[dict]:
        """Readings with start <= ts < end, oldest first."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM readings WHERE ts >= ? AND ts < ? ORDER BY ts", (start, end)
            ).fetchall()
        return [dict(r) for r in rows]

    def first_live_ts(self) -> int | None:
        with self._lock:
            return self._conn.execute("SELECT MIN(ts) FROM readings WHERE src = 'live'").fetchone()[0]

    def has_history(self) -> bool:
        with self._lock:
            return self._conn.execute("SELECT 1 FROM readings WHERE src = 'history' LIMIT 1").fetchone() is not None

    def get_meta(self, key: str) -> str | None:
        with self._lock:
            r = self._conn.execute("SELECT v FROM meta WHERE k = ?", (key,)).fetchone()
        return r[0] if r else None

    def set_meta(self, key: str, value: str) -> None:
        with self._lock, self._conn:
            self._conn.execute("INSERT OR REPLACE INTO meta (k, v) VALUES (?, ?)", (key, value))

    def start_test(self, location: str, start: int, end: int) -> int:
        with self._lock, self._conn:
            return self._conn.execute(
                "INSERT INTO tests (location, start_ts, end_ts) VALUES (?, ?, ?)", (location, start, end)).lastrowid

    def stop_test(self, test_id: int, now: int) -> None:
        with self._lock, self._conn:
            self._conn.execute("UPDATE tests SET end_ts = MIN(end_ts, ?), stopped = 1 WHERE id = ?", (now, test_id))

    def running_test(self, now: float) -> dict | None:
        with self._lock:
            r = self._conn.execute("SELECT * FROM tests WHERE stopped = 0 AND end_ts > ? ORDER BY id DESC LIMIT 1", (now,)).fetchone()
        return dict(r) if r else None

    def list_tests(self, limit: int = 60) -> list[dict]:
        with self._lock:
            rows = self._conn.execute("SELECT * FROM tests ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]

    def run(self, sql: str, args: tuple = ()):
        """One write statement; returns the cursor (for lastrowid or rowcount)."""
        with self._lock, self._conn:
            return self._conn.execute(sql, args)

    def rows(self, sql: str, args: tuple = ()) -> list[dict]:
        with self._lock:
            return [dict(r) for r in self._conn.execute(sql, args).fetchall()]

    def bp_counts(self, since: int) -> dict:
        with self._lock:
            return dict(self._conn.execute(
                "SELECT bp, COUNT(*) FROM readings WHERE ts >= ? AND bp IS NOT NULL GROUP BY bp", (since,)).fetchall())

    # ---- logs and reports ----
    def add_log(self, ts: float, level: str, msg: str, keep: int = 3000) -> None:
        with self._lock, self._conn:
            self._conn.execute("INSERT INTO logs (ts, level, msg) VALUES (?, ?, ?)", (ts, level, msg))
            self._log_count += 1
            if self._log_count % 200 == 0:
                self._conn.execute("DELETE FROM logs WHERE id <= (SELECT MAX(id) FROM logs) - ?", (keep,))

    def recent_logs(self, n: int = 200) -> list[dict]:
        with self._lock:
            rows = self._conn.execute("SELECT ts, level, msg FROM logs ORDER BY id DESC LIMIT ?", (n,)).fetchall()
        return [dict(r) for r in reversed(rows)]

    def log_level_counts(self, since: float) -> dict:
        with self._lock:
            return dict(self._conn.execute("SELECT level, COUNT(*) FROM logs WHERE ts >= ? GROUP BY level", (since,)).fetchall())

    def add_report(self, kind: str, note: str, bundle: str, ts: int) -> int:
        with self._lock, self._conn:
            return self._conn.execute(
                "INSERT INTO reports (ts, kind, note, bundle) VALUES (?, ?, ?, ?)", (ts, kind, note, bundle)).lastrowid

    def open_report_of_kind(self, kind: str) -> int | None:
        with self._lock:
            r = self._conn.execute("SELECT id FROM reports WHERE kind = ? AND status = 'open' ORDER BY id DESC LIMIT 1", (kind,)).fetchone()
        return r[0] if r else None

    def bump_report(self, report_id: int, bundle: str, ts: int) -> None:
        with self._lock, self._conn:
            self._conn.execute("UPDATE reports SET count = count + 1, bundle = ?, ts = ? WHERE id = ?", (bundle, ts, report_id))

    def list_reports(self, include_cleared: bool = False, limit: int = 50) -> list[dict]:
        where = "" if include_cleared else "WHERE status = 'open'"
        with self._lock:
            rows = self._conn.execute(
                f"SELECT id, ts, kind, note, status, count FROM reports {where} ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]

    def get_report(self, report_id: int) -> dict | None:
        with self._lock:
            r = self._conn.execute("SELECT * FROM reports WHERE id = ?", (report_id,)).fetchone()
        return dict(r) if r else None

    def clear_report(self, report_id: int) -> bool:
        with self._lock, self._conn:
            return self._conn.execute("UPDATE reports SET status = 'cleared' WHERE id = ? AND status = 'open'", (report_id,)).rowcount == 1

    def backup_bytes(self) -> bytes:
        """The whole database as one consistent file image."""
        with self._lock:
            return self._conn.serialize()

    def close(self) -> None:
        self._conn.close()
