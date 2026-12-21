"""How often each sock field changes between readings (from stored readings): shows which fields follow the body, which flip with state, which never move."""
import json
import statistics


def activity(db, now: float, hours: int = 12) -> dict:
    rows = db.between(int(now - hours * 3600), int(now) + 1)
    gaps = [b["ts"] - a["ts"] for a, b in zip(rows, rows[1:])]
    seen: dict[str, dict] = {}
    prev: dict = {}
    for r in rows:
        try:
            vit = json.loads(r.get("raw") or "{}")
        except ValueError:
            continue
        if not isinstance(vit, dict):
            continue
        for k, v in vit.items():
            f = seen.setdefault(k, {"n": 0, "changes": [], "values": []})
            f["n"] += 1
            v = json.dumps(v)[:24]
            if len(f["values"]) < 6 and v not in f["values"]:
                f["values"].append(v)
            if k in prev and prev[k] != v:
                f["changes"].append(r["ts"])
            prev[k] = v
    fields = {}
    for k, f in sorted(seen.items()):
        holds = [b - a for a, b in zip(f["changes"], f["changes"][1:])]
        fields[k] = {"changed_share": round(len(f["changes"]) / max(f["n"] - 1, 1), 2), "sample_values": f["values"],
                     "median_hold_s": round(statistics.median(holds)) if holds else None}
    return {"hours": hours, "readings": len(rows), "median_gap_s": round(statistics.median(gaps)) if gaps else None,
            "longest_gap_s": max(gaps) if gaps else None, "fields": fields}
