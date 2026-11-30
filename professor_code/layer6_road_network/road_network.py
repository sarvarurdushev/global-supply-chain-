"""
LAYER 6 · ROAD NETWORK — which roads were blocked, and what did that do to the network?
(a Python copy of the first half of pipelines/analyse/infrastructure.mjs; the routes
 between districts are layer7_relief_supply_chain/relief_routes.py)

QUESTION
    What exactly are the NGA "blocked road" and "landslide" features? Were blockages
    near landslides? How many blockages sit on the mapped road network, and how far
    does losing those roads break the network apart?

DATA
    NGA infrastructure damage: 179 blocked-road lines, 5 bridges out, 51 landslide polygons
    OpenStreetMap roads as they were on 2015-04-24 (motorway ... tertiary): 2,129 ways
    OpenStreetMap roads of EVERY class within ~600 m of each blockage (diagnosis)
    75 districts, ShakeMap contours, WorldPop 1 km population

METHOD
    1. Measure the features before describing them: a median blocked-road "line" is
       65 m long - an obstruction MARKER, not the length of road closed.
    2. Count features per district and per shaking band.
    3. Road-landslide association across distances 0-1,000 m (not at one chosen
       distance); the headline distance comes from the geometry itself.
    4. Build the road graph: cut ways at junctions -> nodes and edges (common/roads.py).
    5. Snap every blockage to its nearest edge, at 25-500 m; pick the tolerance at the
       knee of that curve. Diagnose the unmatched ones against roads of every class.
    6. Remove the blocked edges and count the connected components again.

OUTPUT
    outputs/layer6_road_network/road_network.json, blocked_roads_by_district.csv, blockage_matching.csv
    figures/layer6_road_network/*.png
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # lets us import `common`

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from common.datasets import load_contour_rings, load_districts
from common.districts import district_containing, district_names
from common.files import load_processed, load_processed_envelope, save_csv, save_figure, save_json, section, show
from common.geo import polygon_area_sq_metres, to_utm
from common.population import load_population_1km
from common.roads import (_project, build_road_graph, component_profile, disabled_edges_for,
                          match_blockages_to_edges, point_to_segment, segment_to_segment)
from common.rounding import js_fixed, js_round
from common.shakemap import intensity_at

LAYER = "layer6_road_network"
ASSOCIATION_TOLERANCES_METRES = [0, 25, 50, 100, 250, 500, 1000]
SNAP_TOLERANCES_METRES = [25, 50, 100, 250, 500]
SNAP_CEILING_METRES = 100  # beyond this a marker can attach to a parallel street
STRATEGIC = ["motorway", "trunk", "primary", "secondary", "tertiary"]

# What this layer cannot answer, and what would answer it. Stated, not hidden.
DATA_GAPS = [
    {"gap": "Road speeds and surface condition for April 2015",
     "consequence": "No travel time, and therefore no isochrone or response-time analysis.",
     "couldBeFilledBy": "A contemporaneous road inventory from the Department of Roads; not found in open form."},
    {"gap": "A digital elevation model for the study area",
     "consequence": "Landslide susceptibility cannot be related to slope or aspect, so §5.6’s terrain question is unanswered.",
     "couldBeFilledBy": "SRTM or ALOS AW3D30, both openly licensed; not ingested in this stage."},
    {"gap": "Which roads were checked and found open",
     "consequence": "Blockage counts have no denominator, exactly as the damage points have none.",
     "couldBeFilledBy": "Nothing published: the NGA products do not record an examined-area footprint."},
    {"gap": "Reopening dates for blocked roads",
     "consequence": "Disruption cannot be given a duration; every network result is a single snapshot.",
     "couldBeFilledBy": "Logistics Cluster access constraint updates; not machine-readable for this event."},
    {"gap": "A settlement gazetteer with populations",
     "consequence": "Landslide proximity is measured to modelled population cells rather than to named settlements.",
     "couldBeFilledBy": "OCHA COD-PS settlement points; not ingested in this stage."},
]


def quantile(values, p):
    """The app's quantile: the sorted value at floor(p x (n - 1)) - no interpolation."""
    if not values:
        return None
    s = sorted(values)
    return s[min(len(s) - 1, max(0, math.floor(p * (len(s) - 1))))]


def polyline_length_m(coords):
    pts = _project(coords)
    total = 0.0
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        total += math.hypot(x1 - x0, y1 - y0)
    return total


