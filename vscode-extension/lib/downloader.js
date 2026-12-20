'use strict';
/*
 * Download + verify (byte size / SHA-256) + ZIP extraction + workspace helpers
 * for the 3DFreeland VS Code extension. Node built-ins only (no dependencies).
 */

const fs = require('fs');
const path = require('path');
const https = require('https');
const http = require('http');
const crypto = require('crypto');
const zlib = require('zlib');
const catalog = require('./catalog');

const USER_AGENT = '3DFreeland-VSCode-Extension/1.0.0';

function sha256(buf) {
  return crypto.createHash('sha256').update(buf).digest('hex');
}

function safeFilename(name) {
  let base = path.basename(String(name || 'download'));
  base = base.replace(/[^A-Za-z0-9._-]+/g, '_');
  if (!base || base === '.' || base === '..') base = 'download';
  return base;
}

function httpGet(url, opts) {
  const options = Object.assign({ redirects: 5, timeoutMs: 120000, maxBytes: 400 * 1024 * 1024 }, opts || {});
  return new Promise((resolve, reject) => {
    let parsed;
    try {
      parsed = new URL(url);
    } catch (e) {
      reject(new Error('잘못된 URL: ' + url));
      return;
    }
    if (parsed.protocol !== 'https:' && parsed.protocol !== 'http:') {
      reject(new Error('지원하지 않는 URL 프로토콜: ' + parsed.protocol));
      return;
    }
    const lib = parsed.protocol === 'https:' ? https : http;
    const req = lib.get(parsed, {
      headers: { 'User-Agent': USER_AGENT, Accept: '*/*', 'Accept-Encoding': 'identity' },
      timeout: options.timeoutMs
    }, (res) => {
      const code = res.statusCode || 0;
      if (code >= 300 && code < 400 && res.headers.location) {
        res.resume();
        if (options.redirects <= 0) {
          reject(new Error('리다이렉트 횟수 초과: ' + url));
          return;
        }
        const next = new URL(res.headers.location, parsed).toString();
        httpGet(next, Object.assign({}, options, { redirects: options.redirects - 1 })).then(resolve, reject);
        return;
      }
      if (code < 200 || code >= 300) {
        res.resume();
        reject(new Error('HTTP ' + code + ' — ' + url));
        return;
      }
      const chunks = [];
      let total = 0;
      res.on('data', (chunk) => {
        total += chunk.length;
        if (total > options.maxBytes) {
          req.destroy(new Error('파일이 너무 큽니다 (최대 ' + options.maxBytes + ' B)'));
          return;
        }
        chunks.push(chunk);
      });
      res.on('end', () => resolve({ body: Buffer.concat(chunks), code }));
      res.on('error', reject);
    });
    req.on('timeout', () => req.destroy(new Error('다운로드 시간 초과: ' + url)));
    req.on('error', reject);
  });
}

function verifyBuffer(buf, expectedBytes, expectedSha) {
  if (!buf || buf.length === 0) return { ok: false, error: '빈 파일입니다', sha: '' };
  const eb = Number(expectedBytes) || 0;
  if (eb > 0 && buf.length !== eb) {
    return { ok: false, error: '크기 불일치: 받은 ' + buf.length + ' B, 카탈로그 ' + eb + ' B', sha: '' };
  }
  const sha = sha256(buf);
  const es = String(expectedSha || '').trim().toLowerCase();
  if (es && sha !== es) {
    return { ok: false, error: 'SHA-256 불일치: 받은 ' + sha.slice(0, 12) + '…, 카탈로그 ' + es.slice(0, 12) + '…', sha };
  }
  return { ok: true, error: '', sha };
}

function verifyFile(filePath, expectedBytes, expectedSha) {
  if (!fs.existsSync(filePath)) return { ok: false, error: '파일이 없습니다', sha: '' };
  const stat = fs.statSync(filePath);
  if (!stat.isFile() || stat.size === 0) return { ok: false, error: '빈 파일입니다', sha: '' };
  const eb = Number(expectedBytes) || 0;
  if (eb > 0 && stat.size !== eb) {
    return { ok: false, error: '크기 불일치: 받은 ' + stat.size + ' B, 카탈로그 ' + eb + ' B', sha: '' };
  }
  const sha = sha256(fs.readFileSync(filePath));
  const es = String(expectedSha || '').trim().toLowerCase();
  if (es && sha !== es) {
    return { ok: false, error: 'SHA-256 불일치: 받은 ' + sha.slice(0, 12) + '…, 카탈로그 ' + es.slice(0, 12) + '…', sha };
  }
  return { ok: true, error: '', sha };
}

