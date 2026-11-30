# Plan — analysis layers, Python code for the professor, and the team's work in the app

Written before any implementation, from a full read of the team's ZIP (`bpc.zip`) and of this
repository. It is the contract the work below follows; the final state is described in
[`professor_code/README.md`](../professor_code/README.md).

## 1. What we start from

### 1.1 The team's work (in `bpc.zip`)

| Person | Work | Files | What it computes |
| --- | --- | --- | --- |
| **Shakhriyor** | Data preparation | `Basic Project by Shakhriyor.py` (first version, on the NGA file by mistake), `UNOSAT_preprocessing_by_Shakhriyor.py` (final) | UNOSAT damage sites 4,583 → drops 95 *Possible Damage* → **4,488** sites; each matched to its nearest USGS ShakeMap grid point (haversine), giving MMI / PGA / PGV, the cell id and the distance (0.03–2.44 km). 71 distinct cells. Quality report CSV. |
| **Madaminov Sardorbek** | Geography, independent audit, population exposure | `project_by_sardor_01.ipynb` (first version), `BP_sardor_02.ipynb` (final) | Source inventory with licences; checks of districts (75), WorldPop (27.0 M people) and the ShakeMap grid (79,765 points; 12,165 inside Nepal); **independent audit of Shakhriyor's file — 36 checks, 28 PASS, 8 INFO, 0 FAIL**; population per MMI band from the 100 m WorldPop raster × ShakeMap grid, nationally and for all 75 districts; bilinear sensitivity check. |
| **Ismailov Aziz** | Hypothesis H1 | `Aziz_UNOSAT_H1_Final.ipynb` | "Is stronger shaking associated with more severe damage?" Destroyed share 28 % → 63 % across five 0.5-MMI bands; χ² p = 9.5e-43 but **not trusted** (sites share cells); Cramér's V 0.156; **cell-level Spearman ρ = 0.30, p = 0.012 (71 cells)**; thirds 30 → 40 → 50 % destroyed; robust without the largest cell. *H1 partially supported.* |
| **Mirzabdullaev Azizbek** | Machine learning | `Nepal_UNOSAT_ML_Final_Azizbek.ipynb`, README, findings, metrics, figures, 3-slide deck | Decision tree (depth 7, leaf 10) on MMI/PGA/PGV, split by shaking cell (56 development / 15 test cells); **test accuracy 0.600, Macro-F1 0.402 vs majority baseline 0.244**; Destroyed recall 91.8 %, Moderate 14.6 %, Severe 17.5 %; feature importance PGA 0.57; geographic-block check 0.216 vs 0.171. |

Also in the ZIP: the 2017 USGS ShakeMap grid (`grid.xml`) and its rasters, the UNOSAT package,
OCHA boundaries, WorldPop 2015, GADM 2.8 districts, and copies of this repository's own roads
and health-facility files (byte-identical).

### 1.2 This repository

- The app: a 40-scene directed briefing over a 3D globe, offered as **3 MIN / 6 MIN / FULL**.
- The analysis: JavaScript pipelines (`pipelines/`, ≈ 4,800 lines, plus ≈ 4,500 lines of
  library code in `src/nepal/`) producing six artefacts in `data/analysis/`, 30 methodology
  records. **There is no Python analysis.**

### 1.3 Findings that shape the plan

1. **The team's results reproduce exactly from this repository's own data.** A spike rebuilt
   Shakhriyor's 4,488-row file from `data/processed/nepal-2015-unosat-damage-sites.json` and the
   2017 grid (same labels, same cells, same MMI/PGA/PGV), then re-ran Azizbek's frozen model
   (accuracy 0.6003, Macro-F1 0.4023, identical confusion matrix) and Aziz's cell-level test
   (ρ = 0.296, p = 0.0123) with today's library versions.
