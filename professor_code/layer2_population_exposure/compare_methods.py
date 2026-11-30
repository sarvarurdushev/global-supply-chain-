"""
LAYER 2 · POPULATION EXPOSURE — why do the team and the app give different numbers?

QUESTION
    The team (Sardorbek, exposure_grid.py) finds about 5.8 million people at MMI 7
    or more; the app (exposure_contours.py) finds about 7.5 million. Both are
    correct calculations. Which choices make them differ, and by how much?

THREE CHOICES DIFFER
    1. The ShakeMap version:   2017 Atlas v5 grid        vs  2020 ShakeMap 4.0 (more
                                                              observations, finite fault)
    2. Population resolution:  WorldPop 100 m pixels     vs  WorldPop summed to 1 km
    3. How shaking is looked up: nearest grid point      vs  inside the MMI contour line

METHOD
    Compute exposure for five combinations that change ONE choice at a time, so each
    step between two neighbouring rows isolates one effect:

        A  2017 grid,     100 m   (the team's result)
        B  2017 grid,     1 km
        C  2020 grid,     100 m
        D  2020 grid,     1 km
        E  2020 contours, 1 km    (the app's result)

    version effect = C - A (and D - B), resolution effect = B - A (and D - C),
    lookup effect = E - D.

OUTPUT
    outputs/layer2_population_exposure/compare_methods.csv / .json
    figures/layer2_population_exposure/compare_methods.png
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # lets us import `common`

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from common.datasets import load_contour_rings
from common.downloads import ensure
from common.files import load_output, save_csv, save_figure, save_json, section, show
from common.population import load_population_1km
from common.shakemap import intensity_at, read_grid

LAYER = "layer2_population_exposure"
THRESHOLDS = [6, 7, 8]


def nearest_grid_mmi(header, grid, lon, lat):
    """MMI of the grid square containing each point (NaN outside the grid) - the same rounding as exposure_grid.py."""
    mmi_grid = grid["MMI"].to_numpy().reshape(header["nlat"], header["nlon"])
    c = np.rint((lon - header["lon_min"]) / header["lon_step"]).astype(int)
    r = np.rint((header["lat_max"] - lat) / header["lat_step"]).astype(int)
    on = (c >= 0) & (c < header["nlon"]) & (r >= 0) & (r < header["nlat"])
    out = np.full(len(lon), np.nan)
    out[on] = mmi_grid[r[on], c[on]]
    return out


def at_or_above(people, mmi):
    """People at or above each threshold."""
    return {t: float(people[mmi >= t].sum()) for t in THRESHOLDS}


def main():
    section("Rows A and C: 100 m pixels (from exposure_grid.py)")
    grid_results = load_output(LAYER, "exposure_grid")
    rows = []
    for label, key in [("A", "grid2017"), ("C", "grid2020")]:
        r = grid_results[key]
        rows.append({"row": label, "shakemap": "2017 grid" if key == "grid2017" else "2020 grid", "population": "100 m",
                     "lookup": "nearest grid point", 6: r["mmi6plus"], 7: r["mmi7plus"], 8: r["mmi8plus"]})

    section("Rows B, D and E: 1 km cells")
    pop = load_population_1km()
    lon, lat, people = pop["lon"].to_numpy(), pop["lat"].to_numpy(), pop["people"].to_numpy()
    for label, key, name in [("B", "shakemap_grid_2017", "2017 grid"), ("D", "shakemap_grid_2020", "2020 grid")]:
        header, grid = read_grid(ensure(key))
        rows.append({"row": label, "shakemap": name, "population": "1 km", "lookup": "nearest grid point",
                     **at_or_above(people, nearest_grid_mmi(header, grid, lon, lat))})
    rings = load_contour_rings()
    rows.append({"row": "E", "shakemap": "2020 contours", "population": "1 km", "lookup": "inside the contour line",
                 **at_or_above(people, intensity_at(rings, lon, lat))})

    table = pd.DataFrame(rows).sort_values("row").reset_index(drop=True)
    for t in THRESHOLDS:
        table[t] = table[t].round().astype(int)
    table = table.rename(columns={t: f"mmi{t}plus" for t in THRESHOLDS})
    print(table.to_string(index=False))

    section("Effects, one choice at a time (people at MMI >= 7)")
    v = table.set_index("row")["mmi7plus"]
    effects = {
        "version (C - A, 100 m)": int(v["C"] - v["A"]),
        "version (D - B, 1 km)": int(v["D"] - v["B"]),
        "resolution (B - A, 2017)": int(v["B"] - v["A"]),
        "resolution (D - C, 2020)": int(v["D"] - v["C"]),
        "contour vs grid (E - D)": int(v["E"] - v["D"]),
        "total (E - A)": int(v["E"] - v["A"]),
    }
    for k, val in effects.items():
        show(k, f"{val:+,}")
    save_csv(LAYER, "compare_methods", table)

    fig, ax = plt.subplots(figsize=(10, 5))
    x = np.arange(len(table))
    for i, t in enumerate(THRESHOLDS):
        ax.bar(x + (i - 1) * 0.27, table[f"mmi{t}plus"] / 1e6, width=0.27, label=f"MMI >= {t}")
    ax.set_xticks(x, [f"{r.row}\n{r.shakemap}\n{r.population}" for r in table.itertuples()])
    ax.set_ylabel("people (millions)")
    ax.set_title("Exposure: one choice changed at a time (A = team, E = app)")
    ax.legend()
    save_figure(LAYER, "compare_methods", fig)

    summary = {"rows": table.to_dict(orient="records"), "effectsMmi7": effects,
               "biggestEffect": max((k for k in effects if not k.startswith("total")), key=lambda k: abs(effects[k]))}
    save_json(LAYER, "compare_methods", summary)
    return summary


if __name__ == "__main__":
    main()
