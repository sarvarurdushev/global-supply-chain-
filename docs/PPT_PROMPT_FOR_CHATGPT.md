# Prompt for ChatGPT — build the project's PowerPoint, layer by layer

**How to use this file**

1. Open ChatGPT (a model that can create files, e.g. with "Code Interpreter / Data analysis" on).
2. Upload these files from the repository, so it can read the code and place the figures:
   - `professor_code/README.md`
   - every script it should explain (at least one per layer — the list is in section C below)
   - every PNG in `professor_code/figures/` (all ten layer folders)
   - optionally `professor_code/team_original/azizbek/Nepal Earthquake — ML Results.pptx` (Azizbek's own deck, for style continuity on his slides)
3. Copy **everything between the two lines below** into the chat and send it.
4. If the deck comes back too dense, reply: *"Split any slide with more than 5 bullets into two; keep every number."*

Every number in the prompt was produced by the project's Python code (`professor_code/`, run with `python run_all.py`) and checked against the web app (`verify_against_app.py`: 9,926 values compared, 0 differ). Do not let ChatGPT change, round differently or "estimate" any of them.

---

## THE PROMPT (copy from here)

You are building a university presentation as a PowerPoint file (.pptx, 16:9). The course is *Basic Programming and Practice* (Inha University). The project is a data analysis of the **25 April 2015 Gorkha earthquake in Nepal**, done by a team of five, with all analysis code written in **Python** and an interactive web app that presents it. I have uploaded the Python scripts, their README and the figures they produce.

### A. Ground rules — read these first, they override everything else

1. **Use only the numbers in this prompt or in the uploaded files.** Never invent, round differently, extrapolate or "estimate" a figure. If a slide seems to need a number that is not given, leave it out.
2. **Wording.** "Exposed" means *living inside a modelled shaking contour* — never write "affected", "impacted", "victims", "hit by" or "suffered". Damage counts describe *the places satellites examined*, not all of Nepal. Never claim travel times, hospital bed counts or casualties: the project has no source for them and says so.
3. **Every analysis slide names the Python file and function** that produced its result, in a small monospace footer, e.g. `layer2_population_exposure/exposure_contours.py · population_by_intensity()`.
4. **Credit the team member** on every slide that presents their work (names in section B).
5. **Figures:** use the uploaded PNGs named in each slide (paths are relative to `professor_code/figures/`). Do not redraw them with different numbers. Where no figure is named, build a simple native chart or table from the numbers given.
6. **Speaker notes on every slide:** 80–150 words, plain spoken English, explaining the slide to a classmate who has not seen the project, ending with one sentence that links to the next slide.
7. **Design:** dark background (near-black navy `#05080B`), off-white text (`#E4F5EC`), one accent green (`#22D97F`) for headings and highlights, orange (`#FF8C42`) only for team-member credits and warnings. Monospace font (e.g. JetBrains Mono or Consolas) for code and file names; a clean sans-serif (e.g. Inter or Calibri) for text. At most 5 bullets per slide, at most 12 words per bullet. A small layer badge ("LAYER 3 · SATELLITE DAMAGE") top-left on every layer slide.
8. **Each layer follows the same four-slide rhythm**: (1) *What it means* — the question in plain words; (2) *How it works* — data → method → output, as a 3–4 step diagram; (3) *What we found* — the key numbers and the figure; (4) *The code* — the file, the 2–4 key functions, and a 6–15 line excerpt from the uploaded script (copy it exactly; do not rewrite code). Layers with less content may merge slides 3 and 4.

### B. The team

| Member | Role in the project | Layers |
|---|---|---|
| **Sarvar** | Team lead; integrated everyone's work, built the web app and the Python re-implementation of the app's analyses | all |
| **Shakhriyor** | Prepared the damage file: removed the uncertain class, matched each site to the shaking grid | 0 |
| **Madaminov Sardorbek** | Data-source table, geographic checks, independent 36-check audit, population exposure on 100 m pixels | 0, 2 |
| **Ismailov Aziz** | Hypothesis H1 — does stronger shaking go with more severe damage? | 4 |
| **Mirzabdullaev Azizbek** | Machine learning — a decision tree predicting the damage class from shaking | 5 |

### C. The ten layers (the structure of the whole talk)

The project is organised in ten **analysis layers**. The web app presents them the same way: each layer opens with *what it means*, plays its scenes, and ends with *the code*.

| # | Layer | Question | Main Python files |
|---|---|---|---|
| 0 | Data & quality | Where does every number come from, and can we trust the inputs? | `layer0_data_quality/data_sources_and_checks.py`, `clean_damage_sites.py`, `audit_damage_sites.py` |
| 1 | Earthquake | What happened, how big was it, and was it over? | `layer1_earthquake/earthquake_analysis.py` |
| 2 | Population exposure | Who lived where the ground shook hardest? | `layer2_population_exposure/exposure_contours.py`, `exposure_grid.py`, `compare_methods.py` |
| 3 | Satellite damage | What did the satellites see, where, and when? | `layer3_satellite_damage/satellite_damage.py`, `damage_and_population.py` |
| 4 | Shaking vs damage (H1) | Did stronger shaking go with more severe damage? | `layer4_shaking_vs_damage/h1_cell_level.py`, `damage_by_intensity.py` |
| 5 | Machine learning | Can shaking alone predict how badly a building was damaged? | `layer5_machine_learning/damage_classifier.py` |
| 6 | Road network | What did the blockages do to the roads? | `layer6_road_network/road_network.py`, `common/roads.py` |
| 7 | Relief supply chain | Could relief still travel from Kathmandu to the districts? | `layer7_relief_supply_chain/relief_routes.py`, `common/roads.py` |
| 8 | Health access & rescue | Could people still reach a hospital by road? | `layer8_health_access/health_access.py` |
| 9 | Synthesis | What do we know, infer and simulate — and what can we not know? | `layer9_synthesis/synthesis.py`, `verify_against_app.py` |

Shared helpers in `professor_code/common/`: `geo.py` (point-in-polygon, distances), `districts.py`, `shakemap.py`, `population.py`, `stats.py` (chi-square, Spearman, Gini written out in full), `roads.py` (graph building, Dijkstra, Yen's k-shortest paths, Brandes betweenness written out in full), `rounding.py`.

### D. Slide-by-slide content

**Opening (4 slides)**

1. **Title.** "The 2015 Nepal Earthquake — a data analysis in ten layers". Subtitle: course, team names, date. Background: `layer1_earthquake/event_map.png` faded.
2. **The question.** On 25 April 2015 a magnitude 7.8 earthquake struck central Nepal. Using only open data, what can we establish about the shaking, the people inside it, the damage, the roads and access to hospitals — and what can we *not* establish?
3. **How the project is built.** Three parts: (1) the data (16 open datasets), (2) the analysis — all in Python, in `professor_code/`, one folder per layer, (3) the web app that presents each layer: *what it means → see it → the code*. Show the ten-layer table from section C as a 2×5 grid of tiles.
4. **The team.** Table from section B.

**Layer 0 — Data & quality (4 slides)**

5. *What it means.* Before any analysis every dataset is traced to its publisher and licence, and the damage file is prepared and then audited by a second person.
6. *How it works.* 16 datasets listed with publisher, URL, licence and redistribution status (6 share-alike, 4 non-commercial, 2 open, 4 downloaded on demand and not stored). District map: 75 districts of 2015 (OCHA COD-AB), checked for missing names and invalid polygons (2 tiny self-intersections, Nawalparasi and Rukum, reported as a limitation).
7. *What we found — preparing the damage file (Shakhriyor).* UNOSAT published **4,583** damage sites; the **95** "Possible Damage" sites are too uncertain and are removed; **4,488** are kept (Destroyed 2,084 · Severe 1,347 · Moderate 1,057). Each site gets the shaking of its nearest point on the 2017 ShakeMap grid (79,765 grid points) by **haversine** distance: mean match **1.17 km**, farthest **2.44 km**; the sites fall in **71** grid cells. Figure: `layer0_data_quality/damage_file_preparation.png`. Code: `clean_damage_sites.py · exclude_possible_damage(), match_sites_to_shaking_grid()`.
8. *What we found — the independent audit (Madaminov Sardorbek).* **36 checks** against the original UNOSAT shapefile, written without reusing the cleaning code: **28 pass, 8 recorded for information, 0 fail.** Includes a random sample of 40 sites re-matched with an independently written distance formula. Figure: `layer0_data_quality/audit_sample_matches.png`. Code: `audit_damage_sites.py · check_damage_rows(), check_shaking_values(), check_random_sample()`.

**Layer 1 — Earthquake (3 slides)**

9. *What it means / how it works.* The USGS catalogue: main shock and every aftershock above the reporting threshold. Methods: split the catalogue at the main shock; Gutenberg–Richter law log N = a − bM; Omori's law for the decay of the aftershock rate.
10. *What we found.* Main shock **M 7.8 (Mww)**, depth **8.2 km**, 06:11 UTC on 25 April 2015, 67 km NNE of Bharatpur. **316** events in the catalogue (315 aftershocks): **89** in the first day, **135** in the first week. Gutenberg–Richter **b = 0.799** (a = 5.572, R² = 0.97). Second large shock **M 7.3** on 12 May, **17 days** later. Aftershocks spread over **495 km** east–west and **291 km** north–south. Figures: `layer1_earthquake/magnitude_histogram.png`, `layer1_earthquake/gutenberg_richter_and_omori.png`.
11. *The code.* `earthquake_analysis.py · split_sequence(), gutenberg_richter(), omori_segmented()`; show the least-squares fit of the Gutenberg–Richter line.

**Layer 2 — Population exposure (4 slides)**

12. *What it means.* "Exposed" = living inside a modelled shaking contour. There is no single intensity at which a person becomes exposed, so the result is a **curve**.
13. *What we found — the app's method (ShakeMap 2020 contours × WorldPop 1 km).* People at or above each intensity: MMI ≥ 6: **13,835,518** (51.2 % of Nepal's modelled population); MMI ≥ 7: **7,453,534**; MMI ≥ 8: **235,116**. **37** districts have people at MMI ≥ 6; Kathmandu district: **2,779,012**, all of it at MMI ≥ 6. High shaking × high density: **11,834,041** people (43.8 %). Figures: `layer2_population_exposure/threshold_curve.png`, `quadrants.png`. Code: `exposure_contours.py · population_by_intensity(), population_intensity_quadrants()`.
14. *Two ways to count (Madaminov Sardorbek).* His method: 100 m WorldPop pixels × the 2017 ShakeMap grid → **5,838,922** people at MMI ≥ 7. The app: **7,453,534**. `compare_methods.py` changes one choice at a time: the **ShakeMap version** adds **+1,819,056**; pixel size changes only **−2,418**; contour line vs grid point **−238,450**. Both are correct; the input version matters most. Figure: `layer2_population_exposure/compare_methods.png`.
15. *A comparison we could not make.* OCHA published a district table, but its population column cannot be pinned to a definition: in **52 of 66** districts it is larger than the district's own population (median ratio ×1.35). Verdict: **not comparable** — stated, not forced.

**Layer 3 — Satellite damage (4 slides)**

16. *What it means.* UNOSAT analysts marked damaged structures on satellite images; Copernicus graded every building in eight towns, intact ones included. A damage date is the day a place was photographed, not the day a building fell.
17. *What we found — UNOSAT.* The Python reproduces UNOSAT's published counts **exactly**: 4,583 sites — Destroyed 45.5 %, Severe 29.4 %, Moderate 23.1 %, Possible 2.1 %. All in **9** districts; Gorkha **1,847**, Dhading **926**. Damage is extremely concentrated: on 1 km squares, **half** of all sites lie in **37 of 362** occupied squares (Gini **0.65**). Figures: `layer3_satellite_damage/damage_by_district.png`, `damage_hotspots_1km.png`.
18. *What we found — Copernicus, the only real rate.* **41,042** structures graded; **448** destroyed. Destroyed rate by shaking band: MMI 6.5 **0.055 %** (Pokhara), MMI 7 **1.0 %**, MMI 7.5 **5.0 %**. But each band is a different set of towns, so band and town are the same variable — consistent with shaking, not proof of it. Figure: `layer3_satellite_damage/copernicus_dose_response.png`.
19. *The four clocks & people nearby.* Images were taken a median **4 days** after the earthquake (1–12); NGA layers were published **11–12 days** after. People living within 1 km of an observed damage site: **250,510** (within 10 km: 2,644,051) — a statement about place, not harm. Figures: `layer3_satellite_damage/observation_timeline.png`, `population_near_damage.png`. Code: `satellite_damage.py · reproduce_unosat_counts(), damage_concentration(), copernicus_analysis()`.

**Layer 4 — Shaking vs damage, hypothesis H1 (4 slides, Ismailov Aziz)**

20. *What it means.* H1: where the modelled shaking was stronger, the mapped damage is more severe. Two tests: the damage mix inside each shaking band, and a test that counts each grid cell once.
21. *Damage mix by band.* Destroyed share rises from **28.4 %** (MMI 6.5–7.0) to **63.0 %** (MMI 8.5–9.0). Chi-square **218.1**, Cramér's V **0.156** (a small effect) — but buildings in one cell share the same shaking value, so they are not independent and the p-value cannot be trusted. Figure: `layer4_shaking_vs_damage/h1_mmi_stacked_percentage.png`.
22. *Counting each cell once.* Over the **71** cells, Spearman ρ between shaking and destroyed share = **0.296** (p = 0.012); for the 47 cells with ≥ 10 buildings, **0.382** (p = 0.008). By thirds of shaking, the median destroyed share is **30 % → 40 % → 50 %**. Removing the largest cell leaves ρ = 0.291. Verdict: **H1 partially supported** — a real, moderate link. Warning: **63 of 71** cells contain more than one damage class under identical shaking. Figure: `layer4_shaking_vs_damage/h1_cell_level_bubbles.png`.
23. *The code.* `h1_cell_level.py · damage_mix_by_band(), chi_square_all_buildings(), spearman_per_cell(), thirds(), robustness()`; and `common/stats.py · chi_square_test(), spearman()` written out step by step. Note the app's own version (2020 contours: MMI 7 / 7.5 / 8, χ² 255.5, V 0.167) agrees in direction.

**Layer 5 — Machine learning (4 slides, Mirzabdullaev Azizbek)**

24. *What it means.* A decision tree gets only three numbers per site — MMI, peak ground acceleration (PGA), peak ground velocity (PGV) — and predicts Moderate / Severe / Destroyed.
25. *How it works.* Split by **cell**, not by building: development **56 cells / 3,262 buildings**, test **15 cells / 1,226 buildings** never seen. Depth chosen by grouped 5-fold cross-validation (mean Macro-F1 0.300 vs baseline 0.197), then **frozen**: `DecisionTreeClassifier(max_depth=7, min_samples_leaf=10, random_state=42)`. Code: `damage_classifier.py · split_by_cell(), cross_validate(), final_test()`.
26. *What we found.* On the test cells: **Macro-F1 0.402** vs **0.244** for a baseline that always answers "Destroyed"; accuracy 0.600 vs 0.578. Recall: Destroyed **91.8 %**, Severe 17.5 %, Moderate 14.6 %. Importance: PGA 0.568, PGV 0.278, MMI 0.154. Figures: `layer5_machine_learning/ml_model_comparison.png`, `ml_final_test_confusion_matrix.png`.
27. *Why shaking alone is not enough.* **49 of 56** shaking-value combinations carry more than one damage class (3,247 buildings); even a perfect model could reach only **0.4985** accuracy on them. What decides the rest — building type, age, ground — is not in the data. Geographic-block check: Macro-F1 0.216 vs 0.171. Figure: `layer5_machine_learning/ml_feature_importance.png`.

**Layer 6 — Road network (3 slides)**

28. *What it means / how it works.* NGA marked **179** blocked roads, **5** bridges out and **51** landslides. Measure first: the 179 lines total only **19.9 km**, median **65 m** — markers, not lengths of road closed. The 2015 OpenStreetMap roads (motorway–tertiary, 2,129 ways) become a graph: **2,268** junction nodes, **5,454** directed edges, 40 connected pieces. Code: `common/roads.py · build_road_graph()`.
29. *What we found.* Only **21 of 184** blockages sit within 25 m of that network. Re-matched against roads of every class: 21 on a strategic road, **45** on minor roads, **48** near a road but further, **70** with **no mapped road within 600 m** — the 2015 map simply did not have those roads. Removing the matched edges splits the network from 40 into **49** pieces. 17 blocked roads (9.5 %) lie within 50 m of a mapped landslide. Figures: `layer6_road_network/what_blockages_sit_on.png`, `network_and_blockages.png`, `association_curves.png`.
30. *The code.* `road_network.py · blocked_road_geometry(), association(), network_inputs()`; `common/roads.py · match_blockages_to_edges(), component_profile()`. Cross-checked with networkx (same component count).

**Layer 7 — Relief supply chain (3 slides)**

31. *What it means / how it works.* Relief was staged in Kathmandu. Shortest road route (Dijkstra) from Kathmandu to each of the **14** districts with observed road damage, before and after the blockages; spare routes with Yen's k-shortest paths (k = 4); critical junctions with Brandes betweenness. Distances only — no speed data exists for April 2015.
32. *What we found.* **8** districts unchanged, **1** detour (Nuwakot, **+9.16 km**), **0** severed, **5** with no route at all on the 2015 map (Gorkha, Okhaldhunga, Ramechhap, Rasuwa, Sindhuli). Every reachable district kept the maximum of 4 spare routes — the counter hit its cap, so it proves spare routes existed, not how many. The most central junctions are all in the Kathmandu valley (up to **26.2 %** of all shortest paths). Only 1 of the 5 lost bridges is on this network. Mapped landing places: **17** aerodromes, **45** helipads. Figure: `layer7_relief_supply_chain/routes_from_kathmandu.png`.
33. *The code.* `relief_routes.py · route_impact(), alternative_routes(), centrality_shift()`; `common/roads.py · shortest_path(), k_shortest_paths(), betweenness()` — show Dijkstra's loop (priority queue, relax edges). Cross-checked with networkx's Dijkstra.

**Layer 8 — Health access & rescue (3 slides)**

34. *What it means / how it works.* For every populated square kilometre of the hill districts (study population **9,781,313**), the road distance to the nearest government hospital (38 hospitals) on the **full** 2015 road map (50,947 nodes, 62,583 edges), before and after the blockages. One multi-source Dijkstra from all hospitals at once. Categories: similar (≤ 1 km longer), longer, different hospital, cut off, no route even before.
35. *What we found.* Of **7,941,981** road-connected people: **92.6 %** similar; **31,885** longer; **10,296** switched hospital; **85,783 (1.1 %)** lost every road route to a hospital; 459,646 had no road route even before. **1,839,332** people (18.8 %) live more than 2 km from any mapped road. Median distance stays **7.45 km**. Districts compared without weights (Pareto front): Chitawan, Dhading, Gorkha, Kathmandu, Nuwakot, Sindhuli, Sindhupalchok; most disrupted: Sindhuli (**70.1 %** of road-connected people). One lost bridge alone cuts **14,476** people off. Figures: `layer8_health_access/access_change.png`, `pressure_pareto.png`.
36. *The code.* `health_access.py · multi_source_dijkstra(), classify_change(), pareto_front(), weighting_sensitivity()`. No bed counts or capacities exist for April 2015, and none are invented.

**Layer 9 — Synthesis and verification (3 slides)**

37. *Observed, inferred, simulated, unknown.* Observed: the earthquake record, satellite damage marks, blockages. Derived: exposure, concentration, routes. Scenario: the damaged-network what-ifs. Unknown: travel times, hospital capacity, where damage was absent (satellites record only damage found).
38. *How we know the Python is right.* Every analysis the app shows was written a second time in Python and compared value by value: **9 checks, 9,926 values, 0 differences**. Of the **151** numbers the presentation shows, **145** are recomputed exactly (the other 6 are text or map coordinates). Code: `verify_against_app.py`, `layer9_synthesis/synthesis.py`.
39. *A bug we found by writing it twice.* The original pipeline's Copernicus chi-square test read a field that had been renamed, so it reported χ² = 0, p = 1. The Python re-implementation disagreed; the pipeline was fixed (χ² = 797.4, p ≈ 7 × 10⁻¹⁷⁴). Lesson: an independent re-implementation is a test.

**Closing (3 slides)**

40. *Conclusions* (one line per layer, from the "What we found" slides).
41. *Limitations* — modelled shaking and population; satellite coverage is where analysts looked; the 2015 road map was incomplete (OpenStreetMap had about 3.4× as many ways in these tiles when measured in 2026); no travel times or hospital capacity.
42. *Thank you / questions*, with how to run the code: `pip install -r professor_code/requirements.txt` then `python professor_code/run_all.py` (about 2 minutes).

**Appendix (optional)** — one slide per teammate showing their original file in `professor_code/team_original/` next to the documented version in the layer folder.

### E. Before you finish

- Check every number on every slide against this prompt. Remove anything that is not here or in the uploaded files.
- Check no slide uses "affected", "impacted", "victims", "hit by" or "suffered".
- Every layer slide has its layer badge, a code footer and speaker notes.
- Give me the .pptx file to download, and a one-paragraph summary of the slide count per layer.

## (copy to here)

---

*Source of every number: `professor_code/outputs/` after `python run_all.py` on this commit. If the analysis is re-run and a number changes, update this file from the outputs before using it.*
