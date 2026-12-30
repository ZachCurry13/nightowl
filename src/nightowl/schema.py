"""The tables. Tables and indexes are only ever added here, never changed or removed: an older version must still be able to open the file."""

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
CREATE TABLE IF NOT EXISTS people (   -- own sign-ins, next to the one from the settings file (number 0, not in here); nk is the name as compared
  id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, nk TEXT NOT NULL UNIQUE, pw TEXT NOT NULL, created INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS invites (h TEXT PRIMARY KEY, exp INTEGER NOT NULL);   -- links to join: only a hash of each
CREATE TABLE IF NOT EXISTS session_people (h TEXT PRIMARY KEY, person INTEGER NOT NULL);   -- whose login cookie it is; not listed: number 0
CREATE TABLE IF NOT EXISTS push_people (endpoint TEXT PRIMARY KEY, person INTEGER NOT NULL);   -- whose phone it is, so it stops with them
CREATE TABLE IF NOT EXISTS choices (   -- how the screens look for one person: zoom, full screen, Bedside, colors
  person INTEGER NOT NULL, k TEXT NOT NULL, v TEXT NOT NULL, PRIMARY KEY (person, k)
);
CREATE TABLE IF NOT EXISTS marks (   -- what really happened, noted by hand: rocking, asleep, woke, body position
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts INTEGER NOT NULL, kind TEXT NOT NULL, value TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS cam_events (   -- what the camera saw or heard: motion, sound, look (a short AI description)
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts INTEGER NOT NULL, kind TEXT NOT NULL, value TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS cam_events_ts ON cam_events (ts);   -- with a note every few seconds this table grows to hundreds of thousands of rows
CREATE TABLE IF NOT EXISTS room_temps (ts INTEGER PRIMARY KEY, f REAL NOT NULL);   -- the room's temperature in °F, measured by a Nest thermostat
CREATE TABLE IF NOT EXISTS tests (   -- signal tests: one place, one time window
  id INTEGER PRIMARY KEY AUTOINCREMENT, location TEXT NOT NULL,
  start_ts INTEGER NOT NULL, end_ts INTEGER NOT NULL, stopped INTEGER NOT NULL DEFAULT 0
);
"""
