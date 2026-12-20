'use strict';
/*
 * 3DFreeland catalog helpers for the VS Code extension (pure Node, no vscode API).
 * Mirrors the search/sort/summary/import-plan logic used by the other 3DFreeland add-ons.
 */

const API_URL = 'https://raw.githubusercontent.com/rjswnto789-sketch/3dfreeland-assets/main/api/v1/assets.json';
const RAW_BASE = 'https://raw.githubusercontent.com/rjswnto789-sketch/3dfreeland-assets/main';
const SITE_URL = 'https://hanpan-free-assets.qlxmwhhihpalvhih.chatgpt.site';
const REPO_URL = 'https://github.com/rjswnto789-sketch/3dfreeland-assets';
const LICENSE_URL = 'https://creativecommons.org/licenses/by/4.0/';
const THUMB_BASE = RAW_BASE + '/catalog/thumbs-jpg/';

function hashOf(v) { return v && typeof v === 'object' && !Array.isArray(v) ? v : {}; }
function arr(v) { return Array.isArray(v) ? v : []; }
function str(v, d) {
  if (typeof v === 'string') return v;
  if (v === null || v === undefined) return d === undefined ? '' : d;
  return String(v);
}
function toInt(v, d) {
  const n = Number(v);
  return Number.isFinite(n) ? Math.round(n) : (d === undefined ? 0 : d);
}
function toFloat(v) {
  const n = Number(v);
  return Number.isFinite(n) ? n : 0;
}
function safeId(v) {
  const out = str(v, '').replace(/[^A-Za-z0-9._-]/g, '_');
  return out || 'asset';
}

function parseCatalog(text) {
  if (typeof text !== 'string' || !text.trim()) return null;
  try {
    const data = JSON.parse(text);
    if (!data || typeof data !== 'object' || !Array.isArray(data.assets)) return null;
    return data;
  } catch (e) {
    return null;
  }
}
function count(data) { return arr(hashOf(data).assets).length; }
function thumbUrl(id) { return THUMB_BASE + safeId(id) + '.jpg'; }
function pageUrlOf(asset) {
  const u = str(hashOf(hashOf(asset).download).page_url).trim();
  return u || (SITE_URL + '/model/' + safeId(hashOf(asset).id));
}
function titleKo(asset) { return str(hashOf(hashOf(asset).titles).ko, str(hashOf(asset).id)); }
function titleEn(asset) { return str(hashOf(hashOf(asset).titles).en, str(hashOf(asset).id)); }
function licenseId(asset) { return str(hashOf(hashOf(asset).license).id, 'CC BY 4.0'); }
function licenseUrl(asset) { return str(hashOf(hashOf(asset).license).url, LICENSE_URL); }

function attributionOf(asset) {
  const author = str(hashOf(asset).author, '최건주 (3DFreeland)');
  return '"' + titleKo(asset) + '" (' + titleEn(asset) + ') by ' + author + ' / 3DFreeland — ' +
    'License: ' + licenseId(asset) + ' (' + licenseUrl(asset) + '). Source: ' + pageUrlOf(asset);
}

function findById(data, id) {
  return arr(hashOf(data).assets).find((a) => a && str(a.id) === str(id)) || null;
}

function githubFiles(asset) {
  return arr(hashOf(hashOf(asset).download).github_files).filter((f) => f && typeof f === 'object' && str(f.url).trim() !== '');
}
function findFile(asset, format) {
  const want = str(format).toUpperCase();
  return githubFiles(asset).find((f) => str(f.format).toUpperCase() === want) || null;
}
function webGlbEntry(asset) {
  const url = str(hashOf(hashOf(asset).download).web_glb_url).trim();
  if (!url) return null;
  const sp = hashOf(asset.specs);
  return {
    role: 'model', format: 'GLB', filename: safeId(hashOf(asset).id) + '.glb',
    bytes: toInt(sp.web_glb_bytes), sha256: '', url, source: 'web_glb'
  };
}
function fileEntry(f, role, extra) {
  if (!f) return null;
  return Object.assign({
    role, format: str(f.format).toUpperCase(), filename: safeId(f.filename || 'download'),
    bytes: toInt(f.bytes), sha256: str(f.sha256).trim().toLowerCase(), url: str(f.url).trim(),
    source: str(f.source, 'github_release')
  }, extra || {});
}

