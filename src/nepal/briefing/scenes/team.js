/**
 * THE TEAM'S SCENES — the four teammates' analyses, played inside their layers.
 *
 * Every figure is a `{team.*}` fact read from data/analysis/nepal-2015-team-analyses.json,
 * which the team's own Python (professor_code/, export_for_app.py) writes. Nothing here
 * is computed: a scene arranges the Python's results on screen.
 *
 * These scenes play in the LAYER runs (see ../layers.js). They are not part of the
 * storyboard's forty, so the timed 3 / 6 / full runs are unchanged.
 */

import { RUNS, defineScene } from '../timeline.js';

const FULL = [RUNS.FULL];

const dim = [
  { type: 'veil', opacity: 0.5 },
  { type: 'layer.show', layer: 'outline' },
  { type: 'layer.show', layer: 'mask', alpha: 0.6 },
];
const overDamage = [
  { type: 'veil', opacity: 0.2 },
  { type: 'layer.show', layer: 'outline' },
  { type: 'layer.show', layer: 'mask', alpha: 0.6 },
  {
    type: 'camera.fly',
    to: 'damageCentre',
    rangeKm: 260,
    pitch: -62,
    heading: 0,
  },
];

/*
 * A slow camera drift under every beat, from the scene's own opening view,
 * so the picture keeps moving while the voice explains a chart (the pacing
 * lint allows no more than six seconds without a visible change).
 */
const DRIFT_MS = 18000;
function teamScene(scene) {
  const view = (scene.setup ?? []).find(
    (action) => action.type === 'camera.fly',
  );
  return defineScene({
    ...scene,
    beats: scene.beats.map((beat, i) => {
      const flies = beat.actions.some((action) => action.type === 'camera.fly');
      const actions = flies
        ? beat.actions.map((action) =>
            action.type === 'camera.fly'
              ? {
                  ...action,
                  duration: Math.max(action.duration ?? 3000, DRIFT_MS),
                }
              : action,
          )
        : [
            ...beat.actions,
            {
              at: 0,
              type: 'camera.fly',
              to: view.to,
              rangeKm: view.rangeKm * (i % 2 ? 0.92 : 1.06),
              pitch: view.pitch,
              heading: (view.heading ?? 0) + (i % 2 ? -5 : 5),
              duration: DRIFT_MS,
            },
          ];
      return { ...beat, actions };
    }),
  });
}

const card = (id, at, lines, screen, extra = {}) => ({
  at,
  type: 'annotation.draw',
  kind: 'typed',
  id,
  duration: 1400,
  screen,
  className: 'brf-typed brf-typed--data',
  lines,
  ...extra,
});

/* ------------------------------------------------------------------ layer 0 */

export const TEAM_SOURCES = teamScene({
  id: 'team-sources',
  number: 101,
  act: 'I',
  title: 'Where every number comes from',
  question:
    'Which datasets does the analysis stand on, and may they be shared?',
  runs: FULL,
  setup: [
    ...dim,
    { type: 'camera.fly', to: 'nepal', rangeKm: 1400, pitch: -80, heading: 0 },
  ],
  beats: [
    {
      id: 'table',
      caption:
        '{team.sourcesCount|int} DATASETS · EACH WITH ITS PUBLISHER, LINK AND LICENCE',
      narration:
        'Before any analysis, every dataset is written down: {team.sourcesCount|int} of them, each with its publisher, its link and its licence.',
      minHoldMs: 900,
      actions: [
        { at: 0, type: 'audio.cue', cue: 'tick' },
        card(
          'sources',
          0,
          ['{team.sourcesCount|int} DATASETS · SOURCE TABLE'],
          { x: 0.04, y: 0.32 },
          {
            linesFrom: { fact: 'team.sources', field: 'dataset', limit: 8 },
            tag: { source: 'SARDORBEK', cls: 'OFFICIAL' },
          },
        ),
        {
          at: 400,
          type: 'camera.fly',
          to: 'nepal',
          rangeKm: 1250,
          pitch: -76,
          heading: 6,
          duration: 6000,
        },
      ],
    },
    {
      id: 'licences',
      kind: 'limit',
      caption:
        'SOME MAY BE SHARED FREELY · SOME ONLY NON-COMMERCIALLY · SOME NOT AT ALL',
      narration:
        'Some may be shared freely, some only for non-commercial use, and some not at all. Those are downloaded when the code runs, never stored here.',
      minHoldMs: 900,
      actions: [
        { at: 0, type: 'annotation.remove', id: 'sources' },
        {
          at: 200,
          type: 'chart.enter',
          chart: 'bars',
          id: 'licences',
          title: 'DATASETS BY WHAT THE LICENCE ALLOWS',
          rowsFrom: {
            fact: 'team.licences',
            label: 'key',
            value: 'value',
            labels: {
              OPEN: 'OPEN',
              SHARE_ALIKE: 'SHARE ALIKE',
              NON_COMMERCIAL: 'NON-COMMERCIAL',
              'downloaded on demand, not committed': 'NOT STORED · DOWNLOADED',
            },
          },
          colour: '#7fdcff',
          screen: { x: 0.04, y: 0.34 },
        },
        { at: 500, type: 'chart.update', id: 'licences', op: 'revealAll' },
      ],
    },
  ],
});

