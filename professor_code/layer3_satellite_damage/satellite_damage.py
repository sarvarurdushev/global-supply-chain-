"""
LAYER 3 · SATELLITE DAMAGE — what did the satellites see, where, and when?
(a Python copy of pipelines/analyse/damage.mjs, except the shaking-vs-damage part,
 which is layer4_shaking_vs_damage/damage_by_intensity.py)

QUESTION
    What does each damage product actually record? Where is the damage concentrated?
    Can the damage classes be turned into a "severity score"? And how long after the
    earthquake was each observation made?

DATA
    UNOSAT damage sites (4,583 points, 4 classes: Possible / Moderate / Severe / Destroyed)
    Copernicus EMSR125 grading (every structure inside 8 areas of interest, graded)
    NGA infrastructure damage (blocked roads, bridges out, landslides)
    75 districts, WorldPop 1 km population, ShakeMap contours

METHOD
    1. Reproduce UNOSAT's published class counts (2,084 / 1,347 / 1,057 / 95).
    2. Tally by confidence, imagery date, analysis area and field validation.
    3. Put every point in a district (containment, then nearest district within 2 km).
    4. Severity index: score places under FOUR different class weightings and check
       whether the ORDER of places changes (Spearman between every pair of schemes).
    5. Bin the points on 1, 2 and 5 km UTM squares: Gini coefficient, concentration
       curve, and the 15 busiest squares with their modelled population.
    6. Copernicus: the only product with a denominator (it grades intact buildings
       too), so it gives real damage RATES - per area, and per shaking band.
    7. Four clocks: earthquake -> image taken -> feature mapped -> layer published.
    8. Why the three products cannot be added together.

OUTPUT
    outputs/layer3_satellite_damage/satellite_damage.json
    outputs/layer3_satellite_damage/damage_by_district.csv, damage_hotspots_1km.csv,
        copernicus_by_area.csv, observation_timeline.csv
    figures/layer3_satellite_damage/*.png
"""

import re
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # lets us import `common`

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from common.datasets import load_contour_rings, load_districts
from common.districts import district_containing, district_names, nearest_district
from common.files import load_processed, save_csv, save_figure, save_json, section, show
from common.geo import polygon_area_sq_metres, to_utm
from common.population import load_population_1km
from common.rounding import js_fixed, js_round, rate_percent
from common.shakemap import intensity_at
from common.stats import chi_square_test, concentration_curve, gini, spearman

LAYER = "layer3_satellite_damage"

UNOSAT_CLASSES = ["Possible Damage", "Moderate Damage", "Severe Damage", "Destroyed"]
UNOSAT_PUBLISHED_COUNTS = {"Destroyed": 2084, "Severe Damage": 1347, "Moderate Damage": 1057, "Possible Damage": 95}
GRID_SIZES_METRES = [1000, 2000, 5000]  # the first is the headline
POPULATION_BASE_FLOOR = 100  # below this many modelled people a damage-per-head ratio is meaningless
DISTRICT_FALLBACK_KM = 2

# Four ways to turn ORDINAL classes into a number. If the ranking of places is the same
# under all four (including "count only the destroyed"), the weights are not doing the work.
SEVERITY_SCHEMES = [
    {"id": "ordinal-linear", "label": "Equal ordinal steps (1/2/3/4)",
     "weights": {"Possible Damage": 1, "Moderate Damage": 2, "Severe Damage": 3, "Destroyed": 4}},
    {"id": "destroyed-only", "label": "Destroyed count only (0/0/0/1)",
     "weights": {"Possible Damage": 0, "Moderate Damage": 0, "Severe Damage": 0, "Destroyed": 1}},
    {"id": "collapse-weighted", "label": "Collapse-weighted (0/1/3/5)",
     "weights": {"Possible Damage": 0, "Moderate Damage": 1, "Severe Damage": 3, "Destroyed": 5}},
    {"id": "geometric", "label": "Doubling steps (1/2/4/8)",
     "weights": {"Possible Damage": 1, "Moderate Damage": 2, "Severe Damage": 4, "Destroyed": 8}},
]

