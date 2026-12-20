'use strict';
/*
 * 3DFreeland Free 3D Assets — VS Code extension (v1.0.0).
 *
 * Commands:
 *   3DFreeland: Open Asset Browser    — full webview panel (search, 3D preview, download, snippets)
 *   3DFreeland: Search Assets...      — Quick Pick search from the command palette
 *   3DFreeland: Refresh Catalog       — re-fetch api/v1/assets.json into the offline cache
 *
 * Sidebar: Activity Bar "3DFreeland" → 3D Assets webview view (same UI as the panel).
 *
 * Zero npm dependencies: Node built-ins + vscode API only.
 */

const vscode = require('vscode');
const path = require('path');
const fs = require('fs');
const catalog = require('./lib/catalog');
const snippets = require('./lib/snippets');
const downloader = require('./lib/downloader');

const VIEW_ID = '3dfreeland.browser';
const PANEL_TYPE = '3dfreeland.browserPanel';
const STALE_MS = 24 * 60 * 60 * 1000;
const PLUGIN_VERSION = '1.0.0';

// ---------------------------------------------------------------------------
//  Extension state: catalog cache, active webviews, last downloads
// ---------------------------------------------------------------------------
class ExtensionState {
  constructor(context) {
    this.context = context;
    this.storageRoot = context.globalStorageUri.fsPath;
    this.views = new Set();
    this.catalogText = '';
    this.catalogData = null;
    this.catalogMeta = {};
    this.pendingSelect = null;
    this.lastDownload = new Map();
    this.fetching = null;
  }

  config(key, fallback) {
    try {
      const v = vscode.workspace.getConfiguration('3dfreeland').get(key);
      return v === undefined || v === null || v === '' ? fallback : v;
    } catch (e) {
      return fallback;
    }
  }

  catalogUrl() { return this.config('catalogUrl', catalog.API_URL); }
  downloadFolder() { return this.config('downloadFolder', '3dfreeland-assets'); }

  cacheFile(name) {
    return path.join(this.storageRoot, 'catalog', name);
  }

  loadCachedCatalog() {
    try {
      const textPath = this.cacheFile('assets.json');
      if (!fs.existsSync(textPath)) return null;
      const text = fs.readFileSync(textPath, 'utf8');
      const data = catalog.parseCatalog(text);
      if (!data) return null;
      let meta = {};
      try {
        const metaPath = this.cacheFile('assets.meta.json');
        if (fs.existsSync(metaPath)) meta = JSON.parse(fs.readFileSync(metaPath, 'utf8')) || {};
      } catch (e) { meta = {}; }
      this.catalogText = text;
      this.catalogData = data;
      this.catalogMeta = meta;
      return { text, data, meta };
    } catch (e) {
      return null;
    }
  }

  saveCatalog(text) {
    const data = catalog.parseCatalog(text);
    if (!data) return null;
    const dir = path.join(this.storageRoot, 'catalog');
    fs.mkdirSync(dir, { recursive: true });
    fs.writeFileSync(this.cacheFile('assets.json'), text, 'utf8');
    const meta = {
      url: this.catalogUrl(),
      fetched_at: new Date().toISOString(),
      count: catalog.count(data),
      extension_version: PLUGIN_VERSION
    };
    fs.writeFileSync(this.cacheFile('assets.meta.json'), JSON.stringify(meta, null, 1), 'utf8');
    this.catalogText = text;
    this.catalogData = data;
    this.catalogMeta = meta;
    return { text, data, meta };
  }

  isStale(meta) {
    const t = Date.parse((meta && meta.fetched_at) || '');
    if (!Number.isFinite(t)) return true;
    return (Date.now() - t) > STALE_MS;
  }

  async fetchCatalogFromNetwork() {
    if (this.fetching) return this.fetching;
    this.fetching = (async () => {
      const res = await downloader.httpGet(this.catalogUrl(), { timeoutMs: 60000 });
      const text = res.body.toString('utf8');
      const saved = this.saveCatalog(text);
      if (!saved) throw new Error('카탈로그 JSON 형식이 올바르지 않습니다');
      return saved;
    })();
    try {
      return await this.fetching;
    } finally {
      this.fetching = null;
    }
  }

