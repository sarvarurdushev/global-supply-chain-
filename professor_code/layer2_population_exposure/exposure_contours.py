"""
LAYER 2 · POPULATION EXPOSURE — how many people were inside each shaking contour?
(the method the app uses; a Python copy of pipelines/analyse/exposure.mjs)

QUESTION
    How many people lived where the modelled shaking reached MMI 6, 7, 8 ...? Which
    districts held them? And is there an official figure we can check it against?

DEFINITION OF "EXPOSED"
    A person is counted as exposed at intensity X when the 1 km population cell they
    are modelled into lies INSIDE the closed MMI X contour line of the USGS ShakeMap.
    That is a geographic statement about modelled shaking and modelled population.
    It is NOT a statement that they were harmed.

DATA
    data/processed/nepal-2015-population-1km.json   WorldPop 2015 UN-adjusted, summed to 1 km
    data/processed/nepal-2015-shakemap-contours.json USGS ShakeMap 4.0 (2020) MMI contours
    data/processed/nepal-districts-adm2-2015.json   75 districts (OCHA COD-AB)
    data/processed/nepal-2015-ocha-district-exposure.json   OCHA's published table

METHOD
    1. Turn contour lines into closed rings; drop levels that run off the model grid.
    2. Give every cell the strongest contour that contains it (point-in-polygon).
    3. Sum people per intensity band, and at-or-above each threshold (the "curve").
    4. Cross intensity with population density -> four quadrants.
    5. Put every cell in a district (point-in-polygon). Cells that fall in the small
       gaps of the simplified district outlines go to the nearest district within
       20 km; the strict (no fill) result is kept as well.
    6. Compare with OCHA's table, and test whether the two are comparable at all.

    Every number is computed the same way as the app, with JavaScript rounding
    (common/rounding.py), so verify_against_app.py can check them digit for digit.

OUTPUT
    outputs/layer2_population_exposure/exposure_contours.json
    outputs/layer2_population_exposure/exposure_by_district_mmi6.csv
    outputs/layer2_population_exposure/exposure_threshold_curve.csv
    figures/layer2_population_exposure/threshold_curve.png
    figures/layer2_population_exposure/quadrants.png
    figures/layer2_population_exposure/top_districts_mmi6.png
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # lets us import `common`

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from common.datasets import load_districts
from common.files import load_processed, load_processed_envelope, save_csv, save_figure, save_json, section, show
from common.districts import district_containing, nearest_district
from common.geo import distance_metres
from common.population import load_population_1km
from common.rounding import js_fixed, js_round, population_text
from common.shakemap import contours_to_rings, intensity_at

LAYER = "layer2_population_exposure"
HEADLINE_THRESHOLD = 6  # MMI VI: the lowest intensity at which USGS describe any damage
FILL_TOLERANCE_KM = 20  # how far outside every district outline a cell may lie and still be placed
DENSITY_QUANTILE = 0.75  # the density split for the quadrants
OCHA_EXCEEDS_FACTOR = 1.1  # OCHA "exceeds" a district when it reports >10% more people than the district holds

# USGS descriptions of each intensity - why a threshold means something.
MMI_MEANING = {
    4: ("IV", "Light", "None"),
    4.5: ("IV-V", "Light to moderate", "None to very light"),
    5: ("V", "Moderate", "Very light"),
    5.5: ("V-VI", "Moderate to strong", "Very light to light"),
    6: ("VI", "Strong", "Light — the lowest intensity at which damage occurs at all"),
    6.5: ("VI-VII", "Strong to very strong", "Light to moderate"),
    7: ("VII", "Very strong", "Moderate — general in poorly built structures"),
    7.5: ("VII-VIII", "Very strong to severe", "Moderate to heavy"),
    8: ("VIII", "Severe", "Heavy — considerable in ordinary buildings, partial collapse"),
}


def meaning(mmi):
    roman, perceived, damage = MMI_MEANING[mmi]
    return {"roman": roman, "perceived": perceived, "damage": damage}


# ---------------------------------------------------------------- step 1 + 2

def load_inputs():
    """Population cells, contour rings and districts, with the intensity of every cell."""
    cells = load_population_1km()
    rings = contours_to_rings(load_processed("nepal-2015-shakemap-contours")["features"])
    districts = load_districts()
    keys = [f["properties"]["districtKey"] for f in districts]
    if len(set(keys)) != len(keys):
        raise ValueError("two district polygons share a key; aggregating on it would merge them")
    cells["mmi"] = intensity_at(rings, cells["lon"].to_numpy(), cells["lat"].to_numpy())
    return cells, rings, districts


# ---------------------------------------------------------------- step 3

def population_by_intensity(cells, rings):
    """People in each band (between two contours) and at or above each contour."""
    levels = rings["usable_levels"]
    in_band = {m: float(cells.loc[cells["mmi"] == m, "people"].sum()) for m in levels}
    bands = []
    for i, m in enumerate(levels):
        at_or_above = sum(in_band[x] for x in levels[i:])
        bands.append({"mmi": m, "meaning": meaning(m), "populationInBand": js_round(in_band[m]),
                      "populationAtOrAbove": js_round(at_or_above)})
    return {
        "bands": bands,
        "populationOutsideAllContours": js_round(float(cells.loc[cells["mmi"].isna(), "people"].sum())),
        "totalPopulationConsidered": js_round(float(cells["people"].sum())),
    }


def threshold_sensitivity(intensity):
    """The threshold curve: there is no single intensity at which a person becomes 'affected'."""
    total = intensity["totalPopulationConsidered"]
    return [{
        "threshold": b["mmi"], "roman": b["meaning"]["roman"], "damageAtThisIntensity": b["meaning"]["damage"],
        "exposedPopulation": b["populationAtOrAbove"],
        "shareOfConsidered": js_fixed(b["populationAtOrAbove"] / total * 100, 2),
    } for b in intensity["bands"]]


def threshold_curve(sensitivity, intensity):
    """The same curve with its definition attached to every row, so no row can be quoted alone."""
    rows = []
    for row in sensitivity:
        band = next(b for b in intensity["bands"] if b["mmi"] == row["threshold"])
        roman, perceived, damage = MMI_MEANING[row["threshold"]]
        rows.append({
            "threshold": row["threshold"], "roman": roman,
            "definition": (f"Population whose ~819 m cell centre lies inside the closed MMI {roman} contour. "
                           f"USGS describe this intensity as: perceived {perceived}, damage {damage}."),
            "exposedPopulationExact": row["exposedPopulation"],
            "exposedPopulationRounded": population_text(row["exposedPopulation"]),
            "populationInThisBandOnly": band["populationInBand"],
            "shareOfConsideredPercent": js_fixed(row["shareOfConsidered"], 1),
            "statement": (f"{population_text(row['exposedPopulation'])} people were geographically exposed "
                          f"to modelled shaking of MMI {roman} or greater"),
        })
    return rows


# ---------------------------------------------------------------- step 4

QUADRANTS = {
    "HIGH_INTENSITY_HIGH_DENSITY": ("High shaking, high density",
                                    "Where the most people met the strongest shaking. The first place to look, and the place a single figure hides."),
    "HIGH_INTENSITY_LOW_DENSITY": ("High shaking, low density",
                                   "Severe shaking over few people. Small absolute numbers, and often the hardest ground to reach."),
    "LOW_INTENSITY_HIGH_DENSITY": ("Low shaking, high density",
                                   "Many people, little shaking. Large absolute populations that a threshold-based exposure figure correctly excludes."),
    "LOW_INTENSITY_LOW_DENSITY": ("Low shaking, low density", "The remainder of the country."),
}


def population_intensity_quadrants(cells, threshold=HEADLINE_THRESHOLD, quantile=DENSITY_QUANTILE):
    """Every populated cell in one of four boxes: high/low shaking x high/low density.

    The density cut is a quantile of POPULATED cells, so it adapts to how Nepal is
    settled. (Including the empty land would drag the cut to zero.)
    """
    populated = cells[cells["people"] > 0].reset_index(drop=True)
    people_sorted = np.sort(populated["people"].to_numpy())
    cut = people_sorted[min(len(people_sorted) - 1, math.floor(len(people_sorted) * quantile))]

    high_i = populated["mmi"].to_numpy() >= threshold  # NaN >= 6 is False: outside every contour is "low"
    high_d = populated["people"].to_numpy() >= cut
    populated["quadrant"] = [f"{'HIGH' if a else 'LOW'}_INTENSITY_{'HIGH' if b else 'LOW'}_DENSITY"
                             for a, b in zip(high_i, high_d)]
    total = float(populated["people"].sum())
    out = []
    for qid, (label, text) in QUADRANTS.items():
        q = populated[populated["quadrant"] == qid]
        densest = q.loc[q["people"].idxmax()] if len(q) else None  # idxmax returns the FIRST maximum, like the app
        out.append({
            "id": qid, "label": label, "meaning": text, "cells": int(len(q)), "people": js_round(float(q["people"].sum())),
            "maxMmi": None if q["mmi"].isna().all() else float(q["mmi"].max()),
            "densestCellPeople": float(densest["people"]) if densest is not None else 0,
            "densestCellAt": [js_fixed(densest["lon"], 4), js_fixed(densest["lat"], 4)] if densest is not None else None,
            "shareOfPopulationPercent": js_fixed(float(q["people"].sum()) / total * 100, 1),
        })
    return {
        "parameters": {"intensityThreshold": threshold, "densityQuantile": quantile,
                       "densityCutPeoplePerCell": js_fixed(float(cut), 1), "populatedCells": int(len(populated))},
        "quadrants": out,
        "totalPopulationClassified": js_round(total),
    }


# ---------------------------------------------------------------- step 5

def assign_districts(cells, districts):
    """Index of the district containing each cell (-1 if none), and for the cells in
    no outline, the nearest district and its distance in km (common/districts.py).

    Districts are tested in file order and the first containing one wins, exactly
    like the app. A bounding-box test first skips districts that cannot contain the cell.
    """
    lon, lat = cells["lon"].to_numpy(), cells["lat"].to_numpy()
    inside = district_containing(lon, lat, districts)
    out = np.flatnonzero(inside < 0)
    nearest = np.full(len(cells), -1)
    nearest_km = np.full(len(cells), np.nan)
    best, degrees = nearest_district(lon[out], lat[out], districts)
    nearest[out] = best
    # The distance is measured in degrees for ranking, then converted to km along the parallel, as the app does.
    nearest_km[out] = distance_metres(lon[out], lat[out], lon[out] + degrees, lat[out]) / 1000
    return inside, nearest, nearest_km


def exposure_by_district(cells, districts, inside, nearest, nearest_km, threshold, fill_km):
    """People and exposed people per district at one threshold (one pass, each cell counted once)."""
    filled = (inside < 0) & (nearest >= 0) & (nearest_km <= fill_km) if fill_km > 0 else np.zeros(len(cells), bool)
    district = np.where(filled, nearest, inside)
    placed = district >= 0
    people = cells["people"].to_numpy()
    mmi = cells["mmi"].to_numpy()
    n = len(districts)
    population = np.bincount(district[placed], weights=people[placed], minlength=n)
    exposed_mask = placed & (mmi >= threshold)
    exposed = np.bincount(district[exposed_mask], weights=people[exposed_mask], minlength=n)
    cell_count = np.bincount(district[placed], minlength=n)
    filled_people = np.bincount(district[filled], weights=people[filled], minlength=n)
    filled_cells = np.bincount(district[filled], minlength=n)
    max_mmi = pd.Series(mmi[placed]).groupby(district[placed]).max()

    rows = []
    for i, f in enumerate(districts):
        p = f["properties"]
        mx = max_mmi.get(i, np.nan)
        rows.append({
            "district": p["district"], "districtKey": p["districtKey"], "areaSqKm": p["areaSqKm"],
            "population": js_round(population[i]), "exposed": js_round(exposed[i]),
            "maxMmi": None if np.isnan(mx) else float(mx), "cells": int(cell_count[i]),
            "exposedPercent": js_fixed(exposed[i] / population[i] * 100, 2) if population[i] > 0 else 0,
            "populationDensityPerSqKm": js_fixed(population[i] / p["areaSqKm"], 1) if p["areaSqKm"] > 0 else None,
            "filledCells": int(filled_cells[i]), "filledPeople": js_round(filled_people[i]),
        })
    rows.sort(key=lambda r: -r["exposed"])  # Python's sort is stable, like JavaScript's

    in_districts = float(population.sum())
    outside = float(people[~placed].sum())
    total_filled = float(people[filled].sum())
    return {
        "threshold": threshold, "fillToleranceKm": fill_km,
        "filledByNearestDistrict": {"people": js_round(total_filled), "cells": int(filled.sum()),
                                    "shareOfTotalPercent": js_fixed(total_filled / (in_districts + outside) * 100, 2)},
        "districts": rows,
        "totalPopulationInDistricts": js_round(in_districts),
        "totalExposed": js_round(float(exposed.sum())),
        "districtsWithExposure": sum(1 for r in rows if r["exposed"] > 0),
        "populationOutsideAnyDistrict": js_round(outside),
        "cellsOutsideAnyDistrict": int((~placed).sum()),
        "roundingResidual": js_fixed(in_districts + outside - (sum(r["population"] for r in rows) + js_round(outside)), 2),
    }


def district_quadrants(rows, threshold=HEADLINE_THRESHOLD, share_cut=50):
    """Did the strongest shaking in a district reach the threshold, and were most of its people inside it?"""
    return [{
        "district": r["district"], "districtKey": r["districtKey"], "population": r["population"],
        "exposed": r["exposed"], "exposedPercent": r["exposedPercent"], "maxMmi": r["maxMmi"],
        "densityPerSqKm": r["populationDensityPerSqKm"],
        "reachedThreshold": r["maxMmi"] is not None and r["maxMmi"] >= threshold,
        "majorityExposed": r["exposedPercent"] >= share_cut,
    } for r in rows]


# ---------------------------------------------------------------- step 6

def compare_with_ocha(by_district):
    """Put OCHA's published district figure beside ours, and test what OCHA's column can mean.

    OCHA's 'population' column was first assumed to be district total population.
    Two facts rule that out (Jhapa reads 1,511 for a district of ~800,000), and a
    second reading - 'people inside the shaken area' - fails too: in most districts
    OCHA's figure is LARGER than the whole district, which a clipped subset cannot be.
    So no difference is computed; the verdict is NOT COMPARABLE.
    """
    ocha = load_processed("nepal-2015-ocha-district-exposure")["districts"]
    ocha_by_key = {}
    for row in ocha:
        if row.get("joinKey"):
            ocha_by_key[row["joinKey"]] = row
    ours = {r["districtKey"]: r for r in by_district["districts"]}
    pairs = []
    for key, o in ocha_by_key.items():
        if key not in ours:
            continue
        us = ours[key]
        pairs.append({
            "district": o["district"], "districtKey": key, "ourDistrictPopulation": us["population"],
            "ourExposedAtMmi6": us["exposed"], "ourMaxMmi": us["maxMmi"], "ochaPublishedFigure": o["population"],
            "ochaPgaG": o["pgaG"], "ochaSeverity": o["severityClass"],
            "ochaExceedsOurDistrictPopulation": o["population"] > us["population"] * OCHA_EXCEEDS_FACTOR,
        })
    pairs.sort(key=lambda r: -r["ochaPublishedFigure"])
    exceeding = [r for r in pairs if r["ochaExceedsOurDistrictPopulation"]]
    ratios = sorted(r["ochaPublishedFigure"] / r["ourDistrictPopulation"] for r in exceeding)
    return {
        "verdict": "NOT COMPARABLE",
        "differenceComputed": False,
        "districtsPairedForDisplay": len(pairs),
        "districtsWhereOchaExceedsDistrictPopulation": len(exceeding),
        "ratioStatistics": {"count": len(ratios), "median": js_fixed(ratios[len(ratios) // 2], 2),
                            "min": js_fixed(ratios[0], 2), "max": js_fixed(ratios[-1], 2)} if ratios else None,
        "examplesOfTheInconsistency": [{"district": r["district"], "ochaFigure": r["ochaPublishedFigure"],
                                        "ourDistrictPopulation": r["ourDistrictPopulation"],
                                        "ratio": js_fixed(r["ochaPublishedFigure"] / r["ourDistrictPopulation"], 2)}
                                       for r in exceeding[:5]],
        "ochaDistrictsTotal": len(ocha),
        "notResolvedToAPolygon": [r["district"] for r in ocha if not r.get("joinKey")],
        "rows": pairs,
    }


# ---------------------------------------------------------------- figures

def draw_figures(curve, quadrants, by_district):
    table = pd.DataFrame(curve)
    fig, ax = plt.subplots(figsize=(9, 5))
    ax.plot(table["threshold"], table["exposedPopulationExact"] / 1e6, marker="o", color="#2a9d8f", linewidth=2)
    for r in table.itertuples():
        ax.annotate(f"{r.exposedPopulationExact / 1e6:.1f} M", (r.threshold, r.exposedPopulationExact / 1e6),
                    textcoords="offset points", xytext=(0, 8), ha="center", fontsize=9)
    ax.axvline(HEADLINE_THRESHOLD, color="0.45", linestyle="--", linewidth=1)
    ax.text(HEADLINE_THRESHOLD + 0.05, 1, "MMI VI: damage begins", color="0.35", fontsize=9)
    ax.set_xlabel("threshold (MMI, people inside this contour or a stronger one)")
    ax.set_ylabel("people (millions)")
    ax.set_title("Exposure is a curve, not one number")
    ax.grid(alpha=0.3)
    save_figure(LAYER, "threshold_curve", fig)

    q = pd.DataFrame(quadrants["quadrants"])
    fig, ax = plt.subplots(figsize=(9, 4.5))
    ax.barh(q["label"], q["people"] / 1e6, color=["#990000", "#e76f51", "#6c757d", "#adb5bd"])
    for i, r in enumerate(q.itertuples()):
        ax.text(r.people / 1e6 + 0.1, i, f"{r.people / 1e6:.2f} M ({r.shareOfPopulationPercent}%) - {r.cells:,} cells",
                va="center", fontsize=9)
    ax.invert_yaxis()
    ax.set_xlabel("people (millions)")
    ax.set_title(f"Shaking (MMI >= {HEADLINE_THRESHOLD}) crossed with density "
                 f"(>= {quadrants['parameters']['densityCutPeoplePerCell']} people per cell)")
    ax.set_xlim(0, q["people"].max() / 1e6 * 1.45)
    save_figure(LAYER, "quadrants", fig)

    top = pd.DataFrame(by_district["districts"]).head(15)
    fig, ax = plt.subplots(figsize=(9, 6))
    ax.barh(top["district"], top["population"] / 1e6, color="#dee2e6", label="district population")
    ax.barh(top["district"], top["exposed"] / 1e6, color="#e76f51", label=f"exposed at MMI >= {HEADLINE_THRESHOLD}")
    ax.invert_yaxis()
    ax.set_xlabel("people (millions)")
    ax.set_title("The 15 districts with the most people exposed at MMI VI or more")
    ax.legend(loc="lower right")
    save_figure(LAYER, "top_districts_mmi6", fig)


# ---------------------------------------------------------------- main

def main():
    section("STEP 1-2: contours to rings, and the intensity of every population cell")
    cells, rings, districts = load_inputs()
    show("population cells", f"{len(cells):,}")
    show("usable contour levels", rings["usable_levels"])
    show("excluded contour parts", len(rings["excluded"]))

    section("STEP 3: people per band and the threshold curve")
    intensity = population_by_intensity(cells, rings)
    sensitivity = threshold_sensitivity(intensity)
    curve = threshold_curve(sensitivity, intensity)
    for row in curve:
        show(f"MMI >= {row['threshold']:<4}", f"{row['exposedPopulationExact']:>12,}  ({row['shareOfConsideredPercent']}%)")
    show("outside every contour", f"{intensity['populationOutsideAllContours']:,}")

    section("STEP 4: shaking x density quadrants")
    quadrants = population_intensity_quadrants(cells)
    show("density cut (people per cell)", quadrants["parameters"]["densityCutPeoplePerCell"])
    for q in quadrants["quadrants"]:
        show(q["label"], f"{q['people']:>12,}  {q['shareOfPopulationPercent']}%  {q['cells']:,} cells")

    section("STEP 5: districts (strict containment, then 20 km nearest-district fill)")
    inside, nearest, nearest_km = assign_districts(cells, districts)
    strict = exposure_by_district(cells, districts, inside, nearest, nearest_km, HEADLINE_THRESHOLD, 0)
    by_district = exposure_by_district(cells, districts, inside, nearest, nearest_km, HEADLINE_THRESHOLD, FILL_TOLERANCE_KM)
    show("cells in no district outline", f"{strict['cellsOutsideAnyDistrict']:,} ({strict['populationOutsideAnyDistrict']:,} people)")
    show("farthest of them from a district (km)", round(float(np.nanmax(nearest_km)), 2))
    show("exposed at MMI 6, strict", f"{strict['totalExposed']:,}")
    show("exposed at MMI 6, with fill", f"{by_district['totalExposed']:,}")
    show("districts with exposure", by_district["districtsWithExposure"])
    per_threshold = {}
    for level in rings["usable_levels"]:
        run = exposure_by_district(cells, districts, inside, nearest, nearest_km, level, FILL_TOLERANCE_KM)
        per_threshold[str(level).removesuffix(".0")] = {"threshold": level, "totalExposed": run["totalExposed"],
                                                       "districtsWithExposure": run["districtsWithExposure"]}

    section("STEP 6: OCHA's table - comparable or not?")
    comparison = compare_with_ocha(by_district)
    show("districts paired", comparison["districtsPairedForDisplay"])
    show("OCHA larger than the whole district", comparison["districtsWhereOchaExceedsDistrictPopulation"])
    show("median ratio there", comparison["ratioStatistics"]["median"])
    show("verdict", comparison["verdict"])

    stored_total = load_processed_envelope("nepal-2015-population-1km")["validation"]["storedTotalPopulation"]
    exact_total = float(cells["people"].sum())
    validation = {
        "cellsProcessed": len(cells),
        "populationDecoded": js_round(exact_total),
        "decodeReconciles": abs(exact_total - stored_total) < 2,
        "districtAssignmentReconciles": abs(by_district["totalPopulationInDistricts"] + by_district["populationOutsideAnyDistrict"] - stored_total) < 2,
        "strictContainment": {"populationInDistricts": strict["totalPopulationInDistricts"],
                              "populationOutside": strict["populationOutsideAnyDistrict"],
                              "outsidePercent": js_fixed(strict["populationOutsideAnyDistrict"] / stored_total * 100, 2),
                              "cellsOutside": strict["cellsOutsideAnyDistrict"], "exposedAtHeadline": strict["totalExposed"]},
        "nearestDistrictFill": {"toleranceKm": FILL_TOLERANCE_KM, "people": by_district["filledByNearestDistrict"]["people"],
                                "cells": by_district["filledByNearestDistrict"]["cells"],
                                "remainingOutside": by_district["populationOutsideAnyDistrict"],
                                "exposedAtHeadline": by_district["totalExposed"]},
        "roundingResidualPeople": by_district["roundingResidual"],
        "sensitivityIsMonotonic": all(b["exposedPopulation"] <= a["exposedPopulation"] for a, b in zip(sensitivity, sensitivity[1:])),
        "usableContourLevels": rings["usable_levels"],
        "excludedContourParts": len(rings["excluded"]),
    }
    section("Checks")
    for k in ["decodeReconciles", "districtAssignmentReconciles", "sensitivityIsMonotonic"]:
        show(k, validation[k])

    results = {
        "intensity": intensity,
        "thresholdSensitivity": sensitivity,
        "thresholdCurve": curve,
        "populationIntensityQuadrants": quadrants,
        "exposureAtHeadlineThreshold": by_district,
        "districtQuadrants": district_quadrants(by_district["districts"]),
        "exposureStrictContainment": {k: strict[k] for k in ["threshold", "totalPopulationInDistricts", "totalExposed",
                                                             "populationOutsideAnyDistrict", "districtsWithExposure"]},
        "exposureTotalsByThreshold": per_threshold,
        "contours": {"usableLevels": rings["usable_levels"], "excluded": rings["excluded"]},
    }
    save_csv(LAYER, "exposure_by_district_mmi6", pd.DataFrame(by_district["districts"]))
    save_csv(LAYER, "exposure_threshold_curve", pd.DataFrame(curve)[["threshold", "roman", "exposedPopulationExact",
                                                                    "populationInThisBandOnly", "shareOfConsideredPercent"]])
    draw_figures(curve, quadrants, by_district)
    out = {"results": results, "comparison": comparison, "validation": validation}
    save_json(LAYER, "exposure_contours", out)
    return out


if __name__ == "__main__":
    main()
