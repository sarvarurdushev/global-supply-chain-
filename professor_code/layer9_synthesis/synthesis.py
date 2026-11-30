"""
LAYER 9 · SYNTHESIS — every number the presentation shows, recomputed in Python

QUESTION
    The presentation (the web app) quotes about 110 numbers and lists. Can each one
    be traced to a Python script in this folder, and does the Python value equal the
    value the app shows?

HOW
    presentation_facts.json lists every fact the app's scenes use: its id, the
    analysis file it is read from, and the path inside that file (exported from
    src/nepal/briefing/facts.js). This script reads the SAME path from the Python
    outputs of layers 1-8, reads it from the app's file too, and compares them.

    It also computes the five map facts of the app's briefing geometry (district
    count, the epicentre's district, the districts at the strongest shaking, the
    three largest damage areas, the NGA counts), and writes one table of headline
    findings per layer for the slides.

OUTPUT
    outputs/layer9_synthesis/presentation_facts_checked.csv   one row per fact: value, Python script, matches app
    outputs/layer9_synthesis/synthesis.json                   headline findings per layer + the fact check
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # lets us import `common`

import pandas as pd

from common.datasets import load_districts
from common.districts import district_containing
from common.files import load_output, load_processed, save_csv, save_json, section, show
from common.paths import APP_ANALYSIS
from verify_against_app import compare

LAYER = "layer9_synthesis"
HERE = Path(__file__).resolve().parent

APP_FILES = {"seismic": "nepal-2015-seismic-analysis", "exposure": "nepal-2015-population-exposure",
             "damage": "nepal-2015-damage-analysis", "damagePopulation": "nepal-2015-damage-population",
             "infrastructure": "nepal-2015-infrastructure-analysis", "access": "nepal-2015-health-access",
             "geometry": "nepal-2015-briefing-geometry", "team": "nepal-2015-team-analyses"}

SCRIPTS = {"seismic": "layer1_earthquake/earthquake_analysis.py",
           "exposure": "layer2_population_exposure/exposure_contours.py",
           "damage": "layer3_satellite_damage/satellite_damage.py (+ layer4_shaking_vs_damage/damage_by_intensity.py)",
           "damagePopulation": "layer3_satellite_damage/damage_and_population.py",
           "infrastructure": "layer6_road_network/road_network.py (+ layer7_relief_supply_chain/relief_routes.py)",
           "access": "layer8_health_access/health_access.py",
           "geometry": "layer9_synthesis/synthesis.py",
           "team": "export_for_app.py (the team's analyses, layers 0, 2, 4, 5, 7)"}


# Facts that are drawing data for the map (route lines, cell colours), not results.
MAP_DRAWING = {"access.display", "access.detour", "access.cut"}


def python_artefacts():
    """The Python outputs, assembled in the same shape as the app's files."""
    damage = load_output("layer3_satellite_damage", "satellite_damage")
    damage["results"]["damageByIntensity"] = load_output("layer4_shaking_vs_damage", "damage_by_intensity")["results"]
    infrastructure = load_output("layer6_road_network", "road_network")
    infrastructure["results"]["network"].update(load_output("layer7_relief_supply_chain", "relief_routes")["results"]["network"])
    exposure = load_output("layer2_population_exposure", "exposure_contours")
    return {
        "seismic": {"results": load_output("layer1_earthquake", "earthquake_analysis")},
        "exposure": exposure,
        "damage": damage,
        "damagePopulation": load_output("layer3_satellite_damage", "damage_and_population"),
        "infrastructure": infrastructure,
        "access": load_output("layer8_health_access", "health_access"),
        "geometry": briefing_geometry(exposure, damage),
        # The team's facts are written BY the Python (export_for_app.py), so they are read back from that file.
        "team": json.loads((APP_ANALYSIS / "nepal-2015-team-analyses.json").read_text()),
    }


