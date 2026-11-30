"""
LAYER 1 · EARTHQUAKE — what happened, how big, and was it over?

QUESTION
    Describe the 25 April 2015 Gorkha earthquake and the sequence that followed:
    how large and deep the events were, how fast the activity died down, whether
    the catalogue can be trusted at small magnitudes, and where the shocks were.

DATA
    USGS earthquake catalogue: 316 events of magnitude 2.5 or more within 300 km
    of the epicentre, 25 April 2015 - 25 April 2016
    (data/processed/nepal-2015-seismic.json, USGS public domain).

METHOD
    1. Split the catalogue into the main shock and its aftershocks.
    2. Count events per magnitude band (M2.5-4, M4-5, M5-6, M6-7, M7+) and per
       depth band; events without a depth are counted apart, never as 0 km.
    3. Count events per hour (first 3 days) and per day (afterwards).
    4. Completeness: the smallest magnitude the catalogue records reliably.
       "Maximum curvature" takes the most common 0.1-magnitude bin; a sudden jump
       in the counts (41 events at M4.0 against 2 at M3.9) reveals a REPORTING
       threshold.
    5. Gutenberg-Richter law: log10 N(>=M) = a - b*M, fitted by least squares on
       the cumulative counts above the completeness magnitude; b is re-fitted at
       several cut-offs to show how much it depends on that choice.
    6. Omori law: the aftershock rate decays as n(t) = K / (t + c)^p. Fitted on daily
       counts in log-log space - over the whole year, and split at the M7.3 of
       12 May, which restarted the sequence.
    7. Where: bounding box, extent in km, distances from the epicentre.

OUTPUT
    outputs/layer1_earthquake/earthquake_analysis.json (+ magnitude_bands.csv, daily_counts.csv)
    figures/layer1_earthquake/*.png
"""

import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # lets us import `common`

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from common.files import load_processed, save_csv, save_figure, save_json, section, show
from common.rounding import js_fixed, js_round

LAYER = "layer1_earthquake"
MAGNITUDE_BANDS = [("M2.5-4", 2.5, 4), ("M4-5", 4, 5), ("M5-6", 5, 6), ("M6-7", 6, 7), ("M7+", 7, math.inf)]
DEPTH_BANDS = [("0-10 km", 0, 10), ("10-20 km", 10, 20), ("20-35 km", 20, 35), ("35-70 km", 35, 70), ("70 km+", 70, math.inf)]


def median(values):
    """Median rounded to 3 decimals (the app's rule)."""
    s = sorted(values)
    if not s:
        return None
    mid = len(s) // 2
    value = (s[mid - 1] + s[mid]) / 2 if len(s) % 2 == 0 else s[mid]
    return js_fixed(value, 3)


def least_squares(x, y):
    """Ordinary least-squares line y = intercept + slope * x, and R-squared."""
    x, y = np.asarray(x, float), np.asarray(y, float)
    mx, my = x.mean(), y.mean()
    sxx = ((x - mx) ** 2).sum()
    slope = 0.0 if sxx == 0 else ((x - mx) * (y - my)).sum() / sxx
    intercept = my - slope * mx
    ss_res = ((y - (intercept + slope * x)) ** 2).sum()
    ss_tot = ((y - my) ** 2).sum()
    return slope, intercept, 1.0 if ss_tot == 0 else 1 - ss_res / ss_tot


def split_sequence(events, main_id):
    """Step 1 — the main shock, the aftershocks (after it) and any foreshocks (before it)."""
    main = next(e for e in events if e["id"] == main_id)
    after = [e for e in events if e["id"] != main_id and e["timeMs"] > main["timeMs"]]
    before = [e for e in events if e["timeMs"] < main["timeMs"]]
    return main, after, before


def magnitude_distribution(events):
    """Step 2 — events per magnitude band, with min, max, median and mean."""
    mags = sorted(e["magnitude"] for e in events)
    bands = [{"label": label, "min": lo, "max": hi, "count": sum(lo <= m < hi for m in mags)} for label, lo, hi in MAGNITUDE_BANDS]
    return {"bands": bands, "total": len(events), "min": mags[0], "max": mags[-1], "median": median(mags),
            "mean": js_fixed(sum(mags) / len(mags), 3)}


def depth_distribution(events):
    """Step 2 — events per depth band; events without a depth are counted separately."""
    depths = sorted(e["depthKm"] for e in events if e.get("depthKm") is not None)
    bands = [{"label": label, "min": lo, "max": hi, "count": sum(lo <= d < hi for d in depths)} for label, lo, hi in DEPTH_BANDS]
    return {"bands": bands, "withDepth": len(depths), "missingDepth": len(events) - len(depths), "min": depths[0], "max": depths[-1],
            "median": median(depths), "mean": js_fixed(sum(depths) / len(depths), 2)}


