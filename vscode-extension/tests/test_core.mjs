// Unit tests for the 3DFreeland VS Code extension core (no VS Code needed).
//   node --test vscode-extension/tests/test_core.mjs
// Uses the real api/v1/assets.json catalog + a local 127.0.0.1 HTTP server.
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import http from 'node:http';
import zlib from 'node:zlib';
import crypto from 'node:crypto';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const EXT_DIR = path.resolve(__dirname, '..');
const REPO_DIR = path.resolve(EXT_DIR, '..');

import catalog from '../lib/catalog.js';
import snippets from '../lib/snippets.js';
import downloader from '../lib/downloader.js';

const catalogText = fs.readFileSync(path.join(REPO_DIR, 'api', 'v1', 'assets.json'), 'utf8');
const data = catalog.parseCatalog(catalogText);
const assets = data.assets;
const byId = (id) => assets.find((a) => a.id === id);

// ---------------------------------------------------------------------------
//  helpers
// ---------------------------------------------------------------------------
function buildZip(entries, method = 8) {
  const chunks = [];
  const central = [];
  let offset = 0;
  const names = Object.keys(entries);
  for (const name of names) {
    const nameBuf = Buffer.from(name, 'utf8');
    const raw = Buffer.from(entries[name]);
    const comp = method === 8 ? zlib.deflateRawSync(raw) : raw;
    const local = Buffer.alloc(30);
    local.writeUInt32LE(0x04034b50, 0);
    local.writeUInt16LE(20, 4);
    local.writeUInt16LE(method, 8);
    local.writeUInt32LE(comp.length, 18);
    local.writeUInt32LE(raw.length, 22);
    local.writeUInt16LE(nameBuf.length, 26);
    chunks.push(local, nameBuf, comp);
    const cen = Buffer.alloc(46);
    cen.writeUInt32LE(0x02014b50, 0);
    cen.writeUInt16LE(20, 4);
    cen.writeUInt16LE(20, 6);
    cen.writeUInt16LE(method, 10);
    cen.writeUInt32LE(comp.length, 20);
    cen.writeUInt32LE(raw.length, 24);
    cen.writeUInt16LE(nameBuf.length, 28);
    cen.writeUInt32LE(offset, 42);
    central.push(cen, nameBuf);
    offset += 30 + nameBuf.length + comp.length;
  }
  const cd = Buffer.concat(central);
  const eocd = Buffer.alloc(22);
  eocd.writeUInt32LE(0x06054b50, 0);
  eocd.writeUInt16LE(names.length, 8);
  eocd.writeUInt16LE(names.length, 10);
  eocd.writeUInt32LE(cd.length, 12);
  eocd.writeUInt32LE(offset, 16);
  return Buffer.concat([...chunks, cd, eocd]);
}

function startServer(routes) {
  return new Promise((resolve) => {
    const hits = {};
    const server = http.createServer((req, res) => {
      const urlPath = req.url.split('?')[0];
      hits[urlPath] = (hits[urlPath] || 0) + 1;
      let route = routes[urlPath];
      if (typeof route === 'function') route = route(req);
      if (route === undefined || route === null) {
        res.writeHead(404, { 'Content-Length': 0 });
        res.end();
        return;
      }
      if (route.redirect) {
        res.writeHead(302, { Location: route.redirect });
        res.end();
        return;
      }
      const body = Buffer.isBuffer(route) ? route : Buffer.from(route);
      res.writeHead(200, { 'Content-Type': 'application/octet-stream', 'Content-Length': body.length });
      res.end(body);
    });
    server.listen(0, '127.0.0.1', () => {
      const port = server.address().port;
      resolve({
        port, hits,
        url: (p) => `http://127.0.0.1:${port}${p}`,
        close: () => new Promise((r) => server.close(r))
      });
    });
  });
}

function deepClone(o) { return JSON.parse(JSON.stringify(o)); }

