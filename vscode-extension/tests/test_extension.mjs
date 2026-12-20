// Extension tests with a fake `vscode` module (no VS Code binary needed).
//   node --test vscode-extension/tests/test_extension.mjs
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import http from 'node:http';
import zlib from 'node:zlib';
import crypto from 'node:crypto';
import { fileURLToPath } from 'node:url';
import Module from 'node:module';
import { createRequire } from 'node:module';

const require = createRequire(import.meta.url);
const __dirname = path.dirname(fileURLToPath(import.meta.url));
const EXT_DIR = path.resolve(__dirname, '..');
const REPO_DIR = path.resolve(EXT_DIR, '..');
const stub = require('./vscode_stub.cjs');

// Route require('vscode') to the fake module before loading extension.js.
const origLoad = Module._load;
Module._load = function (request, parent, isMain) {
  if (request === 'vscode') return stub.vscode;
  return origLoad.apply(this, arguments);
};
const ext = require('../extension.js');
const catalog = require('../lib/catalog.js');

const catalogText = fs.readFileSync(path.join(REPO_DIR, 'api', 'v1', 'assets.json'), 'utf8');
const data = catalog.parseCatalog(catalogText);
const byId = (id) => data.assets.find((a) => a.id === id);

function tmpdir(prefix) { return fs.mkdtempSync(path.join(os.tmpdir(), prefix)); }

function buildZip(entries) {
  const chunks = [];
  const central = [];
  let offset = 0;
  const names = Object.keys(entries);
  for (const name of names) {
    const nameBuf = Buffer.from(name, 'utf8');
    const raw = Buffer.from(entries[name]);
    const comp = zlib.deflateRawSync(raw);
    const local = Buffer.alloc(30);
    local.writeUInt32LE(0x04034b50, 0);
    local.writeUInt16LE(20, 4);
    local.writeUInt16LE(8, 8);
    local.writeUInt32LE(comp.length, 18);
    local.writeUInt32LE(raw.length, 22);
    local.writeUInt16LE(nameBuf.length, 26);
    chunks.push(local, nameBuf, comp);
    const cen = Buffer.alloc(46);
    cen.writeUInt32LE(0x02014b50, 0);
    cen.writeUInt16LE(20, 4);
    cen.writeUInt16LE(20, 6);
    cen.writeUInt16LE(8, 10);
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
      const p = req.url.split('?')[0];
      hits[p] = (hits[p] || 0) + 1;
      let route = routes[p];
      if (typeof route === 'function') route = route(req);
      if (route === undefined || route === null) { res.writeHead(404, { 'Content-Length': 0 }); res.end(); return; }
      if (route.status) { res.writeHead(route.status, { 'Content-Length': 0 }); res.end(); return; }
      const body = Buffer.isBuffer(route) ? route : Buffer.from(route);
      res.writeHead(200, { 'Content-Type': 'application/octet-stream', 'Content-Length': body.length });
      res.end(body);
    });
    server.listen(0, '127.0.0.1', () => {
      const port = server.address().port;
      resolve({ hits, url: (p) => `http://127.0.0.1:${port}${p}`, close: () => new Promise((r) => server.close(r)) });
    });
  });
}

const OBJ = Buffer.from('o cube\nv 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n');
const MTL = Buffer.from('newmtl mat\nmap_Kd boucle_alb.jpg\n');
const TEX_ZIP = buildZip({ 'boucle_alb.jpg': Buffer.alloc(1024, 0x4a) });
const GLB = Buffer.concat([Buffer.from('glTF'), Buffer.alloc(64, 0), Buffer.from('binaryglb')]);

function mkEntry(server, format, filename, body, urlPath, sha) {
  return {
    format, filename, bytes: body.length,
    sha256: sha || crypto.createHash('sha256').update(body).digest('hex'),
    url: server.url(urlPath)
  };
}

function releaseAsset(server) {
  const a = JSON.parse(JSON.stringify(byId('wine-cellar-cabinet-oak')));
  a.download.github_files = [
    mkEntry(server, 'GLB', 'sofa.glb', GLB, '/glb'),
    mkEntry(server, 'OBJ', 'sofa.obj', OBJ, '/obj'),
    mkEntry(server, 'MTL', 'sofa.mtl', MTL, '/mtl'),
    mkEntry(server, 'TEXTURE_2K', 'sofa_textures_2k.zip', TEX_ZIP, '/tex'),
    mkEntry(server, 'STL', 'sofa.stl', Buffer.from('solid x\nendsolid x\n'), '/stl')
  ];
  a.download.web_glb_url = server.url('/webglb');
  a.specs.web_glb_bytes = GLB.length;
  return a;
}