def temporal_series(events, main_ms):
    """Step 3 — events per hour for 72 hours, per day afterwards, with running totals."""
    hourly, daily, before = {}, {}, 0
    for e in events:
        hours = (e["timeMs"] - main_ms) / 3_600_000
        if hours < 0:
            before += 1
            continue
        if hours < 72:
            hourly[math.floor(hours)] = hourly.get(math.floor(hours), 0) + 1
        day = math.floor(hours / 24)
        daily[day] = daily.get(day, 0) + 1

    def series(counts, key):
        out, running = [], 0
        for k in sorted(counts):
            running += counts[k]
            out.append({key: k, "count": counts[k], "cumulative": running})
        return out

    return {"beforeMainShock": before, "firstThreeDaysHourly": series(hourly, "hour"), "daily": series(daily, "day"),
            "firstDayCount": sum(c for h, c in hourly.items() if h < 24), "firstWeekCount": sum(c for d, c in daily.items() if d < 7)}


def magnitude_bins(events, decimals):
    """Counts per 0.1-magnitude bin (magnitudes rounded to the nearest 0.1, as the app does)."""
    counts = {}
    for e in events:
        b = js_fixed(js_round(e["magnitude"] / 0.1) * 0.1, decimals)
        counts[b] = counts.get(b, 0) + 1
    return counts


def completeness_magnitude(events):
    """Step 4 — maximum curvature: the most populated 0.1 bin (the smaller one on a tie)."""
    counts = magnitude_bins(events, 2)
    mc, n = min(counts.items(), key=lambda kv: (-kv[1], kv[0]))
    return {"mc": mc, "method": "maximum curvature (mode of the non-cumulative magnitude distribution)", "binWidth": 0.1, "eventsInModalBin": n}


def reporting_threshold(events, drop_factor=5):
    """Step 4 — the first bin whose count is at least 5x the bin below it (and at least 10)."""
    bins = sorted(magnitude_bins(events, 1).items())
    for (below_bin, below), (b, count) in zip(bins, bins[1:]):
        if count >= below * drop_factor and count >= 10:
            return {"magnitude": b, "countAtThreshold": count, "countBelow": below, "ratio": js_fixed(count / max(below, 1), 1)}
    return None


def gutenberg_richter(events, mc):
    """Step 5 — least squares on log10 N(>=M) against M, for M from mc upwards in 0.1 steps."""
    above = [e["magnitude"] for e in events if e["magnitude"] >= mc]
    if len(above) < 10:
        return None
    points, m = [], mc
    while m <= max(above):
        n = sum(x >= m for x in above)
        if n > 0:
            points.append({"magnitude": m, "cumulative": n, "log10": math.log10(n)})
        m = js_fixed(m + 0.1, 2)
    if len(points) < 5:
        return None
    slope, intercept, r2 = least_squares([p["magnitude"] for p in points], [p["log10"] for p in points])
    return {"bValue": js_fixed(-slope, 3), "aValue": js_fixed(intercept, 3), "rSquared": js_fixed(r2, 4), "completenessMagnitude": mc,
            "eventsUsed": len(above), "pointsFitted": len(points), "points": points}


def b_value_sensitivity(events, cuts=(4.0, 4.2, 4.4, 4.5, 4.6, 4.8)):
    """Step 5 — b re-fitted at several completeness cut-offs; the spread is the honest uncertainty."""
    fits = []
    for mc in cuts:
        fit = gutenberg_richter(events, mc)
        if fit:
            fits.append({"completenessMagnitude": mc, "bValue": fit["bValue"], "rSquared": fit["rSquared"], "eventsUsed": fit["eventsUsed"]})
    values = [f["bValue"] for f in fits]
    return {"fits": fits, "range": [min(values), max(values)], "spread": js_fixed(max(values) - min(values), 3)}


def omori_decay(events, main_ms, c=0.1, min_days=5):
    """Step 6 — n(t) = K / (t + c)^p fitted on log10(daily count) against log10(day + 0.5 + c)."""
    per_day = {}
    for e in events:
        days = (e["timeMs"] - main_ms) / 86_400_000
        if days > 0:
            per_day[math.floor(days)] = per_day.get(math.floor(days), 0) + 1
    days = sorted(per_day)
    if len(days) < min_days:
        return None
    x = [math.log10(d + 0.5 + c) for d in days]
    y = [math.log10(per_day[d]) for d in days]
    slope, intercept, r2 = least_squares(x, y)
    return {"pValue": js_fixed(-slope, 3), "kValue": js_fixed(10**intercept, 3), "cFixedAt": c, "rSquared": js_fixed(r2, 4),
            "daysFitted": len(days), "points": [{"day": d, "count": per_day[d]} for d in days]}


