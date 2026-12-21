import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { Client, PRESETS, Part } from '../index.mjs';
import * as geo from '../geometry.mjs';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const REPO = path.resolve(HERE, '..', '..', '..');
const ASSETS = path.join(REPO, 'api', 'v1', 'assets.json');
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'df_js_sdk_'));

function makeSphere(path) {
  const pos = [], idx = [], uvs = [];
  const R = 1, seg = 12, rings = 8;
  for (let r = 0; r <= rings; r++) { const th = Math.PI * r / rings; for (let s = 0; s <= seg; s++) { const ph = 2 * Math.PI * s / seg; pos.push([R * Math.sin(th) * Math.cos(ph), R * Math.sin(th) * Math.sin(ph), R * Math.cos(th) + 2]); uvs.push([s / seg, 1 - r / rings]); } }
  for (let r = 0; r < rings; r++) for (let s = 0; s < seg; s++) { const a = r * (seg + 1) + s, b = a + 1, c = a + seg + 1, d = c + 1; idx.push(a, b, c, b, d, c); }
  idx.push(0, 0, 1);
  const glb = geo.writeGlbFromParts([new Part(pos, idx, null, uvs, 'sphere', 'matA')]);
  fs.writeFileSync(path, glb);
  return glb;
}

const ASSET_COUNT = JSON.parse(fs.readFileSync(ASSETS, 'utf8')).assets.length;
const ALL_TOOLS = ['search_3d_assets', 'get_3d_asset', 'get_ready_to_use_asset', 'batch_get_3d_assets', 'convert_3d_model', 'optimize_3d_model', 'repair_3d_model', 'check_3d_license', 'generate_3d_scene', 'execute_3d_commands'];
const df = new Client({ dataUrl: ASSETS });
const glbPath = path.join(tmp, 'sphere.glb');
makeSphere(glbPath);

test('meta', async () => {
  assert.equal(await df.assetCount(), ASSET_COUNT);
  const tools = await df.tools();
  assert.deepEqual(tools.map((t) => t.name), ALL_TOOLS);
});

test('search + filters + fallback', async () => {
  const r = await df.search('모바일 게임 주방 가전 5만 트라이 이하 CC BY', { limit: 5 });
  assert.ok(r.count > 0);
  for (const a of r.results) { assert.ok(a.triangles <= 50000); assert.ok(a.license.startsWith('CC BY')); assert.ok(a.id); assert.ok('dim_m' in a); }
  const r2 = await df.search('냉장괴');
  assert.deepEqual(r2.did_you_mean, { '냉장괴': '냉장고' });
  assert.ok(r2.count > 0);
  const r3 = await df.search('등대', { module_spec: '3d-printing' });
  assert.equal(r3.count, 0); assert.equal(r3.fallback, true); assert.ok(r3.suggestions.length > 0); assert.ok(r3.hint);
  const r4 = await df.search('의자', { category: '가구', format: 'STL', sort: 'triangles_asc', limit: 4 });
  assert.ok(r4.count > 0); const tris = r4.results.map((x) => x.triangles); assert.deepEqual(tris, [...tris].sort((a, b) => a - b));
  for (const x of r4.results) { assert.ok(x.formats.includes('STL')); assert.equal(x.category, '가구'); }
});

test('get', async () => {
  const g = await df.get('wine-cellar-cabinet-oak');
  assert.equal(g.id, 'wine-cellar-cabinet-oak');
  assert.ok(g.download.files.length >= 7);
  assert.ok(g.specs.origin.includes('Z = 0'));
  assert.ok(g.attribution_text.includes('CC BY 4.0'));
  const bad = await df.get('nope-nope');
  assert.ok(bad.error);
});

test('ready', async () => {
  const r = await df.ready('웹 three.js에 넣을 소파', { usecase: 'web' });
  assert.equal(r.ready, true); assert.equal(r.chosen_format, 'GLB'); assert.ok(r.download_url.startsWith('https://'));
  assert.ok(r.usage_snippets.threejs.includes('GLTFLoader')); assert.ok(r.license.attribution_text.includes('CC BY 4.0'));
  const b = await df.ready('blender용 와인장', { usecase: 'blender' });
  assert.equal(b.chosen_format, 'BLEND'); assert.ok(b.download_url.includes('.blend'));
  const p = await df.ready('의자', { usecase: '3d-printing' });
  assert.equal(p.chosen_format, 'STL');
  const w = await df.ready('', { assetId: 'mediterranean-lighthouse-harbor-diorama', usecase: '3d-printing' });
  assert.ok(w.warning);
});

test('batch', async () => {
  const b = await df.batch({ ids: ['wine-cellar-cabinet-oak', 'modern-fabric-3seat-sofa', 'nope'], formats: ['GLB', 'STL'] });
  assert.equal(b.count, 2); assert.equal(b.not_found.length, 1); assert.equal(b.download_manifest.file_count, 4); assert.ok(b.download_manifest.total_bytes > 0);
});