function verifyRecordPath(storageRoot, assetId) {
  return path.join(storageRoot, 'verify', catalog.safeId(assetId) + '.json');
}
function readVerifyRecord(storageRoot, assetId) {
  try {
    const p = verifyRecordPath(storageRoot, assetId);
    if (!fs.existsSync(p)) return {};
    const parsed = JSON.parse(fs.readFileSync(p, 'utf8'));
    return parsed && typeof parsed === 'object' ? parsed : {};
  } catch (e) {
    return {};
  }
}
function writeVerifyRecord(storageRoot, assetId, record) {
  const p = verifyRecordPath(storageRoot, assetId);
  fs.mkdirSync(path.dirname(p), { recursive: true });
  fs.writeFileSync(p, JSON.stringify(record, null, 1), 'utf8');
}

function entryKey(entry, filename) {
  return String(entry.format || '').toUpperCase() + ':' + filename;
}
function expectedShaFor(entry, filename, recorded) {
  const sha = String(entry.sha256 || '').trim().toLowerCase();
  if (sha) return sha;
  if (entry.source === 'web_glb' && recorded) {
    const rec = recorded[entryKey(entry, filename)];
    if (rec && rec.sha256) return String(rec.sha256);
  }
  return '';
}

/**
 * Download and verify one catalog file entry into destDir.
 * Returns {ok, path, filename, bytes, sha256, cached, error}.
 */
async function fetchEntry(entry, assetId, destDir, opts) {
  const options = opts || {};
  const fmt = String(entry.format || '').toUpperCase();
  let filename = safeFilename(entry.filename);
  if (filename === 'download') filename = catalog.safeId(assetId) + '.' + fmt.toLowerCase();
  const dest = path.join(destDir, filename);
  const recorded = readVerifyRecord(options.storageRoot || '', assetId);
  const expectedSha = expectedShaFor(entry, filename, recorded);
  if (fs.existsSync(dest)) {
    const cached = verifyFile(dest, entry.bytes, expectedSha);
    if (cached.ok) {
      return { ok: true, path: dest, filename, bytes: fs.statSync(dest).size, sha256: cached.sha, cached: true, error: '' };
    }
  }
  let res;
  try {
    res = await httpGet(entry.url, options.httpOptions);
  } catch (e) {
    return { ok: false, path: '', filename, bytes: 0, sha256: '', cached: false, error: '다운로드 실패 (' + filename + '): ' + e.message };
  }
  const verified = verifyBuffer(res.body, entry.bytes, expectedSha);
  if (!verified.ok) {
    return { ok: false, path: '', filename, bytes: 0, sha256: '', cached: false, error: verified.error + ' (' + filename + ')' };
  }
  fs.mkdirSync(destDir, { recursive: true });
  const tmp = dest + '.part';
  fs.writeFileSync(tmp, res.body);
  fs.renameSync(tmp, dest);
  if (entry.source === 'web_glb' && !String(entry.sha256 || '').trim()) {
    const key = entryKey(entry, filename);
    const rec = readVerifyRecord(options.storageRoot || '', assetId);
    rec[key] = { sha256: verified.sha, bytes: res.body.length, url: entry.url, source: 'web_glb', verified_at: new Date().toISOString() };
    if (options.storageRoot) writeVerifyRecord(options.storageRoot, assetId, rec);
  }
  return { ok: true, path: dest, filename, bytes: res.body.length, sha256: verified.sha, cached: false, error: '' };
}

// ---------------------------------------------------------------------------
//  Minimal ZIP extraction (stored + deflate, path-traversal safe)
// ---------------------------------------------------------------------------
function findEocd(buf) {
  const sig = 0x06054b50;
  const lowest = Math.max(0, buf.length - 22 - 65535);
  let pos = buf.length - 22;
  while (pos >= lowest) {
    if (pos >= 0 && buf.readUInt32LE(pos) === sig) {
      const clen = buf.readUInt16LE(pos + 20);
      if (pos + 22 + clen <= buf.length) return pos;
    }
    pos -= 1;
  }
  return -1;
}

