"""The WorldPop 2015 population grid, aggregated to 1 km cells.

The committed file stores only the populated cells. Each populated cell is written
as a "gap" (how many cells to skip, counting row by row from the north-west corner)
and a head count. Decoding walks the gaps back into positions; the result is exact.
"""

import numpy as np
import pandas as pd

from common.files import load_processed


def load_population_1km():
    """Return a table with one row per populated 1 km cell: lon, lat (cell centre) and people."""
    data = load_processed("nepal-2015-population-1km")
    grid = data["grid"]
    index = np.cumsum(np.asarray(data["gaps"], dtype=np.int64)) - 1  # position of each cell in the full grid
    col = index % grid["cols"]
    row = index // grid["cols"]
    return pd.DataFrame(
        {
            "lon": grid["originLon"] + col * grid["stepLon"],
            "lat": grid["originLat"] - row * grid["stepLat"],
            "people": np.asarray(data["people"], dtype=float),
        }
    )