def omori_segmented(aftershocks, main_ms):
    """Step 6 — the whole year, and split at the largest aftershock (re-zeroed on it)."""
    second = max(aftershocks, key=lambda e: e["magnitude"])
    before = [e for e in aftershocks if e["timeMs"] < second["timeMs"]]
    after = [e for e in aftershocks if e["timeMs"] > second["timeMs"]]
    return {
        "whole": omori_decay(aftershocks, main_ms),
        "secondary": {"id": second["id"], "magnitude": second["magnitude"], "time": second["time"],
                      "daysFromMainShock": js_fixed((second["timeMs"] - main_ms) / 86_400_000, 2)},
        "beforeSecondary": omori_decay(before, main_ms, min_days=4),
        "afterSecondary": omori_decay(after, second["timeMs"], min_days=4),
    }


def spatial_distribution(events, main_id):
    """Step 7 — bounding box, extent in km, and distances of the aftershocks from the epicentre."""
    d = sorted(e["distanceFromEpicentreKm"] for e in events if e["id"] != main_id and e.get("distanceFromEpicentreKm") is not None)
    lons, lats = [e["longitude"] for e in events], [e["latitude"] for e in events]
    west, east, south, north = min(lons), max(lons), min(lats), max(lats)
    return {"bbox": [west, south, east, north],
            "extentEastWestKm": js_fixed((east - west) * 111.32 * math.cos(28 * math.pi / 180), 1),
            "extentNorthSouthKm": js_fixed((north - south) * 110.57, 1), "aftershockCount": len(d),
            "distanceFromEpicentreKm": {"min": d[0], "median": median(d), "max": d[-1], "within50km": sum(x <= 50 for x in d),
                                        "within100km": sum(x <= 100 for x in d), "within200km": sum(x <= 200 for x in d)}}


def largest_events(events, limit=10):
    keys = ["id", "magnitude", "time", "hoursFromMainShock", "depthKm", "distanceFromEpicentreKm", "place", "longitude", "latitude"]
    return [{k: e.get(k) for k in keys} for e in sorted(events, key=lambda e: -e["magnitude"])[:limit]]


def draw_figures(events, main, aftershocks, gr, omori):
    figs = {}
    fig, ax = plt.subplots(figsize=(9, 4.5))
    bins = magnitude_bins(aftershocks, 1)
    ax.bar(list(bins), list(bins.values()), width=0.08, color="#2a9d8f")
    ax.axvline(4.0, color="#e76f51", linestyle="--")
    ax.text(4.02, max(bins.values()) * 0.95, "M4.0: reporting threshold", color="#e76f51")
    ax.set_xlabel("magnitude (0.1 bins)")
    ax.set_ylabel("aftershocks")
    ax.set_title("Aftershock magnitudes: a cliff at M4.0, not a taper")
    figs["magnitude_histogram"] = fig

    fig, (a1, a2) = plt.subplots(1, 2, figsize=(12, 4.5))
    pts = gr["points"]
    a1.scatter([p["magnitude"] for p in pts], [p["log10"] for p in pts], s=14, label="observed log10 N(>=M)")
    m = np.array([pts[0]["magnitude"], pts[-1]["magnitude"]])
    a1.plot(m, gr["aValue"] - gr["bValue"] * m, color="#e76f51", label=f"fit: b = {gr['bValue']} (MODEL FIT)")
    a1.set_xlabel("magnitude M")
    a1.set_ylabel("log10 N(>=M)")
    a1.set_title("Gutenberg-Richter")
    a1.legend()
    for name, fit, colour in [("before 12 May", omori["beforeSecondary"], "#264653"), ("after 12 May (re-zeroed)", omori["afterSecondary"], "#e9c46a")]:
        d = np.array([p["day"] for p in fit["points"]])
        a2.scatter(d + 0.5, [p["count"] for p in fit["points"]], s=14, color=colour, label=f"{name}: p = {fit['pValue']}, R² = {fit['rSquared']}")
        t = np.linspace(0.5, d.max() + 0.5, 50)
        a2.plot(t, fit["kValue"] / (t + 0.1) ** fit["pValue"], color=colour)
    a2.set_xscale("log")
    a2.set_yscale("log")
    a2.set_xlabel("days since the shock")
    a2.set_ylabel("aftershocks per day")
    a2.set_title("Omori decay, split at the M7.3")
    a2.legend(fontsize=8)
    figs["gutenberg_richter_and_omori"] = fig

    fig, ax = plt.subplots(figsize=(8, 5.5))
    ax.scatter([e["longitude"] for e in aftershocks], [e["latitude"] for e in aftershocks], s=[(e["magnitude"] - 2) ** 3 * 3 for e in aftershocks],
               c=[e["hoursFromMainShock"] / 24 for e in aftershocks], cmap="viridis_r", alpha=0.7)
    ax.plot(main["longitude"], main["latitude"], marker="*", color="red", markersize=18, linestyle="none", label="M7.8 main shock")
    ax.set_aspect("equal")
    ax.set_title("Where the sequence happened (colour = days after the main shock)")
    ax.legend()
    figs["event_map"] = fig
    return figs