export const TEAM_DAMAGE_FILE = teamScene({
  id: 'team-damage-file',
  number: 102,
  act: 'I',
  title: 'Preparing the damage file',
  question:
    'Which damage records are fit for analysis, and what shaking does each one sit in?',
  runs: FULL,
  setup: overDamage,
  beats: [
    {
      id: 'funnel',
      caption:
        '{team.prepRead|int} SITES PUBLISHED · {team.prepRemoved|int} UNCERTAIN REMOVED · {team.prepKept|int} KEPT',
      narration:
        'UNOSAT published {team.prepRead|int} damage sites. The {team.prepRemoved|int} marked possible damage are too uncertain to analyse, so {team.prepKept|int} are kept.',
      minHoldMs: 900,
      actions: [
        { at: 0, type: 'layer.show', layer: 'damage', duration: 1400 },
        {
          at: 200,
          type: 'chart.enter',
          chart: 'bars',
          id: 'funnel',
          title:
            '{team.prepRead|int} PUBLISHED · {team.prepRemoved|int} REMOVED · {team.prepKept|int} KEPT',
          rowsFrom: { fact: 'team.prepFunnel', label: 'step', value: 'sites' },
          colour: '#ff8c42',
          screen: { x: 0.04, y: 0.34 },
        },
        { at: 400, type: 'chart.update', id: 'funnel', op: 'revealAll' },
      ],
    },
    {
      id: 'match',
      kind: 'meaning',
      caption:
        'EACH SITE TAKES THE SHAKING OF ITS NEAREST GRID POINT · AT MOST {team.prepMatchKm.max|dec1} KM AWAY',
      narration:
        'Each site then takes the shaking of its nearest ShakeMap grid point, found by great-circle distance. The farthest match is {team.prepMatchKm.max|dec1} kilometres.',
      minHoldMs: 900,
      actions: [
        {
          at: 0,
          type: 'layer.show',
          layer: 'bands',
          minMmi: 6.5,
          duration: 2400,
        },
        { at: 0, type: 'term.show', term: 'haversine' },
        card(
          'match-card',
          300,
          [
            'NEAREST GRID POINT · HAVERSINE DISTANCE',
            '{team.prepGridPoints|int} GRID POINTS · {team.prepCells|int} CELLS HOLD A SITE',
            'MEAN MATCH {team.prepMatchKm.mean|dec2} KM · FARTHEST {team.prepMatchKm.max|dec1} KM',
          ],
          { x: 0.58, y: 0.2 },
          { tag: { source: 'SHAKHRIYOR', cls: 'DERIVED' } },
        ),
      ],
    },
  ],
});

