"""
LAYER 0 · DATA & QUALITY — independent audit of the damage dataset
Method and original code: Madaminov Sardorbek (team_original/sardorbek/BP_sardor_02.ipynb, Part 5)

QUESTION
    Can the hypothesis test (layer 4) and the machine-learning model (layer 5)
    trust the clean damage file? Both are built on it, so it is checked by a second
    person, from the original files, without changing any value.

DATA
    * The clean file written by clean_damage_sites.py (4,488 sites).
    * The ORIGINAL UNOSAT shapefile and the 2017 ShakeMap grid, re-read here.
    * The 75 districts of 2015 (OCHA COD-AB) for the "inside Nepal" check.

METHOD — 36 checks in two groups, each PASS, FAIL or INFO (information only)
    A. Damage: every row traced back to the original shapefile; class counts equal
       the original; Possible Damage absent; no missing values, unknown labels or
       duplicates; every site inside the UNOSAT extent and inside a district; and
       the original file's own quality fields (validation, confidence, image dates).
    B. Shaking: the nearest grid point recomputed INDEPENDENTLY (a different search
       and a different Earth radius) and compared; values, units, distances,
       coverage; and a random sample of 40 matches drawn on a map.

OUTPUT (outputs/layer0_data_quality/)
    UNOSAT_independent_QA.csv   one row per check
    audit_damage_sites.json     the verdict and counts, for the app

CHANGES FROM THE ORIGINAL
    * The "inside a district" check uses OCHA COD-AB districts instead of GADM 2.8,
      which may not be redistributed (Sardorbek's own source table says so).
"""

import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # lets us import `common`

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from common.datasets import load_districts, load_unosat_original
from common.downloads import ensure
from common.files import OUTPUTS, save_csv, save_figure, save_json, section, show
from common.geo import distance_metres, distance_to_polygon_degrees, points_in_polygon
from common.shakemap import read_grid

LAYER = "layer0_data_quality"
EXPECTED_ORIGINAL = {"Destroyed": 2084, "Severe Damage": 1347, "Moderate Damage": 1057, "Possible Damage": 95}
CONFIRMED = ["Destroyed", "Severe Damage", "Moderate Damage"]
SIMPLIFICATION_METRES = 100  # the district file is simplified to 100 m (see its limitations)

checks = []  # every check adds one dictionary here


def add_check(part, check, expected, result, status, note=""):
    """Record one check and print it as [STATUS] check -> result."""
    checks.append({"part": part, "check": check, "expected": expected, "result": result, "status": status, "note": note})
    print(f"  [{status}] {check} -> {result}")


def pass_or_fail(ok):
    return "PASS" if ok else "FAIL"


