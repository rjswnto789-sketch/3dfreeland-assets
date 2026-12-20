// Node tests for scene_generator/scene_generator.mjs  (+ parity dump for the Python test)
// Run:  node scene_generator/tests/test_scene_generator.mjs            (tests)
//       node scene_generator/tests/test_scene_generator.mjs --dump    (JSON digest for Python parity test)
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import assert from 'node:assert';
import * as SG from '../scene_generator.mjs';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(HERE, '..', '..');
const catalog = JSON.parse(fs.readFileSync(path.join(ROOT, 'api', 'v1', 'assets.json'), 'utf8'));
const packRaw = JSON.parse(fs.readFileSync(path.join(ROOT, 'scene_generator', 'pack', 'pack.json'), 'utf8'));
const packIndex = {};
for (const a of packRaw.assets) packIndex[a.id] = a;

const PROMPTS = [
  ['중세 마을, 우물과 대장간, 밤, 나무 4그루', 42],
  ['미래 도시 사이버펑크, 가로등과 충전소, 노을', 7],
  ['좀비 생존게임 맵, 폐허가 된 창고와 망루', 1234],
  ['우주정거장, 동력 코어와 에어록', 99],
  ['숲과 강이 있는 자연환경, 나무 6그루, 나무다리', 2026],
  ['실사형 아파트 내부 거실과 침실, 소파와 침대, 식탁', 5],
  ['해변에 있는 상자와 벤치', 77],
];

function digest(res) {
  const m = res.manifest;
  return {
    preset: m.preset.id, seed: m.seed,
    keywords: m.parsed.keywords.map(k => [k.id, k.count]),
    modifiers: m.parsed.modifiers,
    assets: m.assets.map(a => [a.id, a.role, a.position[0], a.position[2], a.rotation_y_deg]),
    procedural: m.procedural.map(p => [p.name, p.shape, p.pos[0], p.pos[1], p.pos[2], p.rot_y]),
    env: m.environment,
  };
}

if (process.argv.includes('--dump')) {
  const out = PROMPTS.map(([p, seed]) => digest(SG.generateScenePlan(p, catalog, { seed, max_assets: 16, only_pack: true, pack_index: packIndex })));
  process.stdout.write(JSON.stringify(out));
  process.exit(0);
}

let passed = 0;
function test(name, fn) { fn(); passed++; console.log('ok -', name); }

test('presets: 6 presets + freeform with labels and picks', () => {
  for (const id of SG.PRESET_ORDER) {
    assert.ok(SG.PRESETS[id], id);
    assert.ok(SG.PRESETS[id].label_ko && SG.PRESETS[id].label_en);
    assert.ok(Array.isArray(SG.PRESETS[id].picks));
  }
  assert.ok(SG.PRESETS.freeform);
});

test('parsePrompt detects all 6 presets + keywords/modifiers', () => {
  const cases = [
    ['중세 마을, 우물과 대장간, 밤, 나무 4그루', 'medieval-village', ['well', 'tree']],
    ['미래 도시 사이버펑크, 가로등과 충전소, 노을', 'future-city', ['streetlight']],
    ['좀비 생존게임 맵, 폐허가 된 창고와 망루', 'zombie-survival-map', ['warehouse', 'tower']],
    ['우주정거장, 동력 코어와 에어록', 'space-station', ['power', 'airlock']],
    ['숲과 강이 있는 자연환경, 나무 6그루, 나무다리', 'forest-river', ['tree', 'bridge']],
    ['실사형 아파트 내부 거실과 침실, 소파와 침대, 식탁', 'apartment-interior', ['sofa', 'bed', 'table']],
  ];
  for (const [p, preset, kws] of cases) {
    const plan = SG.parsePrompt(p, { seed: 1 });
    assert.strictEqual(plan.preset, preset, p);
    for (const k of kws) assert.ok(plan.keywords.some(x => x.id === k), p + ' missing kw ' + k);
  }
  assert.strictEqual(SG.parsePrompt('중세 마을, 밤', {}).modifiers.time, 'night');
  assert.strictEqual(SG.parsePrompt('미래 도시, 노을', {}).modifiers.time, 'dusk');
  const kwTree = SG.parsePrompt('숲과 강, 나무 6그루', {}).keywords.find(k => k.id === 'tree');
  assert.strictEqual(kwTree.count, 6);
});

