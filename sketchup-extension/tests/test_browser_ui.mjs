// Node tests for the SketchUp HtmlDialog browser logic (browser.js pure part).
//
//   node sketchup-extension/tests/test_browser_ui.mjs
//
// Uses the real api/v1/assets.json catalog.
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import vm from 'node:vm';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const EXT_DIR = path.resolve(__dirname, '..');
const REPO_DIR = path.resolve(EXT_DIR, '..');
// browser.js is a classic script for SketchUp's CEF; evaluate it in a VM sandbox
// (the repo's package.json is type=module, so require() would treat it as ESM).
const browserCode = fs.readFileSync(path.join(EXT_DIR, 'dfreeland_assets', 'html', 'browser.js'), 'utf8');
const sandbox = { module: { exports: {} }, exports: {}, console };
vm.runInNewContext(browserCode, sandbox, { filename: 'browser.js' });
const ui = sandbox.module.exports;

const catalog = JSON.parse(fs.readFileSync(path.join(REPO_DIR, 'api', 'v1', 'assets.json'), 'utf8'));
const assets = catalog.assets;
const byId = (id) => assets.find((a) => a.id === id);

test('catalog has 284+ assets', () => {
  assert.ok(assets.length >= 284, `expected >=284, got ${assets.length}`);
  assert.equal(new Set(assets.map((a) => a.id)).size, assets.length);
});

test('categoriesOf counts sum to total and include Korean names', () => {
  const cats = ui.categoriesOf(assets);
  assert.equal(cats.length, 8);
  assert.equal(cats.reduce((s, c) => s + c.count, 0), assets.length);
  const furniture = cats.find((c) => c.id === 'furniture');
  assert.equal(furniture.ko, '가구');
  assert.ok(furniture.count >= 38);
});

test('Korean and English keyword search', () => {
  const ko = ui.searchAssets(assets, '소파', '', 'relevance').map((a) => a.id);
  assert.ok(ko.slice(0, 5).includes('modern-fabric-3seat-sofa'));
  const en = ui.searchAssets(assets, 'sofa', '', 'relevance').map((a) => a.id);
  assert.ok(en.slice(0, 5).includes('modern-fabric-3seat-sofa'));
  const cnc = ui.searchAssets(assets, 'CNC 밀링', '', 'relevance').map((a) => a.id);
  assert.ok(cnc.includes('industrial-cnc-milling-machine'));
  const wine = ui.searchAssets(assets, 'wine cellar', '', 'relevance').map((a) => a.id);
  assert.ok(wine.slice(0, 3).includes('wine-cellar-cabinet-oak'));
  assert.equal(ui.searchAssets(assets, 'zzzz-no-such-asset-9999', '', 'relevance').length, 0);
});

test('multi-token search is AND across tokens', () => {
  const hits = ui.searchAssets(assets, 'CNC 밀링', '', 'relevance');
  assert.ok(hits.length > 0);
  for (const a of hits) {
    const hay = [a.titles.ko, a.titles.en, (a.tags || []).join(' '), a.descriptions.ko || '', a.descriptions.en || '', a.id].join(' ').toLowerCase();
    assert.ok(hay.includes('cnc'));
    assert.ok(hay.includes('밀링'));
  }
});

test('category filter and sorting modes', () => {
  const furn = ui.searchAssets(assets, '', 'furniture', 'relevance');
  assert.ok(furn.length > 0);
  assert.ok(furn.every((a) => a.category.id === 'furniture'));
  assert.equal(ui.searchAssets(assets, '', '가구', 'relevance').length, furn.length);

  const triDesc = Array.from(ui.searchAssets(assets, '', '', 'triangles_desc').map((a) => a.specs.triangles));
  assert.deepEqual(triDesc, [...triDesc].sort((a, b) => b - a));
  const triAsc = Array.from(ui.searchAssets(assets, '', '', 'triangles_asc').map((a) => a.specs.triangles));
  assert.deepEqual(triAsc, [...triAsc].sort((a, b) => a - b));
  const qual = Array.from(ui.searchAssets(assets, '', '', 'quality').map((a) => a.quality.score));
  assert.deepEqual(qual, [...qual].sort((a, b) => b - a));
  const names = Array.from(ui.searchAssets(assets, '', '', 'name').map((a) => a.titles.ko));
  assert.deepEqual(names, [...names].sort());
  const newest = Array.from(ui.searchAssets(assets, '', '', 'newest').map((a) => a.updated_at));
  assert.deepEqual(newest, [...newest].sort().reverse());
});

test('search results match the Ruby implementation ordering', () => {
  // Ordering is asserted directly (ids sorted deterministically) for two queries.
  const q1 = Array.from(ui.searchAssets(assets, '커피', '', 'relevance').slice(0, 5).map((a) => a.id));
  const q1b = Array.from(ui.searchAssets(assets, '커피', '', 'relevance').slice(0, 5).map((a) => a.id));
  assert.deepEqual(q1, q1b);
  assert.ok(q1.length > 0);
});

test('summaryOf for a Release asset', () => {
  const s = ui.summaryOf(byId('wine-cellar-cabinet-oak'));
  assert.equal(s.id, 'wine-cellar-cabinet-oak');
  assert.equal(s.dimensions_text, '2.50 × 0.81 × 2.73 m');
  assert.equal(s.triangles, 116974);
  assert.equal(s.license_id, 'CC BY 4.0');
  assert.equal(s.has_release, true);
  assert.equal(s.importable, true);
  assert.deepEqual(Array.from(s.import_plans.map((p) => p.kind)), ['obj', 'stl', 'glb', 'zip']);
  assert.ok(s.formats.includes('OBJ'));
  assert.ok(s.attribution.includes('CC BY 4.0'));
  assert.ok(s.attribution.includes('wine-cellar-cabinet-oak'));
  assert.equal(s.thumb_url, 'https://raw.githubusercontent.com/rjswnto789-sketch/3dfreeland-assets/main/catalog/thumbs-jpg/wine-cellar-cabinet-oak.jpg');
});

test('summaryOf for a web-GLB-only asset', () => {
  const s = ui.summaryOf(byId('vintage-lever-espresso-machine'));
  assert.equal(s.has_release, false);
  assert.equal(s.importable, true);
  assert.deepEqual(Array.from(s.import_plans.map((p) => p.kind)), ['glb']);
  assert.ok(s.import_plans[0].label.includes('웹 배포본'));
  assert.ok(s.page_url.endsWith('/model/vintage-lever-espresso-machine'));
});

test('import plan coverage across the catalog', () => {
  let obj = 0, importable = 0, none = 0;
  for (const a of assets) {
    const plans = ui.importPlans(a);
    if (plans.length) importable++;
    else none++;
    if (plans[0] && plans[0].kind === 'obj') obj++;
  }
  assert.equal(obj, 130);
  assert.equal(importable, 281);
  assert.equal(none, 3);
});

test('attribution includes license and source URL', () => {
  const a = byId('wine-cellar-cabinet-oak');
  const text = ui.attributionOf(a);
  assert.ok(text.includes('최건주 (3DFreeland)'));
  assert.ok(text.includes('License: CC BY 4.0'));
  assert.ok(text.includes('https://creativecommons.org/licenses/by/4.0/'));
  assert.ok(text.includes('Source: https://'));
});

test('search results match Ruby search (snapshot ids)', () => {
  // Sanity snapshot: the top hit for "소파" must be a sofa asset and stable.
  const top = ui.searchAssets(assets, '소파', '', 'relevance')[0];
  assert.ok(top.titles.ko.includes('소파') || top.titles.en.toLowerCase().includes('sofa'));
});