def point_in_ring(p, ring):
    inside = False
    j = len(ring) - 1
    for i in range(len(ring)):
        xi, yi = ring[i]
        xj, yj = ring[j]
        if (yi > p[1]) != (yj > p[1]) and p[0] < (xj - xi) * (p[1] - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


def polygons_of(geometry):
    return [geometry["coordinates"]] if geometry["type"] == "Polygon" else geometry["coordinates"]


def polyline_to_polygon_m(line_coords, geometry, projected_polygons=None):
    """0 if any vertex of the line is inside the polygon, else the shortest edge-to-edge distance."""
    line = _project(line_coords)
    best = math.inf
    for rings in projected_polygons or [[_project(r) for r in rings] for rings in polygons_of(geometry)]:
        outer, holes = rings[0], rings[1:]
        for p in line:
            if point_in_ring(p, outer) and not any(point_in_ring(p, h) for h in holes):
                return 0.0
        for ring in rings:
            for i in range(1, len(ring)):
                for j in range(1, len(line)):
                    d = segment_to_segment(line[j - 1], line[j], ring[i - 1], ring[i])
                    if d < best:
                        best = d
                    if best == 0:
                        return 0.0
    return best


def point_to_polygon_m(lon, lat, geometry):
    e, n = to_utm(lon, lat)
    p = (float(e), float(n))
    best = math.inf
    for rings in polygons_of(geometry):
        projected = [_project(r) for r in rings]
        if point_in_ring(p, projected[0]) and not any(point_in_ring(p, h) for h in projected[1:]):
            return 0.0
        for ring in projected:
            for i in range(1, len(ring)):
                best = min(best, point_to_segment(p, ring[i - 1], ring[i]))
    return best


def representative_position(geometry):
    """A point for a feature: the point itself, the half-way point of a line, or the vertex mean of a polygon."""
    if geometry["type"] == "Point":
        return geometry["coordinates"]
    if geometry["type"] == "LineString":
        coords = geometry["coordinates"]
        pts = _project(coords)
        lengths = [math.hypot(x1 - x0, y1 - y0) for (x0, y0), (x1, y1) in zip(pts, pts[1:])]
        total = 0.0
        for v in lengths:
            total += v
        travelled = 0.0
        for i, seg in enumerate(lengths):
            if travelled + seg >= total / 2:
                t = 0 if seg == 0 else (total / 2 - travelled) / seg
                (lon1, lat1), (lon2, lat2) = coords[i], coords[i + 1]
                return [lon1 + (lon2 - lon1) * t, lat1 + (lat2 - lat1) * t]
            travelled += seg
        return coords[0]
    ring = (geometry["coordinates"][0] if geometry["type"] == "MultiPolygon" else geometry["coordinates"])[0]
    lon = lat = 0.0
    for x, y in ring[:-1]:
        lon += x
        lat += y
    return [lon / (len(ring) - 1), lat / (len(ring) - 1)]


# ---------------------------------------------------------------- step 1

def blocked_road_geometry(features):
    lengths = [polyline_length_m(f["geometry"]["coordinates"]) for f in features]
    vertices = [len(f["geometry"]["coordinates"]) for f in features]
    spacings = []
    for f in features:
        pts = _project(f["geometry"]["coordinates"])
        spacings += [math.hypot(x1 - x0, y1 - y0) for (x0, y0), (x1, y1) in zip(pts, pts[1:])]
    total = 0.0
    for v in lengths:
        total += v
    return {"features": len(features), "totalLengthKm": js_fixed(total / 1000, 2),
            "lengthMetres": {k: js_round(quantile(lengths, p)) for k, p in [("min", 0), ("p25", .25), ("median", .5), ("p75", .75), ("max", 1)]},
            "vertices": {"min": min(vertices), "median": quantile(vertices, .5), "max": max(vertices)},
            "vertexSpacingMetres": {k: js_fixed(quantile(spacings, p), 1) for k, p in [("p10", .1), ("median", .5), ("p90", .9)]}}


def landslide_geometry(features):
    areas = [polygon_area_sq_metres(f["geometry"]) for f in features]
    radii = [math.sqrt(a / math.pi) for a in areas]
    total = 0.0
    for a in areas:
        total += a
    return {"features": len(features), "totalAreaHectares": js_fixed(total / 1e4, 1), "totalAreaSqKm": js_fixed(total / 1e6, 3),
            "areaSqMetres": {k: js_round(quantile(areas, p)) for k, p in [("min", 0), ("median", .5), ("p90", .9), ("max", 1)]},
            "equivalentRadiusMetres": {k: js_round(quantile(radii, p)) for k, p in [("min", 0), ("median", .5), ("p90", .9), ("max", 1)]}}


# ---------------------------------------------------------------- step 2

def by_area(features, district_of, intensity_of, point_of):
    """Count, length and area of features per district and per shaking band."""
    tables = {"byDistrict": {}, "byIntensity": {}}
    for f in features:
        lon, lat = point_of(f)
        district = district_of(lon, lat) or "(outside the district layer)"
        mmi = intensity_of(lon, lat)
        band = "outside contours" if mmi is None else f"MMI {mmi:g}"
        length = polyline_length_m(f["geometry"]["coordinates"]) if f["geometry"]["type"] == "LineString" else 0
        area = polygon_area_sq_metres(f["geometry"]) if f["geometry"]["type"] in ("Polygon", "MultiPolygon") else 0
        for table, key in [(tables["byDistrict"], district), (tables["byIntensity"], band)]:
            row = table.setdefault(key, {"id": key, "count": 0, "lengthMetres": 0.0, "areaSqMetres": 0.0})
            row["count"] += 1
            row["lengthMetres"] += length
            row["areaSqMetres"] += area

    def finish(table, by_key):
        rows = [{"id": r["id"], "count": r["count"], "lengthMetres": js_round(r["lengthMetres"]),
                 "areaHectares": js_fixed(r["areaSqMetres"] / 1e4, 2)} for r in table.values()]
        return sorted(rows, key=(lambda r: r["id"]) if by_key else (lambda r: -r["count"]))

    return {"byDistrict": finish(tables["byDistrict"], False), "byIntensity": finish(tables["byIntensity"], True)}


# ---------------------------------------------------------------- step 3

def association(roads, landslides):
    """Distance from every blocked road to the nearest landslide, and back."""
    slides = [[[_project(r) for r in rings] for rings in polygons_of(s["geometry"])] for s in landslides]
    matrix = np.array([[polyline_to_polygon_m(r["geometry"]["coordinates"], None, sl) for sl in slides] for r in roads])
    lengths = [polyline_length_m(r["geometry"]["coordinates"]) for r in roads]
    total_length = 0.0
    for v in lengths:
        total_length += v
    road_d = matrix.min(axis=1)
    curve = []
    for t in ASSOCIATION_TOLERANCES_METRES:
        hit = road_d <= t
        hit_len = 0.0
        for v, h in zip(lengths, hit):
            if h:
                hit_len += v
        curve.append({"toleranceMetres": t, "features": int(hit.sum()), "featureShare": js_fixed(hit.sum() / len(roads) * 100, 1),
                      "lengthMetres": js_round(hit_len), "lengthShare": js_fixed(hit_len / total_length * 100, 1)})
    road_to_slide = {"roadFeatures": len(roads), "landslideFeatures": len(landslides), "curve": curve,
                     "distanceMetres": {k: js_round(quantile(road_d.tolist(), p)) for k, p in [("min", 0), ("p25", .25), ("median", .5), ("p75", .75), ("max", 1)]}}
    slide_d = matrix.min(axis=0)
    slide_to_road = {
        "landslideFeatures": len(landslides),
        "perLandslide": [{"distanceMetres": js_round(slide_d[j]), "nearestRoad": int(matrix[:, j].argmin())} for j in range(len(landslides))],
        "curve": [{"toleranceMetres": t, "features": int((slide_d <= t).sum()), "featureShare": js_fixed((slide_d <= t).sum() / len(landslides) * 100, 1)}
                  for t in ASSOCIATION_TOLERANCES_METRES],
        "distanceMetres": {k: js_round(quantile(slide_d.tolist(), p)) for k, p in [("min", 0), ("median", .5), ("max", 1)]},
    }
    return road_to_slide, slide_to_road


def choose_snap_tolerance(curve):
    """The knee of the match curve: keep widening while each step adds >= 5 points of matches, up to 100 m."""
    chosen = curve[0]["toleranceMetres"]
    for prev, row in zip(curve, curve[1:]):
        if row["toleranceMetres"] > SNAP_CEILING_METRES:
            break
        if row["matchedShare"] - prev["matchedShare"] >= 5:
            chosen = row["toleranceMetres"]
        else:
            break
    return chosen


def network_inputs():
    """Graph, blockages, matches and the damaged graph - shared with layer 7."""
    nga = load_processed("nepal-2015-nga-infrastructure-damage")
    roads_file = load_processed_envelope("nepal-2015-osm-roads")
    graph = build_road_graph(roads_file["data"]["segments"])
    blockages = ([{"id": f"road-{i}", "kind": "blocked-road", "geometry": f["geometry"]} for i, f in enumerate(nga["blockedRoads"]["features"])]
                 + [{"id": f"bridge-{i}", "kind": "bridge-out", "geometry": f["geometry"]} for i, f in enumerate(nga["bridgesOut"]["features"])])
    matches = match_blockages_to_edges(graph, blockages, SNAP_TOLERANCES_METRES)
    snap = choose_snap_tolerance(matches["curve"])
    disabled = disabled_edges_for(matches, snap)
    return {"nga": nga, "roadsFile": roads_file, "graph": graph, "blockages": blockages, "matches": matches,
            "snapMetres": snap, "disabled": disabled, "damaged": graph.without(disabled)}


# ---------------------------------------------------------------- main

def main():
    nga = load_processed("nepal-2015-nga-infrastructure-damage")
    roads, bridges, slides = (nga[k]["features"] for k in ("blockedRoads", "bridgesOut", "landslides"))
    districts = load_districts()
    names = district_names(districts)
    rings = load_contour_rings()

    def district_of(lon, lat):
        i = district_containing([lon], [lat], districts)[0]
        return names[i] if i >= 0 else None

    def intensity_of(lon, lat):
        m = intensity_at(rings, np.array([lon]), np.array([lat]))[0]
        return None if np.isnan(m) else float(m)

    section("STEP 1: what the features are")
    road_check = blocked_road_geometry(roads)
    slide_check = landslide_geometry(slides)
    show("blocked-road features", road_check["features"])
    show("total line length (km)", road_check["totalLengthKm"])
    show("median feature length (m)", road_check["lengthMetres"]["median"])
    show("landslides / total area (ha)", f"{slide_check['features']} / {slide_check['totalAreaHectares']}")

    section("STEP 2: where they are")
    distribution = {
        "blockedRoads": by_area(roads, district_of, intensity_of, lambda f: representative_position(f["geometry"])),
        "bridgesOut": by_area(bridges, district_of, intensity_of, lambda f: f["geometry"]["coordinates"]),
        "landslides": by_area(slides, district_of, intensity_of, lambda f: representative_position(f["geometry"])),
    }
    for r in distribution["blockedRoads"]["byDistrict"][:6]:
        show(f"blocked roads in {r['id']}", r["count"])

    section("STEP 3: are blockages near landslides?")
    floor = road_check["vertexSpacingMetres"]["median"]
    radius = slide_check["equivalentRadiusMetres"]["median"]
    tolerance = {"headlineMetres": max(25, js_round(radius / 25) * 25), "geometryFloorMetres": floor,
                 "landslideCharacteristicRadiusMetres": radius}
    road_to_slide, slide_to_road = association(roads, slides)
    headline = next(r for r in road_to_slide["curve"] if r["toleranceMetres"] == tolerance["headlineMetres"])
    for r in road_to_slide["curve"]:
        show(f"within {r['toleranceMetres']} m of a landslide", f"{r['features']} roads ({r['featureShare']}%)")
    show("headline tolerance (one landslide radius)", f"{tolerance['headlineMetres']} m")

    # Landslides and people nearby.
    cells = load_population_1km()
    ce, cn = (np.asarray(v) for v in to_utm(cells["lon"].to_numpy(), cells["lat"].to_numpy()))
    landslide_rows = []
    for i, f in enumerate(slides):
        lon, lat = representative_position(f["geometry"])
        e, n = (float(v) for v in to_utm(lon, lat))
        near = np.flatnonzero((np.abs(cells["lon"].to_numpy() - lon) <= 0.12) & (np.abs(cells["lat"].to_numpy() - lat) <= 0.12))
        d = np.hypot(ce[near] - e, cn[near] - n)
        people = 0.0
        for p, dist in zip(cells["people"].to_numpy()[near], d):
            if dist <= 1000:
                people += p
        populated = d[cells["people"].to_numpy()[near] >= 50]
        landslide_rows.append({
            "index": i, "lon": js_fixed(lon, 5), "lat": js_fixed(lat, 5),
            "areaHectares": js_fixed(polygon_area_sq_metres(f["geometry"]) / 1e4, 2), "district": district_of(lon, lat),
            "mmi": intensity_of(lon, lat), "nearestBlockedRoadMetres": slide_to_road["perLandslide"][i]["distanceMetres"],
            "peopleWithin1Km": js_round(people), "nearestPopulatedCellKm": js_fixed(populated.min() / 1000, 2) if len(populated) else None,
        })
    bridge_rows = [{"lon": b["geometry"]["coordinates"][0], "lat": b["geometry"]["coordinates"][1],
                    "district": district_of(*b["geometry"]["coordinates"]), "mmi": intensity_of(*b["geometry"]["coordinates"]),
                    "sensedOn": b["properties"]["sensedOn"], "producedOn": b["properties"]["producedOn"],
                    "nearestLandslideMetres": js_round(min(point_to_polygon_m(*b["geometry"]["coordinates"], s["geometry"]) for s in slides))}
                   for b in bridges]

    section("STEP 4: the 2015 road network as a graph")
    net = network_inputs()
    graph = net["graph"]
    baseline = component_profile(graph)
    show("OSM ways", len(net["roadsFile"]["data"]["segments"]))
    show("nodes (junctions and ends)", len(graph.nodes))
    show("directed edges", graph.edge_count)
    show("connected components / largest", f"{baseline['components']} / {baseline['largest']:,} nodes")

    # Cross-check with a standard library: networkx must find the same number of pieces.
    import networkx as nx
    undirected = nx.Graph()
    undirected.add_nodes_from(graph.nodes)
    undirected.add_edges_from((e["from"], e["to"]) for e in graph.edges)
    show("networkx agrees on the component count", nx.number_connected_components(undirected) == baseline["components"])

    section("STEP 5: snap blockages to the network")
    matches, snap = net["matches"], net["snapMetres"]
    for r in matches["curve"]:
        show(f"within {r['toleranceMetres']} m", f"{r['matched']} blockages ({r['matchedShare']}%), {r['distinctEdges']} edges")
    unmatched = [m for m in matches["matches"] if m["distanceMetres"] is None or m["distanceMetres"] > snap]
    show("chosen snap tolerance (knee of the curve)", f"{snap} m")
    show("matched / unmatched", f"{len(matches['matches']) - len(unmatched)} / {len(unmatched)}")

    # Diagnosis: match again against roads of EVERY class near each blockage.
    context = build_road_graph(load_processed("nepal-2015-osm-blockage-context")["segments"])
    context_matches = match_blockages_to_edges(context, net["blockages"], [25, 50, 100, 250, 600])
    beneath = {"onMappedRoad": 0, "onStrategicClassRoad": 0, "onRoadBelowTertiary": 0, "nearMappedRoadBeyondTolerance": 0,
               "noMappedRoadWithinQueryBox": 0, "byHighwayClass": {}}
    nearest = []
    for m in context_matches["matches"]:
        if m["distanceMetres"] is None:
            beneath["noMappedRoadWithinQueryBox"] += 1
            continue
        nearest.append(m["distanceMetres"])
        klass = (context.edge_by_id[m["edgeId"]]["highway"] if m["edgeId"] else None) or "(untagged)"
        if m["distanceMetres"] <= snap:
            beneath["onMappedRoad"] += 1
            beneath["byHighwayClass"][klass] = beneath["byHighwayClass"].get(klass, 0) + 1
            if any(klass.startswith(s) for s in STRATEGIC):
                beneath["onStrategicClassRoad"] += 1
            else:
                beneath["onRoadBelowTertiary"] += 1
        else:
            beneath["nearMappedRoadBeyondTolerance"] += 1
    beneath["distanceToNearestMappedRoadMetres"] = {k: quantile(nearest, p) for k, p in [("min", 0), ("p25", .25), ("median", .5), ("p75", .75), ("max", 1)]}
    show("blockages on ANY mapped road", beneath["onMappedRoad"])
    show("  of which strategic class / minor", f"{beneath['onStrategicClassRoad']} / {beneath['onRoadBelowTertiary']}")
    show("near a road but beyond tolerance", beneath["nearMappedRoadBeyondTolerance"])
    show("no mapped road within ~600 m", beneath["noMappedRoadWithinQueryBox"])

    section("STEP 6: the damaged network")
    damaged = component_profile(net["damaged"])
    show("edges disabled (both directions)", len(net["disabled"]))
    show("components before -> after", f"{baseline['components']} -> {damaged['components']}")
    show("largest component before -> after", f"{baseline['largest']:,} -> {damaged['largest']:,}")

    results = {
        "geometry": {"blockedRoads": road_check, "landslides": slide_check},
        "distribution": distribution,
        "bridges": bridge_rows,
        "landslideRoadAssociation": {"tolerance": tolerance, "roadToLandslide": road_to_slide, "landslideToRoad": slide_to_road,
                                     "headline": headline},
        "landslides": landslide_rows,
        "network": {
            "baseline": {"ways": len(net["roadsFile"]["data"]["segments"]), "nodes": len(graph.nodes), "directedEdges": graph.edge_count,
                         "components": baseline["components"], "largestComponent": baseline["largest"],
                         "mappingGrowthSince2015": net["roadsFile"]["validation"]["mappingGrowthSince2015"]},
            "blockageMatching": {"snapToleranceMetres": snap, "curve": matches["curve"],
                                 "matched": len(matches["matches"]) - len(unmatched), "unmatched": len(unmatched),
                                 "distinctEdgesDisabled": len(net["disabled"]) // 2, "disabledEdgeIds": sorted(net["disabled"]),
                                 "whatTheBlockagesSitOn": beneath},
            "damaged": {"components": damaged["components"], "largestComponent": damaged["largest"],
                        "newComponents": damaged["components"] - baseline["components"]},
        },
        "dataGaps": DATA_GAPS,
    }
    save_csv(LAYER, "blocked_roads_by_district", pd.DataFrame(distribution["blockedRoads"]["byDistrict"]))
    save_csv(LAYER, "blockage_matching", pd.DataFrame(matches["curve"]))
    draw_figures(graph, net, road_to_slide, matches, beneath)
    save_json(LAYER, "road_network", {"results": results})
    return results


def draw_figures(graph, net, road_to_slide, matches, beneath):
    fig, ax = plt.subplots(figsize=(8, 8))
    disabled = set(net["disabled"])
    for e in graph.edges:
        if e["id"].endswith("f"):
            xs, ys = zip(*e["coordinates"])
            ax.plot(xs, ys, color="#e76f51" if e["id"] in disabled else "0.6", linewidth=2.5 if e["id"] in disabled else 0.5)
    for f in net["nga"]["blockedRoads"]["features"]:
        x, y = representative_position(f["geometry"])
        ax.scatter(x, y, s=8, color="#990000", zorder=3)
    ax.plot([], [], color="0.6", label="2015 OSM network (tertiary and above)")
    ax.plot([], [], color="#e76f51", linewidth=2.5, label="edges disabled by a matched blockage")
    ax.scatter([], [], color="#990000", s=8, label="NGA blocked-road marker")
    ax.set_title("Most blockages sit on roads the 2015 map did not have")
    ax.legend(loc="lower left", fontsize=8)
    ax.set_xlabel("longitude")
    ax.set_ylabel("latitude")
    save_figure(LAYER, "network_and_blockages", fig)

    fig, ax = plt.subplots(figsize=(8, 4.5))
    curve = pd.DataFrame(road_to_slide["curve"])
    ax.plot(curve["toleranceMetres"], curve["featureShare"], marker="o", color="#2a9d8f", label="blocked roads near a landslide")
    snap = pd.DataFrame(matches["curve"])
    ax.plot(snap["toleranceMetres"], snap["matchedShare"], marker="s", color="#e76f51", label="blockages on the mapped network")
    ax.set_xscale("symlog", linthresh=25)
    ax.set_xlabel("distance tolerance (m)")
    ax.set_ylabel("% of features")
    ax.set_title("Every association is a curve over the distance chosen")
    ax.legend()
    ax.grid(alpha=0.3)
    save_figure(LAYER, "association_curves", fig)

    fig, ax = plt.subplots(figsize=(8, 3.8))
    parts = [("on a strategic road (routable)", beneath["onStrategicClassRoad"], "#2a9d8f"),
             ("on a minor road (not routable)", beneath["onRoadBelowTertiary"], "#e9c46a"),
             ("near a road, beyond tolerance", beneath["nearMappedRoadBeyondTolerance"], "#f4a261"),
             ("no mapped road within 600 m", beneath["noMappedRoadWithinQueryBox"], "#e76f51")]
    left = 0
    for label, value, colour in parts:
        ax.barh([0], [value], left=left, color=colour, label=f"{label}: {value}", edgecolor="white")
        left += value
    ax.set_yticks([])
    ax.set_xlabel("blockages (184)")
    ax.set_title("What each NGA blockage sits on, in the April 2015 map")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.3), ncol=2, fontsize=8)
    save_figure(LAYER, "what_blockages_sit_on", fig)


if __name__ == "__main__":
    main()