function fileEntry(server, { format, filename, body, urlPath, sha }) {
  return {
    format, filename, bytes: body.length,
    sha256: sha || crypto.createHash('sha256').update(body).digest('hex'),
    url: server.url(urlPath)
  };
}

const OBJ = Buffer.from('o cube\nv 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n');
const MTL = Buffer.from('newmtl mat\nmap_Kd boucle_alb.jpg\n');
const TEX_ZIP = buildZip({ 'boucle_alb.jpg': Buffer.alloc(2048, 0x4a), 'README.txt': 'textures' });
const STL = Buffer.from('solid cube\nendsolid cube\n');
const GLB = Buffer.concat([Buffer.from('glTF'), Buffer.alloc(64, 0), Buffer.from('binaryglb')]);
const COMPLETE = buildZip({ 'model/sofa.obj': OBJ, 'model/sofa.mtl': MTL, 'boucle_alb.jpg': Buffer.alloc(512, 0x4b) });

function makeReleaseAsset(server) {
  const asset = deepClone(byId('wine-cellar-cabinet-oak'));
  asset.download.github_files = [
    fileEntry(server, { format: 'GLB', filename: 'sofa.glb', body: GLB, urlPath: '/glb' }),
    fileEntry(server, { format: 'OBJ', filename: 'sofa.obj', body: OBJ, urlPath: '/obj' }),
    fileEntry(server, { format: 'MTL', filename: 'sofa.mtl', body: MTL, urlPath: '/mtl' }),
    fileEntry(server, { format: 'STL', filename: 'sofa.stl', body: STL, urlPath: '/stl' }),
    fileEntry(server, { format: 'TEXTURE_2K', filename: 'sofa_textures_2k.zip', body: TEX_ZIP, urlPath: '/tex' }),
    fileEntry(server, { format: 'COMPLETE', filename: 'sofa_complete.zip', body: COMPLETE, urlPath: '/complete' }),
    fileEntry(server, { format: 'GLTF', filename: 'sofa_gltf.zip', body: buildZip({ 'model.gltf': '{}' }), urlPath: '/gltf' })
  ];
  return asset;
}

function makeWebAsset(server) {
  const asset = deepClone(byId('vintage-lever-espresso-machine'));
  asset.download.github_files = [];
  asset.download.web_glb_url = server.url('/webglb');
  asset.specs.web_glb_bytes = GLB.length;
  return asset;
}

function tmpdir(prefix) { return fs.mkdtempSync(path.join(os.tmpdir(), prefix)); }

// ---------------------------------------------------------------------------
//  catalog
// ---------------------------------------------------------------------------
test('catalog: 284+ assets, unique ids, 8 categories summing to total', () => {
  assert.ok(assets.length >= 284);
  assert.equal(new Set(assets.map((a) => a.id)).size, assets.length);
  const cats = catalog.categoriesOf(assets);
  assert.equal(cats.length, 8);
  assert.equal(cats.reduce((s, c) => s + c.count, 0), assets.length);
  assert.equal(catalog.count(data), assets.length);
  assert.equal(catalog.parseCatalog('{bad'), null);
  assert.equal(catalog.parseCatalog('{"assets": 1}'), null);
});

test('catalog: Korean and English search', () => {
  const ids = (q) => catalog.searchAssets(assets, q, '', 'relevance').map((a) => a.id);
  assert.ok(ids('소파').slice(0, 5).includes('modern-fabric-3seat-sofa'));
  assert.ok(ids('sofa').slice(0, 5).includes('modern-fabric-3seat-sofa'));
  assert.ok(ids('CNC 밀링').includes('industrial-cnc-milling-machine'));
  assert.ok(ids('wine cellar').slice(0, 3).includes('wine-cellar-cabinet-oak'));
  assert.equal(ids('zzzz-no-such-asset-9999').length, 0);
});