function makeContext(storageDir) {
  return {
    extensionUri: stub.FakeUri.file(EXT_DIR),
    globalStorageUri: stub.FakeUri.file(storageDir),
    subscriptions: []
  };
}

function makeEditor(fsPath) {
  const ed = {
    document: { uri: { fsPath, scheme: 'file' } },
    selection: { active: { line: 10, character: 0 } },
    inserted: null,
    edit: async (cb) => { cb({ insert: (_pos, text) => { ed.inserted = text; } }); return true; }
  };
  return ed;
}

const last = (webview) => webview.messages[webview.messages.length - 1];

// ---------------------------------------------------------------------------
test('activate registers commands + activity bar view, openBrowser creates a panel', () => {
  stub.reset(EXT_DIR);
  const ctx = makeContext(tmpdir('dfvs-store-'));
  const api = ext.activate(ctx);
  assert.ok(api.state instanceof ext.ExtensionState);
  assert.deepEqual(Object.keys(stub.state.commands).sort(), ['3dfreeland.openBrowser', '3dfreeland.refreshCatalog', '3dfreeland.searchAssets']);
  assert.ok(stub.state.viewProviders['3dfreeland.browser']);
  const panel = stub.state.commands['3dfreeland.openBrowser']();
  assert.equal(stub.state.panels.length, 1);
  assert.equal(panel.title, '3DFreeland — Free 3D Assets');
  const html = panel.webview.html;
  assert.ok(html.includes('Content-Security-Policy'));
  assert.ok(html.includes("script-src https://webview.test"));
  assert.ok(html.includes('img-src https://webview.test https://raw.githubusercontent.com data:'));
  assert.ok(html.includes('https://webview.test/media/browser.css'));
  assert.ok(html.includes('https://webview.test/media/browser.js'));
  assert.ok(html.includes('https://webview.test/media/preview3d.js'));
  assert.ok(!html.includes('{{'), 'no template placeholders left');
  assert.ok(panel.webview.options.enableScripts);
  // reveal on second call
  stub.state.commands['3dfreeland.openBrowser']();
  assert.equal(stub.state.panels.length, 1);
  assert.equal(panel.revealed, 1);
  panel.dispose();
  ext.deactivate();
});

test('resolveWebviewView attaches the webview view provider', () => {
  stub.reset(EXT_DIR);
  const ctx = makeContext(tmpdir('dfvs-store-'));
  const api = ext.activate(ctx);
  const provider = stub.state.viewProviders['3dfreeland.browser'];
  const webview = new stub.FakeWebview(EXT_DIR);
  provider.resolveWebviewView({ webview });
  assert.ok(webview.html.includes('https://webview.test/media/browser.js'));
  assert.equal(webview.options.enableScripts, true);
  assert.equal(webview._listeners.length, 1);
  ext.deactivate();
});

test('ready → network catalog, cached on disk, second ready uses cache', async () => {
  stub.reset(EXT_DIR);
  const storage = tmpdir('dfvs-store-');
  const server = await startServer({ '/catalog': catalogText });
  try {
    stub.state.config['3dfreeland.catalogUrl'] = server.url('/catalog');
    const ctx = makeContext(storage);
    const state = new ext.ExtensionState(ctx);
    const webview = new stub.FakeWebview(EXT_DIR);
    const res = await ext.handleMessage({ type: 'ready' }, webview, state);
    assert.equal(res.source, 'network');
    const msg = last(webview);
    assert.equal(msg.type, 'catalog');
    assert.equal(msg.source, 'network');
    assert.equal(catalog.parseCatalog(msg.text).assets.length, data.assets.length);
    assert.ok(msg.meta.fetched_at);
    assert.ok(fs.existsSync(path.join(storage, 'catalog', 'assets.json')));
    assert.ok(fs.existsSync(path.join(storage, 'catalog', 'assets.meta.json')));
    assert.equal(server.hits['/catalog'], 1);

    const webview2 = new stub.FakeWebview(EXT_DIR);
    const res2 = await ext.handleMessage({ type: 'ready' }, webview2, state);
    assert.equal(res2.source, 'cache');
    assert.equal(server.hits['/catalog'], 1, 'fresh cache avoids another network request');
    assert.equal(state.catalogData.assets.length, data.assets.length);
  } finally {
    await server.close();
  }
});

