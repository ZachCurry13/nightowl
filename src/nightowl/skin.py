"""Skin temperature unit check: compare the sock's raw number with a real thermometer to learn its unit."""
UNITS = {"celsius": lambda v: v * 9 / 5 + 32, "celsius_tenths": lambda v: v / 10 * 9 / 5 + 32,
         "fahrenheit": lambda v: v, "fahrenheit_tenths": lambda v: v / 10}
TOLERANCE_F = 3.0


def to_f(raw, unit: str):
    return None if raw is None else round(UNITS.get(unit, UNITS["celsius"])(raw), 1)


def matches(raw: float, thermometer_f: float) -> list[str]:
    """Units that would turn the raw number into the thermometer's reading (within a few degrees)."""
    return [u for u, f in UNITS.items() if abs(f(raw) - thermometer_f) <= TOLERANCE_F]
