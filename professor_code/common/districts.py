"""Which district is a point in? (The 75 districts of 2015, OCHA COD-AB.)

Two steps, used by every layer that reports by district:
  1. CONTAINMENT. Test the districts in file order with the even-odd rule; the
     first one that contains the point wins. A bounding-box test first skips the
     districts that cannot possibly contain it.
  2. NEAREST DISTRICT, for the few points that fall in the thin gaps the
     simplified (100 m) district outlines leave along shared borders. The distance
     to every district edge is measured and the closest district is taken - but
     only within a stated tolerance, and the count placed this way is reported.
"""

import numpy as np

from common.geo import points_in_polygon


def district_containing(lon, lat, districts):
    """Index (into `districts`) of the district containing each point, or -1 for none."""
    lon, lat = np.asarray(lon, dtype=float), np.asarray(lat, dtype=float)
    inside = np.full(len(lon), -1)
    for i, feature in enumerate(districts):
        west, south, east, north = feature["properties"]["bbox"]
        candidates = np.flatnonzero((inside < 0) & (lon >= west) & (lon <= east) & (lat >= south) & (lat <= north))
        if len(candidates):
            hit = points_in_polygon(lon[candidates], lat[candidates], feature["geometry"])
            inside[candidates[hit]] = i
    return inside


def distance_to_polygon_degrees_many(lon, lat, geometry):
    """Shortest distance (in degrees) from MANY points to one polygon's edges.

    Degrees are only good for RANKING districts (which one is nearest); a distance
    that is reported is converted to metres or km afterwards.
    """
    polygons = [geometry["coordinates"]] if geometry["type"] == "Polygon" else geometry["coordinates"]
    best = np.full(len(lon), np.inf)
    px, py = np.asarray(lon, dtype=float)[:, None], np.asarray(lat, dtype=float)[:, None]
    for rings in polygons:
        for ring in rings:
            r = np.asarray(ring, dtype=float)
            ax, ay, bx, by = r[:-1, 0], r[:-1, 1], r[1:, 0], r[1:, 1]
            dx, dy = bx - ax, by - ay
            length2 = dx * dx + dy * dy
            with np.errstate(divide="ignore", invalid="ignore"):
                t = np.clip(((px - ax) * dx + (py - ay) * dy) / length2, 0, 1)
            t = np.where(length2 == 0, 0, t)
            best = np.minimum(best, np.hypot(px - (ax + t * dx), py - (ay + t * dy)).min(axis=1))
    return best


def nearest_district(lon, lat, districts):
    """(index of the nearest district, distance to it in degrees) for each point.

    Ties go to the first district in file order, as in the app.
    """
    lon, lat = np.asarray(lon, dtype=float), np.asarray(lat, dtype=float)
    if len(lon) == 0:
        return np.zeros(0, int), np.zeros(0)
    distances = np.column_stack([distance_to_polygon_degrees_many(lon, lat, f["geometry"]) for f in districts])
    best = distances.argmin(axis=1)
    return best, distances[np.arange(len(lon)), best]


def district_names(districts):
    return [f["properties"]["district"] for f in districts]
