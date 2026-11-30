"""Where everything lives. Every other file builds its paths from these."""

from pathlib import Path

# professor_code/common/paths.py -> the repository root is two folders up
REPO = Path(__file__).resolve().parents[2]

# Inputs
PROCESSED = REPO / "data" / "processed"  # cleaned source data, committed to the repository
RAW = REPO / "data" / "raw"  # large downloads (git-ignored), fetched by layer 0
REGISTRY = REPO / "data" / "registry"  # one record per dataset: source URL, licence, limitations

# The app's analysis results (written by the original JavaScript pipeline, and for the
# team's analyses by this Python code). verify_against_app.py compares against these.
APP_ANALYSIS = REPO / "data" / "analysis"

# Outputs of this Python code
PROFESSOR = REPO / "professor_code"
OUTPUTS = PROFESSOR / "outputs"
FIGURES = PROFESSOR / "figures"
