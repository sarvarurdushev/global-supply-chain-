"""The road network as a graph, and the algorithms run on it.

Every algorithm is written out (about 20 lines each) instead of calling a library,
because the presentation explains them step by step, and because the app's
versions (src/disaster/response.js, src/supplychain/routing.js and centrality.js,
src/nepal/analysis/network.js) are written out too - so this file is a readable,
line-for-line Python copy that gives the same answers.

    build_road_graph(segments)        OSM ways -> nodes (junctions) + edges (both directions)
    component_profile(graph)          how many connected pieces, and how big
    match_blockages_to_edges(...)     which edge does each blockage marker sit on?
    shortest_path(graph, a, b)        Dijkstra, edge cost = length in km
    k_shortest_paths(graph, a, b, k)  Yen's algorithm: the k best loop-free routes
    betweenness(graph)                Brandes: how often a junction lies on shortest paths

A standard library agrees: layer6_road_network/road_network.py checks the component
count against networkx (nx.number_connected_components) and
layer7_relief_supply_chain/relief_routes.py checks every route distance against
nx.dijkstra_path_length.
"""

import heapq
import math

import numpy as np

from common.geo import to_utm

EARTH_MEAN_RADIUS_KM = 6371.0088  # the app's haversine radius (src/supplychain/geo.js)
DEG = math.pi / 180


def haversine_km(lon1, lat1, lon2, lat2):
    d_lat = (lat2 - lat1) * DEG
    d_lon = (lon2 - lon1) * DEG
    h = math.sin(d_lat / 2) ** 2 + math.cos(lat1 * DEG) * math.cos(lat2 * DEG) * math.sin(d_lon / 2) ** 2
    return 2 * EARTH_MEAN_RADIUS_KM * math.asin(min(1, math.sqrt(h)))


def line_length_km(coords):
    total = 0.0
    for (lon1, lat1), (lon2, lat2) in zip(coords, coords[1:]):
        total += haversine_km(lon1, lat1, lon2, lat2)
    return total


class Graph:
    """Nodes in insertion order; each edge is a dict with id, from, to, coordinates, km, highway.

    `disabled` is a set of edge ids treated as missing (the damaged-network scenario).
    """

    def __init__(self, nodes, edges, disabled=()):
        self.nodes = nodes  # id -> {"id", "lon", "lat"}
        self.edges = edges  # list, insertion order
        self.edge_by_id = {e["id"]: e for e in edges}
        self.disabled = set(disabled)
        self.out_edges = {n: [] for n in nodes}
        self.in_edges = {n: [] for n in nodes}
        for e in edges:
            if e["id"] in self.disabled:
                continue
            self.out_edges[e["from"]].append(e)
            self.in_edges[e["to"]].append(e)

    def without(self, edge_ids):
        """The same graph with some edges disabled (a blocked road blocks both directions)."""
        return Graph(self.nodes, self.edges, self.disabled | set(edge_ids))

    @property
    def edge_count(self):
        return sum(1 for e in self.edges if e["id"] not in self.disabled)