test('catalog: multi-token AND semantics', () => {
  const hits = catalog.searchAssets(assets, 'CNC 밀링', '', 'relevance');
  assert.ok(hits.length > 0);
  for (const a of hits) {
    const hay = [a.titles.ko, a.titles.en, (a.tags || []).join(' '), a.descriptions.ko || '', a.descriptions.en || '', a.id].join(' ').toLowerCase();
    assert.ok(hay.includes('cnc') && hay.includes('밀링'));
  }
});

test('catalog: category filter and all sort modes', () => {
  const furn = catalog.searchAssets(assets, '', 'furniture', 'relevance');
  assert.ok(furn.length > 0 && furn.every((a) => a.category.id === 'furniture'));
  assert.equal(catalog.searchAssets(assets, '', '가구', 'relevance').length, furn.length);
  const triDesc = catalog.searchAssets(assets, '', '', 'triangles_desc').map((a) => a.specs.triangles);
  assert.deepEqual(triDesc, [...triDesc].sort((a, b) => b - a));
  const triAsc = catalog.searchAssets(assets, '', '', 'triangles_asc').map((a) => a.specs.triangles);
  assert.deepEqual(triAsc, [...triAsc].sort((a, b) => a - b));
  const qual = catalog.searchAssets(assets, '', '', 'quality').map((a) => a.quality.score);
  assert.deepEqual(qual, [...qual].sort((a, b) => b - a));
  const names = catalog.searchAssets(assets, '', '', 'name').map((a) => a.titles.ko);
  assert.deepEqual(names, [...names].sort());
  const newest = catalog.searchAssets(assets, '', '', 'newest').map((a) => a.updated_at);
  assert.deepEqual(newest, [...newest].sort().reverse());
  assert.equal(catalog.searchAssets(assets, '', '', 'relevance', 7).length, 7);
});

test('catalog: summaryOf a Release asset', () => {
  const s = catalog.summaryOf(byId('wine-cellar-cabinet-oak'));
  assert.equal(s.id, 'wine-cellar-cabinet-oak');
  assert.equal(s.dimensions_text, '2.50 × 0.81 × 2.73 m');
  assert.equal(s.triangles, 116974);
  assert.equal(s.license_id, 'CC BY 4.0');
  assert.equal(s.has_release, true);
  assert.ok(s.attribution.includes('CC BY 4.0') && s.attribution.includes('wine-cellar-cabinet-oak'));
  assert.equal(s.thumb_url, 'https://raw.githubusercontent.com/rjswnto789-sketch/3dfreeland-assets/main/catalog/thumbs-jpg/wine-cellar-cabinet-oak.jpg');
  assert.deepEqual(s.download_options.map((o) => o.id), ['OBJ', 'STL', 'GLB', 'GLTF', 'BLEND', 'FBX', 'TEXTURE_2K', 'COMPLETE']);
  const obj = s.download_options.find((o) => o.id === 'OBJ');
  assert.deepEqual(obj.formats, ['OBJ', 'MTL', 'TEXTURE_2K']);
  assert.equal(obj.snippet, true);
  const glb = s.download_options.find((o) => o.id === 'GLB');
  assert.equal(glb.preview, true);
  assert.equal(glb.snippet, true);
  assert.ok(glb.label.includes('원본'));
});

test('catalog: summaryOf a web-GLB-only asset and catalog coverage', () => {
  const s = catalog.summaryOf(byId('vintage-lever-espresso-machine'));
  assert.equal(s.has_release, false);
  assert.deepEqual(s.download_options.map((o) => o.id), ['GLB']);
  assert.ok(s.download_options[0].label.includes('웹 배포본'));
  assert.equal(s.download_options[0].preview, true);
  let withOptions = 0, objCount = 0, glbCount = 0;
  for (const a of assets) {
    const opts = catalog.downloadOptions(a);
    if (opts.length) withOptions++;
    if (opts.some((o) => o.id === 'OBJ')) objCount++;
    if (opts.some((o) => o.id === 'GLB')) glbCount++;
  }
  assert.equal(withOptions, 281);
  assert.equal(objCount, 130);
  assert.equal(glbCount, 281);
});

