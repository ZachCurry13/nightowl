"""How movement is told from two pictures: how much of the (optionally cropped) picture changed, and by how much.
Every number here is a first guess that nothing has been tested against; the Movement test in Settings, Camera exists to tune them."""

# sensitivity level -> (average change 0-255, share of the picture that changed in %). Movement counts when either is reached.
LEVELS = {1: (10.0, 12.0), 2: (8.0, 8.0), 3: (6.0, 5.0), 4: (4.0, 3.0), 5: (3.0, 2.0)}
DEFAULT_LEVEL = 3
GAPS = (5, 15, 30, 60, 120)   # seconds: at most one movement note this often (sound notes stay at 60)
PIXEL_STEP = 15      # a pixel counts as changed when it moved by more than this (0-255)
W, H = 64, 36        # the tiny picture is this many gray pixels


def level(value) -> int:
    try:
        n = int(value)
    except (TypeError, ValueError):
        return DEFAULT_LEVEL
    return n if n in LEVELS else DEFAULT_LEVEL


def parse_area(text) -> tuple[float, float, float] | None:
    """'zoom,x,y' (as the page's saved zoom: 1 to 4, and which part is centered 0 to 1) or None for the whole picture."""
    try:
        z, x, y = (float(p) for p in str(text or "").split(","))
    except ValueError:
        return None
    return (round(z, 3), round(x, 3), round(y, 3)) if 1.05 <= z <= 4 and 0 <= x <= 1 and 0 <= y <= 1 else None


def clean_area(text) -> str:
    a = parse_area(text)
    return "" if a is None else "{},{},{}".format(*a)


def crop(area) -> str:
    """The ffmpeg filter that keeps only the zoomed-in part, matching what the page shows when zoomed (empty for the whole picture)."""
    a = parse_area(area)
    if not a:
        return ""
    z, x, y = a
    return f"crop=iw/{z}:ih/{z}:(iw-iw/{z})*{x}:(ih-ih/{z})*{y},"


def measure(a: bytes, b: bytes) -> tuple[float, float]:
    """(average change 0-255, percent of pixels that changed by more than PIXEL_STEP) between two tiny pictures."""
    diffs = [abs(x - y) for x, y in zip(a, b)]
    return sum(diffs) / len(diffs), 100 * sum(d > PIXEL_STEP for d in diffs) / len(diffs)


def ratio(mean: float, share: float, lvl) -> float:
    """1.0 or more means movement at this sensitivity: the larger of the two measures against its limit."""
    m, s = LEVELS[level(lvl)]
    return max(mean / m, share / s)


def gap(value) -> int:
    try:
        n = int(value)
    except (TypeError, ValueError):
        return 60
    return n if n in GAPS else 60
