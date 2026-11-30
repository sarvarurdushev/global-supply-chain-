# Python code for the professor — Nepal 2015 earthquake, layer by layer

This folder holds **every data analysis of the project, in Python**: the four
teammates' work, and a Python re-implementation of every analysis the web
presentation shows. Each script is one analysis, written to be read from top to
bottom: a docstring states the question, the data, the method and the outputs, and
the script prints its steps as it runs.

```
python -m pip install -r requirements.txt      # Python 3.12
python run_all.py                              # every layer, the check against the app, the export (~2 minutes)
python verify_against_app.py                   # only the check
```

The first run downloads about 100 MB of raw data into `data/raw/` (the UNOSAT
package, two USGS ShakeMap grids and the 100 m WorldPop raster; see
`layer0_data_quality/download_sources.py`). Everything else is read from the
committed files in `data/processed/`. `python run_all.py --skip-downloads` runs
only the layers that need no download.

## The ten layers

The presentation is organised in the same ten layers, so a slide, a scene in the
app and a script here all carry the same number.

| # | Layer | Question | Scripts | Team member |
|---|-------|----------|---------|-------------|
| 0 | Data & quality | Where does every dataset come from, and can the damage file be trusted? | `layer0_data_quality/download_sources.py`, `data_sources_and_checks.py`, `clean_damage_sites.py`, `audit_damage_sites.py` | Shakhriyor (cleaning), Madaminov Sardorbek (sources, checks, audit) |
| 1 | Earthquake | How big, how deep, how did the aftershocks decay? | `layer1_earthquake/earthquake_analysis.py` | — |
| 2 | Population exposure | How many people lived inside each shaking level? | `layer2_population_exposure/exposure_grid.py`, `exposure_contours.py`, `compare_methods.py` | Madaminov Sardorbek (pixel method) |
| 3 | Satellite damage | What did the satellites record, where and when? | `layer3_satellite_damage/satellite_damage.py`, `damage_and_population.py` | — |
| 4 | Shaking vs damage (H1) | Does stronger shaking go with more severe damage? | `layer4_shaking_vs_damage/h1_cell_level.py`, `damage_by_intensity.py` | Ismailov Aziz (H1) |
| 5 | Machine learning | Can shaking alone predict the damage class? | `layer5_machine_learning/damage_classifier.py` | Mirzabdullaev Azizbek |
| 6 | Road network | Which roads were blocked, and what did that do to the network? | `layer6_road_network/road_network.py` | — |
| 7 | Relief supply chain | Could relief still travel from Kathmandu? Which junctions matter most? | `layer7_relief_supply_chain/relief_routes.py` | — |
| 8 | Health access & rescue | How far was the nearest hospital by road, before and after? | `layer8_health_access/health_access.py` | — |
| 9 | Synthesis | Is every number in the presentation reproduced here? | `layer9_synthesis/synthesis.py` | — |

Shared code lives in `common/`: file paths, reading the datasets, point-in-polygon
and distances (`geo.py`), district lookup (`districts.py`), the ShakeMap reader
(`shakemap.py`), the population grid (`population.py`), statistics written out in
full (`stats.py`: chi-square, Spearman, Gini) and the road-network algorithms
written out in full (`roads.py`: graph building, Dijkstra, Yen's k-shortest paths,
Brandes betweenness).

## Outputs

* `outputs/<layer>/` — the results as CSV (open in Excel) and JSON.
* `figures/<layer>/` — the charts, one PNG per figure.
* `../data/analysis/nepal-2015-team-analyses.json` — written by
  `export_for_app.py`; the web presentation reads the team's results from it.

## How we know the Python is right

The web presentation's numbers were first produced by a JavaScript pipeline
(`pipelines/analyse/`). Every analysis was then written again here, in Python, and
`verify_against_app.py` compares the two **value by value**:

| Check | Values compared | Differ |
|-------|----------------:|-------:|
| layer 1 earthquake sequence | 1,074 | 0 |
| layer 2 exposure (contours) | 1,816 | 0 |
| layer 2 OCHA comparison | 623 | 0 |
| layer 3 satellite damage | 2,996 | 0 |
| layer 3 damage near people | 399 | 0 |
| layer 4 damage mix by contour | 97 | 0 |
| layer 6 road network | 925 | 0 |
| layer 7 relief routes | 512 | 0 |
| layer 8 health access | 1,484 | 0 |
| **total** | **9,926** | **0** |

Then `layer9_synthesis/synthesis.py` takes the list of every number the
presentation shows (151 facts, `layer9_synthesis/presentation_facts.json`) and
recomputes each one from the Python outputs: **145 match exactly**. The other six
are three pieces of text and three sets of map-drawing coordinates, not results.
(41 of the 151 are the team's own figures, which the app reads from the file
`export_for_app.py` writes.)

## In the presentation

The app's BEGIN screen now offers the ten layers instead of 3 / 6 / FULL. Each
layer opens on a card — *what it means*, *how it works* (with the figures these
scripts draw), *the code* — then plays its scenes. Press **C** during any scene
to open the Python function that computed it (the mapping is
`src/nepal/briefing/layers.js`, and a test checks every named function exists).

To match to the last digit the Python copies three JavaScript habits on purpose,
and says so where it does: rounding half up (`common/rounding.py`; Python's
`round()` rounds half to even), adding numbers strictly in order
(`common/stats.py: ordered_sum`; Python 3.12's `sum()` compensates), and taking
the first of equal candidates in file order.

### A bug the re-implementation found

Writing the analyses a second time found one real error in the original pipeline.
The Copernicus "destroyed rate by shaking band" chi-square test read a field that
had been renamed, so it ran on empty values and reported χ² = 0, p = 1. The
pipeline is fixed (`pipelines/analyse/damage.mjs`); the corrected test gives
χ² = 797.4, p ≈ 7 × 10⁻¹⁷⁴. No slide or scene had shown the wrong value.

## The teammates' original files

`team_original/` holds the files exactly as each teammate submitted them, with two
changes only: **student ID numbers are removed** (this repository is public), and
**licensed or very large data is left out** (GADM 2.8 boundaries may not be
redistributed; rasters and pickles are re-created by the code). See
`team_original/README.md`.

The re-runnable versions in the layer folders do the same analyses with the same
parameters. Where they differ from the originals, the difference is stated in the
script's docstring. The main ones:

* **District boundaries.** The originals used GADM 2.8. These scripts use OCHA
  COD-AB, merged back to the 75 districts of 2015, because GADM may not be
  redistributed. District totals move by a fraction of a percent. Two merged
  polygons (Nawalparasi, Rukum) have a tiny self-intersection on the seam; this is
  reported as a limitation, not hidden.
* **ShakeMap version.** The team used the 2017 ShakeMap Atlas grid; the app uses
  the 2020 ShakeMap 4.0 contours. `compare_methods.py` measures how much each
  choice changes the exposure count. The version is the largest effect.
* **scikit-learn version.** The ML notebook was run on scikit-learn 1.8.0; here
  1.9.1. The frozen model and the final test give identical results; the
  cross-validation mean moves from 0.3078 to 0.2998 because of how the newer
  version splits groups.

## What this code does not claim

No travel time, no hospital capacity, no count of people harmed, displaced or made
homeless: no source for any of those exists for April 2015, and the scripts say
so where the question arises. "Exposed" means "inside a modelled shaking contour",
not "affected". Damage counts describe the places satellites examined, not Nepal.

## Data and licences

Every dataset, its publisher, URL and licence: `outputs/layer0_data_quality/data_sources.csv`
(written by `data_sources_and_checks.py`), and the project's `DATA_SOURCES.md`.
