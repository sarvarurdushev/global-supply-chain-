"""
RUN ALL — every analysis, in layer order, then the check against the app and the export.

    python run_all.py              everything (about 3 minutes; downloads ~100 MB the first time)
    python run_all.py --skip-downloads    only the layers that read committed data (no internet)

Each script prints its steps and writes outputs/<layer>/ and figures/<layer>/.
The order matters only where a later layer reads an earlier one's output
(compare_methods reads exposure_grid; synthesis reads layers 1-8).
"""

import runpy
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

# (script, needs the large downloads in data/raw/)
SCRIPTS = [
    ("layer0_data_quality/download_sources.py", True),
    ("layer0_data_quality/data_sources_and_checks.py", True),
    ("layer0_data_quality/clean_damage_sites.py", True),
    ("layer0_data_quality/audit_damage_sites.py", True),
    ("layer1_earthquake/earthquake_analysis.py", False),
    ("layer2_population_exposure/exposure_grid.py", True),
    ("layer2_population_exposure/exposure_contours.py", False),
    ("layer2_population_exposure/compare_methods.py", True),
    ("layer3_satellite_damage/satellite_damage.py", False),
    ("layer3_satellite_damage/damage_and_population.py", False),
    ("layer4_shaking_vs_damage/h1_cell_level.py", True),
    ("layer4_shaking_vs_damage/damage_by_intensity.py", False),
    ("layer5_machine_learning/damage_classifier.py", True),
    ("layer6_road_network/road_network.py", False),
    ("layer7_relief_supply_chain/relief_routes.py", False),
    ("layer8_health_access/health_access.py", False),
    ("layer9_synthesis/synthesis.py", False),
]


def refresh_fact_list():
    """Re-export the list of presentation facts from the app, if Node.js is installed."""
    if not shutil.which("node"):
        print("node not found: using the committed layer9_synthesis/presentation_facts.json")
        return
    script = (
        "import('./src/nepal/briefing/facts.js').then((m) => {"
        "const facts = Object.entries(m.FACTS).map(([id, f]) => ({id, artefact: f.artefact, path: f.path, "
        "source: f.source ?? null, cls: f.cls ?? null, record: f.record ?? null}));"
        "const note = 'Every number the presentation shows: the fact id, the analysis file it is read from and the path inside it. "
        "Exported from src/nepal/briefing/facts.js by run_all.py (node); synthesis.py recomputes each one from the Python outputs.';"
        "require('fs').writeFileSync('professor_code/layer9_synthesis/presentation_facts.json', JSON.stringify({note, facts}, null, 1) + '\\n');})"
    )
    subprocess.run(["node", "-e", script], cwd=HERE.parent, check=True)


def main():
    skip_downloads = "--skip-downloads" in sys.argv
    refresh_fact_list()
    timings = []
    for script, needs_downloads in SCRIPTS:
        if skip_downloads and needs_downloads:
            print(f"\n### skipped (needs the downloads): {script}")
            continue
        print(f"\n{'#' * 72}\n### {script}\n{'#' * 72}")
        start = time.time()
        runpy.run_path(str(HERE / script), run_name="__main__")
        timings.append((script, time.time() - start))

    print(f"\n{'#' * 72}\n### verify_against_app.py\n{'#' * 72}")
    from verify_against_app import run
    failed, _rows = run()
    print(f"\n{'#' * 72}\n### export_for_app.py\n{'#' * 72}")
    from export_for_app import main as export
    export()

    print("\nTime per script:")
    for script, seconds in timings:
        print(f"  {seconds:6.1f} s  {script}")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
