"""
LAYER 0 · DATA & QUALITY — where every number comes from, and are the inputs sound?
Method and original code: Madaminov Sardorbek (team_original/sardorbek/BP_sardor_02.ipynb, Parts 1-4b)

QUESTION
    Before any analysis: who published each dataset, under which licence, when was
    it made, and do the files contain what they claim (complete, valid, in the
    right coordinate system)?

DATA
    * The registry record of every dataset used (data/registry/*.json).
    * The 75 districts of 2015, WorldPop 2015 (100 m) and both USGS ShakeMap grids.

METHOD
    1. Build one source table: publisher, URL, licence, redistribution, retrieved.
    2. Districts: 75 rows, no missing or repeated names, valid polygons, the
       pre-2017 structure (Rukum and Nawalparasi still one district each).
    3. WorldPop: coordinate system, cell size, the no-data value (-99999 means
       "outside Nepal", NOT zero people), negative or missing cells, total people.
    4. ShakeMap grids: rows = columns x rows of the grid, no missing values, MMI
       between 1 and 10; then keep only the grid points INSIDE Nepal's border
       (a rectangle around Nepal would also include India and China).

OUTPUT (outputs/layer0_data_quality/)
    data_sources.csv, geographic_checks.csv, data_sources_and_checks.json
    figures/layer0_data_quality/nepal_shaking_map_2017.png

CHANGES FROM THE ORIGINAL
    * Districts are OCHA COD-AB (redistributable) instead of GADM 2.8 (not
      redistributable). Point counts "inside Nepal" therefore differ slightly.
    * The 2020 ShakeMap grid used by the app is checked as well.
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # lets us import `common`

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import rasterio
from shapely.geometry import shape

from common.datasets import load_districts
from common.downloads import SOURCES, ensure
from common.files import save_csv, save_figure, save_json, section, show
from common.geo import points_in_polygon
from common.paths import REGISTRY
from common.shakemap import read_grid

LAYER = "layer0_data_quality"
EARTHQUAKE_DATE = pd.Timestamp("2015-04-25")
report = []  # rows of the geographic checks report


def note(section_name, item, result, status, evidence=""):
    """One line of the report. status: completed check / documented / assumption / limitation."""
    report.append({"section": section_name, "item": item, "result": result, "status": status, "evidence_or_note": evidence})
    print(f"  [{status}] {item}: {result}")


def build_source_table():
    """Step 1 — one row per dataset, from the registry plus the three downloaded files."""
    rows = []
    for path in sorted(REGISTRY.glob("*.json")):
        r = json.loads(path.read_text(encoding="utf-8"))
        rows.append({
            "dataset": r.get("datasetName"),
            "publisher": r.get("publisher"),
            "url": r.get("sourceUrl"),
            "licence": r.get("license"),
            "redistribution": r.get("redistribution"),
            "retrieved": r.get("retrievedAt"),
        })
    for key, s in SOURCES.items():
        rows.append({"dataset": s["what"], "publisher": "see URL", "url": s["url"], "licence": s["licence"],
                     "redistribution": "downloaded on demand, not committed", "retrieved": "on demand"})
    table = pd.DataFrame(rows)
    show("datasets documented", len(table))
    return table


def check_districts(districts):
    """Step 2 — the 75 districts of 2015."""
    names = [f["properties"]["district"] for f in districts]
    invalid = [f["properties"]["district"] for f in districts if not shape(f["geometry"]).is_valid]
    note("boundaries", "Number of districts", len(districts), "completed check", "expected 75")
    note("boundaries", "Missing / duplicate names", f"{sum(n is None for n in names)} / {len(names) - len(set(names))}", "completed check", "0 / 0 is good")
    note("boundaries", "Invalid polygons", f"{len(invalid)} ({', '.join(invalid)})" if invalid else 0,
         "limitation" if invalid else "completed check",
         "a tiny self-intersection where two 2017 halves were merged back into one 2015 district; repairing it changes the area by about 0.01 %")
    note("boundaries", "Older structure (Rukum, Nawalparasi unsplit)", "Rukum" in names and "Nawalparasi" in names, "completed check", "split in 2017")
    note("boundaries", "Source", "OCHA COD-AB, current divisions merged back to the 75 of 2015, simplified to 100 m", "documented",
         "GADM 2.8 (the team's file) may not be redistributed")


def check_worldpop(districts):
    """Step 3 — the WorldPop 2015 raster (people per ~100 m cell)."""
    with rasterio.open(ensure("worldpop_2015_100m")) as src:
        pop = src.read(1)
        nodata, crs, res, bounds = src.nodata, src.crs, src.res, src.bounds
    valid = pop[pop != nodata].astype("float64")  # -99999 = outside Nepal, never "zero people"
    total = float(valid.sum())
    note("worldpop", "CRS / cell size", f"{crs} / {res[0]:.6f} deg (~100 m)", "completed check")
    note("worldpop", "Valid / no-data cells", f"{valid.size:,} / {pop.size - valid.size:,}", "completed check", f"no-data value {nodata}")
    note("worldpop", "Negative / NaN cells", f"{int((valid < 0).sum())} / {int(np.isnan(pop).sum())}", "completed check", "0 / 0 is good")
    note("worldpop", "Estimated total population (valid cells)", f"{total:,.0f}", "completed check", "about 27 million expected")
    note("worldpop", "Largest single cell", f"{valid.max():.1f} people", "completed check", "plausible for a dense city block")
    left, bottom, right, top = np.array([shape(f["geometry"]).bounds for f in districts]).T
    covers = bounds.left <= left.min() + 0.01 and bounds.right >= right.max() - 0.01 and bounds.bottom <= bottom.min() + 0.01 and bounds.top >= top.max() - 0.01
    note("worldpop", "Raster covers every district", covers, "completed check")
    note("worldpop", "Adjustment", "UN-adjusted (file 'UNadj')", "documented")
    return total


def points_inside_nepal(grid, districts):
    """True for every grid point inside one of the 75 district polygons."""
    inside = np.zeros(len(grid), dtype=bool)
    for f in districts:
        inside |= points_in_polygon(grid["LON"], grid["LAT"], f["geometry"])
    return inside


def check_grid(name, key, districts):
    """Step 4 — one ShakeMap grid: complete, sensible, and which points fall inside Nepal."""
    header, grid = read_grid(ensure(key))
    lon_min, lat_min, lon_max, lat_max = (min(shape(f["geometry"]).bounds[0] for f in districts),
                                          min(shape(f["geometry"]).bounds[1] for f in districts),
                                          max(shape(f["geometry"]).bounds[2] for f in districts),
                                          max(shape(f["geometry"]).bounds[3] for f in districts))
    in_rectangle = grid["LON"].between(lon_min, lon_max) & grid["LAT"].between(lat_min, lat_max)
    inside = points_inside_nepal(grid, districts)
    note("usgs", f"{name}: event / version / processed", f"{header['event_id']} / v{header['version']} / {header['processed']}", "documented", "grid.xml header")
    note("usgs", f"{name}: rows = nlon x nlat", f"{len(grid):,} = {header['nlon']} x {header['nlat']}", "completed check")
    note("usgs", f"{name}: missing values", int(grid.isna().sum().sum()), "completed check", "0 is good")
    note("usgs", f"{name}: MMI between 1 and 10 everywhere", bool(grid["MMI"].between(1, 10).all()), "completed check")
    note("usgs", f"{name}: points inside Nepal's rectangle (old method)", f"{int(in_rectangle.sum()):,}", "completed check", "also covers India and China")
    note("usgs", f"{name}: points inside Nepal's border", f"{int(inside.sum()):,}", "completed check",
         f"MMI inside Nepal {grid.loc[inside, 'MMI'].min():.2f} to {grid.loc[inside, 'MMI'].max():.2f}")
    return header, grid, inside


def draw_shaking_map(header, grid, inside, districts):
    """Sardorbek's map: ShakeMap MMI at the grid points inside Nepal's border, with the epicentre."""
    fig, ax = plt.subplots(figsize=(10, 5.5))
    pts = grid[inside]
    dots = ax.scatter(pts["LON"], pts["LAT"], c=pts["MMI"], cmap="YlOrRd", s=6, vmin=3, vmax=9)
    for f in districts:
        for poly in [f["geometry"]["coordinates"]] if f["geometry"]["type"] == "Polygon" else f["geometry"]["coordinates"]:
            ring = np.asarray(poly[0])
            ax.plot(ring[:, 0], ring[:, 1], color="0.45", linewidth=0.3)
    ax.plot(header["epicentre_lon"], header["epicentre_lat"], marker="*", color="black", markersize=14, linestyle="none",
            label=f"Epicentre (M{header['magnitude']})")
    fig.colorbar(dots, ax=ax, label="Shaking intensity (MMI)", shrink=0.8)
    ax.set_title(f"USGS ShakeMap v{header['version']} ({header['processed'][:4]}): MMI at {int(inside.sum()):,} grid points inside Nepal")
    ax.set_aspect("equal")
    ax.legend(loc="lower left")
    return fig


def main():
    section("STEP 1: Document every data source")
    sources = build_source_table()
    save_csv(LAYER, "data_sources", sources)
    districts = load_districts()

    section("STEP 2: Check the district boundaries")
    check_districts(districts)

    section("STEP 3: Check the WorldPop 2015 raster")
    total_pop = check_worldpop(districts)

    section("STEP 4: Check both ShakeMap grids and keep the points inside Nepal")
    h17, g17, in17 = check_grid("2017 grid (team)", "shakemap_grid_2017", districts)
    h20, g20, in20 = check_grid("2020 grid (app)", "shakemap_grid_2020", districts)
    save_figure(LAYER, "nepal_shaking_map_2017", draw_shaking_map(h17, g17, in17, districts))

    table = pd.DataFrame(report)
    save_csv(LAYER, "geographic_checks", table)
    summary = {
        "author": "Madaminov Sardorbek",
        "sources": len(sources),
        "districts": len(districts),
        "worldpopTotal": round(total_pop),
        "grid2017": {"points": len(g17), "insideNepal": int(in17.sum()), "version": h17["version"], "processed": h17["processed"],
                     "spacingDeg": round(h17["lon_step"], 4), "depthKm": h17["depth_km"]},
        "grid2020": {"points": len(g20), "insideNepal": int(in20.sum()), "version": h20["version"], "processed": h20["processed"],
                     "spacingDeg": round(h20["lon_step"], 4), "depthKm": h20["depth_km"]},
        "reportStatus": table["status"].value_counts().to_dict(),
    }
    save_json(LAYER, "data_sources_and_checks", summary)
    return summary


if __name__ == "__main__":
    main()