COPERNICUS_GRADES = {  # group, severity rank, EMS-98 grade
    "Not Affected": ("GRADED_UNDAMAGED", 0, None),
    "Negligible to slight damage": ("GRADED_DAMAGED", 1, 1),
    "Negligible to slight damage (EMS-98 grade 1)": ("GRADED_DAMAGED", 1, 1),
    "Completely Destroyed": ("GRADED_DAMAGED", 5, 5),
    "Completely Destroyed (EMS-98 grade 5)": ("GRADED_DAMAGED", 5, 5),
    "Unknown": ("NOT_GRADED", None, None),
    "Not Applicable": ("NOT_GRADED", None, None),
    "Null": ("NOT_GRADED", None, None),
    "(empty)": ("NOT_GRADED", None, None),
}

EVENT_CLOCK = {"mainShock": "2015-04-25T06:11:26Z", "mainShockMagnitude": 7.8,
               "largestAftershock": "2015-05-12T07:05:19Z", "largestAftershockMagnitude": 7.3}


# ---------------------------------------------------------------- small helpers

def tally(values, order=None):
    """Count each label. Ordered by `order` if given, else most frequent first (ties in first-seen order)."""
    counts = {}
    for v in values:
        label = "(unlabelled)" if v is None else str(v)
        counts[label] = counts.get(label, 0) + 1
    if order:
        keys = list(order) + [k for k in counts if k not in order]
    else:
        keys = sorted(counts, key=lambda k: -counts[k])
    return {k: counts[k] for k in keys if k in counts}


def composition(counts):
    """Each class as a percentage of the total (1 decimal)."""
    total = sum(counts.values())
    if total == 0:
        return {"total": 0, "shares": {}}
    return {"total": total, "shares": {k: js_fixed(v / total * 100, 1) for k, v in counts.items()}}


def count_classes(classes):
    counts = {}
    for c in classes:
        c = c if c is not None else "(unlabelled)"
        counts[c] = counts.get(c, 0) + 1
    return counts


# ---------------------------------------------------------------- step 1-3

def load_points():
    features = load_processed("nepal-2015-unosat-damage-sites")["features"]
    return pd.DataFrame([{
        "lon": f["geometry"]["coordinates"][0], "lat": f["geometry"]["coordinates"][1],
        "damageClass": f["properties"]["damageClass"],
        "area": f["properties"]["settlement"] if f["properties"]["settlement"] is not None else "(unlabelled)",
        "settlement": f["properties"]["settlement"], "sensorDate": f["properties"]["sensorDate"],
        "confidence": f["properties"]["confidence"], "fieldValidated": f["properties"]["fieldValidated"],
    } for f in features])


def reproduce_unosat_counts(points):
    """Do our counts equal the ones UNOSAT published? If not, nothing else can be trusted."""
    observed = tally(points["damageClass"], UNOSAT_CLASSES)
    classes = list(dict.fromkeys(list(UNOSAT_PUBLISHED_COUNTS) + list(observed)))
    differences = [{"class": c, "published": UNOSAT_PUBLISHED_COUNTS.get(c, 0), "observed": observed.get(c, 0),
                    "difference": observed.get(c, 0) - UNOSAT_PUBLISHED_COUNTS.get(c, 0)} for c in classes]
    differences = [d for d in differences if d["difference"] != 0]
    return {"observed": observed, "published": dict(UNOSAT_PUBLISHED_COUNTS), "total": sum(observed.values()),
            "publishedTotal": sum(UNOSAT_PUBLISHED_COUNTS.values()), "reproduced": not differences,
            "differences": differences}