export const TEAM_AUDIT = teamScene({
  id: 'team-audit',
  number: 103,
  act: 'I',
  title: 'An independent audit',
  question: 'Does the prepared file still say what UNOSAT published?',
  runs: FULL,
  setup: overDamage,
  beats: [
    {
      id: 'checks',
      caption: '{team.auditChecks|int} CHECKS AGAINST THE ORIGINAL SHAPEFILE',
      narration:
        'A second teammate checked the prepared file against the original, without reusing any of its code: {team.auditChecks|int} checks.',
      minHoldMs: 900,
      actions: [
        { at: 0, type: 'layer.show', layer: 'damage', duration: 1200 },
        card(
          'audit-list',
          200,
          ['INDEPENDENT AUDIT · {team.auditChecks|int} CHECKS'],
          { x: 0.04, y: 0.32 },
          {
            linesFrom: { fact: 'team.auditList', field: 'check', limit: 7 },
            tag: { source: 'SARDORBEK', cls: 'STATISTIC' },
          },
        ),
      ],
    },
    {
      id: 'verdict',
      kind: 'meaning',
      caption:
        '{team.auditPass|int} PASS · {team.auditInfo|int} FOR INFORMATION · {team.auditFail|int} FAIL',
      narration:
        '{team.auditPass|int} pass, {team.auditInfo|int} are recorded for information, and {team.auditFail|int} fail. The file every later layer uses has been tested, not assumed.',
      minHoldMs: 1000,
      actions: [
        { at: 0, type: 'annotation.remove', id: 'audit-list' },
        {
          at: 100,
          type: 'chart.enter',
          chart: 'bars',
          id: 'audit-status',
          title:
            'AUDIT RESULT · {team.auditPass|int} PASS · {team.auditInfo|int} INFO · {team.auditFail|int} FAIL',
          rowsFrom: { fact: 'team.auditStatus', label: 'key', value: 'value' },
          colour: '#3cf2a0',
          screen: { x: 0.04, y: 0.34 },
        },
        { at: 300, type: 'chart.update', id: 'audit-status', op: 'revealAll' },
      ],
    },
  ],
});

/* ------------------------------------------------------------------ layer 2 */

export const TEAM_EXPOSURE_TWO_WAYS = teamScene({
  id: 'team-exposure-two-ways',
  number: 104,
  act: 'II',
  title: 'Two ways to count exposure',
  question: 'Why do the team and the app give different exposure figures?',
  runs: FULL,
  setup: [
    ...dim,
    {
      type: 'camera.fly',
      to: 'shakeCentre',
      rangeKm: 520,
      pitch: -66,
      heading: 0,
    },
  ],
  beats: [
    {
      id: 'two',
      caption:
        'MMI VII OR MORE · TEAM {team.exposureTeam|mega2} · APP {team.exposureApp|mega2}',
      narration:
        'Two correct calculations, two answers. At intensity seven or more, the team counts {team.exposureTeam|millionWords}, the app {team.exposureApp|millionWords}.',
      minHoldMs: 900,
      actions: [
        {
          at: 0,
          type: 'layer.show',
          layer: 'bands',
          minMmi: 7,
          duration: 2400,
        },
        {
          at: 200,
          type: 'chart.enter',
          chart: 'bars',
          id: 'methods',
          title:
            'MMI VII+ · TEAM {team.exposureTeam|mega2} · APP {team.exposureApp|mega2}',
          rowsFrom: {
            fact: 'team.exposureRows',
            label: 'label',
            value: 'mmi7plus',
            format: 'mega2',
          },
          colour: '#ff8c42',
          screen: { x: 0.04, y: 0.34 },
        },
        { at: 400, type: 'chart.update', id: 'methods', op: 'revealAll' },
      ],
    },
    {
      id: 'why',
      kind: 'meaning',
      caption:
        'THE SHAKEMAP VERSION MOVES IT MOST · {team.exposureVersion|mega2}',
      narration:
        'Changing one choice at a time shows why. The newer ShakeMap adds {team.exposureVersion|millionWords}; the pixel size barely matters.',
      minHoldMs: 1000,
      actions: [
        { at: 0, type: 'chart.update', id: 'methods', op: 'focus', index: 2 },
        card(
          'why-card',
          200,
          [
            'A · TEAM · 2017 GRID · 100 M PIXELS',
            'E · APP · 2020 CONTOURS · 1 KM CELLS',
            'SHAKEMAP VERSION · {team.exposureVersion|mega2}',
            'CONTOUR LINE VS GRID POINT · {team.exposureContour|mega2}',
          ],
          { x: 0.58, y: 0.2 },
          { tag: { source: 'SARDORBEK × APP', cls: 'DERIVED' } },
        ),
      ],
    },
  ],
});

/* ------------------------------------------------------------------ layer 4 */

