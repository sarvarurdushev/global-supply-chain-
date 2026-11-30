/**
 * The presentation's ten ANALYSIS LAYERS.
 *
 * The briefing used to be played at one of three depths (3 minutes, 6
 * minutes, full). It is now organised by TOPIC: each layer is one kind of
 * analysis — the earthquake, the people inside the shaking, the satellite
 * damage, the roads, the relief supply chain, hospital access — and is
 * presented in three steps:
 *
 *   1. WHAT IT MEANS  the question and the idea, in plain words;
 *   2. SEE IT         the layer's scenes, played at full depth;
 *   3. THE CODE       the Python that computed what was on screen
 *                     (professor_code/<layer>/), opened at the exact function.
 *
 * Every scene belongs to exactly one layer, and every scene names the Python
 * function behind it; layers.test.mjs checks both, and checks that each named
 * function exists in the named file.
 *
 * Pure data: no DOM, no fetching. The numbers a layer card shows are facts
 * (see facts.js), never literals.
 */

import { RUNS, planRun } from './timeline.js';

const PY = 'professor_code';

/**
 * @typedef {object} Layer
 * @property {string} id
 * @property {number} number      0-9, the order of the presentation
 * @property {string} name
 * @property {string} question
 * @property {string[]} meaning   plain-words paragraphs
 * @property {string[]} how       numbered steps: data -> method -> output
 * @property {{file:string, about:string}[]} code
 * @property {string[]} figures   figures the layer's Python draws (professor_code/figures/...)
 * @property {string[]} team      teammates whose work the layer presents
 * @property {string[]} scenes    scene ids, in playing order
 */

