"""
LAYER 2 · POPULATION EXPOSURE — people per shaking band, pixel by pixel
Method and original code: Madaminov Sardorbek (team_original/sardorbek/BP_sardor_02.ipynb, Part 6)

QUESTION
    How many people lived where the shaking reached each intensity — for all of
    Nepal and for every one of its 75 districts?
    ("Exposed" only means people lived where that shaking happened. It does not
    mean they were injured, displaced or killed.)

DATA
    * WorldPop 2015: estimated people in every ~100 m cell (about 19.5 million
      populated cells).
    * USGS ShakeMap grid: MMI at points 0.033 deg apart (2017 grid; the 2020 grid
      is run as well, for the comparison in compare_methods.py).
    * The 75 districts of 2015.

METHOD
    1. "Paint" the 75 district polygons onto a grid exactly the size of the
       WorldPop raster: every pixel gets the number of the district that contains
       its centre (rasterio.features.rasterize). No pixel is counted twice.
    2. Every pixel takes the MMI of the ShakeMap square its centre falls in. That
       square is centred on the nearest grid point, so the lookup is just rounding
       (pixel position - grid origin) / grid spacing.
    3. Put every pixel in one band: below 6 | 6-7 | 7-8 | 8 and above (lower edge
       included, upper excluded), or "no shaking data" if it lies west of the grid.
    4. Add up people per district and band; check that no person is lost.
    5. Sensitivity: blend the 4 surrounding grid points instead (bilinear
       interpolation) and see how much the band totals move.

OUTPUT (outputs/layer2_population_exposure/)
    nepal_population_by_mmi_band.csv, nepal_district_population_exposure.csv
    exposure_grid.json (both grids, for the app and for compare_methods.py)

CHANGES FROM THE ORIGINAL
    * Districts are OCHA COD-AB (redistributable) instead of GADM 2.8.
    * The same calculation is also run on the 2020 grid.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # lets us import `common`

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import rasterio
from rasterio import features
from shapely.geometry import shape

from common.datasets import load_districts
from common.downloads import ensure
from common.files import save_csv, save_figure, save_json, section, show
from common.shakemap import read_grid

LAYER = "layer2_population_exposure"
# band name -> (lower edge included, upper edge excluded)
MMI_BANDS = {"below6": (0, 6), "6_7": (6, 7), "7_8": (7, 8), "8plus": (8, 10.1)}
BAND_ORDER = list(MMI_BANDS) + ["no_shaking_data"]


def read_population():
    """The WorldPop raster as a numpy grid, plus what is needed to locate its pixels."""
    with rasterio.open(ensure("worldpop_2015_100m")) as src:
        return src.read(1), src.transform, src.nodata


def district_raster(districts, shape_, transform):
    """Step 1 — every pixel gets the number (1..75) of the district containing its centre; 0 = none."""
    shapes = [(shape(f["geometry"]), i + 1) for i, f in enumerate(districts)]
    return features.rasterize(shapes, out_shape=shape_, transform=transform, fill=0, dtype="int16")


def pixel_table(pop, transform, nodata, district_id, districts):
    """One row per populated pixel inside a district: its row, column, district and people."""
    keep = (pop != nodata) & (district_id > 0)
    rows, cols = np.nonzero(keep)
    names = np.array([f["properties"]["district"] for f in districts])
    return rows, cols, pd.DataFrame({"district": names[district_id[rows, cols] - 1], "pop": pop[rows, cols].astype("float64")})


def assign_mmi(rows, cols, transform, header, grid):
    """Step 2 — the MMI of the ShakeMap square that each pixel centre falls in (NaN outside the grid)."""
    mmi_grid = grid["MMI"].to_numpy().reshape(header["nlat"], header["nlon"])  # rows run north -> south
    lon = transform.c + (cols + 0.5) * transform.a  # pixel centre longitude
    lat = transform.f + (rows + 0.5) * transform.e  # pixel centre latitude (transform.e is negative)
    c = np.rint((lon - header["lon_min"]) / header["lon_step"]).astype(int)
    r = np.rint((header["lat_max"] - lat) / header["lat_step"]).astype(int)
    on_grid = (c >= 0) & (c < header["nlon"]) & (r >= 0) & (r < header["nlat"])
    mmi = np.full(len(rows), np.nan)
    mmi[on_grid] = mmi_grid[r[on_grid], c[on_grid]]
    return mmi, lon, lat, mmi_grid


def band_of(mmi):
    """Step 3 — the band name of each MMI value."""
    band = np.full(mmi.shape, "no_shaking_data", dtype=object)
    for name, (low, high) in MMI_BANDS.items():
        band[(mmi >= low) & (mmi < high)] = name
    return band


def bilinear_mmi(lon, lat, header, mmi_grid):
    """Step 5 — MMI blended from the 4 grid points around each pixel (NaN outside the grid)."""
    fx = (lon - header["lon_min"]) / header["lon_step"]
    fy = (header["lat_max"] - lat) / header["lat_step"]
    c0, r0 = np.floor(fx).astype(int), np.floor(fy).astype(int)
    wx, wy = fx - c0, fy - r0
    inside = (c0 >= 0) & (c0 + 1 <= header["nlon"] - 1) & (r0 >= 0) & (r0 + 1 <= header["nlat"] - 1)
    c0, r0 = np.clip(c0, 0, header["nlon"] - 2), np.clip(r0, 0, header["nlat"] - 2)
    value = ((1 - wx) * (1 - wy) * mmi_grid[r0, c0] + wx * (1 - wy) * mmi_grid[r0, c0 + 1]
             + (1 - wx) * wy * mmi_grid[r0 + 1, c0] + wx * wy * mmi_grid[r0 + 1, c0 + 1])
    return np.where(inside, value, np.nan)


def district_table(cells, districts):
    """Step 4 — people per district and band, with totals, thresholds and shares."""
    band_pop = cells.pivot_table(index="district", columns="mmi_band", values="pop", aggfunc="sum", fill_value=0)
    band_pop = band_pop.reindex(columns=BAND_ORDER, fill_value=0)
    table = band_pop.copy()
    table.columns = ["pop_mmi_" + b for b in BAND_ORDER]
    table["total_population"] = table.sum(axis=1)
    table["pop_mmi7plus"] = table["pop_mmi_7_8"] + table["pop_mmi_8plus"]
    table["pop_mmi6plus"] = table["pop_mmi_6_7"] + table["pop_mmi7plus"]
    people_columns = ["pop_mmi_" + b for b in BAND_ORDER] + ["pop_mmi7plus", "pop_mmi6plus"]
    for col in people_columns:
        table[col.replace("pop_", "pct_")] = (table[col] / table["total_population"] * 100).round(1)
    for col in people_columns + ["total_population"]:
        table[col] = table[col].round().astype("int64")
    table["max_mmi_in_district"] = cells.groupby("district")["MMI"].max()
    table = table.reset_index()
    province = {f["properties"]["district"]: f["properties"]["province"] for f in districts}
    table.insert(0, "province", table["district"].map(province))
    return table.sort_values("pop_mmi7plus", ascending=False).reset_index(drop=True)


def exposure_for_grid(grid_key, pop, transform, nodata, district_id, districts):
    """Steps 2-5 for one ShakeMap grid. Returns the national table, the district table and the check."""
    header, grid = read_grid(ensure(grid_key))
    rows, cols, cells = pixel_table(pop, transform, nodata, district_id, districts)
    mmi, lon, lat, mmi_grid = assign_mmi(rows, cols, transform, header, grid)
    cells["MMI"] = mmi
    cells["mmi_band"] = band_of(mmi)

    national = cells.groupby("mmi_band")["pop"].sum().reindex(BAND_ORDER, fill_value=0).to_frame("people")
    national["pct_of_nepal"] = (national["people"] / national["people"].sum() * 100).round(1)
    national["people"] = national["people"].round().astype("int64")

    bilinear = bilinear_mmi(lon, lat, header, mmi_grid)
    sensitivity = []
    for band, (low, high) in MMI_BANDS.items():
        b = float(cells["pop"][(bilinear >= low) & (bilinear < high)].sum())
        n = int(national.loc[band, "people"])
        sensitivity.append({"band": band, "nearest": n, "bilinear": round(b), "differencePct": round((b - n) / n * 100, 1)})

    table = district_table(cells, districts)
    no_mmi = cells[cells["MMI"].isna()]
    return {
        "header": header,
        "national": national,
        "districts": table,
        "sensitivity": sensitivity,
        "noShakingData": {"people": round(float(no_mmi["pop"].sum())), "districts": sorted(no_mmi["district"].unique())},
        "peopleInDistricts": round(float(cells["pop"].sum())),
    }


def draw_exposure_maps(table, districts, header):
    """Sardorbek's two maps: people at MMI >= 7 per district, and the share of each district's people."""
    by_name = table.set_index("district")
    fig, axes = plt.subplots(1, 2, figsize=(16, 5.5))
    for ax, column, cmap_max, title, label in [
        (axes[0], "pop_mmi7plus", 500_000, "People living where shaking was MMI >= 7", "people (capped at 500 k)"),
        (axes[1], "pct_mmi7plus", 100, "Share of district population at MMI >= 7", "% of district"),
    ]:
        cmap = plt.get_cmap("Reds")
        for f in districts:
            value = by_name.loc[f["properties"]["district"], column]
            colour = cmap(min(value / cmap_max, 1.0))
            geoms = [f["geometry"]["coordinates"]] if f["geometry"]["type"] == "Polygon" else f["geometry"]["coordinates"]
            for poly in geoms:
                ring = np.asarray(poly[0])
                ax.fill(ring[:, 0], ring[:, 1], color=colour, edgecolor="white", linewidth=0.4)
        ax.plot(header["epicentre_lon"], header["epicentre_lat"], marker="*", color="black", markersize=12, linestyle="none")
        ax.set_title(title)
        ax.set_aspect("equal")
        ax.set_axis_off()
        fig.colorbar(plt.cm.ScalarMappable(cmap=cmap, norm=plt.Normalize(0, cmap_max)), ax=ax, label=label, shrink=0.7)
    fig.suptitle("Estimated population exposure, 25 April 2015 (WorldPop 2015 x USGS ShakeMap v5)")
    return fig


def draw_top10(table):
    """Bar chart: the 10 districts with the most people at MMI >= 7."""
    top = table.head(10).iloc[::-1]
    fig, ax = plt.subplots(figsize=(9, 5.5))
    ax.barh(top["district"], top["pop_mmi_7_8"] / 1000, color="#ef6548", label="MMI 7-8")
    ax.barh(top["district"], top["pop_mmi_8plus"] / 1000, left=top["pop_mmi_7_8"] / 1000, color="#990000", label="MMI 8+")
    ax.set_xlabel("People exposed (thousands)")
    ax.set_title("10 districts with the most people exposed to MMI >= 7")
    ax.legend()
    return fig


def main():
    section("STEP 1: Read WorldPop and paint the 75 districts onto its grid")
    districts = load_districts()
    pop, transform, nodata = read_population()
    district_id = district_raster(districts, pop.shape, transform)
    show("WorldPop pixels", pop.size)
    show("pixels inside some district", int(np.count_nonzero(district_id > 0)))

    results = {}
    for name, key in [("2017", "shakemap_grid_2017"), ("2020", "shakemap_grid_2020")]:
        section(f"STEPS 2-5: Exposure with the {name} ShakeMap grid")
        r = exposure_for_grid(key, pop, transform, nodata, district_id, districts)
        print(r["national"].to_string())
        show("people inside the 75 districts", r["peopleInDistricts"])
        show("people with no shaking data", f"{r['noShakingData']['people']:,} in {r['noShakingData']['districts']}")
        print(pd.DataFrame(r["sensitivity"]).to_string(index=False))
        results[name] = r

    main_result = results["2017"]  # Sardorbek's choice: the team's grid
    save_csv(LAYER, "nepal_population_by_mmi_band", main_result["national"].reset_index().rename(columns={"index": "mmi_band"}))
    save_csv(LAYER, "nepal_district_population_exposure", main_result["districts"])
    save_figure(LAYER, "nepal_population_exposure_map", draw_exposure_maps(main_result["districts"], districts, main_result["header"]))
    save_figure(LAYER, "top10_districts_mmi7plus", draw_top10(main_result["districts"]))

    def summarise(r):
        n = r["national"]["people"]
        return {
            "shakemap": {k: r["header"][k] for k in ["event_id", "version", "processed"]},
            "byBand": {b: int(n[b]) for b in BAND_ORDER},
            "mmi6plus": int(n["6_7"] + n["7_8"] + n["8plus"]),
            "mmi7plus": int(n["7_8"] + n["8plus"]),
            "mmi8plus": int(n["8plus"]),
            "peopleInDistricts": r["peopleInDistricts"],
            "noShakingData": r["noShakingData"],
            "sensitivity": r["sensitivity"],
            "topDistricts": r["districts"].head(10)[["district", "total_population", "pop_mmi7plus", "pct_mmi7plus", "pop_mmi_8plus", "max_mmi_in_district"]].to_dict(orient="records"),
        }

    summary = {"author": "Madaminov Sardorbek", "grid2017": summarise(results["2017"]), "grid2020": summarise(results["2020"])}
    save_json(LAYER, "exposure_grid", summary)
    return summary


if __name__ == "__main__":
    main()