export const TEAM_DAMAGE_MIX = teamScene({
  id: 'team-damage-mix',
  number: 105,
  act: 'III',
  title: 'Damage mix by shaking band',
  question: 'In half-step shaking bands, does the destroyed share rise?',
  runs: FULL,
  setup: overDamage,
  beats: [
    {
      id: 'bands',
      caption:
        'DESTROYED SHARE BY HALF-STEP BAND · {team.h1Buildings|int} BUILDINGS',
      narration:
        'Aziz splits the {team.h1Buildings|int} buildings into half-step shaking bands and reads the destroyed share in each.',
      minHoldMs: 900,
      actions: [
        { at: 0, type: 'layer.show', layer: 'damage', duration: 1200 },
        {
          at: 200,
          type: 'chart.enter',
          chart: 'bars',
          id: 'h1-bands',
          title: 'DESTROYED, % OF THE BAND · {team.h1Buildings|int} BUILDINGS',
          rowsFrom: {
            fact: 'team.h1Bands',
            label: 'band',
            value: 'destroyed',
            format: 'pct1',
          },
          colour: '#ff5a5a',
          screen: { x: 0.04, y: 0.34 },
        },
        { at: 400, type: 'chart.update', id: 'h1-bands', op: 'revealAll' },
      ],
    },
    {
      id: 'test',
      kind: 'limit',
      caption:
        'CHI-SQUARE {team.h1Chi.statistic|dec1} · CRAMÉR’S V {team.h1Chi.cramersV|dec3} · BUT BUILDINGS SHARE CELLS',
      narration:
        'The chi-square test says the mix differs, with a small effect: Cramér’s V of {team.h1Chi.cramersV|dec2}. But buildings in one cell share the same shaking, so they are not independent, and the p-value cannot be trusted.',
      minHoldMs: 1000,
      actions: [
        { at: 0, type: 'term.show', term: 'chiSquare' },
        card(
          'h1-chi',
          200,
          [
            'CHI-SQUARE {team.h1Chi.statistic|dec1} · P {team.h1Chi.p|sci}',
            'CRAMÉR’S V {team.h1Chi.cramersV|dec3} · A SMALL EFFECT',
            'NOT TRUSTED · ONE CELL, ONE SHAKING VALUE',
          ],
          { x: 0.58, y: 0.2 },
          { tag: { source: 'AZIZ', cls: 'STATISTIC' } },
        ),
      ],
    },
  ],
});

export const TEAM_CELL_LEVEL = teamScene({
  id: 'team-cell-level',
  number: 106,
  act: 'III',
  title: 'Counting each cell once',
  question:
    'With each ShakeMap cell counted once, does shaking still go with destruction?',
  runs: FULL,
  setup: overDamage,
  beats: [
    {
      id: 'thirds',
      caption:
        'MEDIAN DESTROYED SHARE · WEAKEST · MIDDLE · STRONGEST THIRD OF {team.h1Cells|int} CELLS',
      narration:
        'So each of the {team.h1Cells|int} cells is counted once. Sorted into thirds by shaking, the median destroyed share climbs from the weakest third to the strongest.',
      minHoldMs: 900,
      actions: [
        { at: 0, type: 'layer.show', layer: 'damage-grid', duration: 1600 },
        {
          at: 200,
          type: 'chart.enter',
          chart: 'bars',
          id: 'thirds',
          title: 'MEDIAN DESTROYED % PER CELL · {team.h1Cells|int} CELLS',
          rowsFrom: {
            fact: 'team.h1Thirds',
            label: 'group',
            value: 'medianDestroyed',
            format: 'pct1',
          },
          colour: '#ff5a5a',
          screen: { x: 0.04, y: 0.34 },
        },
        { at: 400, type: 'chart.update', id: 'thirds', op: 'revealAll' },
      ],
    },
    {
      id: 'rho',
      kind: 'meaning',
      caption:
        'SPEARMAN ρ {team.h1Cell.0.rho|dec3} · ALL CELLS · {team.h1Cell.3.rho|dec3} · CELLS OF TEN OR MORE',
      narration:
        'Spearman’s rank correlation agrees: {team.h1Cell.0.rho|dec2} over all cells, {team.h1Cell.3.rho|dec2} over cells with ten buildings or more. A real link, and a moderate one: the hypothesis is {team.h1Verdict}.',
      minHoldMs: 1100,
      actions: [
        { at: 0, type: 'term.show', term: 'Spearman' },
        card(
          'rho-card',
          200,
          [
            'SPEARMAN ρ · SHAKING VS DESTROYED SHARE',
            'ALL {team.h1Cell.0.n_cells|int} CELLS · ρ {team.h1Cell.0.rho|dec3} · P {team.h1Cell.0.p|dec3}',
            '{team.h1Cell.3.n_cells|int} CELLS OF TEN+ · ρ {team.h1Cell.3.rho|dec3} · P {team.h1Cell.3.p|dec3}',
            'H1 · {team.h1Verdict|upper}',
          ],
          { x: 0.58, y: 0.2 },
          { tag: { source: 'AZIZ', cls: 'STATISTIC' } },
        ),
      ],
    },
    {
      id: 'mixed',
      kind: 'limit',
      caption:
        '{team.h1Mixed.mixedCells|int} OF {team.h1Mixed.cells|int} CELLS HOLD MORE THAN ONE DAMAGE CLASS',
      narration:
        'And a warning for what comes next: {team.h1Mixed.mixedCells|int} of the {team.h1Mixed.cells|int} cells hold more than one damage class under identical shaking.',
      minHoldMs: 1000,
      actions: [
        { at: 0, type: 'chart.update', id: 'thirds', op: 'focus', index: 2 },
        card(
          'mixed-card',
          200,
          [
            'SAME SHAKING · DIFFERENT DAMAGE',
            '{team.h1Mixed.mixedCells|int} OF {team.h1Mixed.cells|int} CELLS ARE MIXED',
          ],
          { x: 0.58, y: 0.56 },
          { tag: { source: 'AZIZ', cls: 'STATISTIC' } },
        ),
      ],
    },
  ],
});

