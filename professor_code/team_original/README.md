# The teammates' original files

These are the files each teammate submitted, kept as they were so their own work
can be read and graded as written. The re-runnable, documented versions of the same
analyses are in the layer folders one level up (see `../README.md`).

| Folder | Teammate | What it is | Re-runnable version |
|--------|----------|------------|---------------------|
| `shakhriyor/` | Shakhriyor | UNOSAT damage-site preparation: drop "Possible Damage", match each site to the nearest ShakeMap grid point, quality report. `first_version/` is the earlier draft. | `layer0_data_quality/clean_damage_sites.py` |
| `sardorbek/` | Madaminov Sardorbek | Data-source table, geographic checks, a 36-check independent audit of the damage file, and population exposure on 100 m WorldPop pixels. `first_version/` is the earlier draft. | `layer0_data_quality/data_sources_and_checks.py`, `audit_damage_sites.py`, `layer2_population_exposure/exposure_grid.py` |
| `aziz/` | Ismailov Aziz | Hypothesis H1: is stronger shaking associated with more severe damage? Bands, chi-square, Cramér's V, cell-level Spearman, robustness. | `layer4_shaking_vs_damage/h1_cell_level.py` |
| `azizbek/` | Mirzabdullaev Azizbek | Decision-tree classifier of the damage class from PGA, PGV and MMI, with a test set split by shaking cell, cross-validation and geographic blocks. Includes his results deck. | `layer5_machine_learning/damage_classifier.py` |

## What was changed

1. **Student ID numbers were removed** and replaced with `[student ID removed]`,
   because this repository is public. Nothing else in any file was edited; the
   notebooks are still valid and open in Jupyter.
2. **Data files were left out** where they are licensed for no redistribution
   (GADM 2.8 district boundaries) or are large and re-created by the code (the
   WorldPop raster, ShakeMap grids, intermediate pickles and raw CSV extracts).
   The notebooks therefore will not run from this folder alone; the layer scripts
   download or read everything they need.
