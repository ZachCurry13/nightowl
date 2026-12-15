"""Tags and a note for a night, so a bad night comes with its reason (teething, sick, travel)."""
import datetime as dt

TAGS = ("teething", "sick", "vaccine", "travel", "growth spurt", "new routine", "hot room", "late nap", "left foot", "right foot")


def clean(date, tags, note) -> tuple[str, str, str]:
    night = dt.date.fromisoformat(str(date)).isoformat()
    if not isinstance(tags, list):
        raise ValueError("tags must be a list")
    keep = [t for t in dict.fromkeys(str(t).strip().lower()[:30] for t in tags) if t][:8]
    return night, ",".join(keep), str(note or "").strip()[:500]


def save(db, date, tags, note) -> dict:
    night, tag_text, text = clean(date, tags, note)
    if tag_text or text:
        db.run("INSERT OR REPLACE INTO night_notes (night, tags, note) VALUES (?, ?, ?)", (night, tag_text, text))
    else:
        db.run("DELETE FROM night_notes WHERE night = ?", (night,))
    return get(db, night, night)


def get(db, start: str, end: str) -> dict:
    rows = db.rows("SELECT night, tags, note FROM night_notes WHERE night BETWEEN ? AND ? ORDER BY night", (start, end))
    return {r["night"]: {"tags": [t for t in r["tags"].split(",") if t], "note": r["note"]} for r in rows}
