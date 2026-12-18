"""Feeding counts as awake: readings during a feeding show as awake, whatever the sock said. A feeding runs from its mark until "done feeding",
the next asleep or woke mark, or CAP minutes, whichever comes first."""
CAP = 40 * 60
ENDS = ("fed", "asleep", "woke")


def spans(db, start: int, end: int) -> list[tuple[int, int]]:
    ms = db.rows("SELECT ts, kind FROM marks WHERE kind IN ('feeding','fed','asleep','woke') AND ts BETWEEN ? AND ? ORDER BY ts", (start - CAP, end))
    out = []
    for i, m in enumerate(ms):
        if m["kind"] == "feeding":
            stop = next((n["ts"] for n in ms[i + 1:] if n["kind"] in ENDS), m["ts"] + CAP)
            out.append((m["ts"], min(stop, m["ts"] + CAP)))
    return out


def apply(db, rows: list[dict]) -> list[dict]:
    """The same readings with sleep set to awake (1) inside feedings; rows are copied, never changed."""
    if not rows:
        return rows
    sp = spans(db, rows[0]["ts"], rows[-1]["ts"])
    return [{**r, "sleep": 1} if any(a <= r["ts"] <= b for a, b in sp) else r for r in rows] if sp else rows