test('stale cache + network failure → falls back to cache with error', async () => {
  stub.reset(EXT_DIR);
  const storage = tmpdir('dfvs-store-');
  const server = await startServer({ '/catalog': { status: 503 } });
  try {
    stub.state.config['3dfreeland.catalogUrl'] = server.url('/catalog');
    const ctx = makeContext(storage);
    const state = new ext.ExtensionState(ctx);
    state.saveCatalog(catalogText);
    fs.writeFileSync(path.join(storage, 'catalog', 'assets.meta.json'), JSON.stringify({ fetched_at: '2020-01-01T00:00:00.000Z', count: 284 }), 'utf8');
    const webview = new stub.FakeWebview(EXT_DIR);
    const res = await ext.handleMessage({ type: 'ready' }, webview, state);
    assert.equal(res.source, 'cache');
    assert.match(res.error, /HTTP 503/);
    const msg = last(webview);
    assert.equal(msg.source, 'cache');
    assert.equal(msg.stale, true);
    assert.equal(msg.text, catalogText);
    assert.equal(server.hits['/catalog'], 1);
    // refresh forces a network attempt even for a fresh cache
    state.saveCatalog(catalogText);
    const webview2 = new stub.FakeWebview(EXT_DIR);
    const res2 = await ext.handleMessage({ type: 'refresh' }, webview2, state);
    assert.equal(res2.source, 'cache');
    assert.equal(server.hits['/catalog'], 2);
  } finally {
    await server.close();
  }
});

test('pendingSelect is delivered after the catalog message', async () => {
  stub.reset(EXT_DIR);
  const storage = tmpdir('dfvs-store-');
  const server = await startServer({ '/catalog': catalogText });
  try {
    stub.state.config['3dfreeland.catalogUrl'] = server.url('/catalog');
    const ctx = makeContext(storage);
    const state = new ext.ExtensionState(ctx);
    state.pendingSelect = 'modern-fabric-3seat-sofa';
    const webview = new stub.FakeWebview(EXT_DIR);
    await ext.handleMessage({ type: 'ready' }, webview, state);
    const types = webview.messages.map((m) => m.type);
    assert.deepEqual(types, ['catalog', 'select']);
    assert.equal(webview.messages[1].id, 'modern-fabric-3seat-sofa');
    assert.equal(state.pendingSelect, null);
  } finally {
    await server.close();
  }
});

test('preview: downloads & verifies web GLB and returns a webview URI', async () => {
  stub.reset(EXT_DIR);
  const storage = tmpdir('dfvs-store-');
  const server = await startServer({ '/catalog': catalogText, '/webglb': GLB, '/glb': GLB });
  try {
    stub.state.config['3dfreeland.catalogUrl'] = server.url('/catalog');
    const ctx = makeContext(storage);
    const state = new ext.ExtensionState(ctx);
    await ext.handleMessage({ type: 'ready' }, new stub.FakeWebview(EXT_DIR), state);
    // swap the catalog's asset download URLs to the local server
    state.catalogData.assets = state.catalogData.assets.map((a) => {
      if (a.id === 'wine-cellar-cabinet-oak') return releaseAsset(server);
      return a;
    });
    const webview = new stub.FakeWebview(EXT_DIR);
    await ext.handleMessage({ type: 'preview', id: 'wine-cellar-cabinet-oak' }, webview, state);
    const types = webview.messages.map((m) => m.type);
    assert.ok(types.includes('busy'));
    const ready = webview.messages.find((m) => m.type === 'previewReady');
    assert.ok(ready, JSON.stringify(webview.messages));
    assert.ok(ready.uri.startsWith('https://webview.test/'));
    assert.ok(ready.uri.includes('preview/wine-cellar-cabinet-oak.glb'));
    assert.equal(ready.bytes, GLB.length);
    assert.ok(fs.existsSync(path.join(storage, 'preview', 'wine-cellar-cabinet-oak.glb')));
    assert.equal(server.hits['/webglb'], 1);
    // unknown asset → previewError
    await ext.handleMessage({ type: 'preview', id: 'no-such-asset' }, webview, state);
    assert.equal(last(webview).type, 'previewError');
  } finally {
    await server.close();
  }
});