def attribute_to_districts(points, districts, fallback_km=DISTRICT_FALLBACK_KM):
    """District of every damage point: containment first, then the nearest district within 2 km."""
    names = district_names(districts)
    inside = district_containing(points["lon"], points["lat"], districts)
    out = np.flatnonzero(inside < 0)
    best, degrees = nearest_district(points["lon"].to_numpy()[out], points["lat"].to_numpy()[out], districts)
    fallback_degrees = fallback_km / 111.32  # the app converts with 111.32 km per degree
    district = [names[i] if i >= 0 else None for i in inside]
    fallback_km_used, unplaced = [], []
    for k, idx in enumerate(out):
        if degrees[k] <= fallback_degrees:
            district[idx] = names[best[k]]
            fallback_km_used.append(js_fixed(degrees[k] * 111.32, 2))
        else:
            unplaced.append({"lon": float(points["lon"].iloc[idx]), "lat": float(points["lat"].iloc[idx]),
                             "nearestDistrict": names[best[k]], "nearestKm": js_fixed(degrees[k] * 111.32, 2)})
    rows = {}
    for name, klass in zip(district, points["damageClass"]):
        if name is None:
            continue
        row = rows.setdefault(name, {"district": name, "count": 0, "counts": {}})
        row["count"] += 1
        k = klass if klass is not None else "(unlabelled)"
        row["counts"][k] = row["counts"].get(k, 0) + 1
    table = sorted(rows.values(), key=lambda r: -r["count"])
    contained = int((inside >= 0).sum())
    placed = contained + len(fallback_km_used)
    ledger = {"read": len(points), "contained": contained, "placedByNearestBoundary": len(fallback_km_used),
              "unplaced": len(unplaced), "placed": placed, "reconciles": placed + len(unplaced) == len(points),
              "fallbackKm": fallback_km, "maxFallbackUsedKm": max(fallback_km_used) if fallback_km_used else None}
    return table, ledger, district


# ---------------------------------------------------------------- step 4

def severity_rank_stability(units):
    """Does the ORDER of places survive a change of class weights?"""
    if len(units) < 3:
        return {"units": len(units), "verdict": "NOT_ENOUGH_UNITS"}
    scored = []
    for scheme in SEVERITY_SCHEMES:
        w = scheme["weights"]
        scores = [sum(w[k] * c for k, c in u["counts"].items() if k in w) for u in units]
        scored.append({"scheme": scheme["id"], "label": scheme["label"], "scores": scores})
    pairs, worst = [], 1
    for i in range(len(scored)):
        for j in range(i + 1, len(scored)):
            rho = spearman(scored[i]["scores"], scored[j]["scores"])
            pairs.append({"a": scored[i]["scheme"], "b": scored[j]["scheme"], "spearman": rho})
            if rho is not None and rho < worst:
                worst = rho
    top_five = []
    for entry in scored:
        order = sorted(range(len(units)), key=lambda k: -entry["scores"][k])
        top_five.append([units[k]["id"] for k in order[:5]])
    shared = [x for x in top_five[0] if all(x in other for other in top_five[1:])]
    verdict = "ROBUST" if worst >= 0.9 else "BROADLY_STABLE" if worst >= 0.7 else "NOT_USABLE"
    return {"units": len(units), "schemes": scored, "pairwise": pairs, "worstSpearman": worst,
            "topFiveByScheme": top_five, "topFiveAgreement": len(shared) / min(5, len(units)), "verdict": verdict}


# ---------------------------------------------------------------- step 5

def damage_grid(points, easting, northing, cell_metres):
    """Count damage points in square UTM cells. The cell's position is the MEAN of its points."""
    col = np.floor(easting / cell_metres).astype(int)
    row = np.floor(northing / cell_metres).astype(int)
    cells = {}
    for c, r, lon, lat, klass in zip(col, row, points["lon"], points["lat"], points["damageClass"]):
        cid = f"{c}:{r}"
        cell = cells.setdefault(cid, {"id": cid, "col": int(c), "row": int(r), "count": 0, "counts": {}, "lonSum": 0.0, "latSum": 0.0})
        cell["count"] += 1
        cell["lonSum"] += lon
        cell["latSum"] += lat
        k = klass if klass is not None else "(unlabelled)"
        cell["counts"][k] = cell["counts"].get(k, 0) + 1
    out = [{"id": c["id"], "col": c["col"], "row": c["row"], "count": c["count"], "counts": c["counts"],
            "lon": js_fixed(c["lonSum"] / c["count"], 5), "lat": js_fixed(c["latSum"] / c["count"], 5)} for c in cells.values()]
    out.sort(key=lambda c: (-c["count"], c["id"]))
    area = (cell_metres / 1000) ** 2
    return {"cellMetres": cell_metres, "occupiedCells": len(out), "cells": out,
            "observedFootprintSqKm": len(out) * area, "meanPerOccupiedCell": len(points) / len(out)}