2. **Two different ShakeMaps are in use.** The team used ShakeMap Atlas **v5 (2017)**, 0.033°
   grid; the app uses ShakeMap **4.0 atlas (2020)**, 0.0167° grid, finite fault, 435 intensity
   observations. Their column orders differ (`LON LAT PGA PGV MMI …` vs `LON LAT MMI PGA PGV …`).
   This, plus method (grid cell vs contour polygon) and population resolution (100 m vs 1 km),
   is why the team's exposure (MMI ≥ 7: 5.84 M) differs from the app's (7.45 M). The difference
   will be **explained and measured**, not hidden.
3. **GADM 2.8 may not be redistributed** (Sardorbek's own source table says so). The Python code
   uses this repository's 75 pre-2017 districts (OCHA COD-AB, CC BY-IGO) instead.
4. **The repository is public.** Teammates' files are committed with their names (credit) but
   with student ID numbers masked; the user can restore them.
5. WorldPop 100 m (82 MB) and the ShakeMap grids are **downloaded on demand**, not committed.

## 2. The new structure: ten analysis layers

The 3 / 6 / FULL depth choice is replaced by **topic layers**. Each layer is presented in
three steps: **what it means → see it (the scenes) → the code behind it.**

| # | Layer | Question | Scenes (existing → new) | Python | Team |
| --- | --- | --- | --- | --- | --- |
| 0 | **Data & quality** | Where does every number come from, and can we trust the inputs? | 03 · new: *sources*, *preparing the damage file*, *independent audit* | `layer0_data_quality/` | Sardorbek, Shakhriyor |
| 1 | **Earthquake** | What happened, how big, and was it over? | 01, 02, 04, 05, 06, 07, 08 | `layer1_earthquake/` | — |
| 2 | **Population exposure** | Who lived where the ground shook hardest? | 09, 10, 11 · new: *two ways to count exposure* | `layer2_population_exposure/` | Sardorbek |
| 3 | **Satellite damage** | What did the satellites see, and where? | 12, 13, 14, 15, 16, 17, 19, 20 | `layer3_satellite_damage/` | — |
| 4 | **Shaking vs damage (H1)** | Did stronger shaking mean worse damage? | 18 · new: *damage mix by band*, *count each cell once* | `layer4_shaking_vs_damage/` | Aziz |
| 5 | **Machine learning** | Can shaking alone predict damage severity? | new: *question and split*, *results*, *why it struggles* | `layer5_machine_learning/` | Azizbek |
| 6 | **Road network** | What did the blockages do to the roads? | 21, 22, 23, 24, 25 | `layer6_road_network/` | — |
| 7 | **Relief supply chain** | Could relief still move from Kathmandu to the districts? | 26, 33, 34 · new: *critical junctions and spare routes* | `layer7_relief_supply_chain/` | — |
| 8 | **Health access & rescue** | Could people still reach a hospital? | 27, 28, 29, 30, 31, 32 | `layer8_health_access/` | — |
| 9 | **Synthesis** | What do we know, infer, simulate — and not know? | 35, 36, 37, 38, 39, 40 | `layer9_synthesis/` | — |

Every existing scene belongs to exactly one layer (a test enforces it). "All layers" plays them
in this order.

## 3. App changes

1. **Layer picker replaces 3 MIN / 6 MIN / FULL** on the BEGIN card and in the top bar. Each
   layer is a card: number, name, question, scene count, length, and the team member(s).
   "PLAY ALL LAYERS" plays the whole analysis. The old depth runs stay reachable by URL
   (`?run=six`, `?run=three`) so nothing is lost.
2. **Layer card** before a layer plays: *WHAT IT MEANS* (plain words), *HOW IT WORKS* (data →
   method → output, numbered), *THE CODE* (the Python files). Buttons ▶ PLAY and ⟨/⟩ CODE.
3. **Layer playback** plays that layer's scenes at full depth, then an end card: ⟨/⟩ SHOW THE
   CODE · NEXT LAYER · BACK TO LAYERS.
4. **Code viewer** (new, `C` key or ⟨/⟩ button): the layer's Python files with line numbers and
   syntax colouring, an outline of its functions, and — during a scene — a jump to **the exact
   function that computed what is on screen** (each scene maps to `file + function`; a test
   checks every mapped function exists).
5. **New scenes for the team's work** (12), with narration, captions, music state, term chips,
   and the same sync and lifecycle rules as the existing 40. New visuals: a *funnel* card
   (4,583 → 4,488), a *checklist* card (36 checks), site-to-grid **match lines** on the map, a
   *stacked damage-mix* chart, a *cell bubble* chart (71 cells), a *confusion matrix*, a
   *model comparison* chart, and the development/test **cell split** on the map.
6. **No number originates in the frontend.** The team's figures come from a new artefact,
   `data/analysis/nepal-2015-team-analyses.json`, **written by the Python code**.
7. Narration for new scenes rendered with all three voices; the glossary gains the new terms
   (nearest neighbour, haversine, raster, Spearman's ρ, decision tree, baseline, Macro-F1,
   confusion matrix, cross-validation, betweenness centrality, …).

## 4. The professor's folder: `professor_code/`

```
professor_code/
  README.md                      start here: project, team, layers, how to run, results, file map
  requirements.txt               pinned versions the code was verified with
  run_all.py                     runs every layer in order
  verify_against_app.py          recomputes the app's figures and compares them, one by one
  export_for_app.py              writes data/analysis/nepal-2015-team-analyses.json for the app
  common/                        small shared helpers (paths, loading, geography, ShakeMap, stats)
  layer0_data_quality/           download_sources.py, data_sources_and_checks.py (Sardorbek),
                                 clean_damage_sites.py (Shakhriyor), audit_damage_sites.py (Sardorbek)
  layer1_earthquake/             earthquake_analysis.py
  layer2_population_exposure/    exposure_contours.py, exposure_grid.py (Sardorbek), compare_methods.py
  layer3_satellite_damage/       satellite_damage.py
  layer4_shaking_vs_damage/      damage_by_intensity.py, h1_cell_level.py (Aziz)
  layer5_machine_learning/       damage_classifier.py (Azizbek)
  layer6_road_network/           road_network.py
  layer7_relief_supply_chain/    relief_supply_chain.py
  layer8_health_access/          health_access.py
  layer9_synthesis/              synthesis.py
  outputs/                       every CSV / JSON the scripts write (committed: results visible without running)
  figures/                       every chart the scripts draw (committed)
  team_original/                 the team's files exactly as submitted (student IDs masked)
```

**Style.** Written for a reader who knows basic Python: numbered steps, a docstring on every
function saying what it computes and why, plain comments, printed results, pandas / numpy /
geopandas / networkx / scipy / scikit-learn / matplotlib only. Every script runs on its own
(`python professor_code/layer3_satellite_damage/satellite_damage.py`).

**Data.** Scripts read the committed, documented files in `data/processed/` (works offline after
cloning). Layer 0's `download_sources.py` fetches what is not committed (WorldPop 100 m, the two
ShakeMap grids) into `data/raw/`. The OpenStreetMap 2015 snapshot is read from
`data/processed/` (it came from a historical Overpass query; the query is documented, not re-run).

