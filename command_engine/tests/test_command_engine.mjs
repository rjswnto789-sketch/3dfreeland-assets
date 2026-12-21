// Command Engine (JS) unit tests — node --test command_engine/tests/test_command_engine.mjs
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { CommandEngine, OPS, COMMAND_SCHEMA, FREELAND_SCHEMA, SUBMISSION_SCHEMA, searchCatalog, eulerDegToQuat, primitiveMesh } from '../command_engine.mjs';
import * as geo from '../../sdk/js/geometry.mjs';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const REPO = path.resolve(HERE, '..', '..');
const CATALOG = JSON.parse(fs.readFileSync(path.join(REPO, 'api', 'v1', 'assets.json'), 'utf8'));
const PACK_DIR = path.join(REPO, 'scene_generator', 'pack');
const PACK_INDEX = {};
for (const a of JSON.parse(fs.readFileSync(path.join(PACK_DIR, 'pack.json'), 'utf8')).assets) PACK_INDEX[a.id] = a;
const TMP = fs.mkdtempSync(path.join(os.tmpdir(), 'df_cmd_js_'));

// offline fetch: serve pack GLBs from the local pack directory (no network in tests)
const fetchBytes = async (url) => {
  const name = decodeURIComponent(String(url).split('/').pop().split('?')[0]);
  const p = path.join(PACK_DIR, name);
  if (fs.existsSync(p)) return new Uint8Array(fs.readFileSync(p));
  return null;
};
const io = { async writeFile(p, bytes) { fs.mkdirSync(path.dirname(p), { recursive: true }); fs.writeFileSync(p, bytes); } };
const newEngine = () => new CommandEngine({ catalog: CATALOG, packIndex: PACK_INDEX, fetchBytes, io });

test('search: korean query, filters and limit', () => {
  const r = searchCatalog(CATALOG, { query: '우물', limit: 3 });
  assert.ok(r.results.length >= 1);
  assert.equal(r.results[0].id, 'fieldstone-well-pulley-roof');
  assert.ok(r.results[0].score > 0);
  const r2 = searchCatalog(CATALOG, { query: 'sofa', category: 'furniture', limit: 5 });
  assert.ok(r2.results.length >= 1);
  assert.ok(r2.results.every((x) => x.category === 'furniture'));
  const r3 = searchCatalog(CATALOG, { query: '', max_triangles: 2000, limit: 50 });
  assert.ok(r3.results.every((x) => x.triangles <= 2000));
  const r4 = searchCatalog(CATALOG, { query: 'zzzzqqq' });
  assert.equal(r4.count, 0);
});