/* ------------------------------------------------------------------ layer 5 */

export const TEAM_ML_QUESTION = teamScene({
  id: 'team-ml-question',
  number: 107,
  act: 'III',
  title: 'The question and the split',
  question: 'Can a model predict the damage class from shaking alone?',
  runs: FULL,
  setup: overDamage,
  beats: [
    {
      id: 'inputs',
      caption: 'THREE INPUTS · INTENSITY · PEAK ACCELERATION · PEAK VELOCITY',
      narration:
        'Azizbek gives a decision tree only three numbers per site, the intensity, the peak ground acceleration and the peak velocity, and asks it for the damage class.',
      minHoldMs: 900,
      actions: [
        { at: 0, type: 'layer.show', layer: 'damage', duration: 1200 },
        { at: 0, type: 'term.show', term: 'decisionTree' },
        card(
          'ml-inputs',
          300,
          [
            'INPUTS · MMI · PGA · PGV',
            'OUTPUT · MODERATE · SEVERE · DESTROYED',
            'MODEL · DECISION TREE · DEPTH SEVEN',
          ],
          { x: 0.58, y: 0.2 },
          { tag: { source: 'AZIZBEK', cls: 'MODEL_FIT' } },
        ),
      ],
    },
    {
      id: 'split',
      kind: 'meaning',
      caption:
        'TEST SET · {team.mlSplit.testCells|int} WHOLE CELLS · {team.mlSplit.testBuildings|int} BUILDINGS NEVER SEEN',
      narration:
        'The test is whole cells the model never saw: {team.mlSplit.testCells|int} cells, {team.mlSplit.testBuildings|int} buildings. Split by building instead, it could score well just by remembering its neighbours.',
      minHoldMs: 1000,
      actions: [
        {
          at: 0,
          type: 'layer.show',
          layer: 'fact-marks',
          id: 'ml-test-cells',
          fact: 'team.mlCells',
          where: { split: 'test' },
          shape: 'diamond',
          colour: '#7fdcff',
          size: 7,
          halo: true,
        },
        card(
          'ml-split',
          200,
          [
            'DEVELOPMENT · {team.mlSplit.developmentCells|int} CELLS · {team.mlSplit.developmentBuildings|int} BUILDINGS',
            'TEST · {team.mlSplit.testCells|int} CELLS · {team.mlSplit.testBuildings|int} BUILDINGS',
            'GROUPED BY CELL · NO CELL ON BOTH SIDES',
          ],
          { x: 0.04, y: 0.32 },
          { tag: { source: 'AZIZBEK', cls: 'MODEL_FIT' } },
        ),
      ],
    },
  ],
});

