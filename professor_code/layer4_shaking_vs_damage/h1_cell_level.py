"""
LAYER 4 · SHAKING VS DAMAGE — Hypothesis H1, tested cell by cell
Method and original code: Ismailov Aziz (team_original/aziz/Aziz_UNOSAT_H1_Final.ipynb)

QUESTION (RQ1 / H1)
    Is stronger shaking associated with more severe mapped damage in the surveyed
    locations? We expected a positive association; the job is to measure how strong
    it really is.

DATA
    The clean damage file from layer 0 (4,488 buildings, each with the MMI, PGA and
    PGV of its nearest 2017 ShakeMap grid point, 71 distinct grid cells).

METHOD
    1. Check the file (fails loudly if the wrong file is loaded).
    2. Describe: counts per damage class; median and spread (IQR) of the shaking.
    3. Put buildings into five 0.5-MMI bands and compare the damage mix per band.
    4. The usual chi-square test on all 4,488 buildings, and Cramer's V for strength.
    5. THE KEY STEP. All buildings in one grid cell share exactly the same shaking
       values, so there are really only 71 measurements of shaking, not 4,488. A test
       that counts every building treats copies as new evidence and becomes far too
       sure of itself. So: one row per cell (its MMI and its % destroyed), and
       Spearman's rank correlation across the 71 cells.
    6. Robustness: the same without the biggest cell (452 buildings).
    7. Why shaking cannot separate Moderate from Severe: cells with mixed labels.
    8. Context from layer 2: did UNOSAT survey where the most people were shaken?

OUTPUT (outputs/layer4_shaking_vs_damage/, figures/layer4_shaking_vs_damage/)
    UNOSAT_h1_summary.csv, h1_cells.csv, h1_cell_level.json, five figures

CHANGES FROM THE ORIGINAL
    * Districts come from OCHA COD-AB (not GADM 2.8), so the per-district site counts
      differ slightly; no statistical result depends on districts.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # lets us import `common`

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats

from common.datasets import load_districts
from common.files import OUTPUTS, load_output, save_csv, save_figure, save_json, section, show
from common.geo import distance_metres, distance_to_polygon_degrees, points_in_polygon

LAYER = "layer4_shaking_vs_damage"
ORDER = ["Moderate Damage", "Severe Damage", "Destroyed"]  # mild -> severe
COLORS = {"Moderate Damage": "#F4A261", "Severe Damage": "#E76F51", "Destroyed": "#9B2226"}
MMI_BINS = [6.5, 7.0, 7.5, 8.0, 8.5, 9.0]
MMI_LABELS = ["6.5-7.0", "7.0-7.5", "7.5-8.0", "8.0-8.5", "8.5-9.0"]


def load_and_check():
    """Step 1 — load the clean file and stop if it is not the expected one."""
    df = pd.read_csv(OUTPUTS / "layer0_data_quality" / "UNOSAT_damage_shaking_clean.csv")
    assert len(df) == 4488, "not the corrected UNOSAT file (the NGA file had 7,610 rows)"
    assert df.isna().sum().sum() == 0
    assert df["site_id"].is_unique
    assert set(df["damage_label"]) == set(ORDER)
    assert df["shaking_cell_id"].nunique() == 71
    # every cell must have ONE value of MMI, PGA and PGV - this is why the test is done cell by cell
    assert (df.groupby("shaking_cell_id")[["MMI", "PGA", "PGV"]].nunique() == 1).all().all()
    assert df["match_distance_km"].max() < (3.27**2 + 3.71**2) ** 0.5 / 2  # half the cell diagonal
    print("  === ALL CHECKS PASSED ===")
    df["mmi_band"] = pd.cut(df["MMI"], bins=MMI_BINS, labels=MMI_LABELS)
    df["destroyed"] = df["damage_label"] == "Destroyed"
    return df


def describe(df):
    """Step 2 — counts, percentages, and median / IQR of the shaking per class."""
    counts = df["damage_label"].value_counts().reindex(ORDER)
    pcts = counts / len(df) * 100

    def iqr(x):
        return x.quantile(0.75) - x.quantile(0.25)

    summary = df.groupby("damage_label")[["MMI", "PGA", "PGV"]].agg(["median", iqr]).reindex(ORDER)
    summary.columns = [f"{col}_{stat}" for col, stat in summary.columns]
    summary.insert(0, "n_sites", counts)
    summary.insert(1, "share_%", pcts)
    return counts, pcts, summary.round(2)


def cell_sizes(df):
    """How many buildings share each shaking cell."""
    sizes = df["shaking_cell_id"].value_counts()
    return {
        "median": float(sizes.median()),
        "max": int(sizes.max()),
        "biggestCell": sizes.index[0],
        "biggestShare": round(sizes.iloc[0] / len(df) * 100, 1),
        "fiveBiggestShare": round(sizes.head(5).sum() / len(df) * 100, 1),
        "singletons": int((sizes == 1).sum()),
    }


def damage_mix_by_band(df):
    """Step 3 — % of each damage class within each 0.5-MMI band, with buildings and cells per band."""
    mix = pd.crosstab(df["mmi_band"], df["damage_label"], normalize="index")[ORDER] * 100
    info = df.groupby("mmi_band", observed=True).agg(n=("site_id", "size"), cells=("shaking_cell_id", "nunique"))
    return mix, info


def chi_square_all_buildings(df):
    """Step 4 — chi-square on all 4,488 buildings, and Cramer's V (0 = no link, 1 = band decides the class)."""
    table = pd.crosstab(df["mmi_band"], df["damage_label"])[ORDER]
    chi = stats.chi2_contingency(table)
    n, k = table.values.sum(), min(table.shape) - 1
    v = float(np.sqrt(chi.statistic / (n * k)))
    expected = pd.DataFrame(chi.expected_freq.round(0).astype(int), index=table.index, columns=ORDER)
    return table, expected, float(chi.statistic), float(chi.pvalue), v