// ---------------------------------------------------------------------------
//  snippets
// ---------------------------------------------------------------------------
const sofaSummary = catalog.summaryOf(byId('wine-cellar-cabinet-oak'));

test('snippets: all 5 frameworks generate GLB code with CC BY 4.0 attribution', () => {
  const filePath = './3dfreeland-assets/wine-cellar-cabinet-oak/wine-cellar-cabinet-oak.glb';
  for (const fw of snippets.FRAMEWORKS) {
    const s = snippets.generate(fw.id, { asset: sofaSummary, format: 'GLB', filePath });
    assert.ok(s && s.code, `missing snippet for ${fw.id}`);
    assert.ok(s.code.includes('License: CC BY 4.0'), `${fw.id} attribution license`);
    assert.ok(s.code.includes('attribution required'), `${fw.id} attribution line`);
    assert.ok(s.code.includes(sofaSummary.page_url), `${fw.id} source url`);
    assert.ok(s.code.includes(sofaSummary.author), `${fw.id} author`);
    assert.ok(s.code.includes('wine-cellar-cabinet-oak.glb'), `${fw.id} path`);
    assert.ok(s.language, `${fw.id} language`);
  }
  const three = snippets.generate('three', { asset: sofaSummary, format: 'GLB', filePath }).code;
  assert.ok(three.includes("from 'three/addons/loaders/GLTFLoader.js'"));
  assert.ok(three.includes('new GLTFLoader()'));
  assert.ok(three.includes('// "대형 원목 와인 셀러 & 진열장"'));
  const r3f = snippets.generate('r3f', { asset: sofaSummary, format: 'GLB', filePath }).code;
  assert.ok(r3f.includes("from '@react-three/drei'") && r3f.includes('<primitive object={scene}'));
  const babylon = snippets.generate('babylon', { asset: sofaSummary, format: 'GLB', filePath }).code;
  assert.ok(babylon.includes('SceneLoader.ImportMeshAsync') && babylon.includes("'./3dfreeland-assets/wine-cellar-cabinet-oak/'") && babylon.includes("'wine-cellar-cabinet-oak.glb'"));
  const aframe = snippets.generate('aframe', { asset: sofaSummary, format: 'GLB', filePath }).code;
  assert.ok(aframe.includes('<a-gltf-model') && aframe.includes('<a-asset-item') && aframe.includes('<!--'));
  const mv = snippets.generate('model-viewer', { asset: sofaSummary, format: 'GLB', filePath }).code;
  assert.ok(mv.includes('<model-viewer') && mv.includes('model-viewer.min.js'));
});

test('snippets: OBJ and STL snippets for supported frameworks', () => {
  const objPath = './assets/sofa/sofa.obj';
  for (const fw of ['three', 'r3f', 'babylon', 'aframe']) {
    const s = snippets.generate(fw, { asset: sofaSummary, format: 'OBJ', filePath: objPath });
    assert.ok(s && s.code.includes('sofa.obj'), `${fw} OBJ`);
    if (fw !== 'babylon') assert.ok(s.code.includes('sofa.mtl'), `${fw} OBJ mtl path`);
    else assert.ok(s.code.includes("@babylonjs/loaders/OBJ"), 'babylon OBJ loader import');
  }
  for (const fw of ['three', 'r3f', 'babylon']) {
    const s = snippets.generate(fw, { asset: sofaSummary, format: 'STL', filePath: './assets/sofa/sofa.stl' });
    assert.ok(s && s.code.includes('sofa.stl'), `${fw} STL`);
  }
  assert.equal(snippets.generate('model-viewer', { asset: sofaSummary, format: 'OBJ', filePath: objPath }), null);
  assert.equal(snippets.generate('model-viewer', { asset: sofaSummary, format: 'STL', filePath: './a.stl' }), null);
  assert.equal(snippets.generate('aframe', { asset: sofaSummary, format: 'STL', filePath: './a.stl' }), null);
  assert.equal(snippets.generate('unknown-fw', { asset: sofaSummary, format: 'GLB', filePath: './a.glb' }), null);
  assert.equal(snippets.generate('three', { asset: sofaSummary, format: 'BLEND', filePath: './a.blend' }), null);
});