export const TEAM_ML_RESULTS = teamScene({
  id: 'team-ml-results',
  number: 108,
  act: 'III',
  title: 'What the model achieved',
  question:
    'Did the tree beat a baseline that always guesses the commonest class?',
  runs: FULL,
  setup: [
    ...dim,
    {
      type: 'camera.fly',
      to: 'damageCentre',
      rangeKm: 320,
      pitch: -70,
      heading: 0,
    },
  ],
  beats: [
    {
      id: 'score',
      caption:
        'MACRO F-SCORE · BASELINE {team.mlTest.baselineMacroF1|dec3} · TREE {team.mlTest.treeMacroF1|dec3}',
      narration:
        'On the unseen cells the tree reaches a macro F one of {team.mlTest.treeMacroF1|dec2}, against {team.mlTest.baselineMacroF1|dec2} for a baseline that always answers destroyed.',
      minHoldMs: 900,
      actions: [
        { at: 0, type: 'term.show', term: 'macroF1' },
        {
          at: 200,
          type: 'chart.enter',
          chart: 'bars',
          id: 'ml-compare',
          title:
            'MACRO-F1 · TREE {team.mlTest.treeMacroF1|dec3} · BASELINE {team.mlTest.baselineMacroF1|dec3}',
          rowsFrom: {
            fact: 'team.mlComparison',
            label: 'model',
            value: 'macroF1',
            format: 'dec3',
          },
          colour: '#7fdcff',
          screen: { x: 0.04, y: 0.34 },
        },
        { at: 400, type: 'chart.update', id: 'ml-compare', op: 'revealAll' },
      ],
    },
    {
      id: 'recall',
      kind: 'meaning',
      caption:
        'RECALL · DESTROYED {team.mlRecall.Destroyed|pct1} · THE OTHER TWO CLASSES FAR LOWER',
      narration:
        'It finds the destroyed buildings well, but rarely tells severe from moderate.',
      minHoldMs: 1000,
      actions: [
        { at: 0, type: 'chart.exit', id: 'ml-compare' },
        {
          at: 100,
          type: 'chart.enter',
          chart: 'bars',
          id: 'ml-recall',
          title: 'RECALL BY CLASS · TEST CELLS',
          rowsFrom: {
            fact: 'team.mlRecall',
            label: 'key',
            value: 'value',
            format: 'pct1',
          },
          colour: '#ff8c42',
          screen: { x: 0.04, y: 0.34 },
        },
        { at: 300, type: 'chart.update', id: 'ml-recall', op: 'revealAll' },
      ],
    },
  ],
});

export const TEAM_ML_WHY = teamScene({
  id: 'team-ml-why',
  number: 109,
  act: 'III',
  title: 'Why shaking alone is not enough',
  question: 'What stops any model of shaking alone from doing better?',
  runs: FULL,
  setup: overDamage,
  beats: [
    {
      id: 'identical',
      caption:
        '{team.mlIdentical.mixedCombinations|int} OF {team.mlIdentical.combinations|int} SHAKING VALUES CARRY MORE THAN ONE DAMAGE CLASS',
      narration:
        'Many buildings share exactly the same three shaking values but carry different damage. {team.mlIdentical.mixedCombinations|int} of {team.mlIdentical.combinations|int} combinations are mixed.',
      minHoldMs: 900,
      actions: [
        { at: 0, type: 'layer.show', layer: 'damage', duration: 1200 },
        card(
          'ml-identical',
          200,
          [
            'SAME INPUTS · DIFFERENT ANSWERS',
            '{team.mlIdentical.mixedCombinations|int} OF {team.mlIdentical.combinations|int} INPUT COMBINATIONS MIXED',
            '{team.mlIdentical.buildingsInMixed|int} BUILDINGS INSIDE THEM',
            'BEST POSSIBLE ACCURACY ON THEM · {team.mlIdentical.inSampleCeiling|dec3}',
          ],
          { x: 0.58, y: 0.2 },
          { tag: { source: 'AZIZBEK', cls: 'MODEL_FIT' } },
        ),
      ],
    },
    {
      id: 'importance',
      kind: 'limit',
      caption:
        'WHAT DECIDES DAMAGE IS NOT IN THE DATA · BUILDING TYPE · AGE · GROUND',
      narration:
        'No model can split identical inputs. What decides the rest, how a house was built, how old it is, what ground it stands on, is not in the data.',
      minHoldMs: 1100,
      actions: [
        {
          at: 0,
          type: 'chart.enter',
          chart: 'bars',
          id: 'ml-importance',
          title: 'WHICH INPUT THE TREE USED MOST',
          rowsFrom: {
            fact: 'team.mlImportance',
            label: 'key',
            value: 'value',
            format: 'dec3',
          },
          colour: '#7fdcff',
          screen: { x: 0.04, y: 0.34 },
        },
        { at: 200, type: 'chart.update', id: 'ml-importance', op: 'revealAll' },
      ],
    },
  ],
});