def per_cell(df):
    """Step 5 — one row per shaking cell: its shaking, its buildings and its % destroyed."""
    cells = df.groupby("shaking_cell_id").agg(
        n=("site_id", "size"), MMI=("MMI", "first"), PGA=("PGA", "first"), PGV=("PGV", "first"),
        pct_destroyed=("destroyed", "mean"), categories=("damage_label", "nunique"),
        longitude=("longitude", "mean"), latitude=("latitude", "mean"),
    )
    cells["pct_destroyed"] = cells["pct_destroyed"] * 100
    return cells


def spearman_per_cell(cells):
    """Step 5 — Spearman's rho between shaking and % destroyed, every cell counted once."""
    rows = []
    for name, group in [("all cells", cells), ("10+ buildings", cells[cells["n"] >= 10])]:
        for col in ["MMI", "PGA", "PGV"]:
            rho, p = stats.spearmanr(group[col], group["pct_destroyed"])
            rows.append({"cells": name, "n_cells": len(group), "measure": col, "rho": round(float(rho), 3), "p": round(float(p), 4)})
    return pd.DataFrame(rows)


def thirds(cells):
    """Step 5 in plain words — split the cells into three equal groups by MMI; typical % destroyed in each."""
    cells = cells.copy()
    cells["group"] = pd.qcut(cells["MMI"], 3, labels=["weakest third", "middle third", "strongest third"])
    return cells.groupby("group", observed=True).agg(
        cells=("n", "size"), buildings=("n", "sum"), MMI_from=("MMI", "min"), MMI_to=("MMI", "max"),
        median_destroyed=("pct_destroyed", "median"),
    ).round(2)


def robustness(df, biggest):
    """Step 6 — the key numbers with and without the biggest cell."""
    def key_numbers(data):
        c = per_cell(data)
        rho, p = stats.spearmanr(c["MMI"], c["pct_destroyed"])
        t = pd.crosstab(data["mmi_band"], data["damage_label"])
        v = np.sqrt(stats.chi2_contingency(t).statistic / (t.values.sum() * (min(t.shape) - 1)))
        return {"buildings": len(data), "cells": len(c), "cramersV": round(float(v), 3), "rho": round(float(rho), 3), "p": round(float(p), 4)}

    return {"all": key_numbers(df), "withoutBiggest": key_numbers(df[df["shaking_cell_id"] != biggest]), "biggestCell": biggest}


def mixed_cells(cells, total):
    """Step 7 — cells where the SAME shaking produced DIFFERENT damage classes."""
    mixed = cells[cells["categories"] > 1]
    all_three = cells[cells["categories"] == 3]
    return {"mixedCells": len(mixed), "cells": len(cells), "mixedBuildings": int(mixed["n"].sum()),
            "mixedShare": round(mixed["n"].sum() / total * 100, 1), "allThreeCells": len(all_three),
            "allThreeBuildings": int(all_three["n"].sum())}


def sites_per_district(df, districts):
    """The district of every building (point in polygon; within 100 m of a simplified border -> nearest)."""
    district = pd.Series(pd.NA, index=df.index, dtype="object")
    for f in districts:
        inside = points_in_polygon(df["longitude"], df["latitude"], f["geometry"])
        district[inside & district.isna().to_numpy()] = f["properties"]["district"]
    for i in district[district.isna()].index:
        x, y = df.at[i, "longitude"], df.at[i, "latitude"]
        degrees, name = min((distance_to_polygon_degrees(x, y, f["geometry"]), f["properties"]["district"]) for f in districts)
        if distance_metres(x, y, x + degrees, y) <= 100:
            district[i] = name
    return district


