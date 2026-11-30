"""
EXPORT — hand the team's Python results to the web presentation.

The app never computes a number itself; every figure it shows is read from a file in
data/analysis/. The original analyses there were written by the JavaScript pipeline
and are reproduced exactly by layers 1-8 (see verify_against_app.py). The team's own
analyses exist only in Python, so this script writes them to

    data/analysis/nepal-2015-team-analyses.json

which the app's team scenes (data preparation, the independent audit, two ways to
count exposure, the H1 test, the damage classifier) and the layer cards read.

It also records the verification result - how many values the Python code reproduced
and how many differ - so the presentation can say so with a number that came from a run.

Run the layer scripts first (run_all.py does everything in order).
"""

import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # lets us import `common`

import pandas as pd

from common.datasets import load_districts
from common.districts import district_containing, district_names
from common.files import _to_plain, load_output
from common.paths import APP_ANALYSIS, OUTPUTS
from verify_against_app import run as run_verification

OUT = APP_ANALYSIS / "nepal-2015-team-analyses.json"

TEAM = {
    "shakhriyor": {"name": "Shakhriyor", "role": "Damage data preparation"},
    "sardorbek": {"name": "Madaminov Sardorbek", "role": "Sources, geographic checks, independent audit, pixel exposure"},
    "aziz": {"name": "Ismailov Aziz", "role": "Hypothesis H1: shaking vs damage"},
    "azizbek": {"name": "Mirzabdullaev Azizbek", "role": "Machine learning: damage classifier"},
}

# A bug the independent Python re-implementation found in the original pipeline.
FINDINGS_FROM_VERIFICATION = [{
    "where": "pipelines/analyse/damage.mjs, Copernicus dose-response",
    "what": "The chi-square test read band.graded after the rows had been renamed to structuresGraded, so the table "
            "held NaN and the test reported chi-square 0 and p = 1.",
    "foundBy": "professor_code/layer3_satellite_damage/satellite_damage.py",
    "fixed": "The pipeline now reads structuresGraded; chi-square 797.4, p about 7e-174. No scene displayed the old value.",
}]


def csv_rows(layer, name):
    return pd.read_csv(OUTPUTS / layer / f"{name}.csv").to_dict(orient="records")