test('license', async () => {
  const l = await df.license('wine-cellar-cabinet-oak', { modified: true });
  assert.equal(l.license.commercial, true); assert.ok(l.attribution.plain_en.includes('Changes were made')); assert.ok(l.attribution.html.includes('<a href'));
  const nc = await df.license('hp-forest-ronin');
  assert.equal(nc.license.commercial, false); assert.ok(nc.restrictions.some((x) => x.includes('비상업')));
  const sa = await df.license('hp-paris-eiffel-300m');
  assert.equal(sa.license.share_alike, true); assert.ok(sa.license.share_alike_notice);
});

test('convert / optimize / repair (real files)', async () => {
  const obj = path.join(tmp, 'sphere.obj');
  const c = await df.convert(glbPath, 'obj', { output_path: obj });
  assert.equal(c.ok, true); assert.equal(c.executed, true); assert.ok(fs.existsSync(obj)); assert.ok(fs.existsSync(obj.replace(/\.obj$/, '.mtl')));
  assert.equal(c.triangles_out, 193); assert.ok(Math.abs(c.z_min - 1) < 0.01);
  const stl = path.join(tmp, 'sphere.stl');
  const c2 = await df.convert(obj, 'stl', { output_path: stl });
  assert.equal(c2.ok, true); assert.equal(c2.triangles_out, 193);
  const back = path.join(tmp, 'back.glb');
  const c3 = await df.convert(stl, 'glb', { output_path: back });
  assert.equal(c3.ok, true);
  const parts = geo.loadPartsBytes(new Uint8Array(fs.readFileSync(back)), 'glb').parts;
  const an = geo.analyzeParts(parts);
  assert.ok(Math.abs(an.dimensions_m.z - 2) < 0.01); assert.ok(Math.abs(an.z_min - 1) < 0.01);
  // repair
  const fixed = path.join(tmp, 'fixed.glb');
  const r = await df.repair(glbPath, { output_path: fixed });
  assert.equal(r.ok, true); const rep = r.diagnosis_and_repair;
  assert.equal(rep.before.floor_at_zero, false); assert.equal(rep.after.floor_at_zero, true); assert.equal(rep.after.z_min, 0);
  assert.equal(rep.after.degenerate_triangles, 0);
  assert.ok(rep.operations.some((o) => o.includes('moved floor to z=0')));
  assert.ok(rep.operations.some((o) => o.includes('removed 25 degenerate triangles')));
  const ap = geo.analyzeParts(geo.loadPartsBytes(new Uint8Array(fs.readFileSync(fixed)), 'glb').parts);
  assert.equal(ap.z_min, 0); assert.equal(ap.degenerate_triangles, 0); assert.equal(ap.watertight, true);
  // optimize
  const opt = path.join(tmp, 'opt.glb');
  const o = await df.optimize(glbPath, { ratio: 0.5, output_path: opt });
  assert.equal(o.ok, true); assert.equal(o.stats.applied, true);
  assert.ok(o.stats.after_tris < o.stats.before_tris * 0.65 && o.stats.after_tris > o.stats.before_tris * 0.3);
  const op = geo.analyzeParts(geo.loadPartsBytes(new Uint8Array(fs.readFileSync(opt)), 'glb').parts);
  assert.equal(op.triangles, o.stats.after_tris);
  // preset no-op
  const o2 = await df.optimize(glbPath, { preset: 'web', output_path: path.join(tmp, 'w.glb') });
  assert.equal(o2.stats.applied, false);
  // command-only
  const h = await df.convert(null, 'stl', { asset_id: 'wine-cellar-cabinet-oak', mode: 'command_only' });
  assert.equal(h.executed, false); assert.ok(h.local_command.includes('convert'));
  const bad = await df.optimize(glbPath, { preset: 'nonsense' });
  assert.ok(bad.error);
});

test('geometry engine roundtrip + texture preservation on synthetic glb', async () => {
  const data = new Uint8Array(fs.readFileSync(glbPath));
  const { gltf } = geo.parseGlb(data);
  assert.equal(gltf.meshes.length, 1);
  const rep = geo.repairBytes(data, 'glb', {});
  assert.equal(rep.report.after.watertight, true);
  const opt = geo.optimizeBytes(rep.bytes, 'glb', { ratio: 0.5 });
  assert.equal(opt.stats.applied, true); assert.equal(opt.stats.textures_preserved, true);
  const parts = geo.loadPartsBytes(opt.bytes, 'glb').parts;
  const an = geo.analyzeParts(parts);
  assert.equal(an.triangles, opt.stats.after_tris);
  assert.equal(an.normals_missing, 0);
});