test('snippets: path normalization, escaping, framework lists', () => {
  assert.equal(snippets.posixPath('a\\b\\c.glb'), './a/b/c.glb');
  assert.equal(snippets.posixPath('./a.glb'), './a.glb');
  assert.equal(snippets.posixPath('../x/a.glb'), '../x/a.glb');
  const code = snippets.generate('three', { asset: sofaSummary, format: 'GLB', filePath: "assets/it's a sofa.glb" }).code;
  assert.ok(code.includes("assets/it\\'s a sofa.glb"));
  const mv = snippets.generate('model-viewer', { asset: { id: 'x', title_ko: '"인용" <테스트>', title_en: 'Test', author: 'a', license_id: 'CC BY 4.0', license_url: 'u', page_url: 'p' }, format: 'GLB', filePath: './a b.glb' }).code;
  assert.ok(mv.includes('alt="&quot;인용&quot; &lt;테스트&gt;"'));
  assert.deepEqual(snippets.frameworksFor('GLB').map((f) => f.id), ['three', 'r3f', 'babylon', 'aframe', 'model-viewer']);
  assert.deepEqual(snippets.frameworksFor('STL').map((f) => f.id), ['three', 'r3f', 'babylon']);
  assert.equal(snippets.frameworkById('three').label, 'Three.js (ES modules)');
});

// ---------------------------------------------------------------------------
//  downloader (pure parts)
// ---------------------------------------------------------------------------
test('downloader: verifyBuffer + safeFilename', () => {
  const sha = crypto.createHash('sha256').update(OBJ).digest('hex');
  assert.equal(downloader.verifyBuffer(OBJ, OBJ.length, sha).ok, true);
  assert.equal(downloader.verifyBuffer(OBJ, OBJ.length + 1, sha).ok, false);
  assert.match(downloader.verifyBuffer(OBJ, OBJ.length + 1, sha).error, /크기 불일치/);
  assert.match(downloader.verifyBuffer(OBJ, OBJ.length, 'f'.repeat(64)).error, /SHA-256 불일치/);
  assert.equal(downloader.verifyBuffer(Buffer.alloc(0), 0, '').ok, false);
  assert.equal(downloader.safeFilename('../evil/sofa.obj'), 'sofa.obj');
  assert.equal(downloader.safeFilename('..'), 'download');
  assert.equal(downloader.safeFilename('a b?c.obj'), 'a_b_c.obj');
});

test('downloader: extractZip deflate/stored/traversal', () => {
  const dir = tmpdir('dfvs-zip-');
  const zip = buildZip({
    'boucle_alb.jpg': Buffer.alloc(5000, 0x41),
    'sub/README.txt': 'hello zip\n'.repeat(30),
    '__MACOSX/._junk': 'junk',
    '../../evil.txt': 'pwned',
    '/abs.txt': 'abs',
    'dir/': ''
  });
  const files = downloader.extractZip(zip, dir).sort();
  assert.deepEqual(files, ['boucle_alb.jpg', 'sub/README.txt']);
  assert.equal(fs.readFileSync(path.join(dir, 'boucle_alb.jpg')).length, 5000);
  assert.equal(fs.readFileSync(path.join(dir, 'sub', 'README.txt'), 'utf8'), 'hello zip\n'.repeat(30));
  assert.equal(fs.existsSync(path.join(dir, 'evil.txt')), false);
  assert.equal(fs.existsSync(path.join(path.dirname(dir), 'evil.txt')), false);
  const stored = downloader.extractZip(buildZip({ 'plain.txt': 'stored data' }, 0), path.join(dir, 's'));
  assert.deepEqual(stored, ['plain.txt']);
  assert.equal(fs.readFileSync(path.join(dir, 's', 'plain.txt'), 'utf8'), 'stored data');
  assert.throws(() => downloader.extractZip(Buffer.from('not a zip'), dir), /ZIP/);
  assert.equal(downloader.safeRelative('../x'), null);
  assert.equal(downloader.safeRelative('/etc/passwd'), null);
  assert.equal(downloader.safeRelative('a\\b.txt'), 'a/b.txt');
});