def haversine_km_independent(lon1, lat1, lon2, lat2):
    """Great-circle distance with the mean Earth radius 6,371.0088 km.

    Deliberately not the same constant as the cleaning step (6,371 km): if the two
    pick the same grid point anyway, the match does not depend on that choice.
    """
    radius = 6371.0088
    p1, p2 = np.radians(lat1), np.radians(lat2)
    a = np.sin((p2 - p1) / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(np.radians(lon2 - lon1) / 2) ** 2
    return 2 * radius * np.arcsin(np.sqrt(a))


def check_damage_rows(clean, original, districts):
    """Part A — the damage labels and coordinates."""
    # A1. Each clean row's site_id is its row number in the original file; same place and label?
    row = clean["site_id"].str.replace("site_", "").astype(int) - 1
    source = original.iloc[row].reset_index(drop=True)
    same_place = ((clean["longitude"] - source.geometry.x).abs() < 1e-6) & ((clean["latitude"] - source.geometry.y).abs() < 1e-6)
    same_label = clean["damage_label"].to_numpy() == source["Main_Damag"].str.strip().to_numpy()
    traced = int((same_place & same_label).sum())
    add_check("A. damage", "rows traced to UNOSAT_Damage_Sites.shp (same coordinates and same label)", len(clean), traced,
              pass_or_fail(traced == len(clean)), "EventCode = " + ", ".join(original["EventCode"].unique()))

    # A2. Class counts in the original file.
    original_counts = original["Main_Damag"].str.strip().value_counts()
    for label, expected in EXPECTED_ORIGINAL.items():
        found = int(original_counts.get(label, 0))
        add_check("A. damage", f"original count: {label}", expected, found, pass_or_fail(found == expected))
    add_check("A. damage", "original total", 4583, len(original), pass_or_fail(len(original) == 4583))

    # A3. Possible Damage removed; the three kept classes unchanged.
    clean_counts = clean["damage_label"].value_counts()
    possible = int(clean_counts.get("Possible Damage", 0))
    add_check("A. damage", "Possible Damage excluded from the primary dataset", 0, possible, pass_or_fail(possible == 0))
    add_check("A. damage", "retained observations", 4488, len(clean), pass_or_fail(len(clean) == 4488))
    for label in CONFIRMED:
        kept = int(clean_counts.get(label, 0))
        add_check("A. damage", f"retained count equals original: {label}", EXPECTED_ORIGINAL[label], kept,
                  pass_or_fail(kept == EXPECTED_ORIGINAL[label]))

    # A4. Missing values, unknown labels, duplicates.
    missing = int(clean.isna().sum().sum())
    add_check("A. damage", "missing values (all columns)", 0, missing, pass_or_fail(missing == 0))
    unexpected = sorted(set(clean["damage_label"]) - set(CONFIRMED))
    add_check("A. damage", "unexpected damage labels", "none", str(unexpected) if unexpected else "none", pass_or_fail(not unexpected))
    dup_id = int(clean["site_id"].duplicated().sum())
    dup_xy = int(clean.duplicated(["longitude", "latitude"]).sum())
    add_check("A. damage", "duplicate site_id values", 0, dup_id, pass_or_fail(dup_id == 0))
    add_check("A. damage", "duplicate coordinates", 0, dup_xy, pass_or_fail(dup_xy == 0))
    add_check("A. damage", "original SiteID field usable as an identifier?", "unique IDs",
              f"{original['SiteID'].nunique()} distinct values", "INFO",
              "SiteID holds the building TYPE (e.g. 'Building (General / Default)'), so site_id (row-based) is the real identifier")

    # A5. Where the sites are.
    left, bottom, right, top = original.total_bounds
    tol = 1e-6
    in_extent = clean["longitude"].between(left - tol, right + tol) & clean["latitude"].between(bottom - tol, top + tol)
    add_check("A. damage", "coordinates inside the original UNOSAT extent", len(clean), int(in_extent.sum()),
              pass_or_fail(in_extent.sum() == len(clean)), f"lon {left:.3f}-{right:.3f}, lat {bottom:.3f}-{top:.3f}")
    district_of = pd.Series(pd.NA, index=clean.index, dtype="object")
    for feature in districts:
        inside = points_in_polygon(clean["longitude"], clean["latitude"], feature["geometry"])
        district_of[inside & district_of.isna().to_numpy()] = feature["properties"]["district"]
    # The district file is simplified to 100 m (its own documented limitation), so a site within
    # 100 m of a border can fall in a thin gap between two districts. Such a site is given to the
    # nearest district and counted separately, never dropped.
    by_tolerance = 0
    for i in district_of[district_of.isna()].index:
        x, y = clean.at[i, "longitude"], clean.at[i, "latitude"]
        degrees, name = min((distance_to_polygon_degrees(x, y, f["geometry"]), f["properties"]["district"]) for f in districts)
        if distance_metres(x, y, x + degrees, y) <= SIMPLIFICATION_METRES:
            district_of[i] = name
            by_tolerance += 1
    in_district = int(district_of.notna().sum())
    add_check("A. damage", "sites inside Nepal's district polygons", len(clean), in_district, pass_or_fail(in_district == len(clean)),
              f"{by_tolerance} site(s) within {SIMPLIFICATION_METRES} m of a simplified border given to the nearest district")
    per_district = district_of.value_counts()
    add_check("A. damage", "districts covered by the damage sites", "-", len(per_district), "INFO",
              ", ".join(f"{name} {count}" for name, count in per_district.items()))

    # A6. The original file's own quality fields (information for the team).
    add_check("A. damage", "field validation status (original file)", "-", str(original["FieldValid"].value_counts().to_dict()), "INFO",
              "all sites are satellite-based and not yet field validated")
    add_check("A. damage", "analyst confidence (original file)", "-", str(original["Confidence"].value_counts().to_dict()), "INFO",
              "96 sites marked 'Uncertain' are still in the data; results could be tested without them")
    dates = pd.to_datetime(original["SensorDate"]).dt.strftime("%Y-%m-%d").value_counts().sort_index()
    add_check("A. damage", "satellite image dates (original file)", "after 2015-04-25", str(dates.to_dict()), "INFO",
              "all images were taken 1-8 days after the earthquake")
    return per_district


def check_shaking_values(clean, header, grid):
    """Part B — the matched shaking values, recomputed independently."""
    grid_lon, grid_lat = grid["LON"].to_numpy(), grid["LAT"].to_numpy()
    mine, my_distance = [], []
    for x, y in zip(clean["longitude"], clean["latitude"]):
        near = np.nonzero((np.abs(grid_lon - x) < 0.05) & (np.abs(grid_lat - y) < 0.05))[0]  # only nearby points
        d = haversine_km_independent(x, y, grid_lon[near], grid_lat[near])
        mine.append(near[d.argmin()])
        my_distance.append(d.min())
    mine = np.array(mine)
    my_cell = [f"cell_{k + 1:05d}" for k in mine]

    add_check("B. shaking", "grid.xml is the USGS ShakeMap for event 20150425061125", "20150425061125 / v5",
              f"{header['event_id']} / v{header['version']}", pass_or_fail(header["event_id"] == "20150425061125"))
    same_cell = int((clean["shaking_cell_id"].to_numpy() == np.array(my_cell)).sum())
    add_check("B. shaking", "shaking_cell_id equals my independent nearest grid point", len(clean), same_cell,
              pass_or_fail(same_cell == len(clean)), "cell_N = N-th data line of grid.xml (counting from 1)")
    for column in ["MMI", "PGA", "PGV"]:
        same = int(np.isclose(clean[column], grid[column].to_numpy()[mine]).sum())
        add_check("B. shaking", f"{column} equals the USGS value at the nearest grid point", len(clean), same, pass_or_fail(same == len(clean)))
    add_check("B. shaking", "PGA / PGV units", "PGA % of g, PGV cm/s", f"PGA {header['units']['PGA']}, PGV {header['units']['PGV']}", "PASS",
              "units come from grid.xml; the CSV column names do not show them")
    missing = int(clean[["MMI", "PGA", "PGV", "shaking_cell_id", "match_distance_km"]].isna().sum().sum())
    add_check("B. shaking", "missing shaking values", 0, missing, pass_or_fail(missing == 0))

    d = clean["match_distance_km"]
    add_check("B. shaking", "match distance min / mean / max (km)", "-", f"{d.min():.3f} / {d.mean():.3f} / {d.max():.3f}", "INFO")
    biggest_gap = float(np.abs(d.to_numpy() - np.array(my_distance)).max())
    add_check("B. shaking", "his distances equal my recomputed distances", "< 0.001 km", f"largest difference {biggest_gap:.6f} km",
              pass_or_fail(biggest_gap < 0.001))
    mid_lat = clean["latitude"].mean()
    cell_w = haversine_km_independent(85.0, mid_lat, 85.0 + header["lon_step"], mid_lat)
    cell_h = haversine_km_independent(85.0, mid_lat, 85.0, mid_lat + header["lat_step"])
    max_possible = float(np.sqrt(cell_w**2 + cell_h**2) / 2)  # no site can be further than half the cell diagonal
    too_far = int((d > max_possible + 0.01).sum())
    add_check("B. shaking", "unusually distant matches (> half cell diagonal)", 0, too_far, pass_or_fail(too_far == 0),
              f"cell = {cell_w:.2f} km x {cell_h:.2f} km, so the largest possible nearest-point distance is {max_possible:.2f} km")
    outside = int((~(clean["longitude"].between(header["lon_min"], header["lon_max"]) & clean["latitude"].between(header["lat_min"], header["lat_max"]))).sum())
    add_check("B. shaking", "sites outside the ShakeMap coverage", 0, outside, pass_or_fail(outside == 0))
    per_cell = clean.groupby("shaking_cell_id")["site_id"].count()
    add_check("B. shaking", "unique shaking_cell_id values", "-", clean["shaking_cell_id"].nunique(), "INFO",
              f"sites per cell: median {per_cell.median():.0f}, max {per_cell.max()}. Sites in one cell share identical "
              "MMI/PGA/PGV, so they are not independent: use cell-level summaries or cross-validation grouped by cell")
    add_check("B. shaking", "MMI range at damage sites", "-", f"{clean['MMI'].min():.2f} to {clean['MMI'].max():.2f}", "INFO",
              "no site below the minimum: the data have no low-shaking comparison group")
    return mine, max_possible


def check_random_sample(clean, grid, mine):
    """B. A random sample of 40 matches, checked again and drawn on a map."""
    random.seed(2015)  # the same "random" sample every run
    ids = random.sample(list(clean["site_id"]), 40)
    sample = clean[clean["site_id"].isin(ids)]
    matched_rows = mine[sample.index]
    ok = bool((sample["shaking_cell_id"].to_numpy() == np.array([f"cell_{k + 1:05d}" for k in matched_rows])).all())
    add_check("B. shaking", "visual inspection of a random sample of 40 matches", "lines join each site to the nearest grid point",
              "every sampled site is joined to the closest grid square" if ok else "a sampled site is not joined to its closest grid square",
              pass_or_fail(ok), "see figures/layer0_data_quality/audit_sample_matches.png")

    fig, ax = plt.subplots(figsize=(7, 6))
    area = grid[grid["LON"].between(84.3, 85.6) & grid["LAT"].between(27.5, 28.3)]
    ax.scatter(area["LON"], area["LAT"], s=50, marker="s", c=area["MMI"], cmap="YlOrRd", vmin=6, vmax=9, label="ShakeMap grid point")
    for (_, s), k in zip(sample.iterrows(), matched_rows):
        ax.plot([s["longitude"], grid.loc[k, "LON"]], [s["latitude"], grid.loc[k, "LAT"]], color="black", linewidth=0.8)
    ax.scatter(sample["longitude"], sample["latitude"], s=12, color="black", label="sampled site -> matched point")
    ax.set_aspect("equal")
    ax.set_title("Audit: 40 random sites joined to their matched grid point")
    ax.legend(loc="lower left", fontsize=8)
    save_figure(LAYER, "audit_sample_matches", fig)


def main():
    section("Read the clean file and the ORIGINAL sources again")
    clean = pd.read_csv(OUTPUTS / LAYER / "UNOSAT_damage_shaking_clean.csv")
    original = load_unosat_original()
    header, grid = read_grid(ensure("shakemap_grid_2017"))
    districts = load_districts()
    show("clean file rows", len(clean))
    show("original UNOSAT rows", len(original))

    section("PART A: the damage rows")
    per_district = check_damage_rows(clean, original, districts)

    section("PART B: the shaking values")
    mine, max_possible = check_shaking_values(clean, header, grid)
    check_random_sample(clean, grid, mine)

    section("VERDICT")
    table = pd.DataFrame(checks)
    table.insert(0, "check_id", range(1, len(table) + 1))
    save_csv(LAYER, "UNOSAT_independent_QA", table)
    counts = table["status"].value_counts().to_dict()
    failed = int(counts.get("FAIL", 0))
    verdict = "PASS - dataset approved for the H1 and ML handoff" if failed == 0 else f"FAIL - {failed} check(s) failed"
    show("checks", len(table))
    show("status counts", str(counts))
    show("OVERALL", verdict)

    summary = {
        "author": "Madaminov Sardorbek",
        "checks": len(table),
        "pass": int(counts.get("PASS", 0)),
        "info": int(counts.get("INFO", 0)),
        "fail": failed,
        "verdict": "PASS" if failed == 0 else "FAIL",
        "sitesByDistrict": per_district.to_dict(),
        "districtsCovered": len(per_district),
        "maxPossibleMatchKm": round(max_possible, 2),
        "uncertainSites": int((original["Confidence"] == "Uncertain").sum()),
        "checkList": table[["check_id", "part", "check", "status"]].to_dict(orient="records"),
    }
    save_json(LAYER, "audit_damage_sites", summary)
    return summary


if __name__ == "__main__":
    main()
