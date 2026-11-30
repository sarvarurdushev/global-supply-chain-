"""
LAYER 8 · HEALTH ACCESS & RESCUE — how far was the nearest hospital by road, before
and after the observed blockages?
(a Python copy of pipelines/analyse/health-access.mjs, without the map-drawing data)

QUESTION
    For every populated 1 km cell in the study envelope (Kathmandu to Gorkha and the
    hill districts), what was the road distance to the nearest hospital on the 2015
    network - and what changed when the NGA blockages are applied?

DATA
    OpenStreetMap 2015-04-24, EVERY drivable road class (50,947 nodes, 62,583 edges)
    Government (DoHS) health facility list, 2010; OpenStreetMap hospitals, 2015
    NGA blockages and bridges out; WorldPop 1 km; ShakeMap contours; districts

METHOD
    1. Snap the blockages to this fuller network (it has the minor roads most of them
       sat on) and disable the matched edges.
    2. Snap hospitals and population cells to their nearest road node.
    3. ONE multi-source Dijkstra from all hospitals at once gives every node its
       nearest hospital and road distance - run on the intact and the damaged network.
    4. Each cell falls in one category: SIMILAR (<= 1 km longer), LONGER (same
       hospital, further), DIFFERENT_FACILITY (a different hospital is now nearest),
       DISCONNECTED (no hospital reachable any more), NO_BASELINE_PATH.
    5. Sensitivity to the two thresholds; by district; Pareto front of "pressure"
       (no weights needed), then four weightings to show how much an order depends on them.
    6. Each lost bridge on its own; how the two facility lists agree; airfields.

    No travel time, no bed counts, no capacity: none exists for April 2015.

OUTPUT
    outputs/layer8_health_access/health_access.json, access_by_district.csv, access_sensitivity.csv
    figures/layer8_health_access/*.png
"""

import heapq
import math
import re
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # lets us import `common`

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from common.datasets import load_contour_rings, load_districts
from common.districts import district_containing, district_names
from common.files import load_processed, load_processed_envelope, save_csv, save_figure, save_json, section, show
from common.paths import REGISTRY
from common.population import load_population_1km
from common.roads import match_blockages_to_edges
from common.rounding import js_fixed, js_round
from common.shakemap import intensity_at

LAYER = "layer8_health_access"
ORIGIN_SNAP_METRES = 2000          # a cell further than this from any road counts as "no mapped road nearby"
ORIGIN_SNAP_CANDIDATES = [1000, 2000, 5000]
FACILITY_SNAP_METRES = 1000
SIMILAR_METRES = 1000              # a route at most 1 km longer is "similar"
SIMILAR_CANDIDATES = [500, 1000, 2000]
SNAP_TOLERANCES_METRES = [25, 50, 100, 250, 500]
SNAP_CEILING_METRES = 100
DISTRICT_COVERAGE_FLOOR = 0.9      # compare only districts at least 90 % inside the study envelope
PRESSURE_KEYS = ["peopleMmi7", "medianScenarioKm", "disruptedShare"]
PRESSURE_SCHEMES = [
    {"id": "equal", "weights": {"peopleMmi7": 1, "medianScenarioKm": 1, "disruptedShare": 1}},
    {"id": "exposure-led", "weights": {"peopleMmi7": 2, "medianScenarioKm": 1, "disruptedShare": 1}},
    {"id": "distance-led", "weights": {"peopleMmi7": 1, "medianScenarioKm": 2, "disruptedShare": 1}},
    {"id": "disruption-led", "weights": {"peopleMmi7": 1, "medianScenarioKm": 1, "disruptedShare": 2}},
]
CHANGE_ORDER = ["SIMILAR", "LONGER", "DIFFERENT_FACILITY", "DISCONNECTED", "NO_BASELINE_PATH"]
EARTH_RADIUS_M = 6_371_008.8

# What this layer cannot answer, and what would answer it. Stated, not hidden.
DATA_GAPS = [
    {"gap": "Road speeds and surface condition for April 2015",
     "consequence": "Distances only; no travel time, isochrone or response time.",
     "couldBeFilledBy": "A contemporaneous Department of Roads inventory; not found in open form."},
    {"gap": "Hospital capacity: beds, theatres, staff, damage to the hospital itself",
     "consequence": "A nearer hospital is not a better one. Nothing here ranks hospitals.",
     "couldBeFilledBy": "The 2015 Health Cluster facility-status reporting; not published as open data."},
    {"gap": "A facility list current in April 2015",
     "consequence": "The 2010 government list may include closed facilities and miss new ones; OpenStreetMap is run alongside it to show the difference.",
     "couldBeFilledBy": "The DoHS Health Facility Registry for 2015; not openly downloadable."},
    {"gap": "Air access: helicopter tasking and landing sites in use",
     "consequence": "Road distance understates access where helicopters were the actual route.",
     "couldBeFilledBy": "Logistics Cluster helicopter flight logs; not published as open data."},
    {"gap": "When each blockage cleared",
     "consequence": "The damaged network is one snapshot with every blockage present.",
     "couldBeFilledBy": "Logistics Cluster access constraint updates; not machine-readable."},
]