test('download: OBJ+MTL+textures into workspace, metadata files, relative paths', async () => {
  stub.reset(EXT_DIR);
  const storage = tmpdir('dfvs-store-');
  const wsDir = tmpdir('dfvs-ws-');
  stub.state.workspaceFolders = [{ uri: { fsPath: wsDir } }];
  const server = await startServer({ '/catalog': catalogText, '/obj': OBJ, '/mtl': MTL, '/tex': TEX_ZIP, '/glb': GLB, '/webglb': GLB, '/stl': Buffer.from('solid x\nendsolid x\n') });
  try {
    stub.state.config['3dfreeland.catalogUrl'] = server.url('/catalog');
    const state = new ext.ExtensionState(makeContext(storage));
    await ext.handleMessage({ type: 'ready' }, new stub.FakeWebview(EXT_DIR), state);
    state.catalogData.assets = state.catalogData.assets.map((a) => (a.id === 'wine-cellar-cabinet-oak' ? releaseAsset(server) : a));
    const webview = new stub.FakeWebview(EXT_DIR);
    await ext.handleMessage({ type: 'download', id: 'wine-cellar-cabinet-oak', format: 'OBJ' }, webview, state);
    const done = webview.messages.find((m) => m.type === 'downloadDone');
    assert.ok(done, JSON.stringify(webview.messages.map((m) => m.type)));
    assert.equal(done.format, 'OBJ');
    assert.equal(done.relativeDir, '3dfreeland-assets/wine-cellar-cabinet-oak');
    assert.equal(done.mainFile, '3dfreeland-assets/wine-cellar-cabinet-oak/sofa.obj');
    const destDir = path.join(wsDir, '3dfreeland-assets', 'wine-cellar-cabinet-oak');
    assert.ok(fs.existsSync(path.join(destDir, 'sofa.obj')));
    assert.ok(fs.existsSync(path.join(destDir, 'sofa.mtl')));
    assert.ok(fs.existsSync(path.join(destDir, 'boucle_alb.jpg')));
    assert.ok(fs.existsSync(path.join(destDir, 'ATTRIBUTION.txt')));
    assert.ok(fs.existsSync(path.join(destDir, 'dfreeland.json')));
    assert.ok(webview.messages.some((m) => m.type === 'downloadProgress' && m.phase === 'verified'));
    assert.equal(state.lastDownload.get('wine-cellar-cabinet-oak').format, 'OBJ');

    // custom download folder setting
    stub.state.config['3dfreeland.downloadFolder'] = 'public/models';
    const webview2 = new stub.FakeWebview(EXT_DIR);
    await ext.handleMessage({ type: 'download', id: 'wine-cellar-cabinet-oak', format: 'GLB' }, webview2, state);
    const done2 = webview2.messages.find((m) => m.type === 'downloadDone');
    assert.equal(done2.relativeDir, 'public/models/wine-cellar-cabinet-oak');
    assert.ok(fs.existsSync(path.join(wsDir, 'public', 'models', 'wine-cellar-cabinet-oak', 'sofa.glb')));

    // no workspace → clear error
    stub.state.workspaceFolders = [];
    const webview3 = new stub.FakeWebview(EXT_DIR);
    await ext.handleMessage({ type: 'download', id: 'wine-cellar-cabinet-oak', format: 'GLB' }, webview3, state);
    const err = last(webview3);
    assert.equal(err.type, 'downloadError');
    assert.match(err.error, /폴더/);

    // unknown asset
    await ext.handleMessage({ type: 'download', id: 'nope', format: 'GLB' }, webview3, state);
    assert.match(last(webview3).error, /에셋을 찾을 수 없습니다/);
  } finally {
    await server.close();
  }
});