/** @type {readonly Layer[]} */
export const LAYERS = Object.freeze(
  [
    {
      id: 'data',
      number: 0,
      name: 'Data & quality',
      question:
        'Where does every number come from, and can we trust the inputs?',
      meaning: [
        'Before any analysis, every dataset is traced to its publisher, its licence and the date it was downloaded.',
        'The UNOSAT damage file is then prepared for analysis and audited by a second teammate, check by check, so that every later layer stands on inputs that have been tested rather than assumed.',
      ],
      how: [
        'List all sixteen datasets with publisher, URL, licence and whether they may be shared.',
        'Check the district map, the population raster and the ShakeMap grid: counts, coordinate systems, missing values.',
        'Prepare the damage file: remove the uncertain "Possible Damage" class and attach each site to its nearest ShakeMap grid point.',
        'Audit the result independently: thirty-six checks against the original UNOSAT shapefile.',
      ],
      code: [
        {
          file: `${PY}/layer0_data_quality/data_sources_and_checks.py`,
          about: 'source table and geographic checks',
        },
        {
          file: `${PY}/layer0_data_quality/clean_damage_sites.py`,
          about: 'preparing the damage file (Shakhriyor)',
        },
        {
          file: `${PY}/layer0_data_quality/audit_damage_sites.py`,
          about: 'independent 36-check audit (Sardorbek)',
        },
        {
          file: `${PY}/layer0_data_quality/download_sources.py`,
          about: 'downloads the raw files',
        },
      ],
      figures: [
        'layer0_data_quality/damage_file_preparation.png',
        'layer0_data_quality/audit_sample_matches.png',
        'layer0_data_quality/nepal_shaking_map_2017.png',
      ],
      team: ['Shakhriyor', 'Madaminov Sardorbek'],
      scenes: [
        'team-sources',
        'admin-geography',
        'team-damage-file',
        'team-audit',
      ],
    },
    {
      id: 'earthquake',
      number: 1,
      name: 'Earthquake',
      question: 'What happened, how big was it, and was it over?',
      meaning: [
        'The USGS catalogue records the main shock and every aftershock above the reporting threshold.',
        'This layer reads that record: the size and depth of the main shock, where the ground shook and how hard, and how the aftershocks decayed with time.',
      ],
      how: [
        'Read the USGS event catalogue and split it at the main shock.',
        'Count events per magnitude band and fit the Gutenberg–Richter law (log N = a − bM).',
        'Fit Omori’s law to the aftershock rate, before and after the second large shock.',
        'Draw the ShakeMap’s modelled intensity contours on the map.',
      ],
      code: [
        {
          file: `${PY}/layer1_earthquake/earthquake_analysis.py`,
          about: 'catalogue, Gutenberg–Richter, Omori',
        },
        {
          file: `${PY}/common/shakemap.py`,
          about: 'reading ShakeMap grids and contours',
        },
      ],
      figures: [
        'layer1_earthquake/event_map.png',
        'layer1_earthquake/magnitude_histogram.png',
        'layer1_earthquake/gutenberg_richter_and_omori.png',
      ],
      team: [],
      scenes: [
        'incoming',
        'locate',
        'main-shock',
        'shaking',
        'first-hours',
        'seismic-sequence',
        'second-shock',
      ],
    },
    {
      id: 'exposure',
      number: 2,
      name: 'Population exposure',
      question: 'Who lived where the ground shook hardest?',
      meaning: [
        '"Exposed" here means one thing only: living inside a modelled shaking contour. It is a statement about place, not about harm.',
        'There is no single intensity at which a person becomes exposed, so the answer is a curve across thresholds — and two different methods are compared to show how much the method itself moves the number.',
      ],
      how: [
        'Place every 1 km WorldPop population cell inside the strongest ShakeMap contour that contains it.',
        'Sum people per intensity band and at-or-above each threshold.',
        'Cross shaking with population density into four quadrants.',
        'Repeat on 100 m pixels with the 2017 ShakeMap grid (Sardorbek’s method) and measure what each choice changes.',
      ],
      code: [
        {
          file: `${PY}/layer2_population_exposure/exposure_contours.py`,
          about: 'the app’s method: contours × 1 km cells',
        },
        {
          file: `${PY}/layer2_population_exposure/exposure_grid.py`,
          about: 'pixel method on 100 m WorldPop (Sardorbek)',
        },
        {
          file: `${PY}/layer2_population_exposure/compare_methods.py`,
          about: 'two ways to count, one choice at a time',
        },
      ],
      figures: [
        'layer2_population_exposure/threshold_curve.png',
        'layer2_population_exposure/quadrants.png',
        'layer2_population_exposure/compare_methods.png',
        'layer2_population_exposure/nepal_population_exposure_map.png',
      ],
      team: ['Madaminov Sardorbek'],
      scenes: [
        'population',
        'people-meet-shaking',
        'density-meets-shaking',
        'team-exposure-two-ways',
      ],
    },
    {
      id: 'damage',
      number: 3,
      name: 'Satellite damage',
      question: 'What did the satellites see, where, and when?',
      meaning: [
        'UNOSAT analysts marked 4,583 damaged structures on satellite images; Copernicus graded every building in eight towns, intact ones included.',
        'These are observations of the places that were imaged — not of Nepal — and a damage date is the day a place was photographed, not the day a building fell.',
      ],
      how: [
        'Reproduce UNOSAT’s published class counts exactly before using the file.',
        'Bin the sites on 1, 2 and 5 km squares and measure how concentrated they are (Gini coefficient).',
        'Use Copernicus, the only product with a denominator, for true damage rates.',
        'Line up the four clocks: earthquake, image taken, feature mapped, layer published.',
      ],
      code: [
        {
          file: `${PY}/layer3_satellite_damage/satellite_damage.py`,
          about: 'counts, concentration, Copernicus, four clocks',
        },
        {
          file: `${PY}/layer3_satellite_damage/damage_and_population.py`,
          about: 'people living near observed damage',
        },
      ],
      figures: [
        'layer3_satellite_damage/damage_by_district.png',
        'layer3_satellite_damage/damage_hotspots_1km.png',
        'layer3_satellite_damage/copernicus_dose_response.png',
        'layer3_satellite_damage/population_near_damage.png',
      ],
      team: [],
      scenes: [
        'evidence-arrives',
        'damage-composition',
        'destroyed-areas',
        'severe-moderate',
        'damage-concentration',
        'gorkha',
        'second-system',
        'coverage-gap',
      ],
    },
    {
      id: 'h1',
      number: 4,
      name: 'Shaking vs damage (H1)',
      question: 'Did stronger shaking go with more severe damage?',
      meaning: [
        'Hypothesis H1: where the modelled shaking was stronger, the damage that was mapped is more severe.',
        'Two tests answer it: the damage mix inside each shaking band, and — because thousands of buildings share one grid cell — a test that counts each cell once.',
      ],
      how: [
        'Build a table of shaking band × damage class and test it with chi-square; measure the effect size with Cramér’s V.',
        'Collapse the buildings to their 71 ShakeMap cells and correlate shaking with the destroyed share (Spearman’s ρ).',
        'Check the result without the largest cell, by thirds of shaking, and within single analysis areas.',
      ],
      code: [
        {
          file: `${PY}/layer4_shaking_vs_damage/h1_cell_level.py`,
          about: 'H1 at band and cell level (Aziz)',
        },
        {
          file: `${PY}/layer4_shaking_vs_damage/damage_by_intensity.py`,
          about: 'the app’s contour version',
        },
        {
          file: `${PY}/common/stats.py`,
          about: 'chi-square, Spearman, written out',
        },
      ],
      figures: [
        'layer4_shaking_vs_damage/h1_mmi_stacked_percentage.png',
        'layer4_shaking_vs_damage/h1_cell_level_bubbles.png',
        'layer4_shaking_vs_damage/damage_mix_by_contour.png',
      ],
      team: ['Ismailov Aziz'],
      scenes: ['model-vs-observation', 'team-damage-mix', 'team-cell-level'],
    },
    {
      id: 'ml',
      number: 5,
      name: 'Machine learning',
      question: 'Can shaking alone predict how badly a building was damaged?',
      meaning: [
        'A decision tree is given only the three shaking measures of each site — intensity, peak acceleration, peak velocity — and asked to predict its damage class.',
        'The test set is whole ShakeMap cells the model never saw, so it cannot score well by memorising neighbours.',
      ],
      how: [
        'Split the 71 cells into development and test cells (grouped, so no cell is on both sides).',
        'Choose the tree’s depth by grouped cross-validation, then freeze it.',
        'Score the frozen tree once on the test cells against a baseline that always guesses the commonest class.',
        'Explain the ceiling: many sites share identical shaking but different damage.',
      ],
      code: [
        {
          file: `${PY}/layer5_machine_learning/damage_classifier.py`,
          about: 'decision tree, grouped split, final test (Azizbek)',
        },
      ],
      figures: [
        'layer5_machine_learning/ml_model_comparison.png',
        'layer5_machine_learning/ml_final_test_confusion_matrix.png',
        'layer5_machine_learning/ml_feature_importance.png',
      ],
      team: ['Mirzabdullaev Azizbek'],
      scenes: ['team-ml-question', 'team-ml-results', 'team-ml-why'],
    },
    {
      id: 'roads',
      number: 6,
      name: 'Road network',
      question: 'What did the blockages do to the roads?',
      meaning: [
        'NGA analysts marked blocked roads, lost bridges and landslides on satellite images.',
        'This layer turns the 2015 road map into a network, places every blockage on it, and asks how far the network breaks apart — while showing how much of the damage sat on roads the 2015 map did not have.',
      ],
      how: [
        'Measure the features first: a blocked-road line is a 65 m marker, not the length of road closed.',
        'Cut the OpenStreetMap ways at junctions into a graph of nodes and edges.',
        'Snap each blockage to its nearest edge across tolerances; choose the knee of the curve.',
        'Remove the blocked edges and count the connected pieces again.',
      ],
      code: [
        {
          file: `${PY}/layer6_road_network/road_network.py`,
          about: 'geometry, association, snapping, components',
        },
        {
          file: `${PY}/common/roads.py`,
          about: 'graph building and network algorithms, written out',
        },
      ],
      figures: [
        'layer6_road_network/network_and_blockages.png',
        'layer6_road_network/what_blockages_sit_on.png',
        'layer6_road_network/association_curves.png',
      ],
      team: [],
      scenes: [
        'map-was-thin',
        'blockages',
        'landslides',
        'bridges',
        'main-network',
      ],
    },
    {
      id: 'supply',
      number: 7,
      name: 'Relief supply chain',
      question: 'Could relief still travel from Kathmandu to the districts?',
      meaning: [
        'Relief was staged in Kathmandu. Treating the road map as a supply network, this layer asks which districts could still be reached, how much longer the trip became, how many spare routes existed, and which junctions everything depends on.',
        'Distances only: no road-speed data exists for April 2015, so no travel time is claimed.',
      ],
      how: [
        'Shortest route by road from Kathmandu to each district with observed damage, before and after the blockages (Dijkstra).',
        'Up to four alternative routes per district (Yen’s k-shortest paths).',
        'The most central junctions: how often each lies on a shortest path (Brandes betweenness).',
        'One lost bridge at a time, and the places an aircraft could land.',
      ],
      code: [
        {
          file: `${PY}/layer7_relief_supply_chain/relief_routes.py`,
          about: 'routes, spare routes, critical junctions',
        },
        { file: `${PY}/common/roads.py`, about: 'Dijkstra, Yen, Brandes' },
        {
          file: `${PY}/layer8_health_access/health_access.py`,
          about: 'bridge what-if and landing places',
        },
      ],
      figures: ['layer7_relief_supply_chain/routes_from_kathmandu.png'],
      team: [],
      scenes: [
        'district-routes',
        'team-critical-junctions',
        'bridge-what-if',
        'landing-places',
      ],
    },
    {
      id: 'health',
      number: 8,
      name: 'Health access & rescue',
      question: 'Could people still reach a hospital by road?',
      meaning: [
        'For every populated square kilometre of the hill districts, the road distance to the nearest hospital is measured on the full 2015 road map — before and after the observed blockages.',
        'A nearer hospital is not a better one: no bed counts or capacities exist for April 2015, and none are invented.',
      ],
      how: [
        'Snap hospitals and population cells to the road network.',
        'One search from all hospitals at once gives every point its nearest hospital (multi-source Dijkstra).',
        'Classify each cell: similar, longer, different hospital, cut off, or no road route even before.',
        'Compare districts without weights first (the Pareto front), then show how weights would reorder them.',
      ],
      code: [
        {
          file: `${PY}/layer8_health_access/health_access.py`,
          about: 'nearest hospital by road, before and after',
        },
      ],
      figures: [
        'layer8_health_access/access_change.png',
        'layer8_health_access/pressure_pareto.png',
      ],
      team: [],
      scenes: [
        'facility-data',
        'facility-map',
        'baseline-access',
        'scenario-access',
        'pressure',
        'rescue-route',
      ],
    },
    {
      id: 'synthesis',
      number: 9,
      name: 'Synthesis',
      question:
        'What do we know, infer and simulate — and what can we not know?',
      meaning: [
        'The last layer sorts every result by how it was obtained: observed directly, computed from observations, or simulated as a scenario — and lists what no source available can answer.',
        'Every number the presentation shows was recomputed independently in Python and checked against the app, value by value.',
      ],
      how: [
        'Line up when each piece of evidence became available.',
        'Separate observation, inference and simulation.',
        'Recompute all of the presentation’s facts from the Python outputs and compare them.',
      ],
      code: [
        {
          file: `${PY}/layer9_synthesis/synthesis.py`,
          about: 'every presentation fact, recomputed',
        },
        {
          file: `${PY}/verify_against_app.py`,
          about: 'value-by-value check against the app',
        },
      ],
      figures: [],
      team: [],
      scenes: [
        'four-clocks',
        'what-we-know',
        'what-we-infer',
        'what-we-simulate',
        'unknowns',
        'summary',
      ],
    },
  ].map((layer) =>
    Object.freeze({
      ...layer,
      meaning: Object.freeze(layer.meaning),
      how: Object.freeze(layer.how),
      code: Object.freeze(layer.code.map((c) => Object.freeze(c))),
      figures: Object.freeze(layer.figures),
      team: Object.freeze(layer.team),
      scenes: Object.freeze(layer.scenes),
    }),
  ),
);