/**
 * Download options shown in the UI. Each option is {id, label, files[], hint}.
 * All 284 assets have a GLB (Release GLB or web GLB); the 130 Release assets also
 * offer OBJ+MTL+textures, STL, glTF zip, BLEND, FBX, TEXTURE_2K, COMPLETE.
 */
function downloadOptions(asset) {
  const options = [];
  const glbRel = findFile(asset, 'GLB');
  const obj = findFile(asset, 'OBJ');
  const mtl = findFile(asset, 'MTL');
  const tex = findFile(asset, 'TEXTURE_2K');
  const stl = findFile(asset, 'STL');
  if (obj) {
    const files = [fileEntry(obj, 'model')];
    if (mtl) files.push(fileEntry(mtl, 'material'));
    if (tex) files.push(fileEntry(tex, 'textures', { optional: true, extract: true }));
    options.push({ id: 'OBJ', label: 'OBJ + MTL + 2K 텍스처', files, snippet: true });
  }
  if (stl) options.push({ id: 'STL', label: 'STL (지오메트리만)', files: [fileEntry(stl, 'model')], snippet: true });
  if (glbRel) {
    options.push({ id: 'GLB', label: 'GLB (원본 · 2K PBR 내장)', files: [fileEntry(glbRel, 'model')], snippet: true, preview: true });
  } else if (webGlbEntry(asset)) {
    options.push({ id: 'GLB', label: 'GLB (웹 배포본)', files: [webGlbEntry(asset)], snippet: true, preview: true });
  }
  for (const [fmt, label] of [['GLTF', 'glTF 2.0 (ZIP)'], ['BLEND', 'Blender (.blend)'], ['FBX', 'FBX'], ['TEXTURE_2K', '2K 텍스처 ZIP'], ['COMPLETE', '통합 ZIP (전체 포맷)']]) {
    const f = findFile(asset, fmt);
    if (f) options.push({ id: fmt, label, files: [fileEntry(f, 'extra')], snippet: false });
  }
  return options;
}

function formatList(asset) {
  const fmts = arr(hashOf(hashOf(asset).formats).list).map(String);
  for (let f of arr(hashOf(hashOf(asset).formats).extras)) {
    f = String(f);
    if (f && f !== 'COMPLETE' && !fmts.includes(f)) fmts.push(f);
  }
  return fmts;
}

function summaryOf(asset) {
  const a = hashOf(asset);
  const t = hashOf(a.titles), cat = hashOf(a.category), sp = hashOf(a.specs);
  const lic = hashOf(a.license), dm = hashOf(sp.dimensions_m), desc = hashOf(a.descriptions);
  const id = str(a.id, '');
  const x = toFloat(dm.x), y = toFloat(dm.y), z = toFloat(dm.z);
  const dims = (x > 0 && y > 0 && z > 0) ? x.toFixed(2) + ' × ' + y.toFixed(2) + ' × ' + z.toFixed(2) + ' m' : '-';
  return {
    id,
    title_ko: str(t.ko, ''),
    title_en: str(t.en, ''),
    category_id: str(cat.id, ''),
    category_ko: str(cat.ko, ''),
    category_en: str(cat.en, ''),
    triangles: toInt(sp.triangles),
    meshes: toInt(sp.meshes),
    materials: toInt(sp.materials),
    dimensions_m: { x, y, z },
    dimensions_text: dims,
    texture_resolution: str(sp.texture_resolution, '-'),
    texture_sets_count: toInt(sp.texture_sets_count),
    formats: formatList(a),
    license_id: licenseId(a),
    license_url: licenseUrl(a),
    attribution: attributionOf(a),
    author: str(a.author, '최건주 (3DFreeland)'),
    page_url: pageUrlOf(a),
    thumb_url: thumbUrl(id),
    description_ko: str(desc.ko, ''),
    description_en: str(desc.en, ''),
    quality: toInt(hashOf(a.quality).score),
    updated_at: str(a.updated_at, ''),
    has_release: githubFiles(a).length > 0,
    download_options: downloadOptions(a).map((o) => ({ id: o.id, label: o.label, snippet: !!o.snippet, preview: !!o.preview, formats: o.files.map((f) => f.format) }))
  };
}

