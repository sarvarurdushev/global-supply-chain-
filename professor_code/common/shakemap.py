"""The USGS ShakeMap: modelled shaking intensity (MMI), acceleration (PGA) and
velocity (PGV) for the 25 April 2015 earthquake.

Two products are used in this project, and they are NOT the same model:

  * the 2017 grid (ShakeMap Atlas v5, event 20150425061125, 0.033 deg spacing)
    - used by the team's analyses (Shakhriyor, Sardorbek, Aziz, Azizbek);
  * the 2020 contours and grid (ShakeMap 4.0 atlas, event us20002926,
    0.0167 deg spacing, 435 intensity observations, finite-fault model)
    - used by the app's analyses.

`read_grid` reads the column names from the file header instead of assuming an
order: the two grids list their columns in different orders
(LON LAT PGA PGV MMI ... versus LON LAT MMI PGA PGV ...).
"""

import re

import numpy as np
import pandas as pd

from common.geo import points_in_ring


def read_grid(path):
    """Read a ShakeMap grid.xml into (header, table).

    header: event id, version, processing time, magnitude, epicentre, grid size.
    table:  one row per grid point with the columns named in the file (LON, LAT, MMI, PGA, PGV, ...).
    """
    text = open(path, encoding="utf-8").read()

    def attribute(tag, name):
        match = re.search(rf"<{tag}\b[^>]*\b{name}=\"([^\"]*)\"", text)
        return match.group(1) if match else None

    header = {
        "event_id": attribute("shakemap_grid", "event_id"),
        "version": attribute("shakemap_grid", "shakemap_version"),
        "code_version": attribute("shakemap_grid", "code_version"),
        "processed": attribute("shakemap_grid", "process_timestamp"),
        "magnitude": float(attribute("event", "magnitude")),
        "depth_km": float(attribute("event", "depth")),
        "epicentre_lon": float(attribute("event", "lon")),
        "epicentre_lat": float(attribute("event", "lat")),
        "lon_min": float(attribute("grid_specification", "lon_min")),
        "lon_max": float(attribute("grid_specification", "lon_max")),
        "lat_min": float(attribute("grid_specification", "lat_min")),
        "lat_max": float(attribute("grid_specification", "lat_max")),
        "nlon": int(attribute("grid_specification", "nlon")),
        "nlat": int(attribute("grid_specification", "nlat")),
    }

    # <grid_field index="3" name="MMI" units="intensity" />  ->  column 3 is MMI
    fields = re.findall(r'<grid_field index="(\d+)" name="(\w+)" units="([^"]*)"', text)
    fields.sort(key=lambda f: int(f[0]))
    columns = [name for _, name, _ in fields]
    header["units"] = {name: units for _, name, units in fields}

    body = text.split("<grid_data>")[1].split("</grid_data>")[0]
    values = np.array(body.split(), dtype=float).reshape(-1, len(columns))
    table = pd.DataFrame(values, columns=columns)

    header["lon_step"] = (header["lon_max"] - header["lon_min"]) / (header["nlon"] - 1)
    header["lat_step"] = (header["lat_max"] - header["lat_min"]) / (header["nlat"] - 1)
    return header, table


# ------------------------------------------------------------ contours (2020)


def contours_to_rings(features, min_ring_positions=4):
    """Turn the MMI contour lines into closed rings that can contain points.

    A contour line that is closed (first point == last point) is a ring. A line
    that is NOT closed runs off the edge of the model grid; closing it would invent
    a boundary, so it is dropped and reported. A whole intensity level is used only
    if every part of it is closed - otherwise a count "inside MMI x" would silently
    miss the open parts. Parts with fewer than 4 points are digitising noise and
    are skipped without disqualifying the level.

    Returns {"levels": [{"mmi": 4.5, "rings": [...]}, ...] (weakest first),
             "excluded": [...], "usable_levels": [...]}.
    """
    levels = {}
    excluded = []
    for feature in features:
        mmi = feature["properties"].get("mmi")
        if mmi is None:
            continue
        geometry = feature["geometry"]
        parts = geometry["coordinates"] if geometry["type"] == "MultiLineString" else [geometry["coordinates"]]
        rings = []
        for part in parts:
            if len(part) < min_ring_positions:
                excluded.append({"mmi": mmi, "reason": "fewer positions than a ring needs", "positions": len(part)})
                continue
            closed = abs(part[0][0] - part[-1][0]) < 1e-6 and abs(part[0][1] - part[-1][1]) < 1e-6
            if not closed:
                excluded.append({"mmi": mmi, "reason": "contour is not closed; it runs beyond the ShakeMap grid", "positions": len(part)})
                continue
            rings.append(part)
        open_parts = sum(1 for e in excluded if e["mmi"] == mmi and e["reason"].startswith("contour is not closed"))
        if rings and open_parts == 0:
            levels[mmi] = rings
        elif rings:
            excluded.append({"mmi": mmi, "reason": (f"LEVEL DROPPED: {open_parts} of {len(parts)} parts run beyond the ShakeMap grid and cannot be closed, "
                                       "so a containment count here would silently omit the rest of the area at this intensity"), "positions": None})

    ordered = sorted(levels)
    return {
        "levels": [{"mmi": m, "rings": levels[m]} for m in ordered],
        "excluded": excluded,
        "usable_levels": ordered,
    }


def intensity_at(rings, lon, lat):
    """The highest contour level that contains each point (NaN outside them all).

    Levels are tested from the strongest down, so the first containment wins - the
    correct answer for nested contours.
    """
    lon = np.asarray(lon, dtype=float)
    lat = np.asarray(lat, dtype=float)
    result = np.full(lon.shape, np.nan)
    for level in reversed(rings["levels"]):
        still_open = np.isnan(result)
        if not still_open.any():
            break
        for ring in level["rings"]:
            inside = np.zeros(lon.shape, dtype=bool)
            inside[still_open] = points_in_ring(lon[still_open], lat[still_open], ring)
            result[inside & np.isnan(result)] = level["mmi"]
    return result