  async ensureCatalog(force) {
    const cached = this.loadCachedCatalog();
    if (!force && cached && !this.isStale(cached.meta)) {
      return { text: cached.text, data: cached.data, meta: cached.meta, source: 'cache', error: '', stale: false };
    }
    try {
      const fresh = await this.fetchCatalogFromNetwork();
      return { text: fresh.text, data: fresh.data, meta: fresh.meta, source: 'network', error: '', stale: false };
    } catch (e) {
      if (cached) {
        return { text: cached.text, data: cached.data, meta: cached.meta, source: 'cache', error: e.message, stale: this.isStale(cached.meta) };
      }
      throw e;
    }
  }

  assetById(id) {
    if (!this.catalogData) this.loadCachedCatalog();
    return catalog.findById(this.catalogData, id);
  }

  trackWebview(webview) {
    this.views.add(webview);
    try {
      webview.onDidDispose(() => this.views.delete(webview));
    } catch (e) { /* fake webviews in tests may not implement onDidDispose */ }
  }

  broadcast(message) {
    for (const w of Array.from(this.views)) {
      try { w.postMessage(message); } catch (e) { /* ignore closed webviews */ }
    }
  }
}

// ---------------------------------------------------------------------------
//  Webview HTML
// ---------------------------------------------------------------------------
function buildWebviewHtml(webview, context) {
  const mediaRoot = context.extensionUri;
  const mediaDir = path.join(context.extensionUri.fsPath, 'media');
  const uri = (rel) => {
    const base = vscode.Uri.joinPath(mediaRoot, 'media');
    const parts = rel.split('/');
    let u = base;
    for (const part of parts) u = vscode.Uri.joinPath(u, part);
    return webview.asWebviewUri(u).toString();
  };
  const csp = [
    "default-src 'none'",
    'img-src ' + webview.cspSource + ' https://raw.githubusercontent.com data:',
    "style-src " + webview.cspSource + " 'unsafe-inline'",
    'script-src ' + webview.cspSource,
    'connect-src ' + webview.cspSource + ' https://raw.githubusercontent.com',
    'font-src ' + webview.cspSource
  ].join('; ') + ';';
  const template = fs.readFileSync(path.join(mediaDir, 'browser.html'), 'utf8');
  return template
    .replace(/\{\{csp\}\}/g, csp)
    .replace(/\{\{cssUri\}\}/g, uri('browser.css'))
    .replace(/\{\{previewJsUri\}\}/g, uri('preview3d.js'))
    .replace(/\{\{browserJsUri\}\}/g, uri('browser.js'));
}

// ---------------------------------------------------------------------------
//  Webview message handling
// ---------------------------------------------------------------------------
function postTo(webview, message) {
  try { webview.postMessage(message); } catch (e) { /* webview disposed */ }
}

async function sendCatalog(webview, state, force) {
  try {
    const cat = await state.ensureCatalog(!!force);
    postTo(webview, {
      type: 'catalog', text: cat.text, meta: cat.meta, source: cat.source, error: cat.error || '', stale: !!cat.stale
    });
    if (state.pendingSelect) {
      postTo(webview, { type: 'select', id: state.pendingSelect });
      state.pendingSelect = null;
    }
    return cat;
  } catch (e) {
    const cached = state.loadCachedCatalog();
    postTo(webview, {
      type: 'catalog', text: cached ? cached.text : '', meta: cached ? cached.meta : {},
      source: cached ? 'cache' : 'none', error: e.message || String(e), stale: true
    });
    return null;
  }
}