def context_from_layer2(per_district):
    """Step 8 — the 10 districts with most people at MMI >= 7, and how many UNOSAT buildings each has."""
    exposure = pd.read_csv(OUTPUTS / "layer2_population_exposure" / "nepal_district_population_exposure.csv")
    top10 = exposure.sort_values("pop_mmi7plus", ascending=False).head(10)[
        ["district", "pop_mmi7plus", "pct_mmi7plus", "pop_mmi_8plus", "max_mmi_in_district"]].reset_index(drop=True)
    top10["unosat_buildings"] = top10["district"].map(per_district).fillna(0).astype(int)
    unsurveyed = top10[top10["unosat_buildings"] == 0]
    return top10, {"unsurveyedTop10": len(unsurveyed), "peopleAtMmi8InUnsurveyed": int(unsurveyed["pop_mmi_8plus"].sum()),
                   "unsurveyedNames": unsurveyed["district"].tolist()}


# ------------------------------------------------------------------ figures


def figure_counts(counts, pcts, n):
    fig, ax = plt.subplots(figsize=(7.5, 5))
    bars = ax.bar(ORDER, counts, color=[COLORS[d] for d in ORDER], width=0.7)
    ax.bar_label(bars, labels=[f"{c:,} ({p:.1f}%)" for c, p in zip(counts, pcts)], padding=4, fontweight="bold")
    ax.set_title(f"UNOSAT damaged buildings by category (n = {n:,})")
    ax.set_ylabel("Number of buildings")
    ax.set_ylim(0, counts.max() * 1.15)
    ax.spines[["top", "right"]].set_visible(False)
    return fig


def figure_boxplots(df, summary):
    fig, axes = plt.subplots(1, 3, figsize=(15, 5))
    units = {"MMI": "intensity", "PGA": "% g", "PGV": "cm/s"}
    for ax, col in zip(axes, ["MMI", "PGA", "PGV"]):
        data = [df.loc[df["damage_label"] == c, col] for c in ORDER]
        box = ax.boxplot(data, patch_artist=True, widths=0.6)
        for patch, c in zip(box["boxes"], ORDER):
            patch.set_facecolor(COLORS[c])
        for i, m in enumerate(summary[f"{col}_median"]):
            ax.text(i + 1, m, f"{m:.2f}", ha="center", va="bottom", fontweight="bold")
        ax.set_xticks([1, 2, 3], ["Moderate", "Severe", "Destroyed"])
        ax.set_title(f"{col} ({units[col]})")
    fig.suptitle("Shaking at the building location by damage category")
    return fig


def figure_stacked(mix, info):
    fig, ax = plt.subplots(figsize=(10, 6))
    bottom = np.zeros(len(mix))
    for c in ORDER:
        ax.bar(range(len(mix)), mix[c], bottom=bottom, color=COLORS[c], label=c, edgecolor="white")
        for i, (b, v) in enumerate(zip(bottom, mix[c])):
            ax.text(i, b + v / 2, f"{v:.0f}%", ha="center", va="center", color="black" if c == "Moderate Damage" else "white", fontweight="bold")
        bottom += mix[c].to_numpy()
    ax.set_xticks(range(len(mix)), [f"MMI {b}\nn = {r.n:,}\n{r.cells} cells" for b, r in info.iterrows()])
    ax.set_ylabel("Share of buildings in the band (%)")
    ax.set_title("Damage mix by shaking intensity (MMI band)")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.2), ncol=3, frameon=False)
    return fig


def figure_bubbles(cells, biggest):
    rho, p = stats.spearmanr(cells["MMI"], cells["pct_destroyed"])
    slope, intercept = np.polyfit(cells["MMI"], cells["pct_destroyed"], 1)
    x = np.array([cells["MMI"].min(), cells["MMI"].max()])
    fig, ax = plt.subplots(figsize=(10, 6))
    ax.scatter(cells["MMI"], cells["pct_destroyed"], s=cells["n"] * 2 + 15, color=COLORS["Destroyed"], alpha=0.45, edgecolor="white")
    ax.plot(x, slope * x + intercept, color="gray", linewidth=2, linestyle="--")
    b = cells.loc[biggest]
    ax.annotate(f"biggest cell: {int(b['n'])} buildings", (b["MMI"], b["pct_destroyed"]), (b["MMI"] - 0.55, b["pct_destroyed"] - 18),
                arrowprops=dict(arrowstyle="-", color="gray"))
    ax.set_title(f"Each cell counted once: rho = {rho:.2f}, p = {p:.3f} ({len(cells)} cells)")
    ax.set_xlabel("MMI of the cell")
    ax.set_ylabel("Destroyed buildings in the cell (%)")
    ax.set_ylim(-5, 105)
    return fig