**Verification.** For layers 1–3 and 6–9 the app's numbers were first produced by the JavaScript
pipeline; the Python code recomputes each of them independently and `verify_against_app.py`
reports every comparison (PASS / DIFF with the size of the difference). For layers 0, 2b, 4b and
5 the Python code is the only producer, and the app reads its output.

## 5. What each Python script must reproduce

| Script | Reproduces (app artefact → methodology records) |
| --- | --- |
| `earthquake_analysis.py` | seismic: magnitude and depth distributions, hourly/daily series, completeness and reporting threshold, Gutenberg–Richter b-value and its sensitivity, Omori decay (whole, before/after the M7.3), spatial extent, largest events |
| `exposure_contours.py` | population-exposure: people per MMI band, threshold sensitivity, density × intensity quadrants, district exposure (fill tolerance and strict), OCHA comparison |
| `exposure_grid.py` | Sardorbek's people per band (national + 75 districts) and the bilinear check |
| `compare_methods.py` | the gap between the two methods, split into ShakeMap version, method and population resolution |
| `satellite_damage.py` | damage-analysis: UNOSAT counts and composition, confidence, image dates and lags, by area and district, severity-index stability, spatial concentration (½ of sites in N km², Gini), Copernicus grading and dose–response, cross-source table; damage-population: people near observed damage, concentration, quadrants, by district |
| `damage_by_intensity.py` | the app's contingency table, χ², Cramér's V, destroyed-share trend (scene 18) |
| `h1_cell_level.py` | Aziz's H1 (bands, χ², V, cell Spearman, thirds, robustness, mixed cells) |
| `damage_classifier.py` | Azizbek's split, grouped CV, out-of-fold report, importance, mixed-combination ceiling, geographic blocks, final test |
| `road_network.py` | infrastructure: geometry checks, blockage/bridge/landslide distribution, road–landslide association, main-road graph, blockage matching, components 40 → 49, bridges-only scenario |
| `relief_supply_chain.py` | Kathmandu → district corridors (outcomes, km), k-shortest spare routes, betweenness centrality before/after, single-bridge what-ifs, airfields and helipads |
| `health_access.py` | health-access: full network, blockage matching, nearest-hospital distance per 1 km cell (baseline vs scenario), people cut off / longer / unchanged / no road, by district, pressure Pareto front, area routes, the Sindhuli example route, list agreement |
| `synthesis.py` | the four clocks and the KNOW / INFER / SIMULATE / DON'T KNOW table, assembled from the outputs above |

