"""
LAYER 4 · SHAKING vs DAMAGE — the app's version of the question (scene 18)
(a Python copy of the damage-by-intensity part of pipelines/analyse/damage.mjs)

QUESTION
    Inside each MMI contour band, what is the MIX of UNOSAT damage classes? Does the
    share of "Destroyed" sites rise with the modelled shaking?

HOW THIS DIFFERS FROM h1_cell_level.py (Aziz)
    Aziz looks up the shaking of each site on the 2017 ShakeMap GRID (0.5-MMI bands,
    then 71 grid cells). This script uses the 2020 ShakeMap CONTOURS the app uses, so
    a site gets the strongest contour line it lies inside (MMI 7, 7.5 or 8). Both
    test the same idea; agreeing answers from two different shaking products are
    stronger evidence than either alone.

WHY ONLY THE MIX, NOT THE COUNTS
    Satellites were pointed where damage was expected, so the NUMBER of sites in a
    band measures tasking as much as shaking. Only the composition within a band is
    read - and even that inherits whatever decided which sites were digitised.

METHOD
    1. Contingency table: bands (rows) x damage classes (columns).
    2. Chi-square test of independence + Cramer's V (common/stats.py).
    3. Spearman correlation between band MMI and the destroyed share.
    4. WITHIN-AREA test: two UNOSAT analysis areas straddle a contour, so the same
       place, imagery and analyst can be compared at two intensities. This is the
       only part of the data that separates shaking from place.

OUTPUT
    outputs/layer4_shaking_vs_damage/damage_by_intensity.json, damage_by_intensity.csv
    figures/layer4_shaking_vs_damage/damage_mix_by_contour.png
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # lets us import `common`

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from common.datasets import load_contour_rings
from common.files import load_processed, save_csv, save_figure, save_json, section, show
from common.rounding import js_fixed, rate_percent
from common.shakemap import intensity_at
from common.stats import chi_square_test, spearman

LAYER = "layer4_shaking_vs_damage"
UNOSAT_CLASSES = ["Possible Damage", "Moderate Damage", "Severe Damage", "Destroyed"]
MIN_SITES_PER_BAND = 30  # a band inside one analysis area must hold this many sites to be compared


def composition(counts):
    total = sum(counts.values())
    return {k: js_fixed(v / total * 100, 1) for k, v in counts.items()} if total else {}


def load_sites_with_intensity():
    features = load_processed("nepal-2015-unosat-damage-sites")["features"]
    sites = pd.DataFrame([{"lon": f["geometry"]["coordinates"][0], "lat": f["geometry"]["coordinates"][1],
                           "damageClass": f["properties"]["damageClass"],
                           "area": f["properties"]["settlement"] or "(unlabelled)"} for f in features])
    sites["mmi"] = intensity_at(load_contour_rings(), sites["lon"].to_numpy(), sites["lat"].to_numpy())
    return sites


def damage_by_intensity(sites):
    """The pooled table, the test, and the trend."""
    inside = sites[~sites["mmi"].isna()]
    outside = sites[sites["mmi"].isna()]
    bands = []
    for mmi in sorted(inside["mmi"].unique()):
        band = inside[inside["mmi"] == mmi]
        counts = {}
        for c in band["damageClass"]:  # first-seen order, like the app
            counts[c] = counts.get(c, 0) + 1
        bands.append({"mmi": float(mmi), "count": int(len(band)), "counts": counts})
    table = [[b["counts"].get(c, 0) for c in UNOSAT_CLASSES] for b in bands]
    destroyed_share = [b["counts"].get("Destroyed", 0) / b["count"] for b in bands]
    for b, share in zip(bands, destroyed_share):
        b["destroyedShare"] = js_fixed(share * 100, 1)
        b["composition"] = composition(b["counts"])
    outside_counts = {}
    for c in outside["damageClass"]:
        outside_counts[c] = outside_counts.get(c, 0) + 1
    return {
        "bands": bands, "outsideContours": int(len(outside)), "outsideCounts": outside_counts,
        "classes": UNOSAT_CLASSES, "contingencyTable": table,
        "independenceTest": chi_square_test(table) if len(bands) >= 2 else {"usable": False},
        "destroyedShareTrendSpearman": spearman([b["mmi"] for b in bands], destroyed_share) if len(bands) >= 3 else None,
    }


def within_analysis_area(sites):
    """Same place, same imagery, same analyst - two intensities. Does destroyed share rise?"""
    rows = []
    for area in dict.fromkeys(sites["area"]):  # areas in first-seen order
        group = sites[sites["area"] == area]
        bands = []
        for mmi in sorted(group["mmi"].dropna().unique()):
            b = group[group["mmi"] == mmi]
            bands.append({"mmi": float(mmi), "n": int(len(b)), "destroyed": int((b["damageClass"] == "Destroyed").sum())})
        usable = [b for b in bands if b["n"] >= MIN_SITES_PER_BAND]
        if len(usable) < 2:
            continue
        rows.append({
            "area": area, "totalPoints": int(len(group)),
            "bands": [{"mmi": b["mmi"], "observations": b["n"], "destroyed": b["destroyed"],
                       "destroyedSharePercent": rate_percent(b["destroyed"], b["n"])} for b in usable],
            "direction": ("INCREASES_WITH_INTENSITY" if usable[-1]["destroyed"] / usable[-1]["n"] > usable[0]["destroyed"] / usable[0]["n"]
                          else "DOES_NOT_INCREASE_WITH_INTENSITY"),
            "spearman": spearman([b["mmi"] for b in usable], [b["destroyed"] / b["n"] for b in usable]),
        })
    return rows


def draw_figure(result):
    fig, ax = plt.subplots(figsize=(8, 4.5))
    colours = ["#fcbba1", "#fb6a4a", "#cb181d", "#67000d"]
    labels = [f"MMI {b['mmi']:g}\n({b['count']:,} sites)" for b in result["bands"]]
    left = np.zeros(len(labels))
    for klass, colour in zip(UNOSAT_CLASSES, colours):
        shares = np.array([b["composition"].get(klass, 0) for b in result["bands"]])
        ax.barh(labels, shares, left=left, color=colour, label=klass, edgecolor="white", linewidth=1)
        left += shares
    ax.set_xlabel("share of the band's damage sites (%)")
    t = result["independenceTest"]
    ax.set_title(f"Damage mix by ShakeMap contour - chi-square {t['statistic']:.1f}, Cramer's V {t['cramersV']:.3f}")
    ax.legend(loc="lower center", bbox_to_anchor=(0.5, -0.32), ncol=4, fontsize=8)
    save_figure(LAYER, "damage_mix_by_contour", fig)


def main():
    section("STEP 1: the contingency table (bands x damage classes)")
    sites = load_sites_with_intensity()
    result = damage_by_intensity(sites)
    for b, row in zip(result["bands"], result["contingencyTable"]):
        show(f"MMI {b['mmi']:g} ({b['count']:,} sites)", f"{row}  destroyed {b['destroyedShare']}%")
    show("outside every contour", result["outsideContours"])

    section("STEP 2-3: chi-square test and trend")
    t = result["independenceTest"]
    show("chi-square", round(t["statistic"], 2))
    show("degrees of freedom", t["df"])
    show("p-value", f"{t['p']:.3g}")
    show("Cramer's V (effect size)", round(t["cramersV"], 4))
    show("Spearman MMI vs destroyed share", result["destroyedShareTrendSpearman"])

    section("STEP 4: within one analysis area (same place, two intensities)")
    within = within_analysis_area(sites)
    for r in within:
        show(r["area"], f"{r['direction']}: " + ", ".join(f"MMI {b['mmi']:g} {b['destroyedSharePercent']}% of {b['observations']}" for b in r["bands"]))
    increasing = sum(r["direction"] == "INCREASES_WITH_INTENSITY" for r in within)
    verdict = (f"In {increasing} of {len(within)} analysis areas spanning two intensity bands the destroyed share is higher "
               "in the stronger band.")
    show("verdict", verdict)

    result["withinAnalysisArea"] = within
    save_csv(LAYER, "damage_by_intensity", pd.DataFrame([{"mmi": b["mmi"], "sites": b["count"], **dict(zip(UNOSAT_CLASSES, row)),
                                                          "destroyedSharePercent": b["destroyedShare"]}
                                                         for b, row in zip(result["bands"], result["contingencyTable"])]))
    draw_figure(result)
    save_json(LAYER, "damage_by_intensity", {"results": result, "withinAreaSummary": verdict})
    return result


if __name__ == "__main__":
    main()