test('downloader: httpGet with local server (200, redirect, 404, scheme)', async () => {
  const server = await startServer({
    '/ok': OBJ,
    '/r': { redirect: '/ok' }
  });
  try {
    const ok = await downloader.httpGet(server.url('/ok'));
    assert.equal(ok.code, 200);
    assert.deepEqual(ok.body, OBJ);
    const red = await downloader.httpGet(server.url('/r'));
    assert.deepEqual(red.body, OBJ);
    await assert.rejects(downloader.httpGet(server.url('/missing')), /HTTP 404/);
    await assert.rejects(downloader.httpGet('file:///etc/passwd'), /프로토콜|URL/);
  } finally {
    await server.close();
  }
});

// ---------------------------------------------------------------------------
//  downloader (asset downloads)
// ---------------------------------------------------------------------------
test('downloader: downloadAssetFormat OBJ+MTL+textures, verify, metadata, cache reuse', async () => {
  const server = await startServer({ '/obj': OBJ, '/mtl': MTL, '/tex': TEX_ZIP });
  const storage = tmpdir('dfvs-store-');
  const dest = path.join(tmpdir('dfvs-ws-'), '3dfreeland-assets', 'wine-cellar-cabinet-oak');
  try {
    const asset = makeReleaseAsset(server);
    const r1 = await downloader.downloadAssetFormat(asset, 'OBJ', dest, { storageRoot: storage });
    assert.equal(r1.ok, true, r1.error);
    assert.equal(r1.format, 'OBJ');
    assert.equal(r1.files.length, 3);
    assert.ok(fs.existsSync(path.join(dest, 'sofa.obj')));
    assert.ok(fs.existsSync(path.join(dest, 'sofa.mtl')));
    assert.ok(fs.existsSync(path.join(dest, 'boucle_alb.jpg')), 'textures extracted next to OBJ');
    assert.equal(fs.existsSync(path.join(dest, 'sofa_textures_2k.zip')), false, 'texture zip removed after extraction');
    assert.equal(r1.files.find((f) => f.role === 'textures').extracted.length, 1);
    assert.equal(fs.existsSync(path.join(dest, 'README.txt')), false, 'non-image files from the texture zip are dropped');
    assert.equal(r1.mainFile, path.join(dest, 'sofa.obj'));
    const attr = fs.readFileSync(path.join(dest, 'ATTRIBUTION.txt'), 'utf8');
    assert.ok(attr.includes('CC BY 4.0') && attr.includes('wine-cellar-cabinet-oak'));
    const meta = JSON.parse(fs.readFileSync(path.join(dest, 'dfreeland.json'), 'utf8'));
    assert.equal(meta.asset_id, 'wine-cellar-cabinet-oak');
    assert.equal(meta.license, 'CC BY 4.0');
    assert.equal(meta.files.length, 3);
    assert.equal(meta.files[0].sha256, crypto.createHash('sha256').update(OBJ).digest('hex'));
    const hitsAfterFirst = Object.keys(server.hits).reduce((s, k) => s + server.hits[k], 0);
    assert.equal(hitsAfterFirst, 3);

    const r2 = await downloader.downloadAssetFormat(asset, 'OBJ', dest, { storageRoot: storage });
    assert.equal(r2.ok, true);
    // OBJ + MTL come from the verified cache; the texture zip was removed after
    // extraction, so it is fetched again and re-extracted next to the model.
    assert.equal(r2.files.find((f) => f.role === 'model').cached, true);
    assert.equal(r2.files.find((f) => f.role === 'material').cached, true);
    assert.equal(r2.files.find((f) => f.role === 'textures').cached, false);
    const hitsAfterSecond = Object.keys(server.hits).reduce((s, k) => s + server.hits[k], 0);
    assert.equal(hitsAfterSecond, hitsAfterFirst + 1, 'only the extracted texture zip is re-fetched');
    assert.ok(fs.existsSync(path.join(dest, 'boucle_alb.jpg')));
  } finally {
    await server.close();
  }
});

