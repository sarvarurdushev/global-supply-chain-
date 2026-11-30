"""Geography helpers: is a point inside a polygon, how far apart are two points,
and how big is an area.

The point-in-polygon test is the classic even-odd ray-casting rule (cast a ray
to the right of the point; an odd number of edge crossings means inside). It is
written with numpy so it tests thousands of points at once, and it uses exactly
the same arithmetic as the app's `pointInPolygon`, so both give the same answer
for every point.
"""

import numpy as np
from pyproj import Transformer

EARTH_RADIUS_KM = 6371.0

# WGS 84 longitude/latitude -> UTM zone 45 North (metres). Nepal lies in zones 44-45;
# zone 45 is the study area's zone, used for every distance and area in metres.
_TO_UTM45 = Transformer.from_crs("EPSG:4326", "EPSG:32645", always_xy=True)


def points_in_ring(lon, lat, ring):
    """True for each point (lon[i], lat[i]) that lies inside one closed ring.

    ring: a list of [lon, lat] positions (first == last).
    """
    x = np.asarray(lon, dtype=float)
    y = np.asarray(lat, dtype=float)
    r = np.asarray(ring, dtype=float)
    inside = np.zeros(x.shape, dtype=bool)

    # Cheap rejection: a point outside the ring's bounding box cannot be inside it.
    box = (x >= r[:, 0].min()) & (x <= r[:, 0].max()) & (y >= r[:, 1].min()) & (y <= r[:, 1].max())
    if not box.any():
        return inside
    xs, ys = x[box], y[box]
    hit = np.zeros(xs.shape, dtype=bool)

    xi, yi = r[:, 0], r[:, 1]
    xj, yj = np.roll(xi, 1), np.roll(yi, 1)  # the previous vertex (the last one for vertex 0)
    for k in range(len(r)):
        crosses = (yi[k] > ys) != (yj[k] > ys)  # this edge spans the point's latitude
        if not crosses.any():
            continue
        with np.errstate(divide="ignore", invalid="ignore"):
            x_cross = (xj[k] - xi[k]) * (ys - yi[k]) / (yj[k] - yi[k]) + xi[k]
        hit ^= crosses & (xs < x_cross)  # each crossing to the right flips inside/outside

    inside[box] = hit
    return inside


def points_in_polygon(lon, lat, geometry):
    """True for each point inside a GeoJSON Polygon or MultiPolygon (holes respected)."""
    x = np.asarray(lon, dtype=float)
    y = np.asarray(lat, dtype=float)
    if geometry["type"] == "Polygon":
        polygons = [geometry["coordinates"]]
    elif geometry["type"] == "MultiPolygon":
        polygons = geometry["coordinates"]
    else:
        return np.zeros(x.shape, dtype=bool)

    result = np.zeros(x.shape, dtype=bool)
    for rings in polygons:
        if not rings:
            continue
        in_outer = points_in_ring(x, y, rings[0])
        in_hole = np.zeros(x.shape, dtype=bool)
        for hole in rings[1:]:
            in_hole |= points_in_ring(x, y, hole)
        result |= in_outer & ~in_hole
    return result


def haversine_km(lon1, lat1, lon2, lat2, radius_km=EARTH_RADIUS_KM):
    """Great-circle distance in km between points on a sphere (works on arrays)."""
    p1, p2 = np.radians(lat1), np.radians(lat2)
    dlat = p2 - p1
    dlon = np.radians(np.asarray(lon2) - np.asarray(lon1))
    a = np.sin(dlat / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(dlon / 2) ** 2
    return 2 * radius_km * np.arcsin(np.sqrt(np.clip(a, 0, 1)))


def to_utm(lon, lat):
    """Longitude/latitude -> UTM 45N easting/northing in metres."""
    return _TO_UTM45.transform(lon, lat)


def distance_metres(lon_a, lat_a, lon_b, lat_b):
    """Straight-line distance in metres, measured in UTM 45N."""
    ea, na = to_utm(lon_a, lat_a)
    eb, nb = to_utm(lon_b, lat_b)
    return np.hypot(np.asarray(ea) - eb, np.asarray(na) - nb)


def ring_area_sq_metres(ring):
    """Area of one ring in square metres (shoelace formula in UTM 45N)."""
    r = np.asarray(ring, dtype=float)
    if len(r) < 3:
        return 0.0
    e, n = to_utm(r[:, 0], r[:, 1])
    e, n = np.asarray(e), np.asarray(n)
    return abs(np.sum(np.roll(e, 1) * n - e * np.roll(n, 1)) / 2)


def polygon_area_sq_metres(geometry):
    """Area of a GeoJSON Polygon or MultiPolygon in square metres (holes subtracted)."""
    polygons = [geometry["coordinates"]] if geometry["type"] == "Polygon" else geometry["coordinates"]
    total = 0.0
    for rings in polygons:
        for i, ring in enumerate(rings):
            area = ring_area_sq_metres(ring)
            total += area if i == 0 else -area
    return total


def distance_to_polygon_degrees(lon, lat, geometry):
    """Shortest distance (in degrees) from one point to a polygon's edges.

    Used only to RANK candidate polygons (which district is nearest), never as a
    reported distance, so degrees are enough.
    """
    polygons = [geometry["coordinates"]] if geometry["type"] == "Polygon" else geometry["coordinates"]
    best = np.inf
    for rings in polygons:
        for ring in rings:
            r = np.asarray(ring, dtype=float)
            ax, ay, bx, by = r[:-1, 0], r[:-1, 1], r[1:, 0], r[1:, 1]
            dx, dy = bx - ax, by - ay
            length2 = dx * dx + dy * dy
            with np.errstate(divide="ignore", invalid="ignore"):
                t = np.clip(((lon - ax) * dx + (lat - ay) * dy) / length2, 0, 1)
            t = np.where(length2 == 0, 0, t)
            d = np.hypot(lon - (ax + t * dx), lat - (ay + t * dy))
            best = min(best, float(d.min()))
    return best
