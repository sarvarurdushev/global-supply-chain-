"""
LAYER 3 · SATELLITE DAMAGE — how many people lived near the observed damage?
(a Python copy of pipelines/analyse/damage-population.mjs)

QUESTION
    How many people lived within 500 m, 1, 2, 5 and 10 km of a damage point that a
    satellite analyst recorded? Is damage more concentrated than population?

WHAT THIS IS - AND IS NOT
    "X people lived in ~1 km modelled population cells whose centre lies within D
    metres of an observed damage point." It is NOT a count of homes lost, people
    displaced or anyone harmed: this project holds no source for any of those.

METHOD
    1. Proximity: for every populated 1 km cell, the distance (UTM metres) from its
       centre to the nearest damage point. A grid index of 10 km squares means each
       cell only checks the 3 x 3 squares around it, not all 4,583 points.
    2. Put the damage points on the SAME 1 km population grid, and keep only the
       populated cells of the districts where damage was observed (the "universe").
    3. Gini coefficient of population and of damage over that universe; Spearman
       correlation between the two.
    4. Four quadrants: many/few people x damage/no damage observed - with two cuts:
       any damage at all, and a "concentration" cut at the median occupied count.
    5. Per district.

OUTPUT
    outputs/layer3_satellite_damage/damage_and_population.json, population_near_damage.csv
    figures/layer3_satellite_damage/population_near_damage.png
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # lets us import `common`

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from common.datasets import load_districts
from common.districts import district_containing, district_names
from common.files import load_processed, save_csv, save_figure, save_json, section, show
from common.geo import to_utm
from common.population import load_population_1km
from common.rounding import js_fixed, js_round, population_text
from common.stats import concentration_curve, gini, ordered_sum, spearman

LAYER = "layer3_satellite_damage"
PROXIMITY_BANDS_METRES = [500, 1000, 2000, 5000, 10000]

QUADRANT_KEYS = ["HIGH_POPULATION_HIGH_DAMAGE", "HIGH_POPULATION_LOW_DAMAGE",
                 "LOW_POPULATION_HIGH_DAMAGE", "LOW_POPULATION_LOW_DAMAGE"]


def population_near_damage(cells, damage_e, damage_n, bands=PROXIMITY_BANDS_METRES):
    """People whose cell centre lies within each distance of the nearest damage point (cumulative)."""
    max_distance = max(bands)
    size = max(1000, max_distance)
    index = {}
    for e, n in zip(damage_e, damage_n):
        index.setdefault((int(np.floor(e / size)), int(np.floor(n / size))), []).append((e, n))
    index = {k: np.array(v) for k, v in index.items()}

    ce, cn = to_utm(cells["lon"].to_numpy(), cells["lat"].to_numpy())
    ce, cn = np.asarray(ce), np.asarray(cn)
    best = np.full(len(cells), np.inf)
    col, row = np.floor(ce / size).astype(int), np.floor(cn / size).astype(int)
    for (c, r) in {(c, r) for c, r in zip(col, row)}:
        near = [index[(c + dc, r + dr)] for dc in (-1, 0, 1) for dr in (-1, 0, 1) if (c + dc, r + dr) in index]
        if not near:
            continue
        pts = np.vstack(near)
        sel = np.flatnonzero((col == c) & (row == r))
        d = np.hypot(pts[None, :, 0] - ce[sel, None], pts[None, :, 1] - cn[sel, None]).min(axis=1)
        best[sel] = d
    people = cells["people"].to_numpy()
    within = best <= max_distance
    rows = []
    for band in bands:
        mask = within & (best <= band)
        rows.append({"withinMetres": band, "people": js_round(ordered_sum(people[mask])),
                     "cells": int(mask.sum()), "cumulative": True})
    return {"bands": rows, "populationBeyondFurthestBand": js_round(ordered_sum(people[~within])),
            "populationTotalConsidered": js_round(ordered_sum(people)), "cellsWithinFurthestBand": int(within.sum())}, best


def damage_population_quadrants(cells, damage_threshold=1):
    """Each analysed cell in one of four boxes. Population cut = median; damage cut = presence (or a count)."""
    populations = np.sort(cells["people"].to_numpy())
    cut = float(populations[len(populations) // 2]) if len(populations) else 0
    high_p = cells["people"].to_numpy() >= cut
    high_d = cells["damage"].to_numpy() >= damage_threshold
    keys = np.array([f"{'HIGH' if a else 'LOW'}_POPULATION_{'HIGH' if b else 'LOW'}_DAMAGE" for a, b in zip(high_p, high_d)])
    out = {}
    for key in QUADRANT_KEYS:
        group = cells[keys == key]
        order = sorted(range(len(group)), key=lambda k: (-group["damage"].iloc[k], -group["people"].iloc[k]))[:5]
        out[key] = {
            "cells": int(len(group)), "people": js_round(ordered_sum(group["people"])), "damagePoints": int(group["damage"].sum()),
            "examples": [{"lon": js_fixed(group["lon"].iloc[k], 4), "lat": js_fixed(group["lat"].iloc[k], 4),
                          "people": js_round(float(group["people"].iloc[k])), "damage": int(group["damage"].iloc[k]),
                          "district": group["district"].iloc[k]} for k in order],
        }
    return {"cellsAnalysed": int(len(cells)), "populationThreshold": js_fixed(cut, 1), "damageThreshold": damage_threshold,
            "quadrants": out}


def main():
    section("STEP 1: people near observed damage")
    features = load_processed("nepal-2015-unosat-damage-sites")["features"]
    dlon = np.array([f["geometry"]["coordinates"][0] for f in features])
    dlat = np.array([f["geometry"]["coordinates"][1] for f in features])
    de, dn = to_utm(dlon, dlat)
    cells = load_population_1km()
    proximity, _ = population_near_damage(cells, np.asarray(de), np.asarray(dn))
    for b in proximity["bands"]:
        show(f"within {b['withinMetres']:,} m", f"{b['people']:,} people in {b['cells']:,} cells")
    show("beyond 10 km", f"{proximity['populationBeyondFurthestBand']:,}")

    section("STEP 2: damage on the population grid, in the districts where damage was seen")
    grid = load_processed("nepal-2015-population-1km")["grid"]
    # Nearest cell centre: the same rounding as the app (floor(x + 0.5)).
    dcol = np.floor((dlon - grid["originLon"]) / grid["stepLon"] + 0.5).astype(int)
    drow = np.floor((grid["originLat"] - dlat) / grid["stepLat"] + 0.5).astype(int)
    damage_by_cell = pd.Series(1, index=[f"{c}:{r}" for c, r in zip(dcol, drow)]).groupby(level=0).sum().to_dict()
    districts = load_districts()
    names = district_names(districts)
    damaged_districts = {names[i] for i in district_containing(dlon, dlat, districts) if i >= 0}
    cell_district = district_containing(cells["lon"], cells["lat"], districts)
    cells["district"] = [names[i] if i >= 0 else None for i in cell_district]
    analysed = cells[cells["district"].isin(damaged_districts)].reset_index(drop=True)
    ccol = np.floor((analysed["lon"] - grid["originLon"]) / grid["stepLon"] + 0.5).astype(int)
    crow = np.floor((grid["originLat"] - analysed["lat"]) / grid["stepLat"] + 0.5).astype(int)
    analysed["damage"] = [damage_by_cell.get(f"{c}:{r}", 0) for c, r in zip(ccol, crow)]
    show("districts with observed damage", sorted(damaged_districts))
    show("cells analysed", f"{len(analysed):,}")
    show("damage points landing in a populated analysed cell", f"{int(analysed['damage'].sum()):,} of {len(features):,}")

    section("STEP 3: which is more concentrated - people or damage?")
    pop_gini = gini(analysed["people"].tolist())
    dmg_gini = gini(analysed["damage"].tolist())
    rho = spearman(analysed["people"].tolist(), analysed["damage"].tolist())
    show("Gini of population", round(pop_gini, 4))
    show("Gini of observed damage", round(dmg_gini, 4))
    show("Spearman people vs damage", round(rho, 4))

    section("STEP 4: quadrants")
    occupied = sorted(analysed.loc[analysed["damage"] > 0, "damage"])
    median_occupied = occupied[len(occupied) // 2] if occupied else 1
    by_presence = damage_population_quadrants(analysed, 1)
    by_concentration = damage_population_quadrants(analysed, max(2, median_occupied))
    for k, q in by_presence["quadrants"].items():
        show(k, f"{q['cells']:,} cells, {q['people']:,} people, {q['damagePoints']:,} damage points")

    section("STEP 5: per district")
    by_district = []
    for name in sorted(damaged_districts):
        g = analysed[analysed["district"] == name]
        damaged = g[g["damage"] > 0]
        people = ordered_sum(g["people"])
        by_district.append({
            "district": name, "cells": int(len(g)), "cellsWithObservedDamage": int(len(damaged)),
            "shareOfCellsWithObservedDamage": js_fixed(len(damaged) / len(g) * 100, 1), "population": js_round(people),
            "populationInCellsWithObservedDamage": js_round(ordered_sum(damaged["people"])), "damagePoints": int(g["damage"].sum()),
            "damagePointsPerThousandPeople": js_fixed(g["damage"].sum() / people * 1000, 2) if people > 0 else None,
        })
    by_district.sort(key=lambda r: -r["damagePoints"])
    for r in by_district:
        show(r["district"], f"{r['damagePoints']:,} points, {r['damagePointsPerThousandPeople']} per 1,000 people")

    results = {
        "populationNearObservedDamage": {**proximity, "rounded": [{
            "withinMetres": b["withinMetres"], "people": b["people"], "rounded": population_text(b["people"]),
            "statement": f"{population_text(b['people'])} people lived in ~1 km modelled population cells whose centre lies within "
                         f"{b['withinMetres']} m of an observed damage point."} for b in proximity["bands"]]},
        "concentration": {
            "universe": {"districts": sorted(damaged_districts), "cells": int(len(analysed)),
                         "population": js_round(ordered_sum(analysed["people"])), "damagePointsInside": int(analysed["damage"].sum())},
            "populationGini": pop_gini, "damageGini": dmg_gini,
            "moreConcentrated": "OBSERVED_DAMAGE" if dmg_gini > pop_gini else "POPULATION",
            "populationCurve": concentration_curve(analysed["people"].tolist()),
            "damageCurve": concentration_curve(analysed["damage"].tolist()),
            "spearmanPopulationVsDamage": rho,
        },
        "quadrants": {"byPresence": by_presence, "byConcentration": by_concentration},
        "byDistrict": by_district,
    }
    save_csv(LAYER, "population_near_damage", pd.DataFrame(proximity["bands"]))
    fig, ax = plt.subplots(figsize=(8, 4.5))
    bands = pd.DataFrame(proximity["bands"])
    ax.bar([f"{b / 1000:g} km" for b in bands["withinMetres"]], bands["people"] / 1e6, color="#e76f51")
    for i, v in enumerate(bands["people"]):
        ax.text(i, v / 1e6, population_text(v), ha="center", va="bottom", fontsize=9)
    ax.set_xlabel("cell centre within this distance of an observed damage point")
    ax.set_ylabel("people (millions)")
    ax.set_title("People living near observed damage (a curve, because the distance is a choice)")
    save_figure(LAYER, "population_near_damage", fig)
    save_json(LAYER, "damage_and_population", {"results": results})
    return results


if __name__ == "__main__":
    main()