def main():
    failed, checks = run_verification(quiet=True)
    synthesis = load_output("layer9_synthesis", "synthesis")
    clean = load_output("layer0_data_quality", "clean_damage_sites")
    audit = load_output("layer0_data_quality", "audit_damage_sites")
    sources = load_output("layer0_data_quality", "data_sources_and_checks")
    grid = load_output("layer2_population_exposure", "exposure_grid")
    methods = load_output("layer2_population_exposure", "compare_methods")
    h1 = load_output("layer4_shaking_vs_damage", "h1_cell_level")
    ml = load_output("layer5_machine_learning", "damage_classifier")
    routes = load_output("layer7_relief_supply_chain", "relief_routes")["results"]["network"]

    # The five most central junctions, named by the district they sit in (a node id means nothing on a slide).
    districts = load_districts()
    names = district_names(districts)
    top = routes["centrality"]["mostCentralBaseline"][:5]
    where = district_containing([t["node"]["lon"] for t in top], [t["node"]["lat"] for t in top], districts)
    junctions = [{"label": f"{names[w] if w >= 0 else 'outside'} {t['node']['lon']:.3f} E {t['node']['lat']:.3f} N",
                  "district": names[w] if w >= 0 else None, "lon": t["node"]["lon"], "lat": t["node"]["lat"],
                  "betweenness": t["betweenness"], "sharePercent": round(t["betweenness"] * 100, 1)} for t, w in zip(top, where)]
    status_counts = {}
    for check in audit["checkList"]:
        status_counts[check["status"]] = status_counts.get(check["status"], 0) + 1
    redistribution = {}
    for row in csv_rows("layer0_data_quality", "data_sources"):
        redistribution[row["redistribution"]] = redistribution.get(row["redistribution"], 0) + 1

    verification = {"valuesCompared": sum(c["valuesCompared"] for c in checks),
                    "valuesDiffering": sum(c["valuesDiffering"] for c in checks)}
    explained = synthesis["factsTotal"] - sum(
        1 for f in synthesis["facts"] if f["status"] not in ("matches the app", "text only - not recomputed",
                                                             "map drawing data - not recomputed"))
    artefact = {
        "schemaVersion": 1,
        "stage": 10,
        "artefact": "team-analyses",
        "generatedAt": date.today().isoformat(),
        "dataClass": "DERIVED",
        # The same contract as every other file in data/analysis: a list of named checks, and a
        # methodology record per analysis, so the app counts and classes them like the rest.
        "validation": {
            "passed": not failed and verification["valuesDiffering"] == 0 and audit["fail"] == 0,
            "checks": [
                {"name": "Every app analysis is reproduced by an independent Python re-implementation",
                 "passed": not failed and verification["valuesDiffering"] == 0,
                 "detail": f"{verification['valuesCompared']:,} values compared, {verification['valuesDiffering']} differ"},
                {"name": "Every presentation fact is recomputed in Python, or is text or map drawing",
                 "passed": explained == synthesis["factsTotal"],
                 "detail": f"{synthesis['factsMatching']} of {synthesis['factsTotal']} facts match the app exactly"},
                {"name": "The prepared damage file keeps every site except the Possible Damage class",
                 "passed": clean["cleanSites"] == clean["originalSites"] - clean["excludedPossible"],
                 "detail": f"{clean['originalSites']} - {clean['excludedPossible']} = {clean['cleanSites']}"},
                {"name": "The independent audit of the damage file has no failing check",
                 "passed": audit["fail"] == 0,
                 "detail": f"{audit['pass']} pass, {audit['info']} for information, {audit['fail']} fail"},
            ],
        },
        "methodology": [
            {"id": "team-data-preparation", "name": "Damage file preparation (Shakhriyor)", "dataClass": "DERIVED", "resultClass": "DERIVED"},
            {"id": "team-independent-audit", "name": "Independent audit (Madaminov Sardorbek)", "dataClass": "DERIVED", "resultClass": "DESCRIPTIVE_STATISTIC"},
            {"id": "team-pixel-exposure", "name": "Pixel exposure and method comparison (Madaminov Sardorbek)", "dataClass": "DERIVED", "resultClass": "DERIVED"},
            {"id": "team-h1", "name": "Hypothesis H1 at band and cell level (Ismailov Aziz)", "dataClass": "DERIVED", "resultClass": "DESCRIPTIVE_STATISTIC"},
            {"id": "team-classifier", "name": "Damage classifier (Mirzabdullaev Azizbek)", "dataClass": "DERIVED", "resultClass": "MODEL_FIT"},
            {"id": "python-verification", "name": "Independent Python re-implementation of every app analysis", "dataClass": "DERIVED", "resultClass": "DESCRIPTIVE_STATISTIC"},
        ],
        "statement": "The four teammates' analyses, re-run as documented Python in professor_code/, and the result of checking "
                     "every app analysis against an independent Python re-implementation.",
        "team": TEAM,
        "verification": {
            "checks": checks,
            "checksPassing": sum(c["status"] == "PASS" for c in checks),
            "checksTotal": len(checks),
            "valuesCompared": sum(c["valuesCompared"] for c in checks),
            "valuesDiffering": sum(c["valuesDiffering"] for c in checks),
            "presentationFactsMatching": synthesis["factsMatching"],
            "presentationFactsTotal": synthesis["factsTotal"],
            "bugsFound": FINDINGS_FROM_VERIFICATION,
        },
        "findings": synthesis["findings"],
        "dataPreparation": {
            "author": "shakhriyor", "script": "professor_code/layer0_data_quality/clean_damage_sites.py",
            "originalSites": clean["originalSites"], "excludedPossible": clean["excludedPossible"], "cleanSites": clean["cleanSites"],
            "byClass": clean["byClass"], "gridPoints": clean["gridPoints"], "cells": clean["cells"],
            "matchDistanceKm": clean["matchDistanceKm"], "sitesPerCell": clean["sitesPerCell"], "shakemap": clean["shakemap"],
            "funnel": [{"step": "Published by UNOSAT", "sites": clean["originalSites"]},
                       {"step": "Possible Damage, removed", "sites": clean["excludedPossible"]},
                       {"step": "Kept for analysis", "sites": clean["cleanSites"]}],
        },
        "audit": {
            "author": "sardorbek", "script": "professor_code/layer0_data_quality/audit_damage_sites.py",
            "checks": audit["checks"], "pass": audit["pass"], "info": audit["info"], "fail": audit["fail"], "verdict": audit["verdict"],
            "checkList": audit["checkList"], "sitesByDistrict": audit["sitesByDistrict"], "districtsCovered": audit["districtsCovered"],
            "statusCounts": status_counts,
            "parts": sorted({c["part"] for c in audit["checkList"]}),
        },
        "sources": {
            "author": "sardorbek", "script": "professor_code/layer0_data_quality/data_sources_and_checks.py",
            "count": sources["sources"], "byRedistribution": redistribution,
            "table": [{k: r[k] for k in ("dataset", "publisher", "licence", "redistribution")}
                      for r in csv_rows("layer0_data_quality", "data_sources")],
        },
        "exposureTwoWays": {
            "author": "sardorbek", "script": "professor_code/layer2_population_exposure/compare_methods.py",
            "pixelMethod2017": {k: grid["grid2017"][k] for k in ("byBand", "mmi6plus", "mmi7plus", "mmi8plus", "noShakingData")},
            "rows": [{**r, "label": f"{r['row']} {r['shakemap']} {r['population']}"} for r in methods["rows"]],
            "effectsMmi7": methods["effectsMmi7"], "biggestEffect": methods["biggestEffect"],
            "teamMmi7": methods["rows"][0]["mmi7plus"], "appMmi7": methods["rows"][-1]["mmi7plus"],
            "versionEffectMmi7": methods["effectsMmi7"]["version (C - A, 100 m)"],
            "contourEffectMmi7": methods["effectsMmi7"]["contour vs grid (E - D)"],
        },
        "h1": {
            "author": "aziz", "script": "professor_code/layer4_shaking_vs_damage/h1_cell_level.py",
            **{k: h1[k] for k in ("hypothesis", "verdict", "buildings", "cells", "bands", "chiSquare", "cellLevel", "thirds",
                                  "cellSizes", "robustness", "mixed", "coverageGap", "cellPoints")},
        },
        "classifier": {
            "author": "azizbek", "script": "professor_code/layer5_machine_learning/damage_classifier.py",
            **{k: ml[k] for k in ("model", "split", "crossValidation", "geographicBlocks", "importance", "identicalInputs", "test", "cells")},
            "comparison": [{"model": "Baseline, always the commonest class", "macroF1": ml["test"]["baselineMacroF1"]},
                           {"model": "Decision tree, depth 7", "macroF1": ml["test"]["treeMacroF1"]}],
        },
        "supply": {
            "script": "professor_code/layer7_relief_supply_chain/relief_routes.py",
            "junctions": junctions,
            "alternatives": {k: routes["alternativeRoutes"][k] for k in ("k", "routablePairs", "pairsWithAlternativeBaseline",
                                                                       "pairsThatLostAnAlternative", "saturated")},
            "nodes": routes["centrality"]["nodes"],
        },
    }
    OUT.write_text(json.dumps(_to_plain(artefact), indent=1, ensure_ascii=False) + "\n")
    print(f"wrote {OUT.relative_to(APP_ANALYSIS.parents[1])} ({OUT.stat().st_size:,} bytes)")
    print(f"verification: {artefact['verification']['checksPassing']} of {artefact['verification']['checksTotal']} checks, "
          f"{artefact['verification']['valuesCompared']:,} values compared, {artefact['verification']['valuesDiffering']} differ")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