/**
 * The Python function behind each scene: what the code viewer opens at
 * while that scene is on screen. A `def` (or `class`) of that name must exist
 * in the file; layers.test.mjs reads the files to check.
 */
const L0 = `${PY}/layer0_data_quality`;
const L1 = `${PY}/layer1_earthquake/earthquake_analysis.py`;
const L2 = `${PY}/layer2_population_exposure`;
const L3 = `${PY}/layer3_satellite_damage`;
const L4 = `${PY}/layer4_shaking_vs_damage`;
const L5 = `${PY}/layer5_machine_learning/damage_classifier.py`;
const L6 = `${PY}/layer6_road_network/road_network.py`;
const L7 = `${PY}/layer7_relief_supply_chain/relief_routes.py`;
const L8 = `${PY}/layer8_health_access/health_access.py`;
const L9 = `${PY}/layer9_synthesis/synthesis.py`;

export const SCENE_CODE = Object.freeze(
  Object.fromEntries(
    Object.entries({
      'team-sources': [
        `${L0}/data_sources_and_checks.py`,
        'build_source_table',
      ],
      'admin-geography': [
        `${L0}/data_sources_and_checks.py`,
        'check_districts',
      ],
      'team-damage-file': [
        `${L0}/clean_damage_sites.py`,
        'match_sites_to_shaking_grid',
      ],
      'team-audit': [`${L0}/audit_damage_sites.py`, 'check_damage_rows'],
      incoming: [L1, 'split_sequence'],
      locate: [L1, 'spatial_distribution'],
      'main-shock': [L1, 'depth_distribution'],
      shaking: [`${PY}/common/shakemap.py`, 'contours_to_rings'],
      'first-hours': [L1, 'temporal_series'],
      'seismic-sequence': [L1, 'gutenberg_richter'],
      'second-shock': [L1, 'omori_segmented'],
      population: [`${PY}/common/population.py`, 'load_population_1km'],
      'people-meet-shaking': [
        `${L2}/exposure_contours.py`,
        'population_by_intensity',
      ],
      'density-meets-shaking': [
        `${L2}/exposure_contours.py`,
        'population_intensity_quadrants',
      ],
      'team-exposure-two-ways': [
        `${L2}/compare_methods.py`,
        'nearest_grid_mmi',
      ],
      'evidence-arrives': [`${L3}/satellite_damage.py`, 'observation_timeline'],
      'damage-composition': [
        `${L3}/satellite_damage.py`,
        'reproduce_unosat_counts',
      ],
      'destroyed-areas': [
        `${L3}/satellite_damage.py`,
        'attribute_to_districts',
      ],
      'severe-moderate': [`${L3}/satellite_damage.py`, 'composition'],
      'damage-concentration': [
        `${L3}/satellite_damage.py`,
        'damage_concentration',
      ],
      gorkha: [`${L3}/satellite_damage.py`, 'spatial_distribution'],
      'second-system': [`${L3}/satellite_damage.py`, 'copernicus_analysis'],
      'coverage-gap': [
        `${L3}/damage_and_population.py`,
        'population_near_damage',
      ],
      'model-vs-observation': [
        `${L4}/damage_by_intensity.py`,
        'damage_by_intensity',
      ],
      'team-damage-mix': [`${L4}/h1_cell_level.py`, 'damage_mix_by_band'],
      'team-cell-level': [`${L4}/h1_cell_level.py`, 'spearman_per_cell'],
      'team-ml-question': [L5, 'split_by_cell'],
      'team-ml-results': [L5, 'final_test'],
      'team-ml-why': [L5, 'error_analysis'],
      'map-was-thin': [L6, 'network_inputs'],
      blockages: [L6, 'blocked_road_geometry'],
      landslides: [L6, 'association'],
      bridges: [L6, 'point_to_polygon_m'],
      'main-network': [`${PY}/common/roads.py`, 'component_profile'],
      'district-routes': [L7, 'route_impact'],
      'team-critical-junctions': [L7, 'centrality_shift'],
      'bridge-what-if': [L8, 'multi_source_dijkstra'],
      'landing-places': [L8, 'pick'],
      'facility-data': [L8, 'NodeIndex'],
      'facility-map': [L8, 'snap'],
      'baseline-access': [L8, 'multi_source_dijkstra'],
      'scenario-access': [L8, 'classify_change'],
      pressure: [L8, 'pareto_front'],
      'rescue-route': [L8, 'path_to_source'],
      'four-clocks': [`${L3}/satellite_damage.py`, 'observation_timeline'],
      'what-we-know': [L9, 'check_facts'],
      'what-we-infer': [L9, 'check_facts'],
      'what-we-simulate': [L9, 'check_facts'],
      unknowns: [L9, 'headline_findings'],
      summary: [L9, 'headline_findings'],
    }).map(([id, [file, fn]]) => [id, Object.freeze({ file, function: fn })]),
  ),
);

