"""
LAYER 7 · RELIEF SUPPLY CHAIN — could relief still travel from Kathmandu?
(a Python copy of the second half of pipelines/analyse/infrastructure.mjs)

QUESTION
    Relief for the 2015 earthquake was staged in Kathmandu. On the road network as
    mapped in April 2015, could a truck still reach each district where roads,
    bridges or slopes were observed damaged? How much longer was the trip? How many
    spare routes existed? Which junctions does everything depend on?

METHOD (graph algorithms in common/roads.py)
    1. Origin = the network node nearest Kathmandu's centroid; one destination per
       district with observed infrastructure damage (its centroid, snapped).
    2. Shortest route before and after the blockages (Dijkstra, cost = km).
       Outcome per pair: UNCHANGED, DETOUR (+ extra km), SEVERED, or
       NOT_ROUTABLE_BASELINE (no route even before - a gap in the 2015 map).
    3. Spare routes: Yen's k-shortest paths with k = 4, before and after.
    4. The five bridges out on their own: do they disconnect anything?
    5. Critical junctions: Brandes betweenness (hop count), before and after.

    DISTANCES ONLY. No travel time: no road-speed data exists for April 2015, and
    kilometres x an assumed speed would look like evidence without being any.

OUTPUT
    outputs/layer7_relief_supply_chain/relief_routes.json, routes_from_kathmandu.csv, critical_junctions.csv
    figures/layer7_relief_supply_chain/*.png
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # lets us import `common` and layer 6

import matplotlib.pyplot as plt
import pandas as pd

from common.datasets import load_districts
from common.districts import district_containing, district_names
from common.files import save_csv, save_figure, save_json, section, show
from common.roads import (betweenness, component_profile, disabled_edges_for, k_shortest_paths,
                          match_blockages_to_edges, nearest_node, route_km, shortest_path)
from common.rounding import js_fixed, js_round
from layer6_road_network.road_network import SNAP_TOLERANCES_METRES, by_area, network_inputs, representative_position

LAYER = "layer7_relief_supply_chain"
K_ALTERNATIVES = 4
TOP = 15


def route_impact(baseline, damaged, pairs):
    """Shortest route before and after, and what happened to it."""
    rows = []
    for pair in pairs:
        before = shortest_path(baseline, pair["from"], pair["to"])
        after = shortest_path(damaged, pair["from"], pair["to"]) if before else None
        if before and after:
            b, a = route_km(before), route_km(after)
            rows.append({**pair, "outcome": "DETOUR" if a > b + 1e-6 else "UNCHANGED", "baselineKm": js_fixed(b, 2),
                         "damagedKm": js_fixed(a, 2), "extraKm": js_fixed(a - b, 2), "extraShare": js_fixed((a - b) / b * 100, 1)})
        else:
            rows.append({**pair, "outcome": "SEVERED" if before else "NOT_ROUTABLE_BASELINE",
                         "baselineKm": js_fixed(route_km(before), 2) if before else None,
                         "damagedKm": None, "extraKm": None, "extraShare": None})
    outcomes = {}
    for r in rows:
        outcomes[r["outcome"]] = outcomes.get(r["outcome"], 0) + 1
    detours = [r for r in rows if r["outcome"] == "DETOUR"]
    total = 0.0
    for r in detours:
        total += r["extraKm"]
    return {"pairs": len(rows), "outcomes": outcomes, "routes": rows,
            "detourExtraKm": {"count": len(detours), "totalExtraKm": js_fixed(total, 2),
                              "maxExtraKm": max((r["extraKm"] for r in detours), default=None),
                              "medianExtraKm": sorted(r["extraKm"] for r in detours)[len(detours) // 2] if detours else None}}


def alternative_routes(baseline, damaged, pairs, k=K_ALTERNATIVES):
    """How many distinct routes (up to k) existed before and after."""
    rows = []
    for pair in pairs:
        before = k_shortest_paths(baseline, pair["from"], pair["to"], k)
        after = k_shortest_paths(damaged, pair["from"], pair["to"], k)
        rows.append({**pair, "alternativesBaseline": len(before), "alternativesDamaged": len(after), "lost": len(before) - len(after),
                     "baselineKm": js_fixed(route_km(before[0]), 2) if before else None,
                     "baselineLongestAlternativeKm": js_fixed(route_km(before[-1]), 2) if len(before) > 1 else None})
    routable = [r for r in rows if r["alternativesBaseline"] > 0]
    saturated = bool(routable) and all(r["alternativesBaseline"] == k and r["alternativesDamaged"] == k for r in routable)
    return {"k": k, "pairs": len(rows), "routes": rows,
            "pairsWithAlternativeBaseline": sum(r["alternativesBaseline"] > 1 for r in routable),
            "pairsThatLostAnAlternative": sum(r["lost"] > 0 for r in rows), "routablePairs": len(routable), "saturated": saturated}


def centrality_shift(baseline, damaged, top=TOP):
    """Which junctions carry the most shortest paths, and which lose the most when roads are blocked."""
    before = betweenness(baseline)
    after = betweenness(damaged)
    rows = [{"id": i, "before": v, "after": after.get(i, 0), "change": after.get(i, 0) - v} for i, v in before.items()]
    rows.sort(key=lambda r: -abs(r["change"]))
    top_before = sorted(before.items(), key=lambda kv: -kv[1])[:top]
    return {
        "nodes": len(rows), "weight": "hop count",
        "mostChanged": [{"id": r["id"], "before": js_fixed(r["before"], 6), "after": js_fixed(r["after"], 6),
                         "change": js_fixed(r["change"], 6)} for r in rows[:top]],
        "mostCentralBaseline": [{"id": i, "betweenness": js_fixed(v, 6),
                                 "node": {"lon": baseline.nodes[i]["lon"], "lat": baseline.nodes[i]["lat"]}} for i, v in top_before],
    }


def main():
    section("STEP 1: origin and destinations")
    net = network_inputs()
    graph, damaged = net["graph"], net["damaged"]
    baseline_components = component_profile(graph)
    districts = load_districts()
    by_name = {f["properties"]["district"]: f for f in districts}
    origin, origin_m = nearest_node(graph, *by_name["Kathmandu"]["properties"]["centroid"])

    names = district_names(districts)

    def district_of(lon, lat):
        i = district_containing([lon], [lat], districts)[0]
        return names[i] if i >= 0 else None

    nga = net["nga"]
    seen = set()
    for kind, point_of in [("blockedRoads", lambda f: representative_position(f["geometry"])),
                           ("landslides", lambda f: representative_position(f["geometry"])),
                           ("bridgesOut", lambda f: f["geometry"]["coordinates"])]:
        for row in by_area(nga[kind]["features"], district_of, lambda lon, lat: None, point_of)["byDistrict"]:
            if row["id"] and row["id"] != "Kathmandu" and not row["id"].startswith("("):
                seen.add(row["id"])
    destinations = []
    for name in sorted(seen):
        node, metres = nearest_node(graph, *by_name[name]["properties"]["centroid"])
        destinations.append({"district": name, "centroid": by_name[name]["properties"]["centroid"], "nodeId": node,
                             "snapMetres": js_round(metres), "componentSize": baseline_components["sizeByComponent"][baseline_components["componentOf"][node]]})
    show("origin node (Kathmandu)", f"{origin}, {js_round(origin_m)} m from the centroid")
    show("destinations", ", ".join(d["district"] for d in destinations))
    pairs = [{"from": origin, "to": d["nodeId"], "label": f"Kathmandu → {d['district']}", "district": d["district"],
              "destinationSnapMetres": d["snapMetres"]} for d in destinations]

    section("STEP 2: shortest route before and after the blockages")
    routes = route_impact(graph, damaged, pairs)
    for r in routes["routes"]:
        km = f"{r['baselineKm']} km" if r["baselineKm"] is not None else "no route on the 2015 map"
        extra = f" (+{r['extraKm']} km)" if r["outcome"] == "DETOUR" else ""
        show(r["district"], f"{r['outcome']}: {km}{extra}")
    show("outcomes", routes["outcomes"])

    # Cross-check with a standard library: networkx's Dijkstra must give the same distances.
    import networkx as nx
    nxg = nx.DiGraph()
    for e in graph.edges:  # parallel road pieces between the same two junctions: keep the shorter
        if not nxg.has_edge(e["from"], e["to"]) or e["km"] < nxg[e["from"]][e["to"]]["km"]:
            nxg.add_edge(e["from"], e["to"], km=e["km"])
    agree = all(abs(nx.dijkstra_path_length(nxg, p["from"], p["to"], weight="km") - r["baselineKm"]) < 0.006
                for p, r in zip(pairs, routes["routes"]) if r["baselineKm"] is not None)
    show("networkx agrees on every baseline distance", agree)

    section("STEP 3: spare routes (Yen, k = 4)")
    alternatives = alternative_routes(graph, damaged, pairs)
    show("routable pairs", alternatives["routablePairs"])
    show("pairs that lost a route", alternatives["pairsThatLostAnAlternative"])
    show("saturated (every pair hit the cap of 4)", alternatives["saturated"])

    section("STEP 4: the five bridges out, on their own")
    bridge_blockages = [b for b in net["blockages"] if b["kind"] == "bridge-out"]
    bridge_matches = match_blockages_to_edges(graph, bridge_blockages, SNAP_TOLERANCES_METRES)
    bridge_disabled = disabled_edges_for(bridge_matches, net["snapMetres"])
    bridge_graph = graph.without(bridge_disabled)
    bridge_components = component_profile(bridge_graph)
    bridge_routes = route_impact(graph, bridge_graph, pairs)
    bridges_only = {"bridges": bridge_matches["blockages"], "matchedToNetwork": len(bridge_disabled) // 2,
                    "disabledEdgeIds": sorted(bridge_disabled),
                    "unmatched": sum(m["distanceMetres"] is None or m["distanceMetres"] > net["snapMetres"] for m in bridge_matches["matches"]),
                    "components": bridge_components["components"],
                    "newComponents": bridge_components["components"] - baseline_components["components"],
                    "largestComponent": bridge_components["largest"], "routeOutcomes": bridge_routes["outcomes"]}
    show("bridges on the mapped network", f"{bridges_only['matchedToNetwork']} of {bridges_only['bridges']}")
    show("new components", bridges_only["newComponents"])
    show("route outcomes", bridges_only["routeOutcomes"])

    section("STEP 5: critical junctions (betweenness)")
    centrality = centrality_shift(graph, damaged)
    for r in centrality["mostCentralBaseline"][:5]:
        show(r["id"], f"{r['betweenness']:.4f} at {r['node']['lon']:.3f}, {r['node']['lat']:.3f}")

    results = {"network": {
        "routes": {**routes, "origin": {"district": "Kathmandu", "snapMetres": js_round(origin_m)}},
        "alternativeRoutes": alternatives, "bridgesOnly": bridges_only, "destinations": destinations, "centrality": centrality}}
    save_csv(LAYER, "routes_from_kathmandu", pd.DataFrame(routes["routes"]))
    save_csv(LAYER, "critical_junctions", pd.DataFrame([{"id": r["id"], "betweenness": r["betweenness"], "lon": r["node"]["lon"],
                                                         "lat": r["node"]["lat"]} for r in centrality["mostCentralBaseline"]]))
    draw_figures(graph, pairs, routes, centrality)
    save_json(LAYER, "relief_routes", {"results": results})
    return results


def draw_figures(graph, pairs, routes, centrality):
    fig, ax = plt.subplots(figsize=(8, 8))
    for e in graph.edges:
        if e["id"].endswith("f"):
            xs, ys = zip(*e["coordinates"])
            ax.plot(xs, ys, color="0.75", linewidth=0.5)
    colours = {"UNCHANGED": "#2a9d8f", "DETOUR": "#e76f51", "SEVERED": "#990000"}
    for pair, r in zip(pairs, routes["routes"]):
        if r["outcome"] == "NOT_ROUTABLE_BASELINE":
            node = graph.nodes[pair["to"]]
            ax.scatter(node["lon"], node["lat"], marker="x", color="0.3", s=40, zorder=4)
            continue
        path = shortest_path(graph, pair["from"], pair["to"])
        for e in path["edges"]:
            xs, ys = zip(*e["coordinates"])
            ax.plot(xs, ys, color=colours[r["outcome"]], linewidth=2)
    top = pd.DataFrame(centrality["mostCentralBaseline"])
    ax.scatter(top["node"].str["lon"], top["node"].str["lat"], s=60, facecolor="none", edgecolor="black", zorder=5)
    for label, colour in colours.items():
        ax.plot([], [], color=colour, linewidth=2, label=label.lower())
    ax.scatter([], [], marker="x", color="0.3", label="no route on the 2015 map")
    ax.scatter([], [], s=60, facecolor="none", edgecolor="black", label="15 most central junctions")
    ax.legend(loc="lower left", fontsize=8)
    ax.set_title("Kathmandu to the districts with observed road damage")
    save_figure(LAYER, "routes_from_kathmandu", fig)


if __name__ == "__main__":
    main()