test('create/modify primitives -> export GLB/OBJ/STL real geometry', async () => {
  const eng = newEngine();
  const res = await eng.run([
    { op: 'create', shape: 'box', size: [2, 1, 2], color: '#ff8800', position: [0, 0, 0], name: 'crate' },
    { op: 'create', shape: 'sphere', radius: 0.5, color: '#00aaff', position: [3, 0, 0], name: 'ball' },
    { op: 'create', shape: 'cylinder', radius: 0.4, height: 1.2, color: '#888888', position: [-3, 0, 0], name: 'post' },
    { op: 'create', shape: 'cone', radius: 0.5, height: 1.0, color: '#66aa44', position: [-3, 1.2, 0], name: 'tree' },
    { op: 'create', shape: 'torus', radius: 0.8, tube_radius: 0.15, color: '#aaaaaa', position: [0, 0, 3], name: 'ring' },
    { op: 'create', shape: 'plane', size: [20, 0, 20], color: '#557755', position: [0, 0, 0], name: 'ground' },
    { op: 'modify', target: 'crate', position: [1, 0.5, 1], rotation_y: 45, scale: 1.5 },
    { op: 'modify', target: 'ball', material: { color: '#ff0000', metalness: 0.8, roughness: 0.2, opacity: 0.5 } },
    { op: 'export', format: 'glb', path: path.join(TMP, 'prims.glb') },
    { op: 'export', format: 'obj', path: path.join(TMP, 'prims.obj') },
    { op: 'export', format: 'stl', path: path.join(TMP, 'prims.stl') },
    { op: 'save', name: 'prim-test', path: path.join(TMP, 'prim-test.freeland') },
  ], { return_entities: true });
  assert.equal(res.ok, true, JSON.stringify(res.results.filter((r) => !r.ok)));
  assert.equal(res.executed, 12);
  const crate = res.state.entities.find((e) => e.name === 'crate');
  assert.deepEqual(crate.position, [1, 0.5, 1]);
  assert.deepEqual(crate.rotation_deg, [0, 45, 0]);
  assert.deepEqual(crate.scale, [1.5, 1.5, 1.5]);
  const ball = res.state.entities.find((e) => e.name === 'ball');
  assert.equal(ball.material.color, '#ff0000');
  assert.equal(ball.material.metalness, 0.8);
  assert.equal(ball.material.opacity, 0.5);
  // GLB is real
  const glb = new Uint8Array(fs.readFileSync(path.join(TMP, 'prims.glb')));
  assert.equal(Buffer.from(glb.subarray(0, 4)).toString('ascii'), 'glTF');
  const { gltf, bin } = geo.parseGlb(glb);
  const parts = geo.gltfToParts(gltf, bin);
  const a = geo.analyzeParts(parts);
  assert.ok(a.triangles > 100, 'triangles ' + a.triangles);
  const mats = gltf.materials.map((m) => m.name);
  assert.ok(mats.some((n) => n.includes('FF0000')), 'ball material color');
  const redMat = gltf.materials.find((m) => m.name.includes('FF0000'));
  assert.equal(redMat.pbrMetallicRoughness.metallicFactor, 0.8);
  assert.equal(redMat.alphaMode, 'BLEND');
  // crate node scaled 1.5 & rotated about Y
  const crateNode = gltf.nodes.find((n) => n.name === 'crate');
  assert.deepEqual(crateNode.scale, [1.5, 1.5, 1.5]);
  assert.ok(Math.abs(crateNode.rotation[1] - Math.sin(Math.PI / 8)) < 1e-3, 'y quaternion for 45deg yaw');
  assert.ok(Math.abs(crateNode.rotation[3] - Math.cos(Math.PI / 8)) < 1e-3);
  // OBJ/STL
  const obj = fs.readFileSync(path.join(TMP, 'prims.obj'), 'utf8');
  assert.ok(obj.includes('v ') && obj.includes('f ') && obj.includes('mtllib'));
  assert.ok(fs.existsSync(path.join(TMP, 'prims.mtl')));
  const stl = fs.readFileSync(path.join(TMP, 'prims.stl'));
  assert.equal(stl.readUInt32LE(80), a.triangles);
  assert.equal(stl.length, 84 + a.triangles * 50);
  // .freeland
  const fl = JSON.parse(fs.readFileSync(path.join(TMP, 'prim-test.freeland'), 'utf8'));
  assert.equal(fl.schema, FREELAND_SCHEMA);
  assert.equal(fl.entities.length, 6);
  assert.equal(fl.consent.publication, 'not_requested');
  assert.equal(fl.entities.find((e) => e.name === 'crate').position[0], 1);
});