def build_road_graph(segments, snap_metres=50):
    """Cut every OSM way at its junctions and make one edge per piece, in both directions.

    A position is a node key rounded to ~50 m, so two ways that meet within 50 m
    share a node. A position used by more than one way is a JUNCTION; ways are cut
    there, so no edge has a turning inside it.
    """
    precision = snap_metres / 111_320

    def key(lon, lat):
        return f"n:{math.floor(lon / precision + 0.5)}:{math.floor(lat / precision + 0.5)}"

    usable = [s for s in segments if len(s.get("coordinates") or []) >= 2]
    seen_in = {}
    for s in usable:
        for k in {key(lon, lat) for lon, lat in s["coordinates"]}:
            seen_in[k] = seen_in.get(k, 0) + 1

    nodes, edges, counter = {}, [], 0

    def add_node(lon, lat):
        k = key(lon, lat)
        if k not in nodes:
            nodes[k] = {"id": k, "lon": lon, "lat": lat}
        return k

    for s in usable:
        coords = s["coordinates"]
        cuts = [0] + [i for i in range(1, len(coords) - 1) if seen_in.get(key(*coords[i]), 0) > 1] + [len(coords) - 1]
        for a, b in zip(cuts, cuts[1:]):
            piece = coords[a:b + 1]
            if len(piece) < 2:
                continue
            km = line_length_km(piece)
            if not km > 0:
                continue
            if key(*piece[0]) == key(*piece[-1]):
                continue  # a piece that snaps to one node carries no connectivity
            start, end = add_node(*piece[0]), add_node(*piece[-1])
            counter += 1
            highway = (s.get("tags") or {}).get("highway")
            edges.append({"id": f"e{counter}f", "from": start, "to": end, "coordinates": piece, "km": km, "highway": highway})
            edges.append({"id": f"e{counter}r", "from": end, "to": start, "coordinates": piece[::-1], "km": km, "highway": highway})
    return Graph(nodes, edges)


def component_profile(graph):
    """Connected components (ignoring direction): count, sizes, and which component each node is in."""
    seen, sizes, component_of = set(), [], {}
    for start in graph.nodes:
        if start in seen:
            continue
        stack, members = [start], []
        seen.add(start)
        while stack:
            node = stack.pop()
            members.append(node)
            for e in graph.out_edges[node]:
                if e["to"] not in seen:
                    seen.add(e["to"])
                    stack.append(e["to"])
            for e in graph.in_edges[node]:
                if e["from"] not in seen:
                    seen.add(e["from"])
                    stack.append(e["from"])
        for m in members:
            component_of[m] = len(sizes)
        sizes.append(len(members))
    return {"components": len(sizes), "sizes": sorted(sizes, reverse=True), "largest": max(sizes) if sizes else 0,
            "componentOf": component_of, "sizeByComponent": sizes}


# ---------------------------------------------------------------- snapping blockages to edges

def _project(coords):
    e, n = to_utm(np.array([c[0] for c in coords]), np.array([c[1] for c in coords]))
    return list(zip(np.atleast_1d(e).tolist(), np.atleast_1d(n).tolist()))


def point_to_segment(p, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    if dx == 0 and dy == 0:
        return math.hypot(p[0] - a[0], p[1] - a[1])
    t = max(0, min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / (dx * dx + dy * dy)))
    return math.hypot(p[0] - (a[0] + t * dx), p[1] - (a[1] + t * dy))


def segment_to_segment(p1, p2, q1, q2):
    """Shortest distance between two segments; 0 if they cross."""
    rx, ry = p2[0] - p1[0], p2[1] - p1[1]
    sx, sy = q2[0] - q1[0], q2[1] - q1[1]
    den = rx * sy - ry * sx
    qpx, qpy = q1[0] - p1[0], q1[1] - p1[1]
    if den != 0:
        t = (qpx * sy - qpy * sx) / den
        u = (qpx * ry - qpy * rx) / den
        if 0 <= t <= 1 and 0 <= u <= 1:
            return 0.0
    return min(point_to_segment(p1, q1, q2), point_to_segment(p2, q1, q2),
               point_to_segment(q1, p1, p2), point_to_segment(q2, p1, p2))


def polyline_distance(a, b):
    """Shortest distance between two polylines (or a point and a polyline), in metres."""
    best = math.inf
    for i in range(1, len(a)):
        for j in range(1, len(b)):
            d = segment_to_segment(a[i - 1], a[i], b[j - 1], b[j])
            if d < best:
                best = d
            if best == 0:
                return 0.0
    if len(a) == 1:
        for j in range(1, len(b)):
            best = min(best, point_to_segment(a[0], b[j - 1], b[j]))
    return best