def main():
    section("STEP 1: Load the USGS catalogue and split the sequence")
    data = load_processed("nepal-2015-seismic")
    events = data["events"]
    main_shock, aftershocks, foreshocks = split_sequence(events, data["mainShockId"])
    show("events", len(events))
    show("main shock", f"M{main_shock['magnitude']} {main_shock['time']} depth {main_shock['depthKm']} km")
    show("aftershocks / foreshocks", f"{len(aftershocks)} / {len(foreshocks)}")

    section("STEP 2: Magnitude and depth distributions")
    magnitude = magnitude_distribution(events)
    for b in magnitude["bands"]:
        show(b["label"], b["count"])
    depth = depth_distribution(events)
    show("median depth (km)", depth["median"])

    section("STEP 3: Events over time")
    temporal = temporal_series(events, main_shock["timeMs"])
    show("first day / first week", f"{temporal['firstDayCount']} / {temporal['firstWeekCount']}")

    section("STEP 4: Completeness and the reporting threshold")
    completeness = completeness_magnitude(aftershocks)
    threshold = reporting_threshold(aftershocks)
    show("completeness magnitude (max curvature)", completeness["mc"])
    show("reporting threshold", f"M{threshold['magnitude']}: {threshold['countAtThreshold']} events vs {threshold['countBelow']} below (x{threshold['ratio']})")

    section("STEP 5: Gutenberg-Richter b-value")
    gr = gutenberg_richter(aftershocks, completeness["mc"])
    sensitivity = b_value_sensitivity(aftershocks)
    show("b / a / R²", f"{gr['bValue']} / {gr['aValue']} / {gr['rSquared']}")
    show("b across completeness cut-offs", f"{sensitivity['range'][0]} to {sensitivity['range'][1]}")

    section("STEP 6: Omori decay")
    omori = omori_segmented(aftershocks, main_shock["timeMs"])
    for k in ["whole", "beforeSecondary", "afterSecondary"]:
        show(f"p ({k})", f"{omori[k]['pValue']}  R² {omori[k]['rSquared']}  ({omori[k]['daysFitted']} days)")
    show("the M7.3, days after the main shock", omori["secondary"]["daysFromMainShock"])

    section("STEP 7: Where")
    spatial = spatial_distribution(events, main_shock["id"])
    show("extent east-west / north-south (km)", f"{spatial['extentEastWestKm']} / {spatial['extentNorthSouthKm']}")

    results = {
        "mainShock": {k: main_shock.get(k) for k in ["id", "magnitude", "magType", "time", "longitude", "latitude", "depthKm", "place", "mmi", "alert"]},
        "counts": {"total": len(events), "foreshocksInWindow": len(foreshocks), "aftershocks": len(aftershocks)},
        "magnitude": magnitude,
        "aftershockMagnitude": magnitude_distribution(aftershocks),
        "depth": depth,
        "temporal": temporal,
        "completeness": completeness,
        "reportingThreshold": threshold,
        "gutenbergRichter": gr,
        "bValueSensitivity": sensitivity,
        "omori": omori,
        "spatial": spatial,
        "largestEvents": largest_events(events),
    }
    save_json(LAYER, "earthquake_analysis", results)
    save_csv(LAYER, "magnitude_bands", pd.DataFrame(magnitude["bands"]))
    save_csv(LAYER, "daily_counts", pd.DataFrame(temporal["daily"]))
    for name, fig in draw_figures(events, main_shock, aftershocks, gr, omori).items():
        save_figure(LAYER, name, fig)
    return results


if __name__ == "__main__":
    main()