## 6. Quality gates

- **Python**: `run_all.py` completes; `verify_against_app.py` — every compared figure PASS, any
  residual difference explained in the README; the team's published numbers reproduced exactly.
- **Node**: `npm test`, `format:check`, `check:boundaries`, `build`; new tests — every scene in
  exactly one layer, every scene→function mapping resolves to a real `def` in the named file,
  the team artefact's facts resolve, the new scenes pass the existing narration/sync/lifecycle
  lint, glossary terms exist.
- **Browser**: the layer picker, layer card, end card and code viewer, and stills of every new
  scene, watched; presenter QA still 20/20.
- **Narration**: all new clips rendered for the three voices; `build-narration --check` passes.

## 7. Execution order

1. Professor folder skeleton, `common/`, requirements; team originals copied (IDs masked).
2. Layer 0 (download, sources and checks, cleaning, audit) → layer 4b (H1) → layer 5 (ML) →
   layer 2b (grid exposure, comparison) — the team's work first, exact reproduction.
3. Ports of the app's analyses: layer 1 → 2 → 3/4a → 6 → 7 → 8 → 9, each verified against the
   artefact before the next.
4. `export_for_app.py`, `verify_against_app.py`, `run_all.py`; outputs and figures committed.
5. App: layer model and tests → picker and cards → code viewer → new scenes, charts and facts →
   glossary and narration → script and docs.
6. Gates, watching, report; the ChatGPT prompt for the PPT (`docs/PPT_PROMPT_FOR_CHATGPT.md`).

## 8. Risks and how they are handled

- **Exact parity of ported algorithms** (tie-breaks in shortest paths, snapping tolerances,
  rounding) may leave small residual differences. They are reported by `verify_against_app.py`
  with their cause, never papered over.
- **Two ShakeMaps** — explained in layer 2 and in the README; each analysis states which one it uses.
- **Licences** — UNOSAT-derived files keep the CC BY-NC-SA 3.0 notice; GADM and raw rasters are not
  committed.
- **Narration rendering** needs the 326 MB model downloaded again on the build machine.
