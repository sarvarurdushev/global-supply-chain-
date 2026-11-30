import test from 'node:test';
import assert from 'node:assert/strict';
import { existsSync, readFileSync } from 'node:fs';
import { LAYERS, SCENE_CODE, layerFiles, layerOf, planLayer, scenesOfLayer } from './layers.js';
import { LAYER_SCENES } from './scenes/index.js';

const repo = new URL('../../../', import.meta.url);
const source = (file) => readFileSync(new URL(file, repo), 'utf8');

test('there are ten layers, numbered 0 to 9 in order', () => {
  assert.deepEqual(
    LAYERS.map((layer) => layer.number),
    [0, 1, 2, 3, 4, 5, 6, 7, 8, 9],
  );
  for (const layer of LAYERS) {
    assert.ok(layer.name && layer.question, `${layer.id} names its question`);
    assert.ok(layer.meaning.length >= 1, `${layer.id} explains what it means`);
    assert.ok(layer.how.length >= 2, `${layer.id} explains how it works`);
    assert.ok(layer.code.length >= 1, `${layer.id} points at its code`);
    assert.ok(layer.scenes.length >= 1, `${layer.id} has something to show`);
  }
});

test('every scene belongs to exactly one layer, and every layer scene exists', () => {
  const ids = LAYER_SCENES.map((scene) => scene.id);
  const placed = LAYERS.flatMap((layer) => layer.scenes);
  assert.equal(new Set(placed).size, placed.length, 'no scene is in two layers');
  assert.deepEqual([...placed].sort(), [...ids].sort(), 'the layers hold every scene, and only real ones');
  for (const id of ids) assert.ok(layerOf(id), `${id} has a layer`);
});

test('every scene names the Python function behind it, and that function exists', () => {
  for (const scene of LAYER_SCENES) {
    const code = SCENE_CODE[scene.id];
    assert.ok(code, `${scene.id} maps to code`);
    assert.ok(existsSync(new URL(code.file, repo)), `${code.file} exists`);
    const pattern = new RegExp(`^\\s*(def|class) ${code.function}\\b`, 'm');
    assert.match(source(code.file), pattern, `${code.file} defines ${code.function}`);
  }
});

test('every file and figure a layer card lists is in the repository', () => {
  for (const layer of LAYERS) {
    for (const entry of layerFiles(layer))
      assert.ok(existsSync(new URL(entry.file, repo)), `${layer.id}: ${entry.file}`);
    for (const figure of layer.figures)
      assert.ok(
        existsSync(new URL(`professor_code/figures/${figure}`, repo)),
        `${layer.id}: figure ${figure}`,
      );
  }
});

test('a layer plays its own scenes, in the layer’s order, at full depth', () => {
  for (const layer of LAYERS) {
    const plan = planLayer(LAYER_SCENES, layer.id);
    const order = [...new Set(plan.map((entry) => entry.scene.id))];
    assert.deepEqual(order, layer.scenes, `${layer.id} plays in its order`);
    assert.ok(plan.length >= layer.scenes.length, `${layer.id} has a beat per scene at least`);
  }
  const all = planLayer(LAYER_SCENES);
  assert.deepEqual(
    [...new Set(all.map((entry) => entry.scene.id))],
    LAYERS.flatMap((layer) => layer.scenes),
    'play all = every layer in turn',
  );
  assert.deepEqual(scenesOfLayer(LAYER_SCENES, 'no-such-layer'), []);
});