/* ------------------------------------------------------------------ layer 7 */

export const TEAM_CRITICAL_JUNCTIONS = teamScene({
  id: 'team-critical-junctions',
  number: 110,
  act: 'IV',
  title: 'Critical junctions and spare routes',
  question:
    'Which junctions does the supply network depend on, and were there spare routes?',
  runs: FULL,
  setup: [
    { type: 'veil', opacity: 0.25 },
    { type: 'layer.show', layer: 'outline' },
    { type: 'layer.show', layer: 'mask', alpha: 0.6 },
    {
      type: 'camera.fly',
      to: 'kathmandu',
      rangeKm: 90,
      pitch: -70,
      heading: 0,
    },
  ],
  beats: [
    {
      id: 'junctions',
      caption:
        'MOST CENTRAL JUNCTIONS · SHARE OF ALL SHORTEST PATHS THROUGH EACH',
      narration:
        'Betweenness centrality asks how often each junction lies on the shortest path between two others. The busiest all sit in the Kathmandu valley.',
      minHoldMs: 900,
      actions: [
        {
          at: 0,
          type: 'layer.show',
          layer: 'roads',
          majorOnly: true,
          centre: 'kathmandu',
          duration: 2400,
        },
        { at: 0, type: 'term.show', term: 'betweenness' },
        {
          at: 300,
          type: 'layer.show',
          layer: 'fact-marks',
          id: 'junction-marks',
          fact: 'team.junctions',
          shape: 'diamond',
          colour: '#ff8c42',
          size: 8,
          halo: true,
        },
        {
          at: 400,
          type: 'chart.enter',
          chart: 'bars',
          id: 'junction-bars',
          title: 'SHORTEST PATHS THROUGH THE JUNCTION · %',
          rowsFrom: {
            fact: 'team.junctions',
            label: 'label',
            value: 'sharePercent',
            format: 'pct1',
          },
          colour: '#ff8c42',
          screen: { x: 0.04, y: 0.34 },
        },
        { at: 600, type: 'chart.update', id: 'junction-bars', op: 'revealAll' },
      ],
    },
    {
      id: 'spare',
      kind: 'limit',
      caption:
        'UP TO {team.alternatives.k|int} ROUTES PER DISTRICT · EVERY ROUTABLE PAIR HIT THE CAP',
      narration:
        'Spare routes, counted with Yen’s algorithm up to {team.alternatives.k|int}: every reachable district had the maximum before and after. The counter hit its own cap, so it shows that spare routes existed, not how many.',
      minHoldMs: 1100,
      actions: [
        { at: 0, type: 'layer.show', layer: 'district-routes', duration: 2200 },
        {
          at: 0,
          type: 'camera.fly',
          to: 'kathmandu',
          rangeKm: 260,
          pitch: -66,
          heading: 6,
          duration: 5000,
        },
        card(
          'spare-card',
          300,
          [
            'YEN’S K-SHORTEST PATHS · K = {team.alternatives.k|int}',
            '{team.alternatives.routablePairs|int} ROUTABLE DISTRICTS · {team.alternatives.pairsThatLostAnAlternative|int} LOST A ROUTE',
            'EVERY ONE AT THE CAP · A FLOOR, NOT A COUNT',
          ],
          { x: 0.58, y: 0.2 },
          { tag: { source: 'OSM 2015 · PYTHON', cls: 'DERIVED' } },
        ),
      ],
    },
  ],
});

export const TEAM_SCENES = Object.freeze([
  TEAM_SOURCES,
  TEAM_DAMAGE_FILE,
  TEAM_AUDIT,
  TEAM_EXPOSURE_TWO_WAYS,
  TEAM_DAMAGE_MIX,
  TEAM_CELL_LEVEL,
  TEAM_ML_QUESTION,
  TEAM_ML_RESULTS,
  TEAM_ML_WHY,
  TEAM_CRITICAL_JUNCTIONS,
]);
