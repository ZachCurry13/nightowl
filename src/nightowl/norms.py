"""Typical ranges by age, and a plain comparison of one night against them.

This is a rough guide, not a medical test. The sock's numbers are not clinical readings.
The table is short and hand-entered, so it goes stale: TABLE_DATE says when it was last looked up.
"""
import datetime as dt

TABLE_DATE = "2026-12-14"
# Sleeping heart rate (beats per minute), from the CHEMM / PALS pediatric vital-signs table. Looked up once from a
# secondary page; not checked against the AHA manual. Upper age limit in months, low, high.
HR_ASLEEP = ((3, 80, 160), (24, 75, 160), (120, 60, 90))
HR_SOURCE = "CHEMM pediatric vital signs (PALS-style table, sleeping rates)"
# Average oxygen while asleep: a general guide only. No per-age table was found; one study of healthy newborns
# in sleep reported a mean of about 98 percent (Daftary 2019, J Clin Sleep Med).
OX_ASLEEP = (95, 100)
OX_SOURCE = "general guide (no per-age table found)"
MIN_ASLEEP_MIN = 60


def age_months(birth: dt.date, today: dt.date) -> float:
    return round((today - birth).days / 30.4375, 1)


def parse_birthdate(text: str, today: dt.date) -> dt.date:
    try:
        d = dt.date.fromisoformat(str(text))
    except ValueError:
        raise ValueError("Birthdate must look like 2026-03-14") from None
    if d > today or (today - d).days > 365 * 10:
        raise ValueError("Birthdate must be in the past, within the last 10 years")
    return d


def _status(value, low, high):
    return "below" if value < low else "above" if value > high else "inside"


def compare(summary: dict, months: float) -> dict:
    """summary: asleep_min, avg_hr_asleep, avg_ox_asleep (from the night's asleep readings)."""
    if (summary.get("asleep_min") or 0) < MIN_ASLEEP_MIN:
        return {"enough": False, "age_months": months, "table_date": TABLE_DATE}
    low, high = next(((lo, hi) for top, lo, hi in HR_ASLEEP if months < top), HR_ASLEEP[-1][1:])
    items = []
    if summary.get("avg_hr_asleep") is not None:
        items.append({"metric": "Heart rate asleep", "unit": "bpm", "value": summary["avg_hr_asleep"], "low": low, "high": high,
                      "status": _status(summary["avg_hr_asleep"], low, high), "source": HR_SOURCE})
    if summary.get("avg_ox_asleep") is not None:
        items.append({"metric": "Oxygen asleep", "unit": "%", "value": summary["avg_ox_asleep"], "low": OX_ASLEEP[0], "high": OX_ASLEEP[1],
                      "status": _status(summary["avg_ox_asleep"], *OX_ASLEEP), "source": OX_SOURCE})
    return {"enough": True, "age_months": months, "table_date": TABLE_DATE, "items": items,
            "note": "A rough guide from published ranges. Not medical advice; talk to his doctor about any worry."}