def damage_concentration(grid):
    counts = [c["count"] for c in grid["cells"]]
    return {"cellMetres": grid["cellMetres"], "occupiedCells": grid["occupiedCells"], "gini": gini(counts),
            "curve": concentration_curve(counts), "maxCellCount": counts[0] if counts else 0,
            "medianCellCount": sorted(counts)[len(counts) // 2] if counts else None}


def spatial_distribution(points, districts, rings):
    """Concentration at three cell sizes, and the busiest cells with the people who lived there."""
    e, n = to_utm(points["lon"].to_numpy(), points["lat"].to_numpy())
    pop = load_population_1km()
    pe, pn = to_utm(pop["lon"].to_numpy(), pop["lat"].to_numpy())
    names = district_names(districts)
    grids, raw = [], {}
    for size in GRID_SIZES_METRES:
        grid = damage_grid(points, np.asarray(e), np.asarray(n), size)
        raw[size] = grid
        # Population summed INTO the same squares (each 1 km WorldPop cell goes to exactly one square).
        # np.bincount adds the cells one after another, in file order, like the app; pandas'
        # groupby().sum() uses a compensated sum that can differ in the last digit.
        keys = [f"{c}:{r}" for c, r in zip(np.floor(np.asarray(pe) / size).astype(int), np.floor(np.asarray(pn) / size).astype(int))]
        labels, inverse = np.unique(keys, return_inverse=True)
        people_in = dict(zip(labels, np.bincount(inverse, weights=pop["people"].to_numpy())))
        top = grid["cells"][:15]
        lon = np.array([c["lon"] for c in top])
        lat = np.array([c["lat"] for c in top])
        mmi = intensity_at(rings, lon, lat)
        where = district_containing(lon, lat, districts)
        top_cells = []
        for c, m, d in zip(top, mmi, where):
            people = float(people_in.get(c["id"], 0))
            top_cells.append({
                "lon": c["lon"], "lat": c["lat"], "count": c["count"], "counts": c["counts"],
                "composition": composition(c["counts"])["shares"],
                "mmi": None if np.isnan(m) else float(m), "district": names[d] if d >= 0 else None,
                "modelledPopulation": js_round(people),
                "damagePointsPerThousandPeople": js_fixed(c["count"] / people * 1000, 2) if people > 0 else None,
                "populationBase": "SUFFICIENT" if people >= POPULATION_BASE_FLOOR else "TOO_SMALL_FOR_A_RATIO",
            })
        grids.append({"cellMetres": size, "occupiedCells": grid["occupiedCells"],
                      "observedFootprintSqKm": grid["observedFootprintSqKm"],
                      "meanPerOccupiedCell": js_fixed(grid["meanPerOccupiedCell"], 2),
                      "concentration": damage_concentration(grid), "topCells": top_cells})
    return {"headlineCellMetres": GRID_SIZES_METRES[0], "populationBaseFloor": POPULATION_BASE_FLOOR, "grids": grids}, raw


# ---------------------------------------------------------------- step 6

def copernicus_analysis(rings):
    """Damage RATES inside the areas Copernicus graded - per area and per shaking band."""
    data = load_processed("nepal-2015-copernicus-grading")
    g = data["grading"]
    records = pd.DataFrame({"lon": g["lon"], "lat": g["lat"],
                            "grading": [g["gradingValues"][i] for i in g["grading"]],
                            "aoi": [g["aoiValues"][i] for i in g["aoi"]]})

    by_aoi = {}
    for grade, aoi in zip(records["grading"], records["aoi"]):
        group, rank, ems = COPERNICUS_GRADES.get(grade, ("NOT_GRADED", None, None))
        e = by_aoi.setdefault(aoi, {"aoi": aoi, "total": 0, "graded": 0, "damaged": 0, "destroyed": 0, "slight": 0,
                                    "notAffected": 0, "notGraded": 0, "grades": {}})
        e["total"] += 1
        e["grades"][grade] = e["grades"].get(grade, 0) + 1
        if group == "NOT_GRADED":
            e["notGraded"] += 1
        else:
            e["graded"] += 1
            if rank == 0:
                e["notAffected"] += 1
            else:
                e["damaged"] += 1
                e["destroyed"] += ems == 5
                e["slight"] += ems == 1
    rows = sorted(by_aoi.values(), key=lambda r: -r["total"])
    totals = {k: sum(r[k] for r in rows) for k in ["total", "graded", "damaged", "destroyed", "notAffected", "notGraded"]}

    polygons = []
    for f in data["areasOfInterest"]["features"]:
        name = f["properties"]["aoiName"]
        polygons.append({"aoiName": name, "aoiCode": f["properties"]["aoiCode"], "hasGrading": name in by_aoi,
                         "areaSqKm": js_fixed(polygon_area_sq_metres(f["geometry"]) / 1e6, 2)})
    grades = []
    for r in rows:
        poly = next((p for p in polygons if p["aoiName"] == r["aoi"]), None)
        area = poly["areaSqKm"] if poly else None
        grades.append({**r,
                       "damagedShareOfGraded": js_fixed(r["damaged"] / r["graded"] * 100, 1) if r["graded"] else None,
                       "destroyedShareOfGraded": js_fixed(r["destroyed"] / r["graded"] * 100, 1) if r["graded"] else None,
                       "destroyedShareOfAllRecords": js_fixed(r["destroyed"] / r["total"] * 100, 1) if r["total"] else None,
                       "ungradedShare": js_fixed(r["notGraded"] / r["total"] * 100, 1) if r["total"] else None,
                       "areaSqKm": area, "structuresPerSqKm": js_fixed(r["total"] / area, 1) if area else None,
                       "damagedRatePercent": rate_percent(r["damaged"], r["graded"]),
                       "destroyedRatePercent": rate_percent(r["destroyed"], r["graded"]),
                       "ungradedRatePercent": rate_percent(r["notGraded"], r["total"])})

    # Dose-response: destroyed rate per MMI band (the only place a true rate exists).
    records["mmi"] = intensity_at(rings, records["lon"].to_numpy(), records["lat"].to_numpy())
    bands = {}
    for m, grade, aoi in zip(records["mmi"], records["grading"], records["aoi"]):
        key = "outside" if np.isnan(m) else float(m)
        b = bands.setdefault(key, {"mmi": key, "total": 0, "graded": 0, "damaged": 0, "destroyed": 0, "aois": set()})
        b["total"] += 1
        b["aois"].add(aoi)
        if grade not in ("Unknown", "Not Applicable", "Null", "(empty)"):
            b["graded"] += 1
            if grade.startswith("Completely Destroyed"):
                b["damaged"] += 1
                b["destroyed"] += 1
            elif grade.startswith("Negligible"):
                b["damaged"] += 1
    dose = sorted((b for b in bands.values() if b["mmi"] != "outside" and b["graded"] > 0), key=lambda b: b["mmi"])
    dose = [{"mmi": b["mmi"], "structuresExamined": b["total"], "structuresGraded": b["graded"], "damaged": b["damaged"],
             "destroyed": b["destroyed"], "damagedRatePercent": rate_percent(b["damaged"], b["graded"]),
             "destroyedRatePercent": rate_percent(b["destroyed"], b["graded"]),
             "areasOfInterest": sorted(b["aois"])} for b in dose]
    disjoint = all(not set(a["areasOfInterest"]) & set(b["areasOfInterest"]) for a in dose for b in dose if a["mmi"] != b["mmi"])
    return {
        "totals": totals, "grades": grades, "areaPolygons": polygons,
        "aoisWithoutGrading": [p["aoiName"] for p in polygons if not p["hasGrading"]],
        "doseResponse": {
            "bands": dose,
            "spearman": spearman([b["mmi"] for b in dose], [b["destroyed"] / b["structuresGraded"] for b in dose]),
            "independenceTest": chi_square_test([[b["destroyed"], b["structuresGraded"] - b["destroyed"]] for b in dose]),
            "bandsAreDisjointByArea": disjoint,
        },
    }


# ---------------------------------------------------------------- step 7

MONTHS = {m: f"{i:02d}" for i, m in enumerate(["January", "February", "March", "April", "May", "June", "July",
                                                "August", "September", "October", "November", "December"], 1)}


def publication_date_from_layer_name(name):
    """'NGA_Impassable_Roads_Nepal_May_7th_2015.shp' -> '2015-05-07' (None if the name does not say)."""
    m = re.search(r"_([A-Z][a-z]+)_(\d{1,2})[a-z]{2}_(\d{4})\.", name or "")
    if not m or m.group(1) not in MONTHS:
        return None
    return f"{m.group(3)}-{MONTHS[m.group(1)]}-{m.group(2).zfill(2)}"


def normalise_date(value):
    """'2015-04-27' or '04/27/2015' -> '2015-04-27'."""
    if value is None:
        return None
    text = str(value).strip()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        return text
    m = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", text)
    if m:
        month, day = m.group(1).zfill(2), m.group(2).zfill(2)
        return None if int(month) > 12 else f"{m.group(3)}-{month}-{day}"
    return None


def days_between(a, b):
    if not a or not b:
        return None
    return (date.fromisoformat(b[:10]) - date.fromisoformat(a[:10])).days


def observation_timeline(by_sensor_date):
    """Earthquake -> image acquired -> feature mapped -> layer published, for every product."""
    observations = [{"product": "UNOSAT damage sites", "acquired": d, "produced": None, "published": None, "count": c}
                    for d, c in by_sensor_date.items()]
    for kind, collection in load_processed("nepal-2015-nga-infrastructure-damage").items():
        groups = {}
        for f in collection["features"]:
            p = f["properties"]
            key = (p["sensedOn"], p["producedOn"], p["sourceLayer"])
            groups[key] = groups.get(key, 0) + 1
        for (sensed, produced, layer), count in groups.items():
            observations.append({"product": f"NGA {kind}", "acquired": sensed, "produced": produced,
                                 "published": publication_date_from_layer_name(layer), "count": count})
    shock = EVENT_CLOCK["mainShock"]
    rows = []
    for o in observations:
        acq, prod, pub = normalise_date(o["acquired"]), normalise_date(o["produced"]), normalise_date(o["published"])
        rows.append({"product": o["product"], "count": o["count"], "acquired": acq, "produced": prod, "published": pub,
                     "daysEventToAcquisition": days_between(shock, acq), "daysAcquisitionToProduction": days_between(acq, prod),
                     "daysProductionToPublication": days_between(prod, pub), "daysEventToPublication": days_between(shock, pub)})
    rows.sort(key=lambda r: str(r["acquired"]) if r["acquired"] is not None else "null")

    def lag(key):
        values = sorted(v for r in rows if r[key] is not None for v in [r[key]] * r["count"])
        if not values:
            return None
        return {"observations": len(values), "min": values[0], "median": values[len(values) // 2], "max": values[-1]}

    return {"event": EVENT_CLOCK, "rows": rows,
            "lags": {"eventToAcquisition": lag("daysEventToAcquisition"), "acquisitionToProduction": lag("daysAcquisitionToProduction"),
                     "productionToPublication": lag("daysProductionToPublication"), "eventToPublication": lag("daysEventToPublication")}}


# ---------------------------------------------------------------- figures

def draw_figures(points, by_district, raw_grid, copernicus, timeline):
    fig, ax = plt.subplots(figsize=(9, 4.5))
    table = pd.DataFrame([{"district": r["district"], **{k: r["counts"].get(k, 0) for k in UNOSAT_CLASSES}} for r in by_district])
    colours = ["#fcbba1", "#fb6a4a", "#cb181d", "#67000d"]
    left = np.zeros(len(table))
    for klass, colour in zip(UNOSAT_CLASSES, colours):
        ax.barh(table["district"], table[klass], left=left, color=colour, label=klass, edgecolor="white", linewidth=1)
        left += table[klass].to_numpy()
    ax.invert_yaxis()
    ax.set_xlabel("damage sites recorded by UNOSAT")
    ax.set_title("UNOSAT damage sites per district (only districts the satellites examined)")
    ax.legend(loc="lower right", fontsize=8)
    save_figure(LAYER, "damage_by_district", fig)

    fig, ax = plt.subplots(figsize=(7, 7))
    cells = pd.DataFrame(raw_grid["cells"])
    sc = ax.scatter(cells["lon"], cells["lat"], s=cells["count"] * 1.5, c=cells["count"], cmap="YlOrRd", edgecolor="0.3", linewidth=0.3)
    plt.colorbar(sc, ax=ax, label="damage sites in the 1 km square")
    ax.set_xlabel("longitude")
    ax.set_ylabel("latitude")
    ax.set_title("Damage is concentrated: occupied 1 km squares, sized by count")
    save_figure(LAYER, "damage_hotspots_1km", fig)

    dose = pd.DataFrame(copernicus["doseResponse"]["bands"])
    fig, ax = plt.subplots(figsize=(8, 4.5))
    ax.bar(dose["mmi"].astype(str), dose["destroyedRatePercent"], color="#cb181d")
    for i, r in enumerate(dose.itertuples()):
        ax.text(i, r.destroyedRatePercent, f"{r.destroyedRatePercent}%\n({r.destroyed:,} of {r.structuresGraded:,})",
                ha="center", va="bottom", fontsize=8)
    ax.set_xlabel("modelled shaking (MMI contour)")
    ax.set_ylabel("destroyed, % of graded structures")
    ax.set_title("Copernicus: destroyed rate by shaking band (band = town; see the confound)")
    ax.set_ylim(0, dose["destroyedRatePercent"].max() * 1.35)
    save_figure(LAYER, "copernicus_dose_response", fig)

    rows = pd.DataFrame(timeline["rows"])
    fig, ax = plt.subplots(figsize=(9, 4.5))
    for i, r in enumerate(rows.itertuples()):
        y = i
        if r.daysEventToAcquisition is not None and not pd.isna(r.daysEventToAcquisition):
            ax.plot([0, r.daysEventToAcquisition], [y, y], color="0.8", linewidth=1)
            ax.scatter(r.daysEventToAcquisition, y, color="#2a9d8f", s=20, zorder=3)
        if r.published is not None and not pd.isna(r.daysEventToPublication):
            ax.scatter(r.daysEventToPublication, y, color="#e76f51", marker="s", s=20, zorder=3)
    ax.scatter([], [], color="#2a9d8f", label="image acquired")
    ax.scatter([], [], color="#e76f51", marker="s", label="layer published")
    ax.set_yticks(range(len(rows)), [f"{r.product} ({r.count})" for r in rows.itertuples()], fontsize=6)
    ax.set_xlabel("days after the main shock")
    ax.set_title("Four clocks: a damage date is when it was SEEN, not when it happened")
    ax.legend(fontsize=8)
    save_figure(LAYER, "observation_timeline", fig)


# ---------------------------------------------------------------- main

def main():
    section("STEP 1: reproduce UNOSAT's published counts")
    points = load_points()
    reproduction = reproduce_unosat_counts(points)
    for k, v in reproduction["observed"].items():
        show(k, f"{v:,} (published {UNOSAT_PUBLISHED_COUNTS.get(k, 0):,})")
    show("reproduced", reproduction["reproduced"])

    section("STEP 2: tallies")
    by_confidence = tally(points["confidence"])
    by_sensor_date = tally(points["sensorDate"])
    by_area = tally(points["settlement"])
    field_validated = tally(points["fieldValidated"])
    show("confidence", by_confidence)
    show("imagery dates", len(by_sensor_date))
    show("analysis areas", len(by_area))

    section("STEP 3: district of every damage point")
    districts = load_districts()
    by_district, ledger, point_district = attribute_to_districts(points, districts)
    for r in by_district:
        show(r["district"], f"{r['count']:,}")
    show("placed by containment / nearest / unplaced", f"{ledger['contained']} / {ledger['placedByNearestBoundary']} / {ledger['unplaced']}")

    section("STEP 4: does a severity ranking survive a change of weights?")
    area_counts = {}
    for area, klass in zip(points["area"], points["damageClass"]):
        c = area_counts.setdefault(area, {})
        c[klass] = c.get(klass, 0) + 1
    rings = load_contour_rings()
    spatial, raw_grids = spatial_distribution(points, districts, rings)
    stability = {
        "districts": severity_rank_stability([{"id": r["district"], "counts": r["counts"]} for r in by_district]),
        "analysisAreas": severity_rank_stability([{"id": a, "counts": c} for a, c in area_counts.items()]),
        "gridCells": severity_rank_stability([{"id": c["id"], "counts": c["counts"]} for c in raw_grids[1000]["cells"]]),
    }
    for k, s in stability.items():
        show(k, f"{s['verdict']} (worst Spearman between schemes {s['worstSpearman']:.3f})")

    section("STEP 5: concentration on 1, 2 and 5 km squares")
    for g in spatial["grids"]:
        c = g["concentration"]
        show(f"{g['cellMetres']} m squares", f"{g['occupiedCells']:,} occupied, Gini {c['gini']:.3f}, busiest {c['maxCellCount']}")

    section("STEP 6: Copernicus - real damage rates")
    copernicus = copernicus_analysis(rings)
    show("structures / graded / destroyed", f"{copernicus['totals']['total']:,} / {copernicus['totals']['graded']:,} / {copernicus['totals']['destroyed']:,}")
    for b in copernicus["doseResponse"]["bands"]:
        show(f"MMI {b['mmi']}", f"{b['destroyedRatePercent']}% destroyed ({', '.join(b['areasOfInterest'])})")
    show("bands are different towns (confound)", copernicus["doseResponse"]["bandsAreDisjointByArea"])

    section("STEP 7: four clocks")
    timeline = observation_timeline(by_sensor_date)
    for k, v in timeline["lags"].items():
        if v:
            show(k, f"min {v['min']}, median {v['median']}, max {v['max']} days")

    section("STEP 8: why the products are not added together")
    nga_total = sum(len(c["features"]) for c in load_processed("nepal-2015-nga-infrastructure-damage").values())
    products = [
        {"product": "UNOSAT damage sites", "records": reproduction["total"], "hasDenominator": False, "vocabularySteps": 4},
        {"product": "Copernicus EMSR125 grading", "records": copernicus["totals"]["total"], "hasDenominator": True, "vocabularySteps": 2},
        {"product": "NGA infrastructure damage", "records": nga_total, "hasDenominator": False, "vocabularySteps": 1},
    ]
    for p in products:
        show(p["product"], f"{p['records']:,} records, denominator: {p['hasDenominator']}")

    results = {
        "unosat": {"reproduction": reproduction, "composition": composition(reproduction["observed"]),
                   "byConfidence": by_confidence, "bySensorDate": by_sensor_date, "byAnalysisArea": by_area,
                   "fieldValidated": field_validated, "byDistrict": by_district, "attributionLedger": ledger,
                   "classOrder": UNOSAT_CLASSES},
        "severityIndex": {"stability": stability, "verdict": stability["districts"]["verdict"]},
        "spatialDistribution": spatial,
        "copernicus": copernicus,
        "observationTimeline": timeline,
        "crossSource": {"products": {"products": products}},
    }
    save_csv(LAYER, "damage_by_district", pd.DataFrame([{"district": r["district"], "sites": r["count"],
                                                         **{k: r["counts"].get(k, 0) for k in UNOSAT_CLASSES}} for r in by_district]))
    save_csv(LAYER, "damage_hotspots_1km", pd.DataFrame(spatial["grids"][0]["topCells"]).drop(columns=["counts", "composition"]))
    save_csv(LAYER, "copernicus_by_area", pd.DataFrame(copernicus["grades"]).drop(columns=["grades"]))
    save_csv(LAYER, "observation_timeline", pd.DataFrame(timeline["rows"]))
    draw_figures(points, by_district, raw_grids[1000], copernicus, timeline)
    save_json(LAYER, "satellite_damage", {"results": results})
    return results


if __name__ == "__main__":
    main()
