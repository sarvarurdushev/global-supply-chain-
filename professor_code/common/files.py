"""Reading inputs and writing outputs, plus a little printing so every script
reports what it does in the same way."""

import json
import math
from datetime import date

import numpy as np
import pandas as pd

from common.paths import APP_ANALYSIS, FIGURES, OUTPUTS, PROCESSED, REGISTRY


# ---------------------------------------------------------------- reading


def load_processed(name):
    """Return the `data` part of a processed dataset, e.g. load_processed('nepal-2015-seismic').

    Every processed file has the same envelope (source, lineage, quality, limitations)
    around a `data` object; the analyses only need `data`.
    """
    with open(PROCESSED / f"{name}.json", encoding="utf-8") as f:
        return json.load(f)["data"]


def load_processed_envelope(name):
    """The whole processed file, including its source and quality records."""
    with open(PROCESSED / f"{name}.json", encoding="utf-8") as f:
        return json.load(f)


def load_registry(dataset_id):
    """The registry record of one dataset: publisher, URL, licence, limitations."""
    with open(REGISTRY / f"{dataset_id}.json", encoding="utf-8") as f:
        return json.load(f)


def load_app_result(name):
    """The `results` of one of the app's analysis files in data/analysis/."""
    with open(APP_ANALYSIS / f"nepal-2015-{name}.json", encoding="utf-8") as f:
        return json.load(f)["results"]


# ---------------------------------------------------------------- writing


def _to_plain(value):
    """Turn numpy / pandas values into plain Python so json.dump accepts them."""
    if isinstance(value, dict):
        return {str(k): _to_plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_to_plain(v) for v in value]
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        value = float(value)
    if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
        return None
    if isinstance(value, (np.bool_,)):
        return bool(value)
    if isinstance(value, (pd.Timestamp, date)):
        return value.isoformat()
    return value


def save_json(layer, name, data):
    """Write outputs/<layer>/<name>.json and return the path."""
    folder = OUTPUTS / layer
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{name}.json"
    with open(path, "w", encoding="utf-8") as f:
        json.dump(_to_plain(data), f, indent=1, ensure_ascii=False)
        f.write("\n")
    return path


def save_csv(layer, name, frame):
    """Write outputs/<layer>/<name>.csv (no row numbers) and return the path."""
    folder = OUTPUTS / layer
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{name}.csv"
    frame.to_csv(path, index=False)
    return path


def save_figure(layer, name, fig):
    """Save a matplotlib figure as figures/<layer>/<name>.png and close it."""
    import matplotlib.pyplot as plt

    folder = FIGURES / layer
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{name}.png"
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    return path


def load_output(layer, name):
    """Read back a JSON output written by another layer (used by later layers)."""
    with open(OUTPUTS / layer / f"{name}.json", encoding="utf-8") as f:
        return json.load(f)


# ---------------------------------------------------------------- printing


def section(title):
    """Print a step heading, e.g. section('STEP 2: Count events per magnitude band')."""
    print()
    print("=" * 72)
    print(title)
    print("=" * 72)


def show(label, value):
    """Print one labelled result on one line."""
    if isinstance(value, (bool, np.bool_)):
        value = "yes" if value else "NO"
    elif isinstance(value, float):
        value = f"{value:,.4f}".rstrip("0").rstrip(".")
    elif isinstance(value, (int, np.integer)):
        value = f"{value:,}"
    print(f"  {label:<48} {value}")