def main():
    section("STEP 1: Load and check the clean damage file")
    df = load_and_check()

    section("STEP 2: Describe")
    counts, pcts, summary = describe(df)
    print(summary.to_string())
    save_csv(LAYER, "UNOSAT_h1_summary", summary.reset_index())
    sizes = cell_sizes(df)
    show("buildings per cell: median / max", f"{sizes['median']:.0f} / {sizes['max']}")
    show(f"biggest cell {sizes['biggestCell']}", f"{sizes['biggestShare']}% of all buildings")
    save_figure(LAYER, "h1_damage_counts", figure_counts(counts, pcts, len(df)))
    save_figure(LAYER, "h1_shaking_boxplots", figure_boxplots(df, summary))

    section("STEP 3: Damage mix by 0.5-MMI band")
    mix, info = damage_mix_by_band(df)
    print(mix.round(1).join(info).to_string())
    save_figure(LAYER, "h1_mmi_stacked_percentage", figure_stacked(mix, info))

    section("STEP 4: Chi-square on every building (not trusted: buildings share cells)")
    table, expected, chi2, p_chi, v = chi_square_all_buildings(df)
    print(table.to_string())
    show("chi-square", round(chi2, 1))
    show("p-value", f"{p_chi:.1e}")
    show("Cramer's V", round(v, 3))

    section("STEP 5: Every cell counted once")
    cells = per_cell(df)
    rho_table = spearman_per_cell(cells)
    print(rho_table.to_string(index=False))
    th = thirds(cells)
    print(th.to_string())
    save_csv(LAYER, "h1_cells", cells.reset_index())
    save_figure(LAYER, "h1_cell_level_bubbles", figure_bubbles(cells, sizes["biggestCell"]))

    section("STEP 6: Without the biggest cell")
    robust = robustness(df, sizes["biggestCell"])
    print(pd.DataFrame([robust["all"], robust["withoutBiggest"]], index=["all data", "without " + sizes["biggestCell"]]).to_string())

    section("STEP 7: Same shaking, different damage")
    mixed = mixed_cells(cells, len(df))
    show("cells with 2+ categories", f"{mixed['mixedCells']} of {mixed['cells']} ({mixed['mixedShare']}% of buildings)")
    show("cells with all 3 categories", mixed["allThreeCells"])

    section("STEP 8: Where UNOSAT looked vs where people were shaken (layer 2)")
    district = sites_per_district(df, load_districts())
    per_district = district.value_counts()
    print(per_district.to_string())
    top10, gap = context_from_layer2(per_district)
    print(top10.to_string())
    show("top-10 districts with NO UNOSAT building", f"{gap['unsurveyedTop10']} ({', '.join(gap['unsurveyedNames'])})")

    mmi_row = rho_table[(rho_table["cells"] == "all cells") & (rho_table["measure"] == "MMI")].iloc[0]
    verdict = "partially supported" if mmi_row["p"] < 0.05 and v < 0.3 else ("supported" if mmi_row["p"] < 0.05 else "not supported")
    summary_json = {
        "author": "Ismailov Aziz",
        "hypothesis": "Stronger shaking is associated with more severe mapped damage in surveyed locations",
        "verdict": verdict,
        "buildings": len(df),
        "cells": int(df["shaking_cell_id"].nunique()),
        "counts": counts.to_dict(),
        "mediansMmi": summary["MMI_median"].to_dict(),
        "bands": [{"band": b, "moderate": round(mix.loc[b, ORDER[0]], 1), "severe": round(mix.loc[b, ORDER[1]], 1),
                   "destroyed": round(mix.loc[b, ORDER[2]], 1), "buildings": int(info.loc[b, "n"]), "cells": int(info.loc[b, "cells"])}
                  for b in MMI_LABELS],
        "chiSquare": {"statistic": round(chi2, 1), "p": float(f"{p_chi:.2e}"), "cramersV": round(v, 3), "trusted": False,
                      "why": "buildings in one cell share the same shaking values, so they are not independent"},
        "cellLevel": rho_table.to_dict(orient="records"),
        "thirds": [{"group": g, "cells": int(r.cells), "buildings": int(r.buildings), "mmiFrom": r.MMI_from, "mmiTo": r.MMI_to,
                    "medianDestroyed": r.median_destroyed} for g, r in th.iterrows()],
        "cellSizes": sizes,
        "robustness": robust,
        "mixed": mixed,
        "sitesByDistrict": per_district.to_dict(),
        "coverageGap": gap,
        "cellPoints": [{"mmi": r.MMI, "pctDestroyed": round(r.pct_destroyed, 1), "n": int(r.n)} for r in cells.itertuples()],
    }
    save_json(LAYER, "h1_cell_level", summary_json)
    show("H1 verdict", verdict)
    return summary_json


if __name__ == "__main__":
    main()