function categoriesOf(assets) {
  const counts = {}, derived = {}, order = [];
  for (const a of arr(assets)) {
    const cat = hashOf(hashOf(a).category);
    const cid = str(cat.id);
    if (!cid) continue;
    if (!counts[cid]) { counts[cid] = 0; order.push(cid); }
    counts[cid] += 1;
    if (!derived[cid]) derived[cid] = { id: cid, ko: str(cat.ko, cid), en: str(cat.en, cid), count: 0 };
  }
  order.sort((x, y) => counts[y] - counts[x] || (x < y ? -1 : 1));
  return order.map((cid) => { const e = derived[cid]; e.count = counts[cid]; return e; });
}

/** Keyword (Korean/English, AND across tokens) + category + sort search. */
function searchAssets(assets, query, categoryId, sortMode, limit) {
  const q = str(query).trim().toLowerCase();
  const tokens = q ? q.split(/\s+/).map((t) => t.replace(/^,+/, '').replace(/,+$/, '')).filter(Boolean) : [];
  let filter = str(categoryId).trim().toLowerCase();
  if (filter === 'all' || filter === '전체' || filter === '*') filter = '';
  const ranked = [];
  for (const a of arr(assets)) {
    if (!a || typeof a !== 'object') continue;
    const cat = hashOf(a.category);
    if (filter && !['id', 'ko', 'en'].some((k) => str(cat[k]).toLowerCase() === filter)) continue;
    const sp = hashOf(a.specs), t = hashOf(a.titles), d = hashOf(a.descriptions);
    const ko = str(t.ko), en = str(t.en);
    const tags = arr(a.tags);
    const hayTitle = [ko, en, str(a.id)].join(' ').toLowerCase();
    const hayTags = tags.map((v) => String(v).toLowerCase()).join(' ');
    const hayCat = [str(cat.id), str(cat.ko), str(cat.en)].join(' ').toLowerCase();
    const hayDesc = [str(d.ko), str(d.en)].join(' ').toLowerCase();
    let score = 0;
    if (!tokens.length) {
      score = 1;
    } else {
      let ok = true;
      for (const tk of tokens) {
        if (hayTitle.includes(tk)) score += 10;
        else if (hayTags.includes(tk)) score += 6;
        else if (hayCat.includes(tk)) score += 5;
        else if (hayDesc.includes(tk)) score += 2;
        else { ok = false; break; }
      }
      if (!ok) continue;
      if (hayTitle.includes(q)) score += 8;
      if (q === ko.toLowerCase() || q === en.toLowerCase()) score += 10;
      if (tags.some((tg) => String(tg).toLowerCase() === q)) score += 4;
    }
    ranked.push({
      score, tri: toInt(sp.triangles), quality: toInt(hashOf(a.quality).score),
      name: ko || en, updated: str(a.updated_at), id: str(a.id), asset: a
    });
  }
  let keys;
  switch (sortMode) {
    case 'triangles_asc': keys = [['tri', 1], ['score', -1]]; break;
    case 'triangles_desc': keys = [['tri', -1], ['score', -1]]; break;
    case 'name': keys = [['name', 1]]; break;
    case 'quality': keys = [['quality', -1], ['tri', -1]]; break;
    case 'newest': keys = [['updated', -1], ['score', -1]]; break;
    default: keys = [['score', -1], ['quality', -1], ['tri', -1]];
  }
  ranked.sort((x, y) => {
    for (const [f, dir] of keys) {
      const av = x[f], bv = y[f];
      let c = 0;
      if (typeof av === 'number' && typeof bv === 'number') c = av === bv ? 0 : (av < bv ? -1 : 1);
      else { const as = String(av), bs = String(bv); c = as === bs ? 0 : (as < bs ? -1 : 1); }
      if (c !== 0) return dir === 1 ? c : -c;
    }
    return x.id < y.id ? -1 : (x.id > y.id ? 1 : 0);
  });
  const out = ranked.map((r) => r.asset);
  const lim = toInt(limit);
  return lim > 0 ? out.slice(0, lim) : out;
}

module.exports = {
  API_URL, RAW_BASE, SITE_URL, REPO_URL, LICENSE_URL, THUMB_BASE,
  parseCatalog, count, categoriesOf, searchAssets, summaryOf, findById,
  githubFiles, findFile, webGlbEntry, downloadOptions, formatList,
  attributionOf, pageUrlOf, thumbUrl, titleKo, titleEn, licenseId, licenseUrl, safeId, str, toInt
};