async function handlePreview(message, webview, state) {
  postTo(webview, { type: 'busy', id: message.id, action: 'preview', message: '3D 미리보기용 GLB 준비 중…' });
  const asset = state.assetById(message.id);
  if (!asset) {
    postTo(webview, { type: 'previewError', id: message.id, error: '에셋을 찾을 수 없습니다: ' + message.id });
    return null;
  }
  const dir = path.join(state.storageRoot, 'preview');
  const res = await downloader.fetchPreviewGlb(asset, dir, { storageRoot: state.storageRoot, httpOptions: { timeoutMs: 180000 } });
  if (!res.ok) {
    postTo(webview, { type: 'previewError', id: message.id, error: res.error });
    return null;
  }
  let uri;
  try {
    uri = webview.asWebviewUri(vscode.Uri.file(res.path)).toString();
  } catch (e) {
    postTo(webview, { type: 'previewError', id: message.id, error: '미리보기 URI를 만들 수 없습니다: ' + e.message });
    return null;
  }
  postTo(webview, {
    type: 'previewReady', id: message.id, uri, bytes: res.bytes, sha256: res.sha256, cached: !!res.cached
  });
  return res;
}

async function handleDownload(message, webview, state) {
  const id = message.id;
  const format = String(message.format || 'GLB').toUpperCase();
  const asset = state.assetById(id);
  if (!asset) {
    postTo(webview, { type: 'downloadError', id, format, error: '에셋을 찾을 수 없습니다: ' + id });
    return null;
  }
  const folders = vscode.workspace.workspaceFolders || [];
  if (!folders.length) {
    postTo(webview, { type: 'downloadError', id, format, error: '먼저 VS Code에서 폴더(워크스페이스)를 열어 주세요. 다운로드는 워크스페이스 폴더 안에 저장됩니다.' });
    return null;
  }
  const root = folders[0].uri.fsPath;
  const destDir = path.join(root, state.downloadFolder(), catalog.safeId(id));
  postTo(webview, { type: 'downloadStart', id, format });
  const res = await downloader.downloadAssetFormat(asset, format, destDir, {
    storageRoot: state.storageRoot,
    httpOptions: { timeoutMs: 300000 },
    progress: (p) => postTo(webview, Object.assign({ type: 'downloadProgress', id, format }, p))
  });
  if (!res.ok) {
    postTo(webview, { type: 'downloadError', id, format, error: res.error, warnings: res.warnings || [] });
    return res;
  }
  const rel = (abs) => path.relative(root, abs).split(path.sep).join('/');
  state.lastDownload.set(id, {
    dir: res.dir, mainAbs: res.mainFile, format: res.format,
    files: res.files.map((f) => ({ role: f.role, format: f.format, filename: f.filename, path: f.path }))
  });
  postTo(webview, {
    type: 'downloadDone', id, format: res.format, dir: res.dir, relativeDir: rel(res.dir),
    mainFile: res.mainFile ? rel(res.mainFile) : '',
    files: res.files.map((f) => ({
      role: f.role, format: f.format, filename: f.filename, bytes: f.bytes, sha256: f.sha256, cached: !!f.cached, extracted: f.extracted || null
    })),
    warnings: res.warnings || []
  });
  return res;
}

function defaultRelativePath(state, asset, format) {
  const options = catalog.downloadOptions(asset);
  const opt = options.find((o) => o.id === format) || options[0];
  if (!opt) return catalog.safeId(asset.id) + '.' + format.toLowerCase();
  const mainEntry = opt.files.find((f) => f.role === 'model' || f.role === 'extra') || opt.files[0];
  let filename = downloader.safeFilename(mainEntry.filename);
  if (filename === 'download') filename = catalog.safeId(asset.id) + '.' + format.toLowerCase();
  return state.downloadFolder() + '/' + catalog.safeId(asset.id) + '/' + filename;
}

