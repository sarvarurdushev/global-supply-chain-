"""
LAYER 5 · MACHINE LEARNING — can shaking alone predict how badly a building was damaged?
Method and original code: Mirzabdullaev Azizbek (team_original/azizbek/Nepal_UNOSAT_ML_Final_Azizbek.ipynb)

QUESTION
    Can three modelled shaking measurements (MMI, PGA, PGV) classify the recorded
    damage of a building (Moderate / Severe / Destroyed) better than a baseline that
    always guesses the most common class - when the test buildings come from
    shaking cells the model has never seen?

DATA
    The clean damage file from layer 0: 4,488 damaged buildings in 71 shaking cells.
    There is no "undamaged" class: this is NOT a model of which buildings get damaged.

METHOD
    1. Split BY SHAKING CELL, not by building: all buildings of a cell go either to
       development (56 cells, 3,262 buildings) or to the final test (15 cells, 1,226).
       Buildings in one cell share identical inputs, so a building-level split would
       let the model "see" its test cells during training.
    2. Two models: a majority-class baseline, and a decision tree whose settings were
       chosen on the development data and FROZEN before the test
       (max_depth = 7, min_samples_leaf = 10).
    3. Five-fold cross-validation on development data, grouped by cell; Macro-F1
       (the average F1 over the three classes, so the rare classes count as much as
       Destroyed) is the main score.
    4. Error analysis on development data: confusion matrix, feature importance, and
       how many cells contain several classes with identical inputs.
    5. A tougher check: five geographic blocks (k-means on the cells' locations).
    6. The final test, run ONCE: accuracy, Macro-F1, per-class recall, confusion matrix.

OUTPUT (outputs/layer5_machine_learning/, figures/layer5_machine_learning/)
    ml_final_model_results.csv, ml_final_per_class_metrics.csv, damage_classifier.json, 4 figures
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # lets us import `common`

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import sklearn
from sklearn.cluster import KMeans
from sklearn.dummy import DummyClassifier
from sklearn.metrics import ConfusionMatrixDisplay, accuracy_score, classification_report, confusion_matrix, f1_score
from sklearn.model_selection import GroupKFold, GroupShuffleSplit, cross_val_predict, cross_val_score
from sklearn.tree import DecisionTreeClassifier

from common.files import OUTPUTS, save_csv, save_figure, save_json, section, show

LAYER = "layer5_machine_learning"
LABELS = ["Moderate Damage", "Severe Damage", "Destroyed"]
FEATURES = ["MMI", "PGA", "PGV"]
FROZEN_TREE = {"max_depth": 7, "min_samples_leaf": 10, "class_weight": None, "random_state": 42}


def load_data():
    """The clean damage file; inputs X, labels y, and the shaking cell of every building."""
    df = pd.read_csv(OUTPUTS / "layer0_data_quality" / "UNOSAT_damage_shaking_clean.csv")
    assert df.shape[0] == 4488 and df["shaking_cell_id"].nunique() == 71
    return df, df[FEATURES], df["damage_label"], df["shaking_cell_id"]


def split_by_cell(X, y, groups):
    """Step 1 — whole cells go to development or to the final test (20 % of cells)."""
    dev, test = next(GroupShuffleSplit(n_splits=1, test_size=0.2, random_state=42).split(X, y, groups))
    assert set(groups.iloc[dev]).isdisjoint(set(groups.iloc[test]))  # no cell on both sides
    return dev, test


def cross_validate(X_dev, y_dev, g_dev):
    """Step 3 — five folds, grouped by cell, Macro-F1 for the baseline and the frozen tree."""
    cv = GroupKFold(n_splits=5)
    dummy = cross_val_score(DummyClassifier(strategy="most_frequent"), X_dev, y_dev, groups=g_dev, cv=cv, scoring="f1_macro")
    tree = cross_val_score(DecisionTreeClassifier(**FROZEN_TREE), X_dev, y_dev, groups=g_dev, cv=cv, scoring="f1_macro")
    return dummy, tree


def error_analysis(X_dev, y_dev, g_dev):
    """Step 4 — out-of-fold predictions, feature importance and the 'identical inputs' problem."""
    tree = DecisionTreeClassifier(**FROZEN_TREE)
    oof = cross_val_predict(tree, X_dev, y_dev, groups=g_dev, cv=GroupKFold(n_splits=5))
    oof_matrix = confusion_matrix(y_dev, oof, labels=LABELS)
    importance = pd.Series(tree.fit(X_dev, y_dev).feature_importances_, index=FEATURES).sort_values(ascending=False)

    temp = X_dev.copy()
    temp["damage_label"] = y_dev
    combos = temp.groupby(FEATURES + ["damage_label"]).size().unstack(fill_value=0)
    mixed = combos.gt(0).sum(axis=1) > 1
    ceiling = combos.max(axis=1).sum() / len(temp)  # best possible in-sample accuracy for ANY model on these inputs
    return oof, oof_matrix, importance, {
        "combinations": len(combos), "mixedCombinations": int(mixed.sum()),
        "buildingsInMixed": int(combos.loc[mixed].sum().sum()), "inSampleCeiling": round(float(ceiling), 4),
    }


def geographic_blocks(df, dev_index, X_dev, y_dev, g_dev):
    """Step 5 — five geographic blocks of cells (k-means on the cells' centres), then grouped CV by block."""
    loc = df.loc[X_dev.index, ["shaking_cell_id", "longitude", "latitude"]]
    centres = loc.groupby("shaking_cell_id")[["longitude", "latitude"]].mean()
    xy = centres.copy()
    xy["longitude"] = xy["longitude"] * np.cos(np.deg2rad(28.5))  # make a degree of longitude as long as one of latitude
    centres["geo_block"] = KMeans(n_clusters=5, random_state=42, n_init=10).fit_predict(xy)
    blocks = g_dev.map(centres["geo_block"])
    cv = GroupKFold(n_splits=5)
    dummy = cross_val_score(DummyClassifier(strategy="most_frequent"), X_dev, y_dev, groups=blocks, cv=cv, scoring="f1_macro")
    tree = cross_val_score(DecisionTreeClassifier(**FROZEN_TREE), X_dev, y_dev, groups=blocks, cv=cv, scoring="f1_macro")
    return dummy, tree, centres


def final_test(X_dev, y_dev, X_test, y_test):
    """Step 6 — fit on all development data, evaluate ONCE on the held-out cells."""
    tree = DecisionTreeClassifier(**FROZEN_TREE).fit(X_dev, y_dev)
    dummy = DummyClassifier(strategy="most_frequent").fit(X_dev, y_dev)
    predictions = {"Majority baseline": dummy.predict(X_test), "Decision tree": tree.predict(X_test)}
    results = pd.DataFrame([
        {"Evaluation": "Final shaking-cell-held-out test", "Model": name, "Accuracy": accuracy_score(y_test, p),
         "Macro_F1": f1_score(y_test, p, average="macro", labels=LABELS, zero_division=0), "Test_sites": len(X_test)}
        for name, p in predictions.items()
    ])
    report = pd.DataFrame(classification_report(y_test, predictions["Decision tree"], labels=LABELS, zero_division=0, output_dict=True)).T
    matrix = confusion_matrix(y_test, predictions["Decision tree"], labels=LABELS)
    return results, report, matrix, predictions["Decision tree"]


def figure_confusion(y_true, y_pred, title):
    fig, ax = plt.subplots(figsize=(6.4, 4.8))
    ConfusionMatrixDisplay.from_predictions(y_true, y_pred, labels=LABELS, cmap="Blues", values_format="d", ax=ax)
    ax.set_title(title)
    plt.setp(ax.get_xticklabels(), rotation=20)
    return fig


def main():
    section("STEP 1: Load and split by shaking cell")
    print(f"  pandas {pd.__version__} | scikit-learn {sklearn.__version__}")
    df, X, y, groups = load_data()
    dev, test = split_by_cell(X, y, groups)
    X_dev, X_test, y_dev, y_test = X.iloc[dev], X.iloc[test], y.iloc[dev], y.iloc[test]
    g_dev, g_test = groups.iloc[dev], groups.iloc[test]
    show("development buildings / cells", f"{len(dev):,} / {g_dev.nunique()}")
    show("final-test buildings / cells", f"{len(test):,} / {g_test.nunique()}")

    section("STEPS 2-3: Grouped five-fold cross-validation (Macro-F1)")
    cv_dummy, cv_tree = cross_validate(X_dev, y_dev, g_dev)
    print(pd.DataFrame({"Fold": range(1, 6), "Dummy": cv_dummy, "Tree": cv_tree}).round(4).to_string(index=False))
    show("mean Macro-F1 dummy / tree", f"{cv_dummy.mean():.4f} / {cv_tree.mean():.4f}")

    section("STEP 4: Development error analysis")
    oof, oof_matrix, importance, combos = error_analysis(X_dev, y_dev, g_dev)
    print(classification_report(y_dev, oof, labels=LABELS, zero_division=0))
    print(importance.round(4).to_string())
    show("shaking combinations with several labels", f"{combos['mixedCombinations']} of {combos['combinations']} ({combos['buildingsInMixed']:,} buildings)")
    show("in-sample accuracy ceiling", combos["inSampleCeiling"])
    save_figure(LAYER, "ml_development_confusion_matrix", figure_confusion(y_dev, oof, "Development out-of-fold confusion matrix"))
    fig, ax = plt.subplots(figsize=(7, 4))
    importance.sort_values().plot(kind="barh", ax=ax)
    ax.set_title("Decision tree: feature importance (development fit)")
    ax.set_xlabel("Share of impurity reduction")
    save_figure(LAYER, "ml_feature_importance", fig)

    section("STEP 5: Geographic blocks (exploratory)")
    geo_dummy, geo_tree, centres = geographic_blocks(df, dev, X_dev, y_dev, g_dev)
    show("cells per block", str(centres["geo_block"].value_counts().sort_index().to_dict()))
    show("mean Macro-F1 dummy / tree", f"{geo_dummy.mean():.4f} / {geo_tree.mean():.4f}")

    section("STEP 6: FINAL, ONCE-ONLY TEST on 15 unseen cells")
    results, report, matrix, test_pred = final_test(X_dev, y_dev, X_test, y_test)
    print(results.round(4).to_string(index=False))
    print(matrix)
    save_csv(LAYER, "ml_final_model_results", results)
    save_csv(LAYER, "ml_final_per_class_metrics", report.reset_index().rename(columns={"index": "Damage category"}))
    save_figure(LAYER, "ml_final_test_confusion_matrix", figure_confusion(y_test, test_pred, "Final held-out test: decision tree"))
    comparison = pd.DataFrame({"Majority baseline": [cv_dummy.mean(), geo_dummy.mean(), results.iloc[0]["Macro_F1"]],
                               "Decision tree": [cv_tree.mean(), geo_tree.mean(), results.iloc[1]["Macro_F1"]]},
                              index=["Cell-grouped CV", "Geographic blocks", "Final test"])
    ax = comparison.plot(kind="bar", figsize=(9, 5), rot=0)
    ax.set_ylabel("Macro-F1")
    ax.set_ylim(0, 0.55)
    ax.set_title("UNOSAT damage classification: baseline vs decision tree")
    save_figure(LAYER, "ml_model_comparison", ax.get_figure())

    # Which cells went to the final test (the app shows them on the map).
    test_cells = sorted(g_test.unique())
    cell_split = df.groupby("shaking_cell_id")[["longitude", "latitude"]].mean().round(5)
    cell_split["split"] = np.where(cell_split.index.isin(test_cells), "test", "development")

    recall = {label: round(float(report.loc[label, "recall"]) * 100, 1) for label in LABELS}
    correct = {label: int(matrix[i, i]) for i, label in enumerate(LABELS)}
    support = {label: int(matrix[i].sum()) for i, label in enumerate(LABELS)}
    summary = {
        "author": "Mirzabdullaev Azizbek",
        "libraries": {"pandas": pd.__version__, "scikit-learn": sklearn.__version__},
        "features": FEATURES,
        "labels": LABELS,
        "model": {"type": "DecisionTreeClassifier", **{k: v for k, v in FROZEN_TREE.items() if k != "class_weight"}},
        "split": {"developmentBuildings": len(dev), "developmentCells": int(g_dev.nunique()),
                  "testBuildings": len(test), "testCells": int(g_test.nunique())},
        "crossValidation": {"dummyMean": round(float(cv_dummy.mean()), 4), "treeMean": round(float(cv_tree.mean()), 4),
                            "treeFolds": [round(float(x), 4) for x in cv_tree]},
        "geographicBlocks": {"dummyMean": round(float(geo_dummy.mean()), 4), "treeMean": round(float(geo_tree.mean()), 4)},
        "importance": {k: round(float(v), 3) for k, v in importance.items()},
        "identicalInputs": combos,
        "test": {
            "baselineAccuracy": round(float(results.iloc[0]["Accuracy"]), 4),
            "baselineMacroF1": round(float(results.iloc[0]["Macro_F1"]), 4),
            "treeAccuracy": round(float(results.iloc[1]["Accuracy"]), 4),
            "treeMacroF1": round(float(results.iloc[1]["Macro_F1"]), 4),
            "recallPct": recall, "correct": correct, "support": support,
            "confusionMatrix": matrix.tolist(),
        },
        "cells": [{"cell": c, "lon": r.longitude, "lat": r.latitude, "split": r.split} for c, r in cell_split.iterrows()],
    }
    save_json(LAYER, "damage_classifier", summary)
    return summary


if __name__ == "__main__":
    main()