const BY_ID = new Map(LAYERS.map((layer) => [layer.id, layer]));
const LAYER_OF_SCENE = new Map(
  LAYERS.flatMap((layer) => layer.scenes.map((id) => [id, layer])),
);

/** A layer by id, or undefined. */
export const layerById = (id) => BY_ID.get(id);

/** The layer a scene belongs to, or undefined. */
export const layerOf = (sceneId) => LAYER_OF_SCENE.get(sceneId);

/** Every Python file a layer names, with the scenes that point into it. */
export function layerFiles(layer) {
  const files = new Map(
    layer.code.map((c) => [c.file, { ...c, functions: [] }]),
  );
  for (const id of layer.scenes) {
    const code = SCENE_CODE[id];
    if (!code) continue;
    if (!files.has(code.file))
      files.set(code.file, { file: code.file, about: '', functions: [] });
    const entry = files.get(code.file);
    if (!entry.functions.includes(code.function))
      entry.functions.push(code.function);
  }
  return [...files.values()];
}

/**
 * The scenes a layer plays, in its order, from a pool of scene definitions
 * (the storyboard's forty plus the team's). Ids that are not in the pool are
 * skipped, so a layer never fails to play for want of one scene.
 */
export function scenesOfLayer(pool, layerId) {
  const layer = layerById(layerId);
  if (!layer) return [];
  const byId = new Map(pool.map((scene) => [scene.id, scene]));
  return layer.scenes.map((id) => byId.get(id)).filter(Boolean);
}

/** Every layer's scenes, layer after layer: the "play all layers" order. */
export function scenesInLayerOrder(pool) {
  return LAYERS.flatMap((layer) => scenesOfLayer(pool, layer.id));
}

/**
 * The plan for one layer (or every layer, `layerId = null`): each scene at
 * full depth. A scene's own ordering inside its layer comes from LAYERS, not
 * from the storyboard number, so the team's scenes sit where they explain.
 */
export function planLayer(pool, layerId = null) {
  const scenes = layerId
    ? scenesOfLayer(pool, layerId)
    : scenesInLayerOrder(pool);
  /* planRun keeps the order it is given; FULL plays every beat of every scene. */
  return planRun(
    scenes.map((scene) =>
      scene.runs.includes(RUNS.FULL)
        ? scene
        : { ...scene, runs: [...scene.runs, RUNS.FULL] },
    ),
    RUNS.FULL,
  );
}