function zipEntries(buf) {
  const eocd = findEocd(buf);
  if (eocd < 0) throw new Error('ZIP 형식이 아닙니다 (EOCD를 찾을 수 없음)');
  const total = buf.readUInt16LE(eocd + 10);
  const cdOffset = buf.readUInt32LE(eocd + 16);
  if (total === 0xffff || cdOffset === 0xffffffff) throw new Error('ZIP64 아카이브는 지원하지 않습니다');
  const list = [];
  let pos = cdOffset;
  for (let i = 0; i < total; i++) {
    if (buf.readUInt32LE(pos) !== 0x02014b50) throw new Error('ZIP 중앙 디렉터리가 손상되었습니다');
    const method = buf.readUInt16LE(pos + 10);
    const compSize = buf.readUInt32LE(pos + 20);
    const uncompSize = buf.readUInt32LE(pos + 24);
    const nameLen = buf.readUInt16LE(pos + 28);
    const extraLen = buf.readUInt16LE(pos + 30);
    const commentLen = buf.readUInt16LE(pos + 32);
    const localOffset = buf.readUInt32LE(pos + 42);
    const NAME_OFFSET = 46;
    const name = buf.slice(pos + NAME_OFFSET, pos + NAME_OFFSET + nameLen).toString('utf8');
    list.push({ name, method, compSize, uncompSize, localOffset });
    pos += NAME_OFFSET + nameLen + extraLen + commentLen;
  }
  return list;
}