async function handleInsertSnippet(message, state) {
  const asset = state.assetById(message.id);
  const framework = String(message.framework || 'three');
  const format = String(message.format || 'GLB').toUpperCase();
  if (!asset) return { ok: false, error: '에셋을 찾을 수 없습니다: ' + message.id };
  const summary = catalog.summaryOf(asset);
  const warnings = [];
  const editor = vscode.window.activeTextEditor || null;
  const folders = vscode.workspace.workspaceFolders || [];
  const dl = state.lastDownload.get(asset.id);

  let mainAbs = null;
  if (dl && dl.format === format) mainAbs = dl.mainAbs;
  if (!mainAbs) {
    const cand = path.join(folders.length ? folders[0].uri.fsPath : '', state.downloadFolder(), catalog.safeId(asset.id),
      path.basename(defaultRelativePath(state, asset, format)));
    if (folders.length && fs.existsSync(cand)) mainAbs = cand;
  }

  let filePath;
  if (mainAbs) {
    if (editor && editor.document && editor.document.uri && editor.document.uri.fsPath) {
      const editorDir = path.dirname(editor.document.uri.fsPath);
      filePath = path.relative(editorDir, mainAbs).split(path.sep).join('/');
      if (!filePath.startsWith('.')) filePath = './' + filePath;
    } else if (folders.length) {
      filePath = path.relative(folders[0].uri.fsPath, mainAbs).split(path.sep).join('/');
    } else {
      filePath = path.basename(mainAbs);
    }
  } else {
    filePath = defaultRelativePath(state, asset, format);
    warnings.push('아직 워크스페이스에 다운로드되지 않아 기본 경로(' + filePath + ')를 사용했습니다. 먼저 [워크스페이스에 다운로드]를 누르면 경로가 실제 파일에 맞춰집니다.');
  }

  const snip = snippets.generate(framework, { asset: summary, format, filePath });
  if (!snip) {
    const fw = snippets.frameworkById(framework);
    return {
      ok: false, framework, format, filePath,
      error: (fw ? fw.label : framework) + ' 코드 스니펫은 ' + format + ' 포맷을 지원하지 않습니다. GLB로 다운로드해 선택하거나 다른 프레임워크를 고르세요.'
    };
  }

  if (editor && editor.edit) {
    const inserted = await editor.edit((edit) => { edit.insert(editor.selection.active, snip.code + '\n'); });
    return {
      ok: !!inserted, inserted: !!inserted, framework, format, filePath, language: snip.language,
      warnings, code: snip.code, error: inserted ? '' : '에디터에 코드를 삽입하지 못했습니다.'
    };
  }
  const doc = await vscode.workspace.openTextDocument({ language: snip.language, content: snip.code + '\n' });
  await vscode.window.showTextDocument(doc, { preview: false });
  return {
    ok: true, inserted: false, openedNewDocument: true, framework, format, filePath, language: snip.language,
    warnings, code: snip.code, error: ''
  };
}

