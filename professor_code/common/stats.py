"""Statistics used across the layers, written out in full so every step can be read.

These are line-for-line copies of the app's src/nepal/analysis/stats.js, so the
Python and the app give the same p-values, correlations and Gini coefficients to
the last digit. scipy gives the same answers (chi2_contingency without the
continuity correction, spearmanr); it is not used here only because a library
call hides the arithmetic a reader is meant to check.

    chi_square_test(table)   Pearson's chi-square test of independence + Cramer's V
    spearman(a, b)           rank correlation, ties given their average rank
    gini(values)             0 = spread evenly, 1 = all in one unit
    concentration_curve(v)   how few units hold 25 / 50 / 80 / 90 % of the total
"""

import math


def ordered_sum(values):
    """Add the values one after another, as JavaScript's reduce does.

    (Python 3.12's built-in sum() of floats uses compensated summation, which can
    differ from JavaScript in the last binary digit - enough to flip a rounding.)
    """
    total = 0
    for v in values:
        total += v
    return total

# Lanczos coefficients (g = 7) for the log-gamma function.
LANCZOS = [676.5203681218851, -1259.1392167224028, 771.32342877765313, -176.61502916214059,
           12.507343278686905, -0.13857109526572012, 9.9843695780195716e-6, 1.5056327351493116e-7]


def log_gamma(x):
    """ln Gamma(x) by the Lanczos approximation."""
    if x < 0.5:
        return math.log(math.pi / math.sin(math.pi * x)) - log_gamma(1 - x)
    z = x - 1
    a = 0.99999999999980993
    for i, c in enumerate(LANCZOS):
        a += c / (z + i + 1)
    t = z + len(LANCZOS) - 0.5
    return 0.5 * math.log(2 * math.pi) + (z + 0.5) * math.log(t) - t + math.log(a)


def _lower_gamma_series(a, x):
    total = term = 1 / a
    for n in range(1, 1000):
        term *= x / (a + n)
        total += term
        if abs(term) < abs(total) * 1e-15:
            break
    return total * math.exp(-x + a * math.log(x) - log_gamma(a))


def _upper_gamma_continued_fraction(a, x):
    tiny = 1e-300
    b = x + 1 - a
    c = 1 / tiny
    d = 1 / b
    h = d
    for i in range(1, 1000):
        an = -i * (i - a)
        b += 2
        d = an * d + b
        if abs(d) < tiny:
            d = tiny
        c = b + an / c
        if abs(c) < tiny:
            c = tiny
        d = 1 / d
        delta = d * c
        h *= delta
        if abs(delta - 1) < 1e-15:
            break
    return math.exp(-x + a * math.log(x) - log_gamma(a)) * h


def upper_incomplete_gamma(a, x):
    """Regularised upper incomplete gamma Q(a, x)."""
    if x == 0:
        return 1
    return 1 - _lower_gamma_series(a, x) if x < a + 1 else _upper_gamma_continued_fraction(a, x)


def chi_square_upper_tail(value, df):
    """P(chi-square with df degrees of freedom >= value): the p-value."""
    if not df > 0 or not math.isfinite(value) or value < 0:
        return None
    return upper_incomplete_gamma(df / 2, value / 2)


def chi_square_test(table):
    """Pearson's chi-square test of independence on a table of counts (rows x columns).

    expected[i][j] = row total x column total / grand total
    statistic      = sum of (observed - expected)^2 / expected
    Cramer's V     = sqrt(statistic / (n x (min(rows, cols) - 1)))   (0 = no association, 1 = total)
    Cochran's rule: the p-value is trustworthy only if no expected count is below 1
    and at most a fifth are below 5.
    """
    rows = len(table)
    cols = len(table[0]) if rows else 0
    if rows < 2 or cols < 2:
        return {"usable": False, "reason": "A test of independence needs at least a 2x2 table."}
    row_sums = [sum(r) for r in table]
    col_sums = [sum(r[j] for r in table) for j in range(cols)]
    total = sum(row_sums)
    if total == 0:
        return {"usable": False, "reason": "The table is empty."}
    statistic = 0.0
    min_expected = math.inf
    below_five = 0
    expected = []
    for i in range(rows):
        expected_row = []
        for j in range(cols):
            e = row_sums[i] * col_sums[j] / total
            expected_row.append(e)
            min_expected = min(min_expected, e)
            if e < 5:
                below_five += 1
            if e > 0:
                statistic += (table[i][j] - e) ** 2 / e
        expected.append(expected_row)
    df = (rows - 1) * (cols - 1)
    share_below_five = below_five / (rows * cols)
    cochran = min_expected >= 1 and share_below_five <= 0.2
    return {
        "usable": True,
        "statistic": statistic,
        "df": df,
        "p": chi_square_upper_tail(statistic, df),
        "cramersV": math.sqrt(statistic / (total * min(rows - 1, cols - 1))),
        "total": total,
        "expected": expected,
        "minExpected": min_expected,
        "cellsBelowFive": below_five,
        "shareBelowFive": share_below_five,
        "cochranSatisfied": cochran,
    }


def rank_with_ties(values):
    """Ranks 1..n; tied values share the average of the ranks they occupy."""
    order = sorted(range(len(values)), key=lambda k: values[k])  # stable, like JavaScript's sort
    ranks = [0.0] * len(values)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        shared = (i + j) / 2 + 1
        for k in range(i, j + 1):
            ranks[order[k]] = shared
        i = j + 1
    return ranks


def pearson(a, b):
    """Pearson correlation; None if either side has no variation."""
    n = len(a)
    if n != len(b) or n < 2:
        return None
    mean_a = ordered_sum(a) / n
    mean_b = ordered_sum(b) / n
    num = sa = sb = 0.0
    for x, y in zip(a, b):
        da, db = x - mean_a, y - mean_b
        num += da * db
        sa += da * da
        sb += db * db
    if sa == 0 or sb == 0:
        return None
    return num / math.sqrt(sa * sb)


def spearman(a, b):
    """Spearman rank correlation = Pearson correlation of the ranks."""
    return pearson(rank_with_ties(list(a)), rank_with_ties(list(b)))


def gini(values):
    """Gini coefficient of non-negative values: 0 = perfectly even, close to 1 = all in one unit."""
    s = sorted(v for v in values if math.isfinite(v) and v >= 0)
    n = len(s)
    if n == 0:
        return None
    total = ordered_sum(s)
    if total == 0:
        return None
    weighted = ordered_sum((i + 1) * v for i, v in enumerate(s))
    return 2 * weighted / (n * total) - (n + 1) / n


def concentration_curve(values, shares=(0.25, 0.5, 0.8, 0.9)):
    """How many of the largest units it takes to hold each share of the total."""
    s = sorted((v for v in values if math.isfinite(v) and v >= 0), reverse=True)
    total = ordered_sum(s)
    if total == 0:
        return {"units": 0, "total": 0, "points": []}
    points = []
    for share in shares:
        running = 0
        units = 0
        for v in s:
            running += v
            units += 1
            if running >= share * total:
                break
        points.append({"share": share, "units": units, "unitShare": units / len(s), "cumulative": running})
    return {"units": len(s), "total": total, "points": points, "topUnitShare": s[0] / total}
