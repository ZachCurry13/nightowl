"""Keeps finished answers (as ready-to-send JSON text) in memory so repeat requests are instant.

An entry is only used while the readings inside the time span it covers are unchanged
(same count, same newest time) and the extra value (such as position labels) is the same.
So new readings never serve old numbers, and past nights stay cached until something edits them.
Nothing is written to disk; a restart starts empty.
"""
import json
import threading
from collections import OrderedDict

from aiohttp import web


def window_version(db, start: int, end: int) -> tuple:
    r = db.rows("SELECT COUNT(*) AS n, COALESCE(MAX(ts), 0) AS m FROM readings WHERE ts BETWEEN ? AND ?", (start, end))[0]
    return (r["n"], r["m"])


class ResultCache:
    def __init__(self, size: int = 100):
        self.size, self.hits, self.misses = size, 0, 0
        self._d: OrderedDict = OrderedDict()
        self._lock = threading.Lock()

    def get_json(self, db, key, start: int, end: int, compute, extra: str = "") -> str:
        version = (window_version(db, start, end), extra)
        with self._lock:
            hit = self._d.get(key)
            if hit and hit[0] == version:
                self._d.move_to_end(key)
                self.hits += 1
                return hit[1]
            self.misses += 1
        text = json.dumps(compute())               # computed outside the lock; two at once just do the work twice
        with self._lock:
            self._d[key] = (version, text)
            self._d.move_to_end(key)
            while len(self._d) > self.size:
                self._d.popitem(last=False)
        return text


CACHE = web.AppKey("cache", ResultCache)


def json_response(text: str) -> web.Response:
    return web.Response(text=text, content_type="application/json")