test('place: catalog asset auto placement avoids overlap + export merges pack GLB with textures', async () => {
  const eng = newEngine();
  const res = await eng.run([
    { op: 'place', query: '우물', name: 'well1' },
    { op: 'place', query: '우물', name: 'well2' },
    { op: 'place', asset_id: 'fieldstone-well-pulley-roof', position: [12, 0, 12], rotation_y: 90, scale: 1.2, name: 'well3' },
    { op: 'export', format: 'glb', path: path.join(TMP, 'placed.glb') },
  ], { return_entities: true });
  assert.equal(res.ok, true, JSON.stringify(res.results.filter((r) => !r.ok)));
  const ents = res.state.entities;
  assert.equal(ents.length, 3);
  assert.equal(ents[0].asset_id, 'fieldstone-well-pulley-roof');
  assert.deepEqual(ents[1].position.map((v) => Math.round(v * 10) / 10), [ents[1].position[0], 0, ents[1].position[2]]);
  // auto-placed entity 2 must not overlap entity 1 (AABB + margin)
  const dm = ents[0].dimensions_m;
  const dx = Math.abs(ents[0].position[0] - ents[1].position[1 - 1 + 0] ?? 0);
  const dist = Math.hypot(ents[0].position[0] - ents[1].position[0], ents[0].position[2] - ents[1].position[2]);
  assert.ok(dist > Math.min(dm.x, dm.y) * 0.5, 'auto placement distance ' + dist);
  assert.deepEqual(ents[2].rotation_deg, [0, 90, 0]);
  assert.deepEqual(ents[2].scale, [1.2, 1.2, 1.2]);
  const glb = new Uint8Array(fs.readFileSync(path.join(TMP, 'placed.glb')));
  const { gltf, bin } = geo.parseGlb(glb);
  assert.ok((gltf.images || []).length > 0, 'pack textures embedded');
  const a = geo.analyzeParts(geo.gltfToParts(gltf, bin));
  const one = geo.analyzeParts(geo.gltfToParts(...Object.values(geo.parseGlb(new Uint8Array(fs.readFileSync(path.join(PACK_DIR, 'fieldstone-well-pulley-roof.glb')))))));
  assert.ok(a.triangles >= one.triangles * 3, 'three wells merged: ' + a.triangles + ' vs ' + one.triangles);
  // moving an existing entity via place(target)
  const res2 = await eng.run([{ op: 'place', target: 'well3', position: [20, 0, 20] }, { op: 'place', target: 'well1' }], { return_entities: true });
  assert.equal(res2.ok, true);
  assert.deepEqual(res2.state.entities.find((e) => e.name === 'well3').position, [20, 0, 20]);
});

test('build_scene -> optimize -> save (consent gate + submission + git payload) -> export', async () => {
  const eng = newEngine();
  const res = await eng.run([
    { op: 'build_scene', prompt: '해 질 녘 중세 마을, 우물과 대장간, 나무 4그루', seed: 42, max_assets: 10, only_pack: true },
    { op: 'optimize', target: 'all', preset: 'mobile-game' },
    { op: 'export', format: 'glb', path: path.join(TMP, 'scene.glb') },
    { op: 'save', name: 'medieval-test', path: path.join(TMP, 'medieval-test.freeland'), git: { path: 'examples/command_engine/projects/medieval-test' } },
    { op: 'save', name: 'no-consent', publish: true },
    { op: 'save', name: 'medieval-consent', consent: { agreed: true, confirmed_by: 'user', statement: '사용자가 미리보기 후 동의' }, path: path.join(TMP, 'medieval-consent.freeland'), submission_path: path.join(TMP, 'medieval-consent.submission.json') },
  ], { return_entities: true });
  const [b, opt, exp, sav, bad, good] = res.results;
  assert.equal(b.ok, true);
  assert.equal(b.preset.id, 'medieval-village');
  assert.equal(b.seed, 42);
  assert.equal(b.entity_count, 24); // 14 procedural + 10 assets
  assert.equal(res.state.assets, 10);
  assert.equal(res.state.primitives, 14);
  assert.equal(opt.ok, true);
  assert.ok(opt.reduction_pct > 20, 'optimize reduction ' + opt.reduction_pct);
  assert.equal(exp.ok, true);
  assert.ok(exp.bytes > 1000000);
  assert.equal(exp.missing_assets.length, 0);
  const glbInfo = geo.analyzeParts(geo.gltfToParts(...Object.values(geo.parseGlb(new Uint8Array(fs.readFileSync(path.join(TMP, 'scene.glb')))))));
  assert.ok(glbInfo.triangles < b.stats.triangles_estimate + 500, 'optimized scene tris ' + glbInfo.triangles);
  assert.equal(sav.ok, true);
  assert.equal(sav.published, false);
  assert.ok(sav.git_commit && sav.git_commit.files.length === 1);
  assert.equal(sav.git_commit.repo, 'rjswnto789-sketch/3dfreeland-assets');
  assert.equal(bad.ok, false);
  assert.match(bad.error, /동의/);
  assert.equal(good.ok, true);
  assert.equal(good.published, true);
  assert.equal(good.submission.schema, SUBMISSION_SCHEMA);
  assert.equal(good.submission.consent.agreed, true);
  assert.equal(good.submission.publication.community_upload_url.includes('/community/upload/'), true);
  assert.equal(good.submission.source_assets.length, 10);
  assert.ok(good.submission.glb.bytes > 0);
  const sub = JSON.parse(fs.readFileSync(path.join(TMP, 'medieval-consent.submission.json'), 'utf8'));
  assert.equal(sub.schema, SUBMISSION_SCHEMA);
  // freeland project content
  const fl = JSON.parse(fs.readFileSync(path.join(TMP, 'medieval-test.freeland'), 'utf8'));
  assert.equal(fl.schema, FREELAND_SCHEMA);
  assert.equal(fl.entities.length, 24);
  assert.equal(fl.scene.preset.id, 'medieval-village');
  assert.equal(fl.consent.publication, 'not_requested');
  assert.ok(fl.entities.some((e) => e.kind === 'asset' && e.asset_id === 'fieldstone-well-pulley-roof' && e.license));
  assert.ok(fl.entities.some((e) => e.kind === 'asset' && e.optimized && e.optimized.after_tris < e.optimized.before_tris));
});

