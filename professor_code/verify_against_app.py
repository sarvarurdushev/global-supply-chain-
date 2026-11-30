"""
VERIFY — do the Python scripts reproduce the app's numbers exactly?

The app (the web presentation) reads its numbers from data/analysis/*.json, which
the project's JavaScript pipeline writes. Each Python script in this folder
recomputes the same analysis independently and writes outputs/<layer>/<name>.json.
This script walks both files side by side and reports every value that differs.

    python verify_against_app.py            # all checks
    python verify_against_app.py layer2     # only checks whose name starts with "layer2"

A check passes when every number and every piece of text the Python output holds
equals the app's value at the same place (numbers to 1e-9 relative). Keys that only
the Python side has (extra detail written for the professor) are listed, not failed.
Keys the app has and Python does not compute (mostly explanatory prose) are skipped.

Run the layer scripts first (run_all.py does both).
"""

import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # lets us import `common`

from common.paths import APP_ANALYSIS, OUTPUTS

# name, python output (layer, file, path inside), app artefact (file, path inside)
CHECKS = [
    ("layer1 earthquake sequence", ("layer1_earthquake", "earthquake_analysis", []),
     ("nepal-2015-seismic-analysis", ["results"])),
    ("layer2 exposure (contours)", ("layer2_population_exposure", "exposure_contours", ["results"]),
     ("nepal-2015-population-exposure", ["results"])),
    ("layer2 OCHA comparison", ("layer2_population_exposure", "exposure_contours", ["comparison"]),
     ("nepal-2015-population-exposure", ["comparison"])),
    ("layer3 satellite damage", ("layer3_satellite_damage", "satellite_damage", ["results"]),
     ("nepal-2015-damage-analysis", ["results"])),
    ("layer3 damage near people", ("layer3_satellite_damage", "damage_and_population", ["results"]),
     ("nepal-2015-damage-population", ["results"])),
    ("layer4 damage mix by contour", ("layer4_shaking_vs_damage", "damage_by_intensity", ["results"]),
     ("nepal-2015-damage-analysis", ["results", "damageByIntensity"])),
    ("layer6 road network", ("layer6_road_network", "road_network", ["results"]),
     ("nepal-2015-infrastructure-analysis", ["results"])),
    ("layer7 relief routes", ("layer7_relief_supply_chain", "relief_routes", ["results"]),
     ("nepal-2015-infrastructure-analysis", ["results"])),
    ("layer8 health access", ("layer8_health_access", "health_access", ["results"]),
     ("nepal-2015-health-access", ["results"])),
]

TOLERANCE = 1e-9


def dig(data, path):
    for key in path:
        data = data[key]
    return data


def compare(ours, app, where, problems, extra):
    """Walk `ours` and record every place where it disagrees with `app`."""
    if isinstance(ours, dict):
        if not isinstance(app, dict):
            problems.append(f"{where}: Python has an object, the app has {type(app).__name__}")
            return
        for key, value in ours.items():
            if key not in app:
                extra.append(f"{where}.{key}")
                continue
            compare(value, app[key], f"{where}.{key}", problems, extra)
        return
    if isinstance(ours, list):
        if not isinstance(app, list):
            problems.append(f"{where}: Python has a list, the app has {type(app).__name__}")
            return
        if len(ours) != len(app):
            problems.append(f"{where}: Python has {len(ours)} items, the app has {len(app)}")
        for i, (a, b) in enumerate(zip(ours, app)):
            compare(a, b, f"{where}[{i}]", problems, extra)
        return
    if isinstance(ours, bool) or isinstance(app, bool) or ours is None or app is None:
        if ours != app:
            problems.append(f"{where}: Python {ours!r}, app {app!r}")
        return
    if isinstance(ours, (int, float)) and isinstance(app, (int, float)):
        if math.isnan(ours) and math.isnan(app):
            return
        if abs(ours - app) > TOLERANCE * max(1.0, abs(app)):
            problems.append(f"{where}: Python {ours!r}, app {app!r}")
        return
    if ours != app:
        problems.append(f"{where}: Python {ours!r}, app {app!r}")


def count_leaves(value):
    if isinstance(value, dict):
        return sum(count_leaves(v) for v in value.values())
    if isinstance(value, list):
        return sum(count_leaves(v) for v in value)
    return 1


def run(selected=None, quiet=False):
    """Compare every check; print the result; return (number of failed checks, one row per check)."""
    if quiet:
        import contextlib
        import io
        with contextlib.redirect_stdout(io.StringIO()):
            return run(selected)
    failures = 0
    rows = []
    for name, (layer, file, our_path), (artefact, app_path) in CHECKS:
        if selected and not name.startswith(selected):
            continue
        our_file = OUTPUTS / layer / f"{file}.json"
        if not our_file.exists():
            print(f"[MISSING] {name}: run {layer}/{file}.py first")
            failures += 1
            continue
        ours = dig(json.loads(our_file.read_text()), our_path)
        app = dig(json.loads((APP_ANALYSIS / f"{artefact}.json").read_text()), app_path)
        problems, extra = [], []
        compare(ours, app, "", problems, extra)
        compared = count_leaves(ours)
        status = "PASS" if not problems else "FAIL"
        failures += bool(problems)
        rows.append({"check": name, "status": status, "valuesCompared": compared, "valuesDiffering": len(problems),
                     "pythonScript": f"{layer}/{file}.py", "appFile": f"data/analysis/{artefact}.json"})
        print(f"[{status}] {name}: {compared:,} values compared, {len(problems)} differ, "
              f"{len(extra)} Python-only keys")
        for p in problems[:15]:
            print(f"         {p}")
        if len(problems) > 15:
            print(f"         ... and {len(problems) - 15} more")
    print()
    print(f"{len(rows) - failures} of {len(rows)} checks pass" if rows else "no checks selected")
    return failures, rows


if __name__ == "__main__":
    failed, _rows = run(sys.argv[1] if len(sys.argv) > 1 else None)
    sys.exit(1 if failed else 0)
