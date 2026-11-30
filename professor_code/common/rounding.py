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