test('natural language instruction + JSON string input + unknown op error', async () => {
  const eng = newEngine();
  const res = await eng.run('해 질 녘 중세 마을, 우물과 대장간, 나무 4그루, 최적화해서 GLB로 내보내고 저장해');
  assert.equal(res.input_kind, 'natural');
  const ops = res.results.map((r) => r.op);
  assert.deepEqual(ops, ['build_scene', 'optimize', 'export', 'save']);
  assert.equal(res.ok, true, JSON.stringify(res.results.filter((r) => !r.ok)));
  const eng2 = newEngine();
  const res2 = await eng2.run(JSON.stringify([{ op: 'create', shape: 'box' }, { op: 'export', format: 'stl' }]));
  assert.equal(res2.input_kind, 'json');
  assert.equal(res2.ok, true);
  const eng3 = newEngine();
  const res3 = await eng3.run([{ op: 'fly' }]);
  assert.equal(res3.ok, false);
  assert.match(res3.results[0].error, /unknown command op/);
  assert.deepEqual(OPS, ['search', 'create', 'place', 'modify', 'optimize', 'build_scene', 'save', 'export']);
  assert.equal(COMMAND_SCHEMA, '3dfreeland.command-engine/1.0');
});

test('rotation math + primitive meshes are consistent', () => {
  const q = eulerDegToQuat([0, 90, 0]);
  assert.ok(Math.abs(q[1] - Math.SQRT1_2) < 1e-9 && Math.abs(q[3] - Math.SQRT1_2) < 1e-9);
  const q0 = eulerDegToQuat([0, 0, 0]);
  assert.deepEqual(q0, [0, 0, 0, 1]);
  for (const shape of ['box', 'sphere', 'cylinder', 'cone', 'torus', 'plane', 'capsule']) {
    const m = primitiveMesh({ shape, size: [1, 1, 1], radius: 0.5, height: 1, tube_radius: 0.1 });
    assert.ok(m.positions.length > 0 && m.indices.length > 0, shape);
    assert.ok(m.indices.every((i) => i >= 0 && i < m.positions.length), shape + ' indices in range');
    assert.equal(m.normals.length, m.positions.length);
  }
});
