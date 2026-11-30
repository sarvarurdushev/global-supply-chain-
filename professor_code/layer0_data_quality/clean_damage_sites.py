"""
LAYER 0 · DATA & QUALITY — preparing the damage dataset
Method and original code: Shakhriyor (team_original/shakhriyor/UNOSAT_preprocessing_by_Shakhriyor.py)

QUESTION
    Which damaged buildings can we analyse, and how strongly did the ground shake
    at each of them?

DATA
    * UNOSAT damage sites: 4,583 buildings marked as damaged on satellite images
      taken 26 April - 3 May 2015 (data/processed/nepal-2015-unosat-damage-sites.json).
    * USGS ShakeMap grid, Atlas v5 (2017): modelled shaking (MMI, PGA, PGV) on a
      regular grid of points about 3.3 km apart (downloaded by download_sources.py).

METHOD
    1. Load the 4,583 sites and number them site_00001 ... in file order.
    2. Remove the 95 "Possible Damage" sites: the analyst was not sure there was
       damage at all, so they cannot be compared with the three confirmed classes.
       They are saved to a separate file, not deleted.
    3. Read the ShakeMap grid (79,765 points).
    4. For every site, find the NEAREST grid point with the haversine formula
       (great-circle distance on a sphere of radius 6,371 km) and copy its MMI,
       PGA and PGV to the site. The grid point's number becomes the site's
       `shaking_cell_id`.
    5. Write the clean file and a quality report.

OUTPUT (outputs/layer0_data_quality/)
    UNOSAT_damage_shaking_clean.csv  4,488 sites with shaking values (used by layers 4 and 5)
    damage_excluded.csv              the 95 Possible Damage sites
    UNOSAT_quality_report.csv        counts, cells, match distances
    clean_damage_sites.json          summary for the app

CHANGES FROM THE ORIGINAL (the logic is the same; the result is identical)
    * Reads the original shapefile from the downloaded UNOSAT package instead of a CSV export.
    * Reads the grid's column names from its header instead of assuming the order
      (the 2020 ShakeMap lists MMI before PGA; the original order would mislabel it).
    * The quality report computes every count; the original had fallback values
      typed into the code (e.g. `category_counts.get('Destroyed', 2084)`).
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # lets us import `common`

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from common.datasets import load_unosat_original
from common.downloads import ensure
from common.files import save_csv, save_figure, save_json, section, show
from common.geo import EARTH_RADIUS_KM
from common.shakemap import read_grid

LAYER = "layer0_data_quality"
CONFIRMED_CLASSES = ["Destroyed", "Severe Damage", "Moderate Damage"]


def load_damage_sites():
    """Step 1 — the 4,583 UNOSAT sites from the original shapefile, numbered site_00001 ... in file order."""
    original = load_unosat_original()
    sites = pd.DataFrame(
        {
            "site_id": [f"site_{i + 1:05d}" for i in range(len(original))],
            "longitude": original.geometry.x,
            "latitude": original.geometry.y,
            "damage_label": original["Main_Damag"].str.strip(),
        }
    )
    show("UNOSAT sites loaded", len(sites))
    print(sites["damage_label"].value_counts().to_string())
    return sites


def exclude_possible_damage(sites):
    """Step 2 — set aside 'Possible Damage' (uncertain) and keep the three confirmed classes."""
    is_possible = sites["damage_label"].str.strip().str.lower() == "possible damage"
    excluded = sites[is_possible].copy()
    excluded["exclusion_reason"] = "Excluded category: Possible Damage"
    kept = sites[~is_possible & sites["damage_label"].isin(CONFIRMED_CLASSES)].copy()
    show("excluded as Possible Damage", len(excluded))
    show("kept (Destroyed, Severe, Moderate)", len(kept))
    return kept, excluded


def match_sites_to_shaking_grid(sites, grid, chunk_size=500):
    """Step 4 — give every site the shaking of its nearest ShakeMap grid point.

    Distances are great-circle (haversine) distances. Comparing each site with all
    79,765 grid points at once would need a very large table, so the sites are
    processed in chunks of 500.
    """
    site_lat = np.radians(sites["latitude"].to_numpy())[:, None]  # column vector: one row per site
    site_lon = np.radians(sites["longitude"].to_numpy())[:, None]
    grid_lat = np.radians(grid["LAT"].to_numpy())  # row vector: one column per grid point
    grid_lon = np.radians(grid["LON"].to_numpy())

    nearest, distance_km = [], []
    for start in range(0, len(sites), chunk_size):
        lat1, lon1 = site_lat[start : start + chunk_size], site_lon[start : start + chunk_size]
        a = np.sin((grid_lat - lat1) / 2) ** 2 + np.cos(lat1) * np.cos(grid_lat) * np.sin((grid_lon - lon1) / 2) ** 2
        d = 2 * EARTH_RADIUS_KM * np.arcsin(np.sqrt(np.clip(a, 0, 1)))  # km, one row per site
        nearest.extend(d.argmin(axis=1))  # position of the closest grid point
        distance_km.extend(d.min(axis=1))  # and how far away it is

    matched = sites.copy()
    matched["shaking_cell_id"] = [f"cell_{k + 1:05d}" for k in nearest]  # cell_N = N-th line of grid.xml
    matched["match_distance_km"] = distance_km
    for column in ["MMI", "PGA", "PGV"]:
        matched[column] = grid[column].to_numpy()[nearest]
    return matched


def quality_report(original_count, excluded, clean):
    """Step 5 — the numbers a reader needs to trust the clean file."""
    counts = clean["damage_label"].value_counts()
    d = clean["match_distance_km"]
    rows = [
        ("Original UNOSAT Observations", original_count),
        ("Excluded (Possible Damage)", len(excluded)),
        ("Additional Removals (Missing/Invalid)", original_count - len(excluded) - len(clean)),
        ("Final Clean Observation Count", len(clean)),
        ("Destroyed Count", int(counts.get("Destroyed", 0))),
        ("Severe Damage Count", int(counts.get("Severe Damage", 0))),
        ("Moderate Damage Count", int(counts.get("Moderate Damage", 0))),
        ("Missing Values in Required Columns", int(clean[["longitude", "latitude", "damage_label", "MMI", "PGA", "PGV"]].isna().sum().sum())),
        ("Duplicate Coordinates", int(clean.duplicated(["longitude", "latitude"]).sum())),
        ("Unique Matched Shaking Cells", clean["shaking_cell_id"].nunique()),
        ("Min Matching Distance (km)", round(float(d.min()), 4)),
        ("Mean Matching Distance (km)", round(float(d.mean()), 4)),
        ("Max Matching Distance (km)", round(float(d.max()), 4)),
    ]
    return pd.DataFrame(rows, columns=["metric", "value"])


def draw_figures(original_count, excluded, clean, grid):
    """A funnel of the cleaning steps and a map of a few sites joined to their grid point."""
    fig, (left, right) = plt.subplots(1, 2, figsize=(13, 4.8), width_ratios=[1, 1.3])

    steps = ["UNOSAT sites", "minus Possible Damage", "matched to a\nshaking cell"]
    values = [original_count, original_count - len(excluded), len(clean)]
    bars = left.barh(steps[::-1], values[::-1], color=["#2a9d8f", "#e9c46a", "#264653"])
    left.bar_label(bars, labels=[f"{v:,}" for v in values[::-1]], padding=4)
    left.set_xlim(0, original_count * 1.2)
    left.set_title("Preparing the damage file")
    left.spines[["top", "right"]].set_visible(False)

    # Zoom on the busiest cell: each site joined by a line to the grid point it was matched to.
    busiest = clean["shaking_cell_id"].value_counts().index[0]
    row = int(busiest.split("_")[1]) - 1
    cx, cy = grid.loc[row, "LON"], grid.loc[row, "LAT"]
    zoom = 0.06
    near = grid[(grid["LON"].sub(cx).abs() < zoom) & (grid["LAT"].sub(cy).abs() < zoom)]
    sample = clean[(clean["longitude"].sub(cx).abs() < zoom) & (clean["latitude"].sub(cy).abs() < zoom)].sample(
        n=min(60, len(clean)), random_state=2015
    )
    for _, s in sample.iterrows():
        g = grid.loc[int(s["shaking_cell_id"].split("_")[1]) - 1]
        right.plot([s["longitude"], g["LON"]], [s["latitude"], g["LAT"]], color="#e76f51", linewidth=0.7)
    right.scatter(near["LON"], near["LAT"], s=120, marker="s", facecolor="none", edgecolor="#6c757d", label="ShakeMap grid point")
    right.scatter(sample["longitude"], sample["latitude"], s=10, color="#e76f51", label="damage site -> nearest point")
    right.set_aspect("equal")
    right.set_title(f"Nearest grid point (zoom on {busiest})")
    right.legend(loc="lower left", fontsize=8)
    return fig


def main():
    section("STEP 1: Load the UNOSAT damage sites")
    sites = load_damage_sites()

    section("STEP 2: Set aside 'Possible Damage'")
    kept, excluded = exclude_possible_damage(sites)

    section("STEP 3: Read the 2017 USGS ShakeMap grid")
    header, grid = read_grid(ensure("shakemap_grid_2017"))
    show("event / version / processed", f"{header['event_id']} / v{header['version']} / {header['processed']}")
    show("grid points", len(grid))
    show("columns (read from the header)", " ".join(grid.columns))

    section("STEP 4: Match every site to its nearest grid point")
    clean = match_sites_to_shaking_grid(kept, grid)
    show("distinct shaking cells used", clean["shaking_cell_id"].nunique())
    show("match distance min / mean / max (km)", f"{clean.match_distance_km.min():.4f} / {clean.match_distance_km.mean():.4f} / {clean.match_distance_km.max():.4f}")

    section("STEP 5: Save the clean file and the quality report")
    columns = ["site_id", "longitude", "latitude", "damage_label", "MMI", "PGA", "PGV", "shaking_cell_id", "match_distance_km"]
    save_csv(LAYER, "UNOSAT_damage_shaking_clean", clean[columns])
    save_csv(LAYER, "damage_excluded", excluded)
    report = quality_report(len(sites), excluded, clean)
    save_csv(LAYER, "UNOSAT_quality_report", report)
    print(report.to_string(index=False))
    save_figure(LAYER, "damage_file_preparation", draw_figures(len(sites), excluded, clean, grid))

    summary = {
        "author": "Shakhriyor",
        "shakemap": {k: header[k] for k in ["event_id", "version", "processed", "nlon", "nlat"]},
        "gridPoints": len(grid),
        "originalSites": len(sites),
        "excludedPossible": len(excluded),
        "cleanSites": len(clean),
        "byClass": clean["damage_label"].value_counts().reindex(CONFIRMED_CLASSES).to_dict(),
        "cells": clean["shaking_cell_id"].nunique(),
        "matchDistanceKm": {
            "min": round(float(clean.match_distance_km.min()), 3),
            "mean": round(float(clean.match_distance_km.mean()), 3),
            "max": round(float(clean.match_distance_km.max()), 3),
        },
        "sitesPerCell": {
            "median": float(clean["shaking_cell_id"].value_counts().median()),
            "max": int(clean["shaking_cell_id"].value_counts().max()),
        },
    }
    save_json(LAYER, "clean_damage_sites", summary)
    return summary


if __name__ == "__main__":
    main()