def match_blockages_to_edges(graph, blockages, tolerances=(25, 50, 100, 250, 500)):
    """For each blockage marker, the nearest road edge and its distance (UTM metres).

    Only forward edges are indexed (the reverse twin has the same geometry). A
    grid index of `max(tolerances)` metre squares means each marker is compared
    only with edges in the 3 x 3 squares around it.
    """
    radius = max(tolerances)
    index, projected = {}, {}
    for e in graph.edges:
        if not e["id"].endswith("f"):
            continue
        pts = _project(e["coordinates"])
        projected[e["id"]] = pts
        cells = {(math.floor(x / radius), math.floor(y / radius)) for x, y in pts}
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):  # long edges also register the squares they cross
            steps = math.ceil(math.hypot(x1 - x0, y1 - y0) / radius)
            for s in range(1, steps):
                t = s / steps
                cells.add((math.floor((x0 + (x1 - x0) * t) / radius), math.floor((y0 + (y1 - y0) * t) / radius)))
        for c in cells:
            index.setdefault(c, []).append(e["id"])

    matches = []
    for b in blockages:
        g = b["geometry"]
        pts = _project([g["coordinates"]] if g["type"] == "Point" else g["coordinates"])
        candidates = []
        for x, y in pts:
            c, r = math.floor(x / radius), math.floor(y / radius)
            for dc in (-1, 0, 1):
                for dr in (-1, 0, 1):
                    candidates.extend(index.get((c + dc, r + dr), []))
        best, best_d = None, math.inf
        for eid in dict.fromkeys(candidates):  # first-seen order, each edge once
            d = polyline_distance(pts, projected[eid])
            if d < best_d:
                best, best_d = eid, d
        finite = math.isfinite(best_d)
        matches.append({"id": b["id"], "kind": b["kind"], "edgeId": best if finite and best_d <= radius else None,
                        "distanceMetres": math.floor(best_d + 0.5) if finite else None})
    curve = []
    for t in tolerances:
        hit = [m for m in matches if m["distanceMetres"] is not None and m["distanceMetres"] <= t]
        curve.append({"toleranceMetres": t, "matched": len(hit),
                      "matchedShare": round_half_up(len(hit) / len(matches) * 100, 1),
                      "distinctEdges": len({m["edgeId"] for m in hit})})
    return {"blockages": len(matches), "matches": matches, "curve": curve}


def round_half_up(x, digits):
    from common.rounding import js_fixed
    return js_fixed(x, digits)


def disabled_edges_for(match_result, tolerance):
    """Both directions of every edge a matched blockage sits on."""
    ids = []
    for m in match_result["matches"]:
        if m["edgeId"] and m["distanceMetres"] is not None and m["distanceMetres"] <= tolerance:
            for eid in (m["edgeId"], m["edgeId"][:-1] + "r"):
                if eid not in ids:
                    ids.append(eid)
    return ids


def nearest_node(graph, lon, lat):
    """The graph node closest (UTM metres) to a position."""
    ids = list(graph.nodes)
    e, n = to_utm(np.array([graph.nodes[i]["lon"] for i in ids]), np.array([graph.nodes[i]["lat"] for i in ids]))
    pe, pn = to_utm(lon, lat)
    d = np.hypot(np.asarray(e) - pe, np.asarray(n) - pn)
    k = int(np.argmin(d))
    return ids[k], float(d[k])


# ---------------------------------------------------------------- routing

def shortest_path(graph, source, target, blocked_nodes=(), blocked_edges=()):
    """Dijkstra's algorithm. Returns {"path": [node ids], "edges": [edges], "cost": km} or None.

    The frontier is a priority queue ordered by distance from the source; the
    closest unsettled node is settled next, and its out-edges relax its neighbours.
    """
    if source not in graph.nodes or target not in graph.nodes:
        return None
    if source in blocked_nodes or target in blocked_nodes:
        return None
    if source == target:
        return {"path": [source], "edges": [], "cost": 0}
    dist, prev, settled = {source: 0}, {}, set()
    heap, order = [(0, 0, source)], 1  # (distance, insertion order, node): ties pop first-in, as the app's heap does
    while heap:
        d, _, node = heapq.heappop(heap)
        if node in settled or d > dist.get(node, math.inf):
            continue
        settled.add(node)
        if node == target:
            break
        for e in graph.out_edges[node]:
            if e["id"] in blocked_edges or e["to"] in blocked_nodes or e["to"] in settled:
                continue
            nd = d + e["km"]
            if nd < dist.get(e["to"], math.inf):
                dist[e["to"]] = nd
                prev[e["to"]] = e
                heapq.heappush(heap, (nd, order, e["to"]))
                order += 1
    if target not in settled:
        return None
    edges, cursor = [], target
    while cursor != source:
        e = prev[cursor]
        edges.append(e)
        cursor = e["from"]
    edges.reverse()
    return {"path": [source] + [e["to"] for e in edges], "edges": edges, "cost": dist[target]}


