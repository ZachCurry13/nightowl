"""Summarize a NightOwl database: counts, date range, a few status tallies. Read-only.

Run:  .venv/bin/python scripts/db_summary.py path/to/nightowl.db
Prints counts and small status numbers only, no secrets and no raw vitals text.
"""
import datetime as dt
import sqlite3
import sys


def summarize(path: str) -> list[str]:
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    day = lambda t: dt.datetime.fromtimestamp(t, dt.UTC).strftime("%Y-%m-%d %H:%M")
    out = []
    for src, n, lo, hi, worn in db.execute(
        "SELECT src, COUNT(*), MIN(ts), MAX(ts), SUM(hr IS NOT NULL AND ox IS NOT NULL) FROM readings GROUP BY src"
    ):
        out.append(f"{src}: {n} readings, {day(lo)} .. {day(hi)} UTC, {worn or 0} with heart rate and oxygen")
    if not out:
        return ["No readings stored."]
    out.append("History readings per month:")
    for month, n in db.execute(
        "SELECT strftime('%Y-%m', ts, 'unixepoch'), COUNT(*) FROM readings WHERE src='history' GROUP BY 1 ORDER BY 1"
    ):
        out.append(f"  {month}: {n}")
    for col in ("bp", "sleep", "charging"):
        for src, rows in ((s, db.execute(f"SELECT {col}, COUNT(*) FROM readings WHERE src=? GROUP BY 1 ORDER BY 1", (s,)).fetchall())
                          for s in ("history", "live")):
            if rows:
                out.append(f"{col} values in {src} rows (value: how many): {dict(rows)}")
    meta = dict(db.execute("SELECT k, v FROM meta"))
    out.append(f"Import finished: {meta.get('backfill_done') == '1'}; resume point: {meta.get('backfill_end', 'none')}")
    return out


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    print("\n".join(summarize(sys.argv[1])))