def briefing_geometry(exposure, damage):
    """The five map facts the app's briefing-geometry stage provides."""
    seismic = load_output("layer1_earthquake", "earthquake_analysis")
    main = seismic["mainShock"]
    districts = load_districts()
    i = district_containing([main["longitude"]], [main["latitude"]], districts)[0]
    rows = exposure["results"]["districtQuadrants"]
    peak = max(r["maxMmi"] or 0 for r in rows)
    areas = sorted(((a, n) for a, n in damage["results"]["unosat"]["byAnalysisArea"].items() if a not in ("Nepal", "(unlabelled)")),
                   key=lambda kv: (-kv[1], kv[0]))
    nga = load_processed("nepal-2015-nga-infrastructure-damage")
    return {
        "counts": {"districts": len(districts)},
        "places": {"epicentre": {"district": districts[i]["properties"]["district"] if i >= 0 else None}},
        "summary": {"strongestShaking": {"mmi": peak, "districts": sorted(r["district"] for r in rows if r["maxMmi"] == peak)},
                    "damageAreas": [a for a, _ in areas[:3]],
                    "ngaObservations": {k: len(nga[k]["features"]) for k in ("blockedRoads", "bridgesOut", "landslides")}},
    }


def step(value, key):
    """One step along a fact path: a key, an index, or {"find": {...}} = the list item matching all fields."""
    if isinstance(key, dict):
        want = key["find"]
        return next((item for item in value if all(item.get(k) == v for k, v in want.items())), None)
    if isinstance(value, list):
        return value[key] if isinstance(key, int) and key < len(value) else None
    return value.get(key) if isinstance(value, dict) else None


def resolve(artefact, path):
    for key in path:
        if artefact is None:
            return None
        artefact = step(artefact, key)
    return artefact


def short(value):
    text = json.dumps(value, ensure_ascii=False)
    return text if len(text) <= 80 else text[:77] + "..."


def check_facts():
    facts = json.loads((HERE / "presentation_facts.json").read_text())["facts"]
    ours = python_artefacts()
    app = {k: json.loads((APP_ANALYSIS / f"{v}.json").read_text()) for k, v in APP_FILES.items()}
    rows = []
    for fact in facts:
        mine = resolve(ours[fact["artefact"]], fact["path"])
        theirs = resolve(app[fact["artefact"]], fact["path"])
        if mine is None and fact["id"] in MAP_DRAWING:
            status = "map drawing data - not recomputed"
        elif mine is None:
            status = "text only - not recomputed" if isinstance(theirs, str) else "NOT RECOMPUTED"
        else:
            problems, _extra = [], []
            compare(mine, theirs, "", problems, _extra)
            status = "matches the app" if not problems else f"DIFFERS ({len(problems)})"
        rows.append({"fact": fact["id"], "value": short(mine if mine is not None else theirs), "status": status,
                     "pythonScript": SCRIPTS[fact["artefact"]], "path": "/".join(str(k) if not isinstance(k, dict) else json.dumps(k["find"]) for k in fact["path"]),
                     "source": fact["source"], "class": fact["cls"]})
    return pd.DataFrame(rows), ours