def route_km(route):
    total = 0.0
    for e in route["edges"]:
        total += e["km"]
    return total


def k_shortest_paths(graph, source, target, k=4):
    """Yen's algorithm: the k shortest loop-free routes, each differing somewhere from the others.

    For every node of the last accepted route (the "spur node"), keep the route up
    to it (the "root"), forbid the next edge of every accepted route sharing that
    root, and search a new shortest path from the spur node. The cheapest new
    candidate becomes the next route.
    """
    first = shortest_path(graph, source, target)
    if not first:
        return []
    accepted, candidates, seen = [first], [], {"|".join(first["path"])}
    for i in range(1, k):
        previous = accepted[i - 1]
        for spur_index in range(len(previous["path"]) - 1):
            spur_node = previous["path"][spur_index]
            root_path = previous["path"][:spur_index + 1]
            root_edges = previous["edges"][:spur_index]
            blocked_edges = {c["edges"][spur_index]["id"] for c in accepted
                             if len(c["path"]) > spur_index and c["path"][:spur_index + 1] == root_path
                             and spur_index < len(c["edges"])}
            spur = shortest_path(graph, spur_node, target, blocked_nodes=set(root_path[:-1]), blocked_edges=blocked_edges)
            if not spur:
                continue
            total_edges = root_edges + spur["edges"]
            total_path = root_path[:-1] + spur["path"]
            path_key = "|".join(total_path)
            if path_key in seen:
                continue
            seen.add(path_key)
            cost = 0.0
            for e in total_edges:
                cost += e["km"]
            candidates.append({"path": total_path, "edges": total_edges, "cost": cost})
        if not candidates:
            break
        candidates.sort(key=lambda c: (c["cost"], len(c["path"])))  # stable, like the app
        accepted.append(candidates.pop(0))
    return accepted


def betweenness(graph, normalise=True):
    """Brandes' algorithm, hop count (every road piece counts 1), directed, normalised by (n-1)(n-2).

    For each source: a breadth-first search counts the shortest paths (sigma) to
    every node; walking back from the farthest nodes, each node passes a share of
    its "dependency" to the nodes before it. A node's betweenness is the sum of
    those shares over all sources.
    """
    ids = list(graph.nodes)
    n = len(ids)
    centrality = dict.fromkeys(ids, 0.0)
    out = graph.out_edges
    for s in ids:
        stack, pred = [], {s: []}
        sigma, dist = {s: 1}, {s: 0}
        queue, head = [s], 0
        while head < len(queue):
            v = queue[head]
            head += 1
            stack.append(v)
            dv = dist[v]
            for e in out[v]:
                w = e["to"]
                if w not in dist:
                    dist[w] = dv + 1
                    sigma[w] = 0
                    pred[w] = []
                    queue.append(w)
                if dist[w] == dv + 1:
                    sigma[w] += sigma[v]
                    pred[w].append(v)
        delta = dict.fromkeys(stack, 0.0)
        for w in reversed(stack):
            for v in pred[w]:
                delta[v] += (sigma[v] / sigma[w]) * (1 + delta[w])
            if w != s:
                centrality[w] += delta[w]
    if normalise and n > 2:
        scale = 1 / ((n - 1) * (n - 2))
        centrality = {k: v * scale for k, v in centrality.items()}
    return centrality