test('insertSnippet: after download inserts relative-path code with attribution into the active editor', async () => {
  stub.reset(EXT_DIR);
  const storage = tmpdir('dfvs-store-');
  const wsDir = tmpdir('dfvs-ws-');
  fs.mkdirSync(path.join(wsDir, 'src'), { recursive: true });
  stub.state.workspaceFolders = [{ uri: { fsPath: wsDir } }];
  const server = await startServer({ '/catalog': catalogText, '/obj': OBJ, '/mtl': MTL, '/tex': TEX_ZIP, '/glb': GLB, '/webglb': GLB, '/stl': Buffer.from('solid x\nendsolid x\n') });
  try {
    stub.state.config['3dfreeland.catalogUrl'] = server.url('/catalog');
    const state = new ext.ExtensionState(makeContext(storage));
    await ext.handleMessage({ type: 'ready' }, new stub.FakeWebview(EXT_DIR), state);
    state.catalogData.assets = state.catalogData.assets.map((a) => (a.id === 'wine-cellar-cabinet-oak' ? releaseAsset(server) : a));
    await ext.handleMessage({ type: 'download', id: 'wine-cellar-cabinet-oak', format: 'GLB' }, new stub.FakeWebview(EXT_DIR), state);

    const editor = makeEditor(path.join(wsDir, 'src', 'main.js'));
    stub.state.activeTextEditor = editor;
    const webview = new stub.FakeWebview(EXT_DIR);
    const res = await ext.handleMessage({ type: 'insertSnippet', id: 'wine-cellar-cabinet-oak', framework: 'three', format: 'GLB' }, webview, state);
    assert.equal(res.ok, true, res.error);
    assert.equal(res.inserted, true);
    assert.equal(res.filePath, '../3dfreeland-assets/wine-cellar-cabinet-oak/sofa.glb');
    assert.ok(editor.inserted.includes('License: CC BY 4.0'));
    assert.ok(editor.inserted.includes('attribution required'));
    assert.ok(editor.inserted.includes("loader.load('../3dfreeland-assets/wine-cellar-cabinet-oak/sofa.glb'"));
    assert.ok(editor.inserted.includes('GLTFLoader'));
    const done = last(webview);
    assert.equal(done.type, 'snippetDone');
    assert.equal(done.framework, 'three');

    // React Three Fiber into a TSX file
    const tsx = makeEditor(path.join(wsDir, 'src', 'Scene.tsx'));
    stub.state.activeTextEditor = tsx;
    const res2 = await ext.handleMessage({ type: 'insertSnippet', id: 'wine-cellar-cabinet-oak', framework: 'r3f', format: 'GLB' }, webview, state);
    assert.equal(res2.ok, true);
    assert.equal(res2.language, 'typescriptreact');
    assert.ok(tsx.inserted.includes("useGLTF('../3dfreeland-assets/wine-cellar-cabinet-oak/sofa.glb')"));

    // unsupported framework/format combination → snippetError, nothing inserted
    const htmlEd = makeEditor(path.join(wsDir, 'src', 'index.html'));
    stub.state.activeTextEditor = htmlEd;
    const res3 = await ext.handleMessage({ type: 'insertSnippet', id: 'wine-cellar-cabinet-oak', framework: 'model-viewer', format: 'OBJ' }, webview, state);
    assert.equal(res3.ok, false);
    assert.match(res3.error, /model-viewer/);
    assert.equal(htmlEd.inserted, null);
    assert.equal(last(webview).type, 'snippetError');

    // no active editor → opens an untitled document with the snippet
    stub.state.activeTextEditor = undefined;
    const res4 = await ext.handleMessage({ type: 'insertSnippet', id: 'wine-cellar-cabinet-oak', framework: 'model-viewer', format: 'GLB' }, webview, state);
    assert.equal(res4.ok, true);
    assert.equal(res4.openedNewDocument, true);
    assert.equal(stub.state.openedDocs.length, 1);
    assert.ok(stub.state.openedDocs[0].content.includes('<model-viewer'));
    assert.equal(stub.state.shownDocs.length, 1);
    assert.equal(last(webview).type, 'snippetDone');
  } finally {
    await server.close();
  }
});

