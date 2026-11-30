# Team 3 — Machine-Learning Findings (UNOSAT)

**Student:** [student ID removed] — Mirzabdullaev Azizbek  
**Course:** Basic Programming and Practice, Inha University

## Objective and data

Evaluate whether modeled earthquake shaking (MMI, PGA, and PGV) helps classify mapped UNOSAT damage into **Moderate Damage, Severe Damage, or Destroyed**, compared with a majority-class baseline. The dataset includes **4,488** retained damage observations assigned to **71** shaking cells. The analysis excludes Possible Damage, and it has **no undamaged-building class**.

## Methods

A group-aware split separated **3,262 development sites in 56 shaking cells** from **1,226 final-test sites in 15 different shaking cells**. The same cell never appears in both. The selected model, frozen before final testing, was `DecisionTreeClassifier(max_depth=7, min_samples_leaf=10, class_weight=None, random_state=42)`. The baseline always predicts the training-majority class. The main metric is **Macro-F1** to give each damage category equal weight. Five-fold group cross-validation and an exploratory five-block geographic evaluation were completed on development data only.

## Final test results

| Model | Accuracy | Macro-F1 |
|---|---:|---:|
| Majority baseline | 57.83% | 0.2443 |
| Decision tree | **60.03%** | **0.4023** |

| Actual category | Correct / total | Recall |
|---|---:|---:|
| Moderate Damage | 27 / 185 | 14.6% |
| Severe Damage | 58 / 332 | 17.5% |
| Destroyed | 651 / 709 | 91.8% |

Decision-tree test confusion matrix (rows actual, columns predicted, order: Moderate / Severe / Destroyed):

```
[[ 27, 37, 121],
 [ 29, 58, 245],
 [ 42, 16, 651]]
```

## Interpretation and limitations

The decision tree outperformed the majority baseline on the held-out shaking cells, but substantially favored the Destroyed category. In development data, **49 of 56** distinct shaking-feature combinations had multiple recorded damage categories, covering **3,247 of 3,262 sites**. Therefore, a deterministic model relying only on MMI/PGA/PGV cannot distinguish many observations sharing those features. Geographic-block evaluation was weaker and inconsistent, so the final cell-held-out test should **not** be presented as evidence of reliable transfer to a different Nepal region or future earthquakes. Recorded sites are selectively surveyed and may not be field-validated; results do not represent damage risk for all buildings or population casualties. Feature importance is not causal.

The original exploratory notebook selected depth **7** and leaf size **10** using development CV (recorded mean Macro-F1 **0.2998**). Re-evaluation under a newer scikit-learn runtime can give slightly different CV results; the model choice was **not altered after final-test evaluation**. This document and the executed notebook are ready for integration into the team's single final reproducible project notebook.