def km(metres):
    return js_fixed(metres / 1000, 2) if metres is not None and math.isfinite(metres) else None


def pct(part, whole):
    return js_fixed(part / whole * 100, 1) if whole > 0 else None


def metres_between(lon1, lat1, lon2, lat2):
    r = math.pi / 180
    h = math.sin((lat2 - lat1) * r / 2) ** 2 + math.cos(lat1 * r) * math.cos(lat2 * r) * math.sin((lon2 - lon1) * r / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(min(1, math.sqrt(h)))


# ---------------------------------------------------------------- the graph

def build_adjacency(node_count, edges):
    """For each node, (neighbour, metres, edge index) in the app's order (compressed sparse rows)."""
    adjacency = [[] for _ in range(node_count)]
    for e, (a, b, metres, *_rest) in enumerate(edges):
        adjacency[a].append((b, metres, e))
        adjacency[b].append((a, metres, e))
    return adjacency


def component_sizes(node_count, edges, disabled=None):
    """Union-find: sizes of the connected pieces, largest first."""
    parent = list(range(node_count))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for e, (a, b, *_rest) in enumerate(edges):
        if disabled is not None and disabled[e]:
            continue
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[ra] = rb
    sizes = {}
    for i in range(node_count):
        root = find(i)
        sizes[root] = sizes.get(root, 0) + 1
    return sorted(sizes.values(), reverse=True)


def multi_source_dijkstra(adjacency, sources, disabled=None):
    """Every node's distance to its NEAREST source (hospital), and which source that is.

    All sources start in the queue at once (at their snap distance), so one search
    replaces one search per hospital. Ties go to the lower source index.
    """
    n = len(adjacency)
    dist = [math.inf] * n
    source = [-1] * n
    prev_edge = [-1] * n
    heap = []
    for s, src in enumerate(sources):
        if src["offsetMetres"] < dist[src["node"]]:
            dist[src["node"]] = src["offsetMetres"]
            source[src["node"]] = s
            heapq.heappush(heap, (src["offsetMetres"], src["node"]))
    while heap:
        d, node = heapq.heappop(heap)
        if d > dist[node]:
            continue
        for nxt, metres, e in adjacency[node]:
            if disabled is not None and disabled[e]:
                continue
            nd = d + metres
            if nd < dist[nxt] or (nd == dist[nxt] and source[node] < source[nxt]):
                dist[nxt] = nd
                source[nxt] = source[node]
                prev_edge[nxt] = e
                heapq.heappush(heap, (nd, nxt))
    return {"dist": dist, "source": source, "prevEdge": prev_edge}


def path_to_source(result, edges, node):
    path, at = [], node
    while result["prevEdge"][at] != -1:
        e = result["prevEdge"][at]
        path.append(e)
        a, b = edges[e][0], edges[e][1]
        at = b if a == at else a
    return path


class NodeIndex:
    """Nodes bucketed in 0.02-degree squares, searched ring by ring outwards (the app's snapToNode)."""

    def __init__(self, nodes, cell_degrees=0.02):
        self.nodes, self.cell = nodes, cell_degrees
        self.cells = {}
        for i, (lon, lat) in enumerate(nodes):
            self.cells.setdefault((math.floor(lon / cell_degrees), math.floor(lat / cell_degrees)), []).append(i)

    def snap(self, lon, lat, max_metres):
        col, row = math.floor(lon / self.cell), math.floor(lat / self.cell)
        cell_m = self.cell * 111_320 * math.cos(min(abs(lat) + self.cell, 89) * math.pi / 180)
        max_ring = math.ceil(max_metres / cell_m) + 1
        best, best_m = None, math.inf
        for ring in range(max_ring + 1):
            if best is not None and (ring - 1) * cell_m > best_m:
                break
            for dc in range(-ring, ring + 1):
                for dr in range(-ring, ring + 1):
                    if max(abs(dc), abs(dr)) != ring:
                        continue
                    for i in self.cells.get((col + dc, row + dr), []):
                        m = metres_between(lon, lat, self.nodes[i][0], self.nodes[i][1])
                        if m < best_m:
                            best_m, best = m, i
        return (best, best_m) if best is not None and best_m <= max_metres else None


# ---------------------------------------------------------------- analysis helpers

def classify_change(base_m, scen_m, base_f, scen_f, similar):
    if not math.isfinite(base_m):
        return "NO_BASELINE_PATH"
    if not math.isfinite(scen_m):
        return "DISCONNECTED"
    if scen_m - base_m <= similar:
        return "SIMILAR"
    return "LONGER" if scen_f == base_f else "DIFFERENT_FACILITY"


def weighted_median(values, weights):
    """The value at which half the people are on either side."""
    order = sorted(range(len(values)), key=lambda i: values[i])
    total = 0.0
    for w in weights:
        total += w
    if total <= 0:
        return None
    running = 0.0
    for i in order:
        running += weights[i]
        if running >= total / 2:
            return values[i]
    return values[order[-1]]


def pareto_front(items, keys):
    """Items no other item beats on every criterion (and strictly on one). Needs no weights."""
    def dominated(a, b):
        return all(b[k] >= a[k] for k in keys) and any(b[k] > a[k] for k in keys)
    return [a for a in items if not any(b is not a and dominated(a, b) for b in items)]


def weighting_sensitivity(items, keys, schemes, top=5):
    """Rank the items under each weighting (after min-max scaling) and see who stays on top."""
    ranges = {k: (min(i[k] for i in items), max(i[k] for i in items)) for k in keys}
    scaled = [{**i, "n": {k: (i[k] - ranges[k][0]) / (ranges[k][1] - ranges[k][0]) if ranges[k][1] > ranges[k][0] else 0 for k in keys}}
              for i in items]
    rankings = []
    for scheme in schemes:
        total = 0
        for k in keys:
            total += scheme["weights"][k]
        scored = []
        for i in scaled:
            score = 0
            for k in keys:
                score += scheme["weights"][k] / total * i["n"][k]
            scored.append({"id": i["id"], "score": score})
        scored.sort(key=lambda r: (-r["score"], r["id"]))
        rankings.append({"scheme": scheme["id"], "order": [r["id"] for r in scored]})
    per_item = []
    for i in items:
        ranks = [r["order"].index(i["id"]) + 1 for r in rankings]
        per_item.append({"id": i["id"], "ranks": {r["scheme"]: rk for r, rk in zip(rankings, ranks)}, "bestRank": min(ranks),
                         "worstRank": max(ranks), "inTopUnderEveryScheme": all(r <= top for r in ranks),
                         "inTopUnderSomeScheme": any(r <= top for r in ranks)})
    return {"top": top, "rankings": rankings, "perItem": per_item,
            "stableTop": [p["id"] for p in per_item if p["inTopUnderEveryScheme"]],
            "sometimesTop": [p["id"] for p in per_item if p["inTopUnderSomeScheme"] and not p["inTopUnderEveryScheme"]]}


def choose_snap_tolerance(curve):
    chosen = curve[0]["toleranceMetres"]
    for prev, row in zip(curve, curve[1:]):
        if row["toleranceMetres"] > SNAP_CEILING_METRES:
            break
        if row["matchedShare"] - prev["matchedShare"] >= 5:
            chosen = row["toleranceMetres"]
        else:
            break
    return chosen


def normalise_date(value):
    if value is None:
        return None
    text = str(value).strip()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        return text
    m = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", text)
    return f"{m.group(3)}-{m.group(1).zfill(2)}-{m.group(2).zfill(2)}" if m and int(m.group(1)) <= 12 else None


# ---------------------------------------------------------------- main

def main():
    section("STEP 1: the fuller 2015 network, and the blockages on it")
    network_file = load_processed_envelope("nepal-2015-osm-access-network")
    data = network_file["data"]
    nodes, edges, classes = data["nodes"], data["edges"], data["classes"]
    shapes = [[[flat[i], flat[i + 1]] for i in range(0, len(flat), 2)] for flat in data["edgeShapes"]]
    bbox = data["bbox"]

    def in_box(lon, lat):
        return bbox[0] <= lon <= bbox[2] and bbox[1] <= lat <= bbox[3]

    adjacency = build_adjacency(len(nodes), edges)
    index = NodeIndex(nodes)
    baseline_components = component_sizes(len(nodes), edges)

    nga = load_processed("nepal-2015-nga-infrastructure-damage")
    blockages = ([{"id": f"road-{i}", "kind": "blocked-road", "geometry": f["geometry"], "sensedOn": normalise_date(f["properties"]["sensedOn"])}
                  for i, f in enumerate(nga["blockedRoads"]["features"])]
                 + [{"id": f"bridge-{i}", "kind": "bridge-out", "geometry": f["geometry"], "sensedOn": normalise_date(f["properties"]["sensedOn"])}
                    for i, f in enumerate(nga["bridgesOut"]["features"])])
    matcher = SimpleNamespace(edges=[{"id": f"{e}f", "coordinates": c} for e, c in enumerate(shapes)])
    matching = match_blockages_to_edges(matcher, blockages, SNAP_TOLERANCES_METRES)
    snap = choose_snap_tolerance(matching["curve"])

    def matched_edge(m):
        return int(m["edgeId"][:-1]) if m["edgeId"] and m["distanceMetres"] is not None and m["distanceMetres"] <= snap else None

    disabled = [0] * len(edges)
    matched_by_class = {}
    for m in matching["matches"]:
        e = matched_edge(m)
        if e is not None:
            disabled[e] = 1
            name = classes[edges[e][3]] if edges[e][3] < len(classes) else "unknown"
            matched_by_class[name] = matched_by_class.get(name, 0) + 1
    damaged_components = component_sizes(len(nodes), edges, disabled)
    show("nodes / edges", f"{len(nodes):,} / {len(edges):,}")
    show("connected pieces before -> after", f"{len(baseline_components)} -> {len(damaged_components)}")
    show("blockages matched at the chosen tolerance", f"{sum(matched_edge(m) is not None for m in matching['matches'])} of {len(blockages)} ({snap} m)")

    section("STEP 2: hospitals and population cells on the network")
    districts = load_districts()
    names = district_names(districts)

    def district_of(lon, lat):
        i = district_containing([lon], [lat], districts)[0]
        return names[i] if i >= 0 else None

    def snap_facility(f):
        hit = index.snap(f["lon"], f["lat"], FACILITY_SNAP_METRES)
        return {**f, "node": hit[0], "snapMetres": js_round(hit[1])} if hit else {**f, "node": None, "snapMetres": None}

    cod = load_processed("nepal-2010-health-facilities-dohs")["facilities"]
    osm = load_processed("nepal-2015-osm-health-facilities")["facilities"]
    cod_in_box = [f for f in cod if in_box(f["lon"], f["lat"])]
    cod_hospitals = [snap_facility(f) for f in cod_in_box if f["tier"] == "HOSPITAL"]
    cod_clinical = [snap_facility(f) for f in cod_in_box if f["tier"] != "NON_CLINICAL"]
    osm_hospitals = [snap_facility(f) for f in osm if f["kind"] == "hospital" and in_box(f["lon"], f["lat"])]
    sets = {name: [{"node": f["node"], "offsetMetres": f["snapMetres"], "facility": f} for f in lst if f["node"] is not None]
            for name, lst in [("codHospital", cod_hospitals), ("codClinical", cod_clinical), ("osmHospital", osm_hospitals)]}
    search = {k: {"baseline": multi_source_dijkstra(adjacency, s), "scenario": multi_source_dijkstra(adjacency, s, disabled)}
              for k, s in sets.items()}
    show("government hospitals / OSM hospitals in the envelope", f"{len(cod_hospitals)} / {len(osm_hospitals)}")

    cells = load_population_1km()
    cells = cells[cells["people"] > 0].reset_index(drop=True)
    cell_district = district_containing(cells["lon"], cells["lat"], districts)
    rings = load_contour_rings()
    mmi = intensity_at(rings, cells["lon"].to_numpy(), cells["lat"].to_numpy())
    district_totals, origins = {}, []
    for (lon, lat, people), d, m in zip(cells[["lon", "lat", "people"]].itertuples(index=False), cell_district, mmi):
        if d < 0:
            continue
        name = names[d]
        totals = district_totals.setdefault(name, {"total": 0.0, "inside": 0.0})
        totals["total"] += people
        if not in_box(lon, lat):
            continue
        totals["inside"] += people
        hit = index.snap(lon, lat, max(ORIGIN_SNAP_CANDIDATES))
        origins.append({"lon": lon, "lat": lat, "people": people, "district": name, "mmi": None if np.isnan(m) else float(m),
                        "node": hit[0] if hit else None, "snapMetres": hit[1] if hit else math.inf})
    study_people = 0.0
    for o in origins:
        study_people += o["people"]
    show("study population (cells in the envelope)", f"{js_round(study_people):,}")

    def access_of(o, result):
        if o["node"] is None:
            return math.inf, -1
        d = result["dist"][o["node"]]
        return (d + o["snapMetres"] if math.isfinite(d) else math.inf), result["source"][o["node"]]

    def categorise(o, set_id, similar):
        bm, bf = access_of(o, search[set_id]["baseline"])
        sm, sf = access_of(o, search[set_id]["scenario"])
        return classify_change(bm, sm, bf, sf, similar), bm, sm

    def on_road(o, limit):
        return o["node"] is not None and o["snapMetres"] <= limit

    def summarise(set_id, limit, similar):
        by_category = dict.fromkeys(CHANGE_ORDER, 0.0)
        no_road = 0.0
        base, scen, weights = [], [], []
        for o in origins:
            if not on_road(o, limit):
                no_road += o["people"]
                continue
            category, bm, sm = categorise(o, set_id, similar)
            by_category[category] += o["people"]
            base.append(bm)
            scen.append(sm)
            weights.append(o["people"])
        connected = study_people - no_road
        return {"originSnapMetres": limit, "similarMetres": similar, "peopleNoMappedRoadNearby": js_round(no_road),
                "peopleNoMappedRoadNearbyShare": pct(no_road, study_people), "peopleWithRoad": js_round(connected),
                "byCategory": {c: js_round(by_category[c]) for c in CHANGE_ORDER},
                "byCategoryShareOfRoadConnected": {c: pct(by_category[c], connected) for c in CHANGE_ORDER},
                "medianBaselineKm": km(weighted_median(base, weights)), "medianScenarioKm": km(weighted_median(scen, weights))}

    section("STEP 3-4: nearest hospital by road, before and after")
    headline = {k: summarise(k, ORIGIN_SNAP_METRES, SIMILAR_METRES) for k in ["codHospital", "osmHospital", "codClinical"]}
    h = headline["codHospital"]
    for c in CHANGE_ORDER:
        show(c, f"{h['byCategory'][c]:,} people ({h['byCategoryShareOfRoadConnected'][c]}%)")
    show("no mapped road within 2 km", f"{h['peopleNoMappedRoadNearby']:,} ({h['peopleNoMappedRoadNearbyShare']}%)")
    show("median distance before / after (km)", f"{h['medianBaselineKm']} / {h['medianScenarioKm']}")

    section("STEP 5a: sensitivity to the two thresholds")
    sensitivity = []
    for limit in ORIGIN_SNAP_CANDIDATES:
        for similar in SIMILAR_CANDIDATES:
            s = summarise("codHospital", limit, similar)
            sensitivity.append({"originSnapMetres": limit, "similarMetres": similar, "peopleWithRoad": s["peopleWithRoad"],
                                "disrupted": s["byCategory"]["LONGER"] + s["byCategory"]["DIFFERENT_FACILITY"] + s["byCategory"]["DISCONNECTED"],
                                "disconnected": s["byCategory"]["DISCONNECTED"]})
            show(f"road within {limit} m, similar within {similar} m", f"{sensitivity[-1]['disrupted']:,} disrupted")

    section("STEP 5b: by district, and the Pareto front")
    rows = {}
    for o in origins:
        r = rows.setdefault(o["district"], {"district": o["district"], "people": 0.0, "peopleMmi7": 0.0, "noRoad": 0.0,
                                            "byCategory": dict.fromkeys(CHANGE_ORDER, 0.0), "base": [], "scen": [], "w": []})
        r["people"] += o["people"]
        if o["mmi"] is not None and o["mmi"] >= 7:
            r["peopleMmi7"] += o["people"]
        if not on_road(o, ORIGIN_SNAP_METRES):
            r["noRoad"] += o["people"]
        else:
            category, bm, sm = categorise(o, "codHospital", SIMILAR_METRES)
            r["byCategory"][category] += o["people"]
            if math.isfinite(sm):
                r["base"].append(bm)
                r["scen"].append(sm)
                r["w"].append(o["people"])
    by_district = []
    for r in rows.values():
        t = district_totals[r["district"]]
        connected = r["people"] - r["noRoad"]
        disrupted = r["byCategory"]["LONGER"] + r["byCategory"]["DIFFERENT_FACILITY"] + r["byCategory"]["DISCONNECTED"]
        by_district.append({"district": r["district"], "people": js_round(r["people"]), "coverageShare": js_fixed(t["inside"] / t["total"], 3),
                            "peopleMmi7": js_round(r["peopleMmi7"]), "noMappedRoadShare": pct(r["noRoad"], r["people"]),
                            "byCategory": {c: js_round(r["byCategory"][c]) for c in CHANGE_ORDER},
                            "disruptedShare": js_fixed(disrupted / connected, 4) if connected > 0 else 0,
                            "medianBaselineKm": km(weighted_median(r["base"], r["w"])),
                            "medianScenarioKm": km(weighted_median(r["scen"], r["w"]))})
    by_district.sort(key=lambda r: r["district"])
    comparable = [r for r in by_district if r["coverageShare"] >= DISTRICT_COVERAGE_FLOOR and r["medianScenarioKm"] is not None]
    items = [{"id": r["district"], **{k: r[k] for k in PRESSURE_KEYS}} for r in comparable]
    front = sorted(i["id"] for i in pareto_front(items, PRESSURE_KEYS))
    most_disrupted = sorted((r for r in comparable if r["disruptedShare"] > 0), key=lambda r: (-r["disruptedShare"], r["district"]))[:5]
    most_disrupted = [{"district": r["district"], "disruptedShare": r["disruptedShare"],
                       "disruptedPercent": js_fixed(r["disruptedShare"] * 100, 1), "disconnected": r["byCategory"]["DISCONNECTED"]}
                      for r in most_disrupted]
    weighting = weighting_sensitivity(items, PRESSURE_KEYS, PRESSURE_SCHEMES)
    show("districts compared (>= 90 % inside the envelope)", len(comparable))
    show("Pareto front (no weights)", ", ".join(front))
    show("top 5 under every weighting", ", ".join(weighting["stableTop"]))
    show("most disrupted", ", ".join(f"{r['district']} {r['disruptedPercent']}%" for r in most_disrupted))

    section("STEP 6a: named damage areas - did their hospital route change?")
    base_h, scen_h = search["codHospital"]["baseline"], search["codHospital"]["scenario"]

    def hospital(source_index):
        f = sets["codHospital"][source_index]["facility"] if 0 <= source_index < len(sets["codHospital"]) else None
        return {"id": f["id"], "type": f["type"], "district": f.get("district") or district_of(f["lon"], f["lat"]), "vdc": f.get("vdc"),
                "lon": f["lon"], "lat": f["lat"]} if f else None

    area_sums = {}
    for f in load_processed("nepal-2015-unosat-damage-sites")["features"]:
        name = f["properties"]["settlement"]
        if not name or name == "Nepal":
            continue
        a = area_sums.setdefault(name, {"name": name, "lon": 0.0, "lat": 0.0, "n": 0})
        a["lon"] += f["geometry"]["coordinates"][0]
        a["lat"] += f["geometry"]["coordinates"][1]
        a["n"] += 1
    area_routes = []
    for a in area_sums.values():
        if a["n"] < 20:
            continue
        lon, lat = a["lon"] / a["n"], a["lat"] / a["n"]
        hit = index.snap(lon, lat, ORIGIN_SNAP_METRES)
        if not hit:
            area_routes.append({"area": a["name"], "sites": a["n"], "lon": js_fixed(lon, 5), "lat": js_fixed(lat, 5), "onNetwork": False, "category": None})
            continue
        node, metres = hit
        before_ok, after_ok = math.isfinite(base_h["dist"][node]), math.isfinite(scen_h["dist"][node])
        cutting = [e for e in path_to_source(base_h, edges, node) if disabled[e]] if before_ok else []
        on_route = [m for m in matching["matches"] if matched_edge(m) in cutting]
        area_routes.append({
            "area": a["name"], "sites": a["n"], "lon": js_fixed(lon, 5), "lat": js_fixed(lat, 5), "onNetwork": True, "snapMetres": js_round(metres),
            "category": classify_change(base_h["dist"][node] if before_ok else math.inf, scen_h["dist"][node] if after_ok else math.inf,
                                        base_h["source"][node], scen_h["source"][node], SIMILAR_METRES),
            "baseline": {"km": km(base_h["dist"][node] + metres) if before_ok else None, "hospital": hospital(base_h["source"][node]) if before_ok else None},
            "scenario": {"km": km(scen_h["dist"][node] + metres) if after_ok else None, "hospital": hospital(scen_h["source"][node]) if after_ok else None},
            "blockagesOnBaselineRoute": len(on_route),
        })
    area_routes.sort(key=lambda r: r["area"])
    changed = {"LONGER", "DIFFERENT_FACILITY", "DISCONNECTED"}
    area_summary = {"minimumSites": 20, "areas": len(area_routes), "unchanged": sum(r["category"] == "SIMILAR" for r in area_routes),
                    "changed": sum(r["category"] in changed for r in area_routes),
                    "noBaselinePath": sum(r["category"] == "NO_BASELINE_PATH" for r in area_routes),
                    "offNetwork": sum(not r["onNetwork"] for r in area_routes)}
    for r in area_routes:
        show(r["area"], f"{r['category']}: {r['baseline']['km'] if r['onNetwork'] else 'off network'} km" if r["onNetwork"] else "off network")

    detoured = [(o, categorise(o, "codHospital", SIMILAR_METRES)) for o in origins if on_road(o, ORIGIN_SNAP_METRES)]
    detoured = [(o, c) for o, c in detoured if c[0] in ("LONGER", "DIFFERENT_FACILITY")]
    extra = [(c[2] - c[1]) / 1000 for _, c in detoured]
    weights = [o["people"] for o, _ in detoured]
    people = 0.0
    for w in weights:
        people += w
    detour_distribution = {"people": js_round(people), "medianExtraKm": js_fixed(weighted_median(extra, weights), 2) if extra else None,
                           "maxExtraKm": js_fixed(max(extra), 2) if extra else None}
    show("people with a longer route: median / max extra km", f"{detour_distribution['medianExtraKm']} / {detour_distribution['maxExtraKm']}")

    section("STEP 6b: each lost bridge on its own")
    bridge_what_if = []
    for m in matching["matches"]:
        if m["kind"] != "bridge-out":
            continue
        b = next(x for x in blockages if x["id"] == m["id"])
        e = matched_edge(m)
        row = {"id": m["id"], "lon": js_fixed(b["geometry"]["coordinates"][0], 5), "lat": js_fixed(b["geometry"]["coordinates"][1], 5),
               "matched": e is not None, "distanceMetres": m["distanceMetres"]}
        if e is not None:
            only = [0] * len(edges)
            only[e] = 1
            alone = multi_source_dijkstra(adjacency, sets["codHospital"], only)
            longer = cut = 0.0
            for o in origins:
                if not on_road(o, ORIGIN_SNAP_METRES):
                    continue
                bm, _ = access_of(o, base_h)
                am, _ = access_of(o, alone)
                if not math.isfinite(bm):
                    continue
                if not math.isfinite(am):
                    cut += o["people"]
                elif am - bm > SIMILAR_METRES:
                    longer += o["people"]
            row.update({"roadClass": classes[edges[e][3]], "taggedBridge": edges[e][4] == 1,
                        "peopleLonger": js_round(longer), "peopleCut": js_round(cut)})
        bridge_what_if.append(row)
        show(m["id"], f"matched, {row['peopleLonger']:,} longer, {row['peopleCut']:,} cut" if e is not None else "not on the mapped network")

    section("STEP 6c: do the government and OSM hospital lists agree? and airfields")
    bands = [500, 1000, 2000, 5000]

    def nearest(point, lst):
        return min(metres_between(point["lon"], point["lat"], f["lon"], f["lat"]) for f in lst)

    def within_curve(values):
        return [{"withinMetres": b, "count": sum(v <= b for v in values), "share": pct(sum(v <= b for v in values), len(values))} for b in bands]

    import json
    cod_record = json.loads((REGISTRY / "dohs-who-nepal-health-facilities.json").read_text())
    compiled = re.search(r"(\d{4}-\d{2}-\d{2})", cod_record.get("temporalCoverage") or "")
    list_agreement = {
        "envelope": bbox, "codCompiled": compiled.group(1) if compiled else None,
        "osmInstant": network_file["validation"].get("instant"), "codHospitals": len(cod_hospitals), "osmHospitals": len(osm_hospitals),
        "codClinicalByTier": {t: sum(f["tier"] == t for f in cod_in_box) for t in ["HOSPITAL", "PRIMARY", "HEALTH_POST"]},
        "osmNearestCodHospital": within_curve([nearest(f, cod_hospitals) for f in osm_hospitals]),
        "codNearestOsmHospital": within_curve([nearest(f, osm_hospitals) for f in cod_hospitals]),
        "offNetwork": {"codHospitals": sum(f["node"] is None for f in cod_hospitals), "osmHospitals": sum(f["node"] is None for f in osm_hospitals),
                       "codClinical": sum(f["node"] is None for f in cod_clinical)},
    }
    show("OSM hospitals within 1 km of a government hospital", f"{list_agreement['osmNearestCodHospital'][1]['share']}%")

    def pick(kind):
        return [{"id": f["id"], "name": f.get("name"), "lon": js_fixed(f["lon"], 5), "lat": js_fixed(f["lat"], 5)}
                for f in osm if f["kind"] == kind and in_box(f["lon"], f["lat"])]
    airfields = {"instant": network_file["validation"].get("instant"), "aerodromeCount": len(pick("aerodrome")),
                 "helipadCount": len(pick("helipad")), "aerodromes": pick("aerodrome"), "helipads": pick("helipad")}
    show("mapped aerodromes / helipads", f"{airfields['aerodromeCount']} / {airfields['helipadCount']}")

    results = {
        "network": {"ways": network_file["validation"].get("ways"), "nodes": len(nodes), "edges": len(edges),
                    "lengthKm": network_file["validation"].get("graphLengthKm"), "components": len(baseline_components),
                    "largestComponentShare": js_fixed(baseline_components[0] / len(nodes), 3), "damagedComponents": len(damaged_components),
                    "newComponents": len(damaged_components) - len(baseline_components)},
        "blockageMatching": {"blockages": matching["blockages"], "curve": matching["curve"], "snapToleranceMetres": snap,
                             "matched": sum(matched_edge(m) is not None for m in matching["matches"]), "disabledEdges": sum(disabled),
                             "matchedByRoadClass": matched_by_class},
        "studyPopulation": js_round(study_people),
        "headline": headline, "sensitivity": sensitivity, "byDistrict": by_district,
        "pressure": {"comparedDistricts": [r["district"] for r in comparable],
                     "excludedForCoverage": [{"district": r["district"], "coverageShare": r["coverageShare"]} for r in by_district if r["coverageShare"] < DISTRICT_COVERAGE_FLOOR],
                     "paretoFront": front, "weighting": weighting},
        "mostDisrupted": most_disrupted, "mostDisruptedNames": [r["district"] for r in most_disrupted],
        "areaRoutes": area_routes, "areaRouteSummary": area_summary,
        "exampleRoutes": {"detourDistribution": detour_distribution},
        "bridgeWhatIf": bridge_what_if, "listAgreement": list_agreement, "airfields": airfields,
        "dataGaps": DATA_GAPS,
    }
    save_csv(LAYER, "access_by_district", pd.DataFrame([{k: v for k, v in r.items() if k != "byCategory"} | r["byCategory"] for r in by_district]))
    save_csv(LAYER, "access_sensitivity", pd.DataFrame(sensitivity))
    draw_figures(headline, by_district, comparable, front)
    parameters = {"originSnapMetres": ORIGIN_SNAP_METRES, "facilitySnapMetres": FACILITY_SNAP_METRES, "similarMetres": SIMILAR_METRES,
                  "blockageSnapMetres": snap, "districtCoverageFloor": DISTRICT_COVERAGE_FLOOR}
    save_json(LAYER, "health_access", {"parameters": parameters, "results": results})
    return results


def draw_figures(headline, by_district, comparable, front):
    h = headline["codHospital"]
    fig, ax = plt.subplots(figsize=(9, 3.6))
    colours = {"SIMILAR": "#adb5bd", "LONGER": "#f4a261", "DIFFERENT_FACILITY": "#e76f51", "DISCONNECTED": "#990000", "NO_BASELINE_PATH": "#495057"}
    left = 0
    for c in CHANGE_ORDER:
        v = h["byCategory"][c] / 1e6
        ax.barh([0], [v], left=left, color=colours[c], label=f"{c.lower().replace('_', ' ')}: {h['byCategory'][c]:,}", edgecolor="white")
        left += v
    ax.set_yticks([])
    ax.set_xlabel("road-connected people (millions)")
    ax.set_title("Nearest government hospital by road: what the blockages changed")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.3), ncol=3, fontsize=8)
    save_figure(LAYER, "access_change", fig)

    table = pd.DataFrame(comparable)
    fig, ax = plt.subplots(figsize=(8, 6))
    on_front = table["district"].isin(front)
    ax.scatter(table["medianScenarioKm"], table["peopleMmi7"] / 1e3, s=40 + table["disruptedShare"] * 4000,
               c=np.where(on_front, "#e76f51", "#adb5bd"), edgecolor="0.3")
    for r in table.itertuples():
        ax.annotate(r.district, (r.medianScenarioKm, r.peopleMmi7 / 1e3), fontsize=7, xytext=(4, 3), textcoords="offset points")
    ax.set_xlabel("median road distance to the nearest hospital, damaged network (km)")
    ax.set_ylabel("people at MMI VII or more (thousands)")
    ax.set_title("Pressure on rescue access: orange = Pareto front (no weights); size = share disrupted")
    save_figure(LAYER, "pressure_pareto", fig)


if __name__ == "__main__":
    main()