test('insertSnippet: without prior download uses default path + warning; default folder is respected', async () => {
  stub.reset(EXT_DIR);
  const storage = tmpdir('dfvs-store-');
  const wsDir = tmpdir('dfvs-ws-');
  stub.state.workspaceFolders = [{ uri: { fsPath: wsDir } }];
  const server = await startServer({ '/catalog': catalogText });
  try {
    stub.state.config['3dfreeland.catalogUrl'] = server.url('/catalog');
    const state = new ext.ExtensionState(makeContext(storage));
    await ext.handleMessage({ type: 'ready' }, new stub.FakeWebview(EXT_DIR), state);
    const editor = makeEditor(path.join(wsDir, 'main.js'));
    stub.state.activeTextEditor = editor;
    const webview = new stub.FakeWebview(EXT_DIR);
    const res = await ext.handleMessage({ type: 'insertSnippet', id: 'wine-cellar-cabinet-oak', framework: 'three', format: 'GLB' }, webview, state);
    assert.equal(res.ok, true);
    assert.equal(res.filePath, '3dfreeland-assets/wine-cellar-cabinet-oak/furniture-14-wine-cellar-cabinet-oak.glb');
    assert.ok(res.warnings.length === 1 && res.warnings[0].includes('기본 경로'));
    assert.ok(editor.inserted.includes("'./3dfreeland-assets/wine-cellar-cabinet-oak/furniture-14-wine-cellar-cabinet-oak.glb'"));
  } finally {
    await server.close();
  }
});

test('quickSearch command: input → Quick Pick → browser panel with pending selection', async () => {
  stub.reset(EXT_DIR);
  const storage = tmpdir('dfvs-store-');
  const server = await startServer({ '/catalog': catalogText });
  try {
    stub.state.config['3dfreeland.catalogUrl'] = server.url('/catalog');
    const ctx = makeContext(storage);
    const api = ext.activate(ctx);
    await ext.handleMessage({ type: 'ready' }, new stub.FakeWebview(EXT_DIR), api.state);
    stub.state.inputBoxResult = '소파';
    stub.state.quickPickResult = undefined;
    const cancelled = await stub.state.commands['3dfreeland.searchAssets']();
    assert.equal(cancelled, null);
    const items = stub.state.lastQuickPickItems;
    assert.ok(items.length > 0 && items.length <= 30);
    assert.ok(items[0].label.includes('소파') || items.some((i) => i.assetId === 'modern-fabric-3seat-sofa'));
    assert.ok(items.every((i) => i.assetId && i.description.includes('tris')));
    stub.state.quickPickResult = items.find((i) => i.assetId === 'modern-fabric-3seat-sofa') || items[0];
    const picked = await stub.state.commands['3dfreeland.searchAssets']();
    assert.equal(picked, stub.state.quickPickResult.assetId);
    assert.equal(stub.state.panels.length, 1);
    assert.equal(api.state.pendingSelect, picked);
    stub.state.commands['3dfreeland.openBrowser']();
    ext.deactivate();
  } finally {
    await server.close();
  }
});

test('openPage / reveal messages and refreshCatalog command', async () => {
  stub.reset(EXT_DIR);
  const storage = tmpdir('dfvs-store-');
  const server = await startServer({ '/catalog': catalogText });
  try {
    stub.state.config['3dfreeland.catalogUrl'] = server.url('/catalog');
    const state = new ext.ExtensionState(makeContext(storage));
    await ext.handleMessage({ type: 'ready' }, new stub.FakeWebview(EXT_DIR), state);
    const webview = new stub.FakeWebview(EXT_DIR);
    await ext.handleMessage({ type: 'openPage', id: 'wine-cellar-cabinet-oak' }, webview, state);
    assert.ok(stub.state.opened[0].includes('/model/wine-cellar-cabinet-oak'));
    await ext.handleMessage({ type: 'reveal', dir: storage }, webview, state);
    assert.equal(stub.state.executedCommands[0][0], 'revealFileInOS');
    // refreshCatalog command
    stub.state.commands = {};
    const api = ext.activate(makeContext(tmpdir('dfvs-store2-')));
    const fresh = await stub.state.commands['3dfreeland.refreshCatalog']();
    assert.equal(fresh.data.assets.length, data.assets.length);
    assert.ok(stub.state.lastStatusBar.includes('새로고침 완료'));
    // invalid message ignored
    assert.equal(await ext.handleMessage(null, webview, state), null);
    assert.equal(await ext.handleMessage({ type: 'whatever' }, webview, state), null);
    ext.deactivate();
  } finally {
    await server.close();
  }
});
