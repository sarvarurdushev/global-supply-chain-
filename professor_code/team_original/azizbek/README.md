# Nepal earthquake | Team 3 ML section — private academic handoff

Student: **[student ID removed] — Mirzabdullaev Azizbek**  
Course: Basic Programming and Practice (Inha University)

## Run instructions
1. Extract the ZIP to a local folder without changing the relative paths.
2. Open `Nepal_UNOSAT_ML_Final_Azizbek.ipynb` in JupyterLab.
3. Run All cells. It expects `UNOSAT_damage_shaking_clean.csv` in the **same folder**.
4. Libraries: pandas, numpy, matplotlib, scikit-learn (generated with scikit-learn 1.8.0).
5. The notebook will recreate `ml_final_model_results.csv`, `ml_final_per_class_metrics.csv` and the charts under `figures/`.

## Dataset and evaluation
- 4,488 retained UNOSAT observations; 71 shaking cells; three damage categories.
- Features: MMI, PGA, PGV. Class label: damage_label.
- The held-out test contains 1,226 observations from 15 shaking cells; remaining 3,262 from 56 cells used for model development.
- Model frozen BEFORE test: DecisionTreeClassifier(max_depth=7, min_samples_leaf=10, class_weight=None, random_state=42).
- The original exploratory notebook selected 7 / 10 with cross-validation mean ~0.2998. A newer scikit-learn runtime may produce a different optimal grid-search candidate due to group partition/tie behavior. We preserved the historical pre-test decision; we did not select a model on the final test.

## Final test metrics
| Model | Accuracy | Macro-F1 |
|---|---:|---:|
| Majority baseline | 0.5783 | 0.2443 |
| Decision tree | 0.6003 | 0.4023 |

Decision tree confusion matrix (rows actual, columns predicted; Moderate / Severe / Destroyed):

```
[[ 27, 37, 121],
 [ 29, 58, 245],
 [ 42, 16, 651]]
```

Severe Damage recall is limited. The model is exploratory, not for operational use. The final test checks distinct shaking cells, not geographic transfer to a different event.

## Included files
- `Nepal_UNOSAT_ML_Final_Azizbek.ipynb`: self-contained, already executed ML section.
- `UNOSAT_damage_shaking_clean.csv`: team's corrected dataset, for private academic reproduction.
- `ml_final_model_results.csv`, `ml_final_per_class_metrics.csv`: final scores.
- `figures/`: development confusion matrix, feature importance, final test confusion matrix, model comparison.

## Sharing and provenance
Keep this package for the class project. Before publishing any source or derived site-level files publicly, review the underlying UNOSAT/USGS source licenses and distribution permissions. This file is a separate ML contribution; it should be integrated with teammates' work into the agreed single final team notebook.
