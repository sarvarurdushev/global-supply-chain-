"""Rounding exactly as the app's JavaScript does, so Python and app numbers agree
to the last digit.

Python's round() rounds a tie to the EVEN neighbour (round(2.5) == 2);
JavaScript's Math.round() rounds it UP (Math.round(2.5) == 3). And JavaScript's
x.toFixed(n) rounds the exact binary value of x half up. The two functions below
copy that behaviour.
"""

from decimal import ROUND_HALF_DOWN, ROUND_HALF_UP, Decimal


def js_round(x):
    """JavaScript Math.round: the nearest integer, ties rounded up (towards +infinity)."""
    import math

    return math.floor(x + 0.5)


def js_fixed(x, digits):
    """JavaScript Number(x.toFixed(digits)): round to `digits` decimals, ties towards +infinity."""
    if x is None:
        return None
    quantum = Decimal(1).scaleb(-digits)
    if x >= 0:
        return float(Decimal(x).quantize(quantum, rounding=ROUND_HALF_UP))
    return -float(Decimal(-x).quantize(quantum, rounding=ROUND_HALF_DOWN))


def population_text(value):
    """How the app writes a population (terminology.js roundPopulation): about three
    significant figures, because the fourth digit of a modelled population is noise.
    13,835,518 -> "13.84 million"; 235,116 -> "235,000"; 4,321 -> "4,300"."""
    if abs(value) >= 1e6:
        return f"{js_fixed(value / 1e6, 2):.2f} million"
    if abs(value) >= 1e4:
        return f"{js_round(value / 1000) * 1000:,}"
    if abs(value) >= 1e3:
        return f"{js_round(value / 100) * 100:,}"
    return str(js_round(value))


def rate_percent(numerator, denominator):
    """A percentage with enough decimals that a small rate does not round to zero
    (the damage pipeline's rate()): 1 decimal above 1 %, 2 above 0.1 %, else 3."""
    if not denominator:
        return None
    value = numerator / denominator * 100
    if value == 0:
        return 0
    return js_fixed(value, 1 if value >= 1 else 2 if value >= 0.1 else 3)