async function handleMessage(message, webview, state) {
  if (!message || typeof message !== 'object') return null;
  switch (message.type) {
    case 'ready':
      state.trackWebview(webview);
      return sendCatalog(webview, state, false);
    case 'refresh':
      return sendCatalog(webview, state, true);
    case 'preview':
      return handlePreview(message, webview, state);
    case 'download':
      return handleDownload(message, webview, state);
    case 'insertSnippet': {
      try {
        const res = await handleInsertSnippet(message, state);
        if (res.ok) postTo(webview, Object.assign({ type: 'snippetDone' }, res));
        else postTo(webview, Object.assign({ type: 'snippetError' }, res));
        return res;
      } catch (e) {
        const errRes = { ok: false, error: (e && e.message) || String(e) };
        postTo(webview, Object.assign({ type: 'snippetError', id: message.id, framework: message.framework, format: message.format }, errRes));
        return errRes;
      }
    }
    case 'openPage': {
      const asset = state.assetById(message.id);
      const url = asset ? catalog.pageUrlOf(asset) : String(message.url || '');
      if (/^https:\/\//.test(url)) vscode.env.openExternal(vscode.Uri.parse(url));
      return null;
    }
    case 'reveal': {
      const folder = message.dir || path.join(state.storageRoot, 'preview');
      try { await vscode.commands.executeCommand('revealFileInOS', vscode.Uri.file(folder)); } catch (e) { /* ignore */ }
      return null;
    }
    default:
      return null;
  }
}

// ---------------------------------------------------------------------------
//  Webview view provider + panel + commands
// ---------------------------------------------------------------------------
function attachWebview(webview, context, state) {
  state.trackWebview(webview);
  webview.options = {
    enableScripts: true,
    localResourceRoots: [vscode.Uri.joinPath(context.extensionUri, 'media')]
  };
  webview.html = buildWebviewHtml(webview, context);
  const sub = webview.onDidReceiveMessage((msg) => {
    handleMessage(msg, webview, state).catch((err) => {
      postTo(webview, { type: 'error', error: (err && err.message) || String(err) });
    });
  });
  if (sub && typeof sub.dispose === 'function' && context.subscriptions) context.subscriptions.push(sub);
}

class BrowserViewProvider {
  constructor(context, state) {
    this.context = context;
    this.state = state;
  }

  resolveWebviewView(webviewView) {
    attachWebview(webviewView.webview, this.context, this.state);
  }
}

let panelRef = null;

function openBrowserPanel(context, state, selectId) {
  if (selectId) state.pendingSelect = selectId;
  if (panelRef) {
    panelRef.reveal(vscode.ViewColumn.Beside, true);
    if (selectId) state.broadcast({ type: 'select', id: selectId });
    return panelRef;
  }
  const panel = vscode.window.createWebviewPanel(
    PANEL_TYPE, '3DFreeland — Free 3D Assets', vscode.ViewColumn.Beside,
    { enableScripts: true, retainContextWhenHidden: true, localResourceRoots: [vscode.Uri.joinPath(context.extensionUri, 'media')] }
  );
  panelRef = panel;
  attachWebview(panel.webview, context, state);
  if (typeof panel.onDidDispose === 'function') {
    panel.onDidDispose(() => { panelRef = null; });
  }
  return panel;
}

async function quickSearch(context, state) {
  const query = await vscode.window.showInputBox({
    title: '3DFreeland 에셋 검색',
    placeHolder: '한글/영어 키워드 (예: 소파, sofa, CNC 밀링, 창고)',
    prompt: '284+종 무료 3D 에셋 (CC BY 4.0)'
  });
  if (query === undefined) return null;
  let cat;
  try {
    cat = await state.ensureCatalog(false);
  } catch (e) {
    vscode.window.showErrorMessage('3DFreeland 카탈로그를 불러오지 못했습니다: ' + e.message);
    return null;
  }
  const hits = catalog.searchAssets(cat.data.assets, query, '', 'relevance', 30);
  if (!hits.length) {
    vscode.window.showInformationMessage('3DFreeland: "' + query + '" 검색 결과가 없습니다.');
    return null;
  }
  const items = hits.map((a) => {
    const s = catalog.summaryOf(a);
    return {
      label: s.title_ko || s.title_en,
      description: [s.category_ko, s.triangles.toLocaleString('ko-KR') + ' tris', s.download_options.map((o) => o.id).join('/')].join(' · '),
      detail: s.title_en + ' — ' + s.license_id,
      assetId: s.id
    };
  });
  const picked = await vscode.window.showQuickPick(items, { title: '3DFreeland 에셋', placeHolder: '에셋을 선택하면 브라우저에서 열립니다', matchOnDescription: true, matchOnDetail: true });
  if (!picked) return null;
  openBrowserPanel(context, state, picked.assetId);
  return picked.assetId;
}

function activate(context) {
  const state = new ExtensionState(context);
  context.subscriptions.push(
    vscode.window.registerWebviewViewProvider(VIEW_ID, new BrowserViewProvider(context, state)),
    vscode.commands.registerCommand('3dfreeland.openBrowser', () => openBrowserPanel(context, state)),
    vscode.commands.registerCommand('3dfreeland.searchAssets', () => quickSearch(context, state)),
    vscode.commands.registerCommand('3dfreeland.refreshCatalog', async () => {
      try {
        const fresh = await state.fetchCatalogFromNetwork();
        state.broadcast({ type: 'catalog', text: fresh.text, meta: fresh.meta, source: 'network', error: '', stale: false });
        vscode.window.setStatusBarMessage('3DFreeland: 카탈로그 ' + catalog.count(fresh.data) + '종 새로고침 완료', 4000);
        return fresh;
      } catch (e) {
        vscode.window.showErrorMessage('3DFreeland 카탈로그 새로고침 실패: ' + e.message);
        return null;
      }
    })
  );
  return { state };
}

function deactivate() {
  panelRef = null;
}

module.exports = {
  activate, deactivate, ExtensionState, buildWebviewHtml, handleMessage, handlePreview,
  handleDownload, handleInsertSnippet, openBrowserPanel, quickSearch, defaultRelativePath
};