test('generateScenePlan: all presets produce assets, procedural geometry and provenance', () => {
  for (const [p, seed] of PROMPTS) {
    const { manifest: m } = SG.generateScenePlan(p, catalog, { seed, max_assets: 16, only_pack: true, pack_index: packIndex });
    assert.ok(m.assets.length >= 8, p + ' assets ' + m.assets.length);
    assert.ok(m.assets.length <= 16, p + ' assets ' + m.assets.length);
    assert.ok(m.procedural.length >= 10, p + ' proc');
    assert.strictEqual(new Set(m.assets.map(a => a.id)).size, m.assets.length, 'no duplicate assets');
    for (const a of m.assets) {
      assert.strictEqual(a.position[1], 0, 'floor y=0');
      assert.ok(a.pack && a.pack.file, 'pack present: ' + a.id);
      assert.ok(a.rotation_y_deg !== undefined);
    }
    assert.strictEqual(m.coordinate_system.floor_plane.startsWith('y=0'), true);
    assert.ok(m.stats.asset_count === m.assets.length);
    assert.ok(m.stats.triangles_estimate > 0);
  }
});

test('layouts are collision-free (AABB with zero margin) and inside bounds', () => {
  for (const [p, seed] of PROMPTS.slice(0, 6)) {
    const { manifest: m, plan } = SG.generateScenePlan(p, catalog, { seed, max_assets: 16, only_pack: true, pack_index: packIndex });
    const preset = SG.PRESETS[m.preset.id];
    const boxes = m.assets.map(a => {
      const rad = a.rotation_y_deg * Math.PI / 180;
      const c = Math.abs(Math.cos(rad)), s = Math.abs(Math.sin(rad));
      const hw = (c * a.footprint_m[0] + s * a.footprint_m[1]) / 2;
      const hd = (s * a.footprint_m[0] + c * a.footprint_m[1]) / 2;
      return { x: a.position[0], z: a.position[2], hw, hd, id: a.id };
    });
    for (let i = 0; i < boxes.length; i++) {
      for (let j = i + 1; j < boxes.length; j++) {
        const A = boxes[i], B = boxes[j];
        const overlap = Math.abs(A.x - B.x) < (A.hw + B.hw) - 1e-6 && Math.abs(A.z - B.z) < (A.hd + B.hd) - 1e-6;
        assert.ok(!overlap, `collision ${m.preset.id}: ${A.id} x ${B.id}`);
      }
      const b = preset.bounds;
      if (b.shape === 'rect') {
        assert.ok(Math.abs(boxes[i].x) + boxes[i].hw <= b.hx + 0.05, 'in-bounds x ' + boxes[i].id);
        assert.ok(Math.abs(boxes[i].z) + boxes[i].hd <= b.hz + 0.05, 'in-bounds z ' + boxes[i].id);
      } else {
        assert.ok(Math.hypot(boxes[i].x, boxes[i].z) + Math.max(boxes[i].hw, boxes[i].hd) <= b.r + 0.05, 'in-circle ' + boxes[i].id);
      }
    }
  }
});

test('deterministic: same prompt + seed -> identical plan; seed changes layout', () => {
  const a = JSON.stringify(digest(SG.generateScenePlan(PROMPTS[0][0], catalog, { seed: 42, only_pack: true, pack_index: packIndex })));
  const b = JSON.stringify(digest(SG.generateScenePlan(PROMPTS[0][0], catalog, { seed: 42, only_pack: true, pack_index: packIndex })));
  assert.strictEqual(a, b);
  const c = JSON.stringify(digest(SG.generateScenePlan(PROMPTS[0][0], catalog, { seed: 43, only_pack: true, pack_index: packIndex })));
  assert.notStrictEqual(a, c);
});

test('free keyword combination (no preset trigger) -> freeform with keyword picks', () => {
  const { manifest: m } = SG.generateScenePlan('해변에 있는 상자와 벤치', catalog, { seed: 77, only_pack: true, pack_index: packIndex });
  assert.strictEqual(m.preset.id, 'freeform');
  assert.ok(m.parsed.modifiers.biome === 'sand');
  assert.ok(m.assets.some(a => a.role.startsWith('kw-')));
});

console.log(`\n${passed} tests passed (scene_generator.mjs)`);