test('downloader: SHA-256 mismatch rejects download', async () => {
  const server = await startServer({ '/obj': OBJ, '/mtl': MTL, '/tex': TEX_ZIP });
  const storage = tmpdir('dfvs-store-');
  const dest = path.join(tmpdir('dfvs-ws-'), 'bad-asset');
  try {
    const asset = makeReleaseAsset(server);
    asset.download.github_files.find((f) => f.format === 'OBJ').sha256 = 'a'.repeat(64);
    const r = await downloader.downloadAssetFormat(asset, 'OBJ', dest, { storageRoot: storage });
    assert.equal(r.ok, false);
    assert.match(r.error, /SHA-256 불일치/);
    assert.equal(fs.existsSync(path.join(dest, 'sofa.obj')), false);
  } finally {
    await server.close();
  }
});

test('downloader: web GLB records hash and detects changed remote content', async () => {
  let body = GLB;
  const server = await startServer({ '/webglb': () => body });
  const storage = tmpdir('dfvs-store-');
  const dest = path.join(tmpdir('dfvs-ws-'), 'vintage-lever-espresso-machine');
  try {
    const asset = makeWebAsset(server);
    const r1 = await downloader.downloadAssetFormat(asset, 'GLB', dest, { storageRoot: storage });
    assert.equal(r1.ok, true, r1.error);
    const rec1 = downloader.readVerifyRecord(storage, asset.id);
    const keys = Object.keys(rec1);
    assert.equal(keys.length, 1);
    assert.equal(rec1[keys[0]].sha256, crypto.createHash('sha256').update(GLB).digest('hex'));
    // same-size different content on the remote → rejected on re-download
    body = Buffer.concat([Buffer.from('glTF'), Buffer.alloc(64, 1), Buffer.from('binaryglb')]);
    fs.unlinkSync(path.join(dest, 'vintage-lever-espresso-machine.glb'));
    const r2 = await downloader.downloadAssetFormat(asset, 'GLB', dest, { storageRoot: storage });
    assert.equal(r2.ok, false);
    assert.match(r2.error, /SHA-256 불일치/);
  } finally {
    await server.close();
  }
});

test('downloader: fetchPreviewGlb prefers web GLB, verifies, caches', async () => {
  const server = await startServer({ '/webglb': GLB, '/glb': GLB });
  const storage = tmpdir('dfvs-store-');
  const previewDir = path.join(storage, 'preview');
  try {
    const asset = makeReleaseAsset(server);
    asset.download.web_glb_url = server.url('/webglb');
    asset.specs.web_glb_bytes = GLB.length;
    const r1 = await downloader.fetchPreviewGlb(asset, previewDir, { storageRoot: storage });
    assert.equal(r1.ok, true, r1.error);
    assert.equal(r1.cached, false);
    assert.equal(server.hits['/webglb'], 1);
    assert.equal(server.hits['/glb'] || 0, 0);
    assert.ok(fs.existsSync(path.join(previewDir, asset.id + '.glb')));
    const r2 = await downloader.fetchPreviewGlb(asset, previewDir, { storageRoot: storage });
    assert.equal(r2.ok, true);
    assert.equal(r2.cached, true);
    assert.equal(server.hits['/webglb'], 1);
    // wrong declared size → rejected
    asset.specs.web_glb_bytes = GLB.length + 10;
    fs.unlinkSync(path.join(previewDir, asset.id + '.glb'));
    const r3 = await downloader.fetchPreviewGlb(asset, previewDir, { storageRoot: storage });
    assert.equal(r3.ok, false);
    assert.match(r3.error, /크기 불일치/);
  } finally {
    await server.close();
  }
});