function safeRelative(name) {
  const n = String(name || '').replace(/\\/g, '/');
  if (n.startsWith('/') || /^[A-Za-z]:\//.test(n)) return null;
  const parts = n.replace(/^(\.\/)+/, '').split('/').filter((p) => p && p !== '.');
  if (!parts.length || parts.some((p) => p === '..')) return null;
  return parts.join('/');
}

/** Extract a zip buffer/file into destDir. Returns extracted relative paths. */
function extractZip(source, destDir) {
  const buf = Buffer.isBuffer(source) ? source : fs.readFileSync(source);
  const extracted = [];
  for (const e of zipEntries(buf)) {
    if (e.name.endsWith('/') || e.name.replace(/\\/g, '/').startsWith('__MACOSX/')) continue;
    const rel = safeRelative(e.name);
    if (!rel) continue;
    const loc = e.localOffset;
    if (buf.readUInt32LE(loc) !== 0x04034b50) throw new Error('ZIP 로컬 헤더 서명 오류: ' + e.name);
    const nameLen = buf.readUInt16LE(loc + 26);
    const extraLen = buf.readUInt16LE(loc + 28);
    const start = loc + 30 + nameLen + extraLen;
    const raw = buf.slice(start, start + e.compSize);
    let content;
    if (e.method === 0) content = raw;
    else if (e.method === 8) content = zlib.inflateRawSync(raw);
    else throw new Error('지원하지 않는 ZIP 압축 방식(' + e.method + '): ' + e.name);
    const full = path.join(destDir, rel);
    fs.mkdirSync(path.dirname(full), { recursive: true });
    fs.writeFileSync(full, content);
    extracted.push(rel);
  }
  return extracted;
}

/**
 * Download an asset format option (see catalog.downloadOptions) into destDir,
 * verifying every file. OBJ automatically extracts TEXTURE_2K next to the model.
 * Writes ATTRIBUTION.txt and dfreeland.json into destDir.
 */
async function downloadAssetFormat(asset, format, destDir, opts) {
  const options = opts || {};
  const summary = catalog.summaryOf(asset);
  const optionsList = catalog.downloadOptions(asset);
  const opt = optionsList.find((o) => o.id === String(format).toUpperCase());
  if (!opt) {
    return { ok: false, error: '"' + format + '" 포맷은 이 에셋에서 내려받을 수 없습니다.', files: [] };
  }
  fs.mkdirSync(destDir, { recursive: true });
  const results = [];
  const warnings = [];
  for (const entry of opt.files) {
    if (options.progress) options.progress({ phase: 'download', file: entry.filename, bytes: entry.bytes });
    const r = await fetchEntry(entry, asset.id, destDir, options);
    if (!r.ok) {
      if (entry.optional) {
        warnings.push(r.error);
        continue;
      }
      return { ok: false, error: r.error, files: results, warnings };
    }
    // drop stale .part / previous failed files handled inside fetchEntry
    const item = Object.assign({ role: entry.role, format: entry.format }, r);
    if (entry.extract) {
      try {
        const extractedAll = extractZip(r.path, destDir);
        // keep only image textures (drop README/LICENSE text files bundled in the zip)
        const isImage = (name) => /\.(jpe?g|png|webp|tga|exr|hdr|tiff?|bmp)$/i.test(name);
        const kept = extractedAll.filter(isImage);
        for (const rel of extractedAll) {
          if (!isImage(rel)) { try { fs.unlinkSync(path.join(destDir, rel)); } catch (e) { /* ignore */ } }
        }
        // keep the workspace clean: textures are extracted in place next to OBJ/MTL
        try { fs.unlinkSync(r.path); } catch (e) { /* ignore */ }
        item.extracted = kept;
      } catch (e) {
        warnings.push('텍스처 압축 해제 실패 (' + r.filename + '): ' + e.message);
      }
    }
    results.push(item);
    if (options.progress) options.progress({ phase: 'verified', file: r.filename, bytes: r.bytes, sha256: r.sha256 });
  }
  const main = results.find((r) => r.role === 'model' || r.role === 'extra') || results[0];
  const meta = {
    asset_id: asset.id,
    title_ko: summary.title_ko,
    title_en: summary.title_en,
    categories: [summary.category_ko, summary.category_en],
    license: summary.license_id,
    license_url: summary.license_url,
    attribution: summary.attribution,
    author: summary.author,
    source_url: summary.page_url,
    format: opt.id,
    files: results.map((r) => ({ role: r.role, format: r.format, filename: r.filename, bytes: r.bytes, sha256: r.sha256 })),
    downloaded_at: new Date().toISOString(),
    plugin_version: '1.0.0'
  };
  fs.writeFileSync(path.join(destDir, 'ATTRIBUTION.txt'),
    summary.attribution + '\n\nLicense: ' + summary.license_id + ' — ' + summary.license_url + '\n' +
    'This asset is free to use, modify and redistribute with attribution (3DFreeland).\n', 'utf8');
  fs.writeFileSync(path.join(destDir, 'dfreeland.json'), JSON.stringify(meta, null, 2) + '\n', 'utf8');
  return {
    ok: true, dir: destDir, format: opt.id, mainFile: main ? main.path : '', files: results, warnings,
    meta
  };
}

/**
 * Download a compact GLB for the in-editor 3D preview (web GLB when available,
 * otherwise the Release GLB). Verified like every other download.
 */
async function fetchPreviewGlb(asset, previewDir, opts) {
  const options = opts || {};
  const id = catalog.safeId(asset.id);
  const entry = catalog.webGlbEntry(asset) || (() => {
    const f = catalog.findFile(asset, 'GLB');
    if (!f) return null;
    return {
      role: 'model', format: 'GLB', filename: catalog.safeId(asset.id) + '.glb',
      bytes: catalog.toInt(f.bytes), sha256: String(f.sha256 || '').toLowerCase(),
      url: f.url, source: 'github_release'
    };
  })();
  if (!entry) return { ok: false, error: '이 에셋에는 미리보기용 GLB가 없습니다.' };
  const dir = previewDir;
  fs.mkdirSync(dir, { recursive: true });
  const dest = path.join(dir, id + '.glb');
  const recorded = readVerifyRecord(options.storageRoot || '', asset.id);
  const expectedSha = expectedShaFor(entry, id + '.glb', recorded);
  if (fs.existsSync(dest)) {
    const cached = verifyFile(dest, entry.bytes, expectedSha);
    if (cached.ok) return { ok: true, path: dest, bytes: fs.statSync(dest).size, sha256: cached.sha, cached: true };
  }
  let res;
  try {
    res = await httpGet(entry.url, options.httpOptions);
  } catch (e) {
    return { ok: false, error: 'GLB 다운로드 실패: ' + e.message };
  }
  const verified = verifyBuffer(res.body, entry.bytes, expectedSha);
  if (!verified.ok) return { ok: false, error: verified.error };
  fs.writeFileSync(dest, res.body);
  if (entry.source === 'web_glb' && !String(entry.sha256 || '').trim() && options.storageRoot) {
    const key = entryKey(entry, id + '.glb');
    const rec = readVerifyRecord(options.storageRoot, asset.id);
    rec[key] = { sha256: verified.sha, bytes: res.body.length, url: entry.url, source: 'web_glb', verified_at: new Date().toISOString() };
    writeVerifyRecord(options.storageRoot, asset.id, rec);
  }
  return { ok: true, path: dest, bytes: res.body.length, sha256: verified.sha, cached: false };
}

module.exports = {
  USER_AGENT, sha256, safeFilename, httpGet, verifyBuffer, verifyFile,
  readVerifyRecord, writeVerifyRecord, fetchEntry, extractZip, zipEntries, safeRelative,
  downloadAssetFormat, fetchPreviewGlb
};