def headline_findings(ours):
    """One line per layer for the slides, every number read from a Python output."""
    s = ours["seismic"]["results"]
    e = ours["exposure"]["results"]
    d = ours["damage"]["results"]
    dp = ours["damagePopulation"]["results"]
    i = ours["infrastructure"]["results"]
    a = ours["access"]["results"]
    h1 = load_output("layer4_shaking_vs_damage", "h1_cell_level")
    ml = load_output("layer5_machine_learning", "damage_classifier")
    audit = load_output("layer0_data_quality", "audit_damage_sites")
    clean = load_output("layer0_data_quality", "clean_damage_sites")
    grid = load_output("layer2_population_exposure", "exposure_grid")
    mmi6 = next(r for r in e["thresholdSensitivity"] if r["threshold"] == 6)
    mmi7 = next(r for r in e["thresholdSensitivity"] if r["threshold"] == 7)
    hh = a["headline"]["codHospital"]
    return [
        {"layer": 0, "name": "Data & quality", "finding": f"{clean['originalSites']:,} UNOSAT sites read, {clean['cleanSites']:,} kept after "
         f"excluding 'Possible Damage'; the independent audit ran {audit.get('checks')} checks with {audit.get('fail', 0)} failures."},
        {"layer": 1, "name": "Earthquake", "finding": f"M{s['mainShock']['magnitude']} main shock at {s['mainShock']['depthKm']} km depth; "
         f"{s['counts']['total']} events in the catalogue; Gutenberg-Richter b = {s['gutenbergRichter'].get('b', s['gutenbergRichter'].get('bValue'))}."},
        {"layer": 2, "name": "Population exposure", "finding": f"{mmi6['exposedPopulation']:,} people inside the MMI VI contour and "
         f"{mmi7['exposedPopulation']:,} inside MMI VII (app method); the team's pixel method gives {grid['grid2017']['mmi7plus']:,} at MMI VII on the 2017 grid."},
        {"layer": 3, "name": "Satellite damage", "finding": f"{d['unosat']['reproduction']['total']:,} UNOSAT sites reproduced exactly; "
         f"damage is far more concentrated than people (Gini {dp['concentration']['damageGini']:.2f} vs {dp['concentration']['populationGini']:.2f})."},
        {"layer": 4, "name": "Shaking vs damage", "finding": f"Destroyed share differs by band (chi-square {d['damageByIntensity']['independenceTest']['statistic']:.0f}, "
         f"V {d['damageByIntensity']['independenceTest']['cramersV']:.2f}); at cell level Spearman rho = {h1['cellLevel'][0]['rho']:.2f}: H1 {h1['verdict']}."},
        {"layer": 5, "name": "Machine learning", "finding": f"A depth-7 decision tree on PGA/PGV/MMI reaches Macro-F1 {ml['test']['treeMacroF1']:.3f} "
         f"vs {ml['test']['baselineMacroF1']:.3f} for the baseline; shaking alone cannot separate the damage classes."},
        {"layer": 6, "name": "Road network", "finding": f"Only {i['network']['blockageMatching']['matched']} of 184 blockages sit on the 2015 strategic network; "
         f"{i['network']['blockageMatching']['whatTheBlockagesSitOn']['noMappedRoadWithinQueryBox']} have no mapped road within 600 m."},
        {"layer": 7, "name": "Relief supply chain", "finding": (lambda o: f"From Kathmandu to {i['network']['routes']['pairs']} districts: "
         f"{o.get('UNCHANGED', 0)} unchanged, {o.get('DETOUR', 0)} detour (+{i['network']['routes']['detourExtraKm']['maxExtraKm']} km), "
         f"{o.get('SEVERED', 0)} severed, {o.get('NOT_ROUTABLE_BASELINE', 0)} with no route on the 2015 map.")(i['network']['routes']['outcomes'])},
        {"layer": 8, "name": "Health access", "finding": f"{hh['byCategory']['DISCONNECTED']:,} road-connected people lost every road route to a hospital; "
         f"median distance stays {hh['medianScenarioKm']} km; Pareto front: {', '.join(a['pressure']['paretoFront'])}."},
    ]


def main():
    section("Every presentation fact, recomputed")
    table, ours = check_facts()
    for status, n in table["status"].value_counts().items():
        show(status, n)
    for r in table[~table["status"].isin(["matches the app", "text only - not recomputed", "map drawing data - not recomputed"])].itertuples():
        show(f"  {r.fact}", r.status)
    save_csv(LAYER, "presentation_facts_checked", table)

    section("Headline findings, one per layer")
    findings = []
    try:
        findings = headline_findings(ours)
    except (KeyError, TypeError) as error:  # a team output missing a field: report, do not hide
        show("headline findings incomplete", repr(error))
    for f in findings:
        print(f"  {f['layer']}  {f['name']:<22} {f['finding']}")
    save_json(LAYER, "synthesis", {"findings": findings, "facts": table.to_dict(orient="records"),
                                   "factsMatching": int((table["status"] == "matches the app").sum()), "factsTotal": len(table)})
    return table


if __name__ == "__main__":
    main()
