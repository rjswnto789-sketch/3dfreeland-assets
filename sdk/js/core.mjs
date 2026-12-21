// 3DFreeland core — data, search, 10 MCP tools, license texts, geometry tools, Open 3D Command Engine.
// Platform-neutral (Node 18+, Cloudflare Workers, browsers). No node:* imports.
import {
  Part, GeoError, PRESETS, ALLOWED_FORMATS, detectFormat, loadPartsBytes, convertBytes, optimizeBytes, repairBytes,
  bytesToBase64, base64ToBytes, textEncoder, textDecoder,
} from './geometry.mjs';
import { CommandEngine as DFCommandEngine, COMMAND_ENGINE_VERSION, COMMAND_SCHEMA, OPS as COMMAND_OPS } from '../../command_engine/command_engine.mjs';

export const SERVER_NAME = '3dfreeland-assets';
export const SERVER_TITLE = '3DFreeland AI Agent Asset Network';
export const SERVER_VERSION = '2.2.0';
export const PROTOCOL_VERSION = '2025-06-18';
export const SUPPORTED_PROTOCOLS = ['2024-11-05', '2025-03-26', '2025-06-18'];
export const RAW_BASE = 'https://raw.githubusercontent.com/rjswnto789-sketch/3dfreeland-assets/main';
export const DEFAULT_ASSETS_URL = RAW_BASE + '/api/v1/assets.json';
export const REPO_URL = 'https://github.com/rjswnto789-sketch/3dfreeland-assets';
export const CC_BY_URL = 'https://creativecommons.org/licenses/by/4.0/';

const SYNONYM_GROUPS = [
  ['냉장고', 'refrigerator', 'fridge'], ['주방', 'kitchen'], ['가전', 'appliance', 'appliances'],
  ['그릴', 'grill', 'bbq', 'barbecue', '바비큐', '바베큐'], ['야외', 'outdoor', 'outside', 'patio', 'garden', '정원', '캠핑', 'camping'],
  ['의자', 'chair', 'seat'], ['테이블', 'table', 'desk'], ['소파', 'sofa', 'couch'], ['침대', 'bed'],
  ['책장', 'bookshelf', 'shelf', '선반'], ['수납', 'cabinet', 'wardrobe', '옷장'], ['조명', 'lamp', 'light', '랜턴', 'lantern', 'lighting'],
  ['문', 'door'], ['창', 'window'], ['계단', 'stairs', 'staircase'], ['집', 'house', 'home'], ['건물', 'building', 'architecture'],
  ['나무', 'tree', 'wood', 'timber'], ['바위', 'rock', 'stone', 'boulder'], ['풀', 'grass', 'plant', '식물'],
  ['우주', 'space', 'sci-fi', 'scifi', 'sf'], ['로봇', 'robot'], ['선박', 'ship', 'boat', '배'], ['우주선', 'spacecraft', 'spaceship'],
  ['차', 'car', 'vehicle', '자동차'], ['기차', 'train'], ['비행기', 'airplane', 'plane'], ['무기', 'weapon', 'sword', '칼', '검'],
  ['상자', 'box', 'crate', 'chest', '보물'], ['화분', 'planter', 'pot'], ['시계', 'clock', 'watch'],
  ['카메라', 'camera'], ['커피', 'coffee', 'espresso'], ['프린터', 'printer'], ['모니터', 'monitor'], ['세탁기', 'washing', 'washer'],
  ['에어컨', 'air conditioner', 'aircon'], ['청소기', 'vacuum'], ['오디오', 'audio', 'speaker', '스피커'], ['악기', 'instrument', 'guitar', '드럼', 'drum', '피아노', 'piano'],
  ['욕실', 'bathroom', '화장실', 'toilet', '변기'], ['싱크대', 'sink'], ['샤워', 'shower'], ['욕조', 'bathtub'],
  ['책상', 'desk', 'table'], ['옷장', 'wardrobe', 'closet'], ['서랍', 'drawer', 'dresser'], ['거울', 'mirror'],
  ['냉동고', 'freezer'], ['오븐', 'oven'], ['렌지', 'range', 'stove'], ['전자레인지', 'microwave'], ['토스터', 'toaster'],
  ['도로', 'road', 'street'], ['다리', 'bridge'], ['등대', 'lighthouse'], ['성', 'castle'], ['탑', 'tower'],
  ['기계', 'machine'], ['공구', 'tool'], ['드론', 'drone'], ['자전거', 'bicycle', 'bike'], ['오토바이', 'motorcycle'],
  ['음식', 'food'], ['케이크', 'cake'], ['피자', 'pizza'], ['빵', 'bread', 'bakery'], ['과일', 'fruit'], ['채소', 'vegetable'],
  ['캐릭터', 'character'], ['동물', 'animal'], ['사람', 'person', 'human'], ['로켓', 'rocket'], ['위성', 'satellite', 'antenna'],
  ['텐트', 'tent'], ['모닥불', 'campfire', 'fire'], ['가방', 'bag', 'backpack'], ['신발', 'shoe'],
];
const SYN = new Map();
for (const grp of SYNONYM_GROUPS) for (const w of grp) {
  if (!SYN.has(w)) SYN.set(w, new Set());
  for (const g of grp) SYN.get(w).add(g);
}
const STOP = new Set('게임용 게임 에 for with and the a an of in on to or by under below over max maximum up 이하 미만 이상 이하의 트라이 트라이의 삼각형 삼각형수 폴리곤 폴리 모델 모델용 3d asset assets model models free 무료 please 추천 찾아줘 보여줘 해줘 줘 로서 으로 으로써 at cc0 cc cc-by sa by-sa cc-by-4.0 4.0 용도 좋은 저렴 가벼운 가벼운거 작은 큰 정말 좀 하나 몇개 제발'.split(' '));
const USECASE_HINTS = {
  'mobile-game': ['mobile', '모바일', '핸드폰', '폰게임', 'android', 'ios', '안드로이드', '스마트폰'],
  'pc-game': ['pc', '콘솔', 'console', 'steam', '스팀', '데스크톱', '유니티', 'unity', '언리얼', 'unreal', 'godot', '고도'],
  'web': ['web', '웹', 'webgl', '웹게임', '브라우저', 'three.js', 'threejs', 'three', '쓰리js'],
  'vr-ar': ['vr', 'ar', 'xr', 'mr', '메타버스', 'metaverse', '메타', '퀘스트', 'quest'],
  'archviz': ['archviz', '건축시각화', '아키비즈', '인테리어', 'interior', '건축 시각화', '시각화'],
  'render': ['render', 'rendering', '렌더링', '렌더', '시네마틱', 'cinematic', '블렌더', 'blender'],
  '3d-printing': ['3d printing', '3d print', '3d프린팅', '3d 프린팅', '프린팅', 'printing', 'print', 'stl', '출력'],
};
export const PREFERRED_FORMATS = {
  'web': ['GLB'], 'threejs': ['GLB'], 'three': ['GLB'], 'vr-ar': ['GLB'], 'mobile-game': ['GLB'], 'game': ['GLB'],
  'pc-game': ['FBX', 'GLB'], 'unity': ['FBX', 'GLB'], 'unreal': ['FBX', 'GLB'], 'godot': ['GLB', 'FBX'],
  'blender': ['BLEND', 'GLB'], 'archviz': ['BLEND', 'FBX', 'GLB'], 'render': ['BLEND', 'GLB'],
  '3d-printing': ['STL'], 'printing': ['STL'], '3d-print': ['STL'],
};
const LICENSE_INFO = {
  'CC BY 4.0': { url: CC_BY_URL, commercial: true, redistribution: true, share_alike: false, attribution_required: true, name: 'Creative Commons Attribution 4.0 International' },
  'CC BY-SA 4.0 + ODbL 1.0': { url: 'https://creativecommons.org/licenses/by-sa/4.0/', commercial: true, redistribution: true, share_alike: true, attribution_required: true, name: 'CC BY-SA 4.0 + OpenStreetMap ODbL 1.0' },
  'CC0': { url: 'https://creativecommons.org/publicdomain/zero/1.0/', commercial: true, redistribution: true, share_alike: false, attribution_required: false, name: 'CC0 1.0 Public Domain Dedication' },
};

// ---------- helpers ----------
const norm = (s) => String(s || '').toLowerCase();
function stripParticle(t) {
  for (const suf of ['에서는', '으로는', '에서', '으로', '까지', '부터', '에게', '한테', '처럼', '보다', '을', '를', '이', '가', '은', '는', '의', '에', '로', '와', '과', '도', '만']) {
    if (t.length > suf.length + 1 && t.endsWith(suf)) return t.slice(0, -suf.length);
  }
  return t;
}
function canonUsecase(u) {
  if (!u) return null;
  const s = String(u).toLowerCase().trim();
  const aliases = { mobile: 'mobile-game', mobile_game: 'mobile-game', pc: 'pc-game', game: 'pc-game', threejs: 'web', three: 'web', webar: 'vr-ar', vr: 'vr-ar', ar: 'vr-ar', xr: 'vr-ar', arch: 'archviz', printing: '3d-printing', '3dprinting': '3d-printing', print: '3d-printing', cinematic: 'render', blender: 'render' };
  return aliases[s] || s;
}
export function parseQuery(q, usecase = null) {
  const text = q || '', low = norm(text);
  const parsed = { max_triangles: null, license: null, usecases: [], tokens: [], raw: text };
  let m = /(\d+(?:\.\d+)?)\s*만/.exec(low);
  if (m) parsed.max_triangles = Math.floor(parseFloat(m[1]) * 10000);
  if (parsed.max_triangles === null && (m = /(\d[\d,]*(?:\.\d+)?)\s*(k|천)\s*(?:tri|tris|triangle|triangles|폴리|삼각형|개)?/.exec(low))) parsed.max_triangles = Math.floor(parseFloat(m[1].replace(/,/g, '')) * 1000);
  if (parsed.max_triangles === null && (m = /(\d[\d,]{2,})\s*(?:tri|tris|triangle|triangles|삼각형)/.exec(low))) parsed.max_triangles = parseInt(m[1].replace(/,/g, ''), 10);
  if (parsed.max_triangles === null && (m = /(?:under|below|max|<=|<|이하)\s*(\d[\d,]{2,})/.exec(low))) parsed.max_triangles = parseInt(m[1].replace(/,/g, ''), 10);
  if (/cc\s*[-‑]?\s*by\s*[-‑]?\s*sa/.test(low)) parsed.license = 'CC BY-SA';
  else if (/cc\s*[-‑]?\s*by|ccby|씨씨비와이/.test(low)) parsed.license = 'CC BY';
  else if (low.includes('cc0') || low.includes('퍼블릭 도메인') || low.includes('public domain')) parsed.license = 'CC0';
  else if (/상업(?:적)?\s*(?:사용|이용)?\s*(?:가능|허용|ok)?/.test(low)) parsed.license = 'commercial';
  const ucHint = new Set(); for (const hints of Object.values(USECASE_HINTS)) for (const h of hints) ucHint.add(h.toLowerCase());
  for (const [uc, hints] of Object.entries(USECASE_HINTS)) { if (hints.some((h) => low.includes(h))) parsed.usecases.push(uc); }
  if (usecase) { const uc = canonUsecase(usecase); if (uc && !parsed.usecases.includes(uc)) parsed.usecases.push(uc); }
  const toks = [];
  for (let t of low.match(/[0-9a-zA-Z가-힣]+/g) || []) {
    if (/^\d+$/.test(t)) continue;
    if (ucHint.has(t) || STOP.has(t) || t.length < 2) continue;
    t = stripParticle(t);
    if (t.length >= 2 && !STOP.has(t) && !toks.includes(t)) toks.push(t);
  }
  parsed.tokens = toks.slice(0, 8);
  return parsed;
}
const expandTokens = (tokens) => tokens.map((t) => { const s = new Set(SYN.get(t) || []); s.add(t); return [...s]; });

// asset helpers
const aDims = (a) => { const dm = (a.specs || {}).dimensions_m; return dm ? [Math.round((dm.x || 0) * 1000) / 1000, Math.round((dm.y || 0) * 1000) / 1000, Math.round((dm.z || 0) * 1000) / 1000] : null; };
const aFmtShort = (a) => (a.formats?.list || []).filter((f) => ['GLB', 'FBX', 'OBJ', 'STL', 'BLEND', 'GLTF'].includes(f));
const aWebGlb = (a) => (a.download || {}).web_glb_url || null;
const aPage = (a) => (a.download || {}).page_url || null;
const aTri = (a) => (typeof a.specs?.triangles === 'number' ? a.specs.triangles : null);
const aQuality = (a) => (a.quality?.score || 0);
const aLicenseId = (a) => a.license?.id || 'CC BY 4.0';
const aCommercial = (a) => { const c = a.license?.commercial; return c === null || c === undefined ? String(a.license?.id || '').toUpperCase().startsWith('CC BY') : !!c; };
const aFiles = (a) => (a.download || {}).github_files || [];

export function compactAsset(a) {
  return { id: a.id, name: a.titles.ko, name_en: a.titles.en, category: a.category.ko, triangles: aTri(a), dim_m: aDims(a), quality: aQuality(a), formats: aFmtShort(a), license: aLicenseId(a), usecases: (a.usecases || []).slice(0, 4), glb: aWebGlb(a), page: aPage(a) };
}
export function assetAttribution(a) {
  const lic = a.license || {}; const lid = lic.id || 'CC BY 4.0'; const url = lic.url || CC_BY_URL;
  let s = `"${a.titles.ko}" by ${a.author || '최건주 (3DFreeland)'} — ${lid} (${url})`;
  if (lic.attribution && lic.attribution !== '3DFreeland') s += ' · ' + lic.attribution;
  s += ' · source: ' + (aPage(a) || '');
  return s;
}

function scoreAsset(a, tokens, expansions, usecases, queryLow) {
  const title = (a.titles.ko + ' ' + a.titles.en).toLowerCase();
  const tags = (a.tags || []).join(' ').toLowerCase();
  const aid = a.id.toLowerCase();
  const cat = [a.category.ko, a.category.en, a.category.id].join(' ').toLowerCase();
  const desc = norm(a.descriptions?.ko);
  let score = 0, matched = 0; const mtoks = [];
  for (let i = 0; i < tokens.length; i++) {
    const t = tokens[i]; let hit = false;
    for (const v of expansions[i]) {
      if (v && title.includes(v)) { score += 8; hit = true; }
      if (v && tags.includes(v)) { score += 6; hit = true; }
      if (v && aid.includes(v)) { score += 4; hit = true; }
      if (v && cat.includes(v)) { score += 3; hit = true; }
    }
    if (!hit) for (const v of expansions[i]) { if (v.length >= 2 && desc.includes(v)) { score += 1; hit = true; break; } }
    if (hit) { matched++; mtoks.push(t); score += 2; }
  }
  if (queryLow && queryLow.length >= 3 && (title + ' ' + tags).includes(queryLow)) score += 10;
  score += aQuality(a) * 0.05;
  for (const uc of usecases) { const us = (a.usecase_scores || {})[uc]; if (us !== undefined) score += us * 0.35; }
  if (aQuality(a) >= 90) score += 1;
  return { score, matched, mtoks };
}
const matchCategory = (a, cf, catLookup) => { if (!cf) return true; const c = cf.trim().toLowerCase(); const cid = catLookup.get(c) || c; const ac = a.category; return [ac.id, norm(ac.ko), norm(ac.en)].includes(cid) || [norm(ac.ko), norm(ac.en), ac.id].includes(c); };
function matchLicense(a, lf) {
  if (!lf) return true;
  const f = lf.trim().toLowerCase().replace(/[-_]/g, ' ').replace(/\s+/g, ' ');
  if (['commercial', '상업', '상업용', '상업적 이용', '상업적이용', 'open', 'free', '무료'].includes(f)) return aCommercial(a);
  const lid = aLicenseId(a).toLowerCase().replace(/-/g, ' ');
  if (f.includes('by sa') || f.includes('bysa')) return lid.includes('by sa');
  if (['cc by', 'ccby', 'cc by 4.0', 'cc by 4'].includes(f)) return lid.startsWith('cc by 4');
  if (f === 'cc0') return lid.includes('cc0');
  return lid.includes(f);
}
function matchFormat(a, ff) {
  if (!ff) return true;
  const f = ff.trim().toUpperCase(); const fm = a.formats || {};
  const fl = (fm.list || []).map((x) => x.toUpperCase()); const ex = (fm.extras || []).map((x) => x.toUpperCase());
  if (f === 'GLTF' && fl.includes('GLB')) return true;
  if (f === 'MTL') return fl.includes('OBJ');
  return fl.includes(f) || ex.includes(f);
}
function matchModuleSpec(a, spec) {
  if (!spec) return true;
  const s = spec.trim().toLowerCase(); const fl = (a.formats?.list || []).map((x) => x.toUpperCase()); const us = a.usecase_scores || {};
  if (['web', 'threejs', 'three', 'webgl'].includes(s)) return !!aWebGlb(a) && fl.includes('GLB');
  if (s === 'unity') return fl.includes('FBX') || fl.includes('GLB');
  if (s === 'unreal') return fl.includes('FBX') || fl.includes('GLB');
  if (s === 'godot') return fl.includes('GLB');
  if (s === 'blender') return fl.includes('BLEND');
  if (s === 'archviz') return (us.archviz || 0) >= 70;
  if (s === 'mobile') return (us['mobile-game'] || 0) >= 55;
  if (s === 'vr') return (us['vr-ar'] || 0) >= 70;
  if (['3d-printing', 'printing'].includes(s)) return fl.includes('STL');
  if (['pbr-2k', '2k-pbr', '2k', 'pbr'].includes(s)) return ['2K', '4K'].includes(String(a.specs?.texture_resolution || '').toUpperCase());
  if (s === 'rigged') return !!a.specs?.rigged;
  return true;
}

function levenshtein(a, b) {
  const m = a.length, n = b.length; if (!m) return n; if (!n) return m;
  let prev = Array.from({ length: n + 1 }, (_, j) => j);
  for (let i = 1; i <= m; i++) {
    const cur = [i];
    for (let j = 1; j <= n; j++) cur[j] = Math.min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
    prev = cur;
  }
  return prev[n];
}
function didYouMean(tokens, data, vocab) {
  if (!vocab) {
    vocab = new Set();
    for (const a of data.assets) {
      vocab.add(a.id.split('-')[0].toLowerCase());
      for (const w of norm(a.titles.ko + ' ' + a.titles.en).match(/[0-9a-zA-Z가-힣]+/g) || []) if (w.length >= 2) vocab.add(w);
      for (const t of a.tags || []) for (const w of norm(t).match(/[0-9a-zA-Z가-힣]+/g) || []) if (w.length >= 2) vocab.add(w);
    }
  }
  const out = {};
  for (const t of tokens) {
    if (vocab.has(t)) continue;
    const maxD = t.length <= 3 ? 1 : 2; let best = null, bestD = 99;
    for (const v of vocab) {
      if (Math.abs(v.length - t.length) > maxD) continue;
      const d = levenshtein(t, v);
      if (d <= maxD && d / Math.max(t.length, v.length) <= 0.35 && d < bestD) { bestD = d; best = v; }
    }
    if (best) out[t] = best;
  }
  return out;
}

export class DFCore {
  constructor(opts = {}) {
    this.dataUrl = opts.dataUrl || DEFAULT_ASSETS_URL;
    this.data = opts.data || null;
    this.io = opts.io || { hasFs: false };
    this._idx = null;
    this._loadedAt = 0;
  }

  async getData(force = false) {
    if (this.data && !force) return this.data;
    if (this.dataUrl && !/^https?:\/\//.test(this.dataUrl)) {
      if (this.io.readLocalText) { this.data = JSON.parse(await this.io.readLocalText(this.dataUrl)); return this.data; }
      throw new Error('local dataUrl requires io.readLocalText');
    }
    if (!force && this._dataPromise && Date.now() - this._loadedAt < 600000) return this._dataPromise;
    this._loadedAt = Date.now();
    this._dataPromise = (async () => {
      const res = await fetch(this.dataUrl, { headers: { 'User-Agent': '3dfreeland-mcp/' + SERVER_VERSION } });
      if (!res.ok) throw new Error('failed to fetch assets data: HTTP ' + res.status);
      return await res.json();
    })();
    this.data = await this._dataPromise;
    return this.data;
  }

  async idx() {
    const data = await this.getData();
    if (this._idx && this._idx.data === data) return this._idx;
    const byId = new Map(data.assets.map((a) => [a.id, a]));
    const catLookup = new Map();
    for (const c of data.categories || []) for (const k of [c.id, c.ko, c.en]) if (k) catLookup.set(String(k).toLowerCase(), c.id);
    this._idx = { data, byId, catLookup };
    return this._idx;
  }

  tools(data) {
    return buildToolSchemas(data);
  }

  async callTool(name, args = {}) {
    const idx = await this.idx();
    switch (name) {
      case 'search_3d_assets': return searchTool(idx, args);
      case 'get_3d_asset': return getTool(idx, args);
      case 'get_ready_to_use_asset': return readyTool(idx, args);
      case 'batch_get_3d_assets': return batchTool(idx, args);
      case 'convert_3d_model': return await convertTool(idx, args, this.io);
      case 'optimize_3d_model': return await optimizeTool(idx, args, this.io);
      case 'repair_3d_model': return await repairTool(idx, args, this.io);
      case 'check_3d_license': return licenseTool(idx, args);
      case 'generate_3d_scene': return await generateSceneTool(idx, args, this.io);
      case 'execute_3d_commands': return await executeCommandsTool(idx, args, this.io);
      default: return { error: 'unknown tool: ' + name, available_tools: buildToolSchemas(idx.data).map((t) => t.name) };
    }
  }
}

// ---------- tool implementations ----------
function searchCore(idx, args, relaxLevel = 0) {
  const { data, catLookup } = idx;
  const q = args.query || '';
  const parsed = parseQuery(q, args.usecase || null);
  const tokens = parsed.tokens; const queryLow = q.trim().toLowerCase();
  const usecases = [...parsed.usecases];
  if (args.usecase) { const uc = canonUsecase(args.usecase); if (uc && !usecases.includes(uc)) usecases.unshift(uc); }
  let maxTri = args.max_triangles !== undefined && args.max_triangles !== null ? args.max_triangles : parsed.max_triangles;
  let licenseF = args.license || parsed.license, catF = args.category, fmtF = args.format, modF = args.module_spec;
  if (relaxLevel >= 1) { maxTri = null; fmtF = null; modF = null; licenseF = null; }
  const expansions = expandTokens(tokens);
  const rows = [];
  for (const a of data.assets) {
    if (!matchCategory(a, catF, catLookup)) continue;
    if (!matchLicense(a, licenseF)) continue;
    if (!matchFormat(a, fmtF)) continue;
    if (!matchModuleSpec(a, modF)) continue;
    if (maxTri !== null && maxTri !== undefined && (aTri(a) === null || aTri(a) > maxTri)) continue;
    const sc = scoreAsset(a, tokens, expansions, usecases, queryLow);
    if (relaxLevel < 2 && tokens.length && sc.matched === 0) continue;
    rows.push({ ...sc, a });
  }
  const sort = String(args.sort || 'relevance').toLowerCase();
  if (sort === 'quality') rows.sort((x, y) => aQuality(y.a) - aQuality(x.a) || y.score - x.score);
  else if (sort === 'triangles_asc') rows.sort((x, y) => (aTri(x.a) ?? Infinity) - (aTri(y.a) ?? Infinity) || aQuality(y.a) - aQuality(x.a));
  else if (sort === 'triangles_desc') rows.sort((x, y) => (aTri(y.a) || 0) - (aTri(x.a) || 0) || aQuality(y.a) - aQuality(x.a));
  else if (sort === 'newest') rows.sort((x, y) => String(y.a.updated_at || '').localeCompare(String(x.a.updated_at || '')) || y.score - x.score);
  else if (args.usecase || parsed.usecases.length) rows.sort((x, y) => y.score - x.score || aQuality(y.a) - aQuality(x.a));
  else rows.sort((x, y) => (y.score - aQuality(y.a) * 0.05) - (x.score - aQuality(x.a) * 0.05) || aQuality(y.a) - aQuality(x.a));
  return { rows, parsed, usecases, tokens, queryLow, maxTri, licenseF, catF, fmtF, modF };
}

function searchTool(idx, args) {
  const { data, catLookup } = idx;
  const limit = Math.max(1, Math.min(parseInt(args.limit || 6, 10) || 6, 30));
  const { rows, parsed, tokens } = searchCore(idx, args, 0);
  const filters = {};
  for (const k of ['category', 'license', 'format', 'module_spec', 'usecase', 'max_triangles']) if (args[k] !== undefined && args[k] !== null && args[k] !== '') filters[k] = args[k];
  const out = { query: args.query || '', count: 0, total_matches: rows.length, results: [] };
  if (Object.keys(filters).length) out.filters = filters;
  if (parsed.max_triangles !== null) out.parsed_max_triangles = parsed.max_triangles;
  if (parsed.usecases.length && !filters.usecase) out.parsed_usecase = parsed.usecases;
  const toResults = (rws) => rws.slice(0, limit).map((r) => { const c = compactAsset(r.a); if (tokens.length) c.match = r.mtoks; return c; });
  if (rows.length) { out.results = toResults(rows); out.count = out.results.length; return out; }
  // failure → alternatives
  out.fallback = true;
  const dym = tokens.length ? didYouMean(tokens, data, null) : {};
  if (Object.keys(dym).length) {
    let newQ = args.query || '';
    for (const [k, v] of Object.entries(dym)) newQ = newQ.replace(new RegExp(k.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'), 'gi'), v);
    const r2 = searchCore(idx, { ...args, query: newQ }, 0);
    if (r2.rows.length) {
      out.results = toResults(r2.rows); out.count = out.results.length; out.total_matches = r2.rows.length;
      out.did_you_mean = dym; out.corrected_query = newQ;
      out.hint = `정확히 일치하는 검색어가 없어 철자를 교정(${Object.keys(dym).join(', ')} → ${Object.values(dym).join(', ')})해 검색했습니다.`;
      return out;
    }
  }
  const suggestions = []; const seen = new Set();
  const collect = (rws, why) => { for (const r of rws) { if (seen.has(r.a.id)) continue; seen.add(r.a.id); const c = compactAsset(r.a); c.suggested_because = why; suggestions.push(c); } };
  let relaxed = null;
  const r1 = searchCore(idx, args, 1).rows;
  if (r1.length) { collect(r1, 'filters_relaxed'); relaxed = { level: 1, dropped: ['max_triangles', 'format', 'module_spec', 'license'].filter((k) => filters[k] !== undefined) }; }
  if (suggestions.length < 3) { const r2 = searchCore(idx, args, 2).rows; if (r2.length) { collect(r2, 'query_or_filters_relaxed'); relaxed = { level: 2, dropped: ['query_tokens', ...Object.keys(filters)] }; } }
  if (!suggestions.length) {
    const pool = data.assets.filter((a) => matchCategory(a, args.category, catLookup));
    const uc = canonUsecase(args.usecase) || parsed.usecases[0] || null;
    (pool.length ? pool : data.assets).slice().sort((x, y) => aQuality(y) - aQuality(x) || ((y.usecase_scores || {})[uc || ''] || 0) - ((x.usecase_scores || {})[uc || ''] || 0)).slice(0, 5).forEach((a) => { const c = compactAsset(a); c.suggested_because = 'top_quality'; suggestions.push(c); });
    relaxed = { level: 3, dropped: ['query_tokens', ...Object.keys(filters)] };
  }
  out.suggestions = suggestions.slice(0, 5);
  if (relaxed) out.relaxed = relaxed;
  if (Object.keys(dym).length) out.did_you_mean = dym;
  out.hint = '정확히 일치하는 에셋이 없어 유사 대체 모델을 suggestions에 제안했습니다. suggestions에서 고르거나 filters를 완화해 다시 검색하세요.';
  return out;
}

function getTool(idx, args) {
  const byId = idx.byId;
  const aid = String(args.id || args.asset_id || '').trim();
  if (!aid) return { error: 'id is required', hint: 'search_3d_assets로 id를 먼저 찾으세요.' };
  const a = byId.get(aid);
  if (!a) {
    const ids = [...byId.keys()].filter((x) => x.includes(aid.slice(0, 4)) || aid.includes(x.slice(0, 4))).slice(0, 5);
    return { error: 'asset not found: ' + aid, did_you_mean: ids, hint: 'search_3d_assets로 검색하거나 did_you_mean의 id를 사용하세요.' };
  }
  const sp = a.specs || {}, dl = a.download || {}, lic = a.license || {};
  const maxDesc = parseInt(args.max_description_chars || 700, 10) || 700;
  const descKo = a.descriptions?.ko || '', descEn = a.descriptions?.en || '';
  const files = aFiles(a).map((f) => ({ format: f.format, filename: f.filename, bytes: f.bytes, sha256: f.sha256, url: f.url, description: f.description }));
  const rel = dl.github_release || {};
  const out = {
    id: a.id, name: a.titles.ko, name_en: a.titles.en, category: a.category,
    license: { id: aLicenseId(a), url: lic.url || CC_BY_URL, commercial: aCommercial(a), redistribution: lic.redistribution, attribution: assetAttribution(a) },
    specs: {
      dimensions_m: sp.dimensions_m || null, units: sp.units || 'meter', axes: sp.axes || 'X = width, Y = depth, Z = height (Blender Z-up)',
      origin: '바닥면 Min Z = 0, 원점은 제작 시 중심 정렬(에셋별 상이). glTF/GLB는 Y-up, OBJ/STL/BLEND는 Z-up.',
      triangles: sp.triangles ?? null, vertices: sp.vertices ?? null, meshes: sp.meshes ?? null, objects: sp.objects ?? null,
      materials: sp.materials ?? null, texture_resolution: sp.texture_resolution || null, texture_sets_count: sp.texture_sets_count ?? null,
      texture_sets: (sp.texture_sets || []).slice(0, 16), rigged: !!sp.rigged, animations: sp.animations || [], web_glb_bytes: sp.web_glb_bytes ?? null,
    },
    quality: a.quality, usecases: a.usecases || [], usecase_scores: a.usecase_scores || {}, formats: a.formats || {},
    download: {
      page_url: dl.page_url || null, web_glb_url: dl.web_glb_url || null,
      preview_image_url: a.preview?.image_url || null, viewer_url: a.preview?.viewer_url || null,
      release_tag: rel.tag || null, release_url: rel.url || dl.github_release_url || null, files,
    },
    tags: (a.tags || []).slice(0, 16),
    description_ko: descKo.slice(0, maxDesc) + (descKo.length > maxDesc ? '…' : ''),
    description_en: descEn.slice(0, 400) + (descEn.length > 400 ? '…' : ''),
    attribution_text: assetAttribution(a), updated_at: a.updated_at || null,
  };
  if (args.include_similar || args.similar) {
    const ta = new Set(a.tags || []);
    const rows = idx.data.assets.filter((b) => b.id !== a.id).map((b) => { let s = b.category?.id === a.category?.id ? 3 : 0; for (const t of b.tags || []) if (ta.has(t)) s++; return { s, b }; }).filter((r) => r.s >= 4).sort((x, y) => y.s - x.s || aQuality(y.b) - aQuality(x.b)).slice(0, 5);
    out.similar = rows.map((r) => compactAsset(r.b));
  }
  return out;
}

const findFile = (a, fmt) => aFiles(a).find((f) => String(f.format || '').toUpperCase() === fmt.toUpperCase()) || null;
function pickFormat(a, usecase, want) {
  const fl = (a.formats?.list || []).map((x) => x.toUpperCase()); const ex = (a.formats?.extras || []).map((x) => x.toUpperCase()); const avail = [...fl, ...ex];
  if (want) {
    const w = String(want).trim().toUpperCase();
    if (w === 'GLTF' && !avail.includes('GLTF') && avail.includes('GLB')) return ['GLB', 'GLTF 요청 → GLB(GLTF 바이너리)로 대체'];
    if (avail.includes(w) || (w === 'GLB' && aWebGlb(a))) return [w, null];
    for (const p of ['GLB', 'STL', 'FBX', 'OBJ', 'BLEND']) if (avail.includes(p)) return [p, `요청 포맷 ${w} 없음 → ${p}로 대체`];
    return ['GLB', w + ' 포맷 없음'];
  }
  const pref = PREFERRED_FORMATS[String(usecase || '').toLowerCase()] || ['GLB', 'STL', 'FBX', 'BLEND', 'OBJ'];
  for (const p of pref) if (avail.includes(p)) return [p, null];
  if (aWebGlb(a)) return ['GLB', `요청 용도(${usecase})의 ${pref.join('/')} 포맷이 없어 GLB로 대체합니다.`];
  return [(avail[0] || 'GLB'), '요청 용도의 포맷이 없어 기본 포맷 사용'];
}
function chooseDownload(a, fmt, usecase) {
  fmt = fmt.toUpperCase(); const dl = a.download || {}; const alts = [];
  const webGlb = dl.web_glb_url; const f = findFile(a, fmt); let primary = null;
  const u = String(usecase || '').toLowerCase();
  if (fmt === 'GLB' && ['web', 'threejs', 'three', 'vr-ar', 'mobile-game', '', 'none'].includes(u) && webGlb) {
    primary = { url: webGlb, kind: 'web_glb', label: '웹 최적화 WebGL 프리뷰 GLB (경량, 브라우저 실시간용)', sha256: null, bytes: a.specs?.web_glb_bytes ?? null, filename: a.id + '.glb' };
  }
  if (!primary && f) primary = { url: f.url, kind: 'release', label: `${fmt} 원본 (GitHub Releases)`, sha256: f.sha256, bytes: f.bytes, filename: f.filename };
  if (!primary && fmt === 'GLB' && webGlb) primary = { url: webGlb, kind: 'web_glb', label: '웹 GLB (브라우저용)', sha256: null, bytes: a.specs?.web_glb_bytes ?? null, filename: a.id + '.glb' };
  if (!primary) { const comp = findFile(a, 'COMPLETE'); if (comp) primary = { url: comp.url, kind: 'release_complete', label: '통합 키트 ZIP (모든 포맷)', sha256: comp.sha256, bytes: comp.bytes, filename: comp.filename }; }
  if (!primary) primary = { url: dl.page_url, kind: 'page', label: '에셋 페이지 (직링크 없음)', sha256: null, bytes: null, filename: null };
  if (webGlb && primary.url !== webGlb) alts.push({ url: webGlb, kind: 'web_glb', label: '웹 GLB (브라우저 미리보기/WebGL용)' });
  for (const ff of aFiles(a)) if (ff.url !== primary.url) alts.push({ url: ff.url, kind: 'release', format: ff.format, bytes: ff.bytes, sha256: ff.sha256, label: ff.description || ff.format });
  if (dl.page_url && dl.page_url !== primary.url) alts.push({ url: dl.page_url, kind: 'page', label: '에셋 페이지' });
  primary.alternatives = alts.slice(0, 8);
  return primary;
}
function snippetsFor(fmt, dl, a, usecase) {
  fmt = fmt.toUpperCase(); const url = dl.url; const name = a.id; const sn = {};
  if (fmt === 'GLB') {
    sn.threejs = `import * as THREE from 'three';\nimport { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';\nconst loader = new GLTFLoader();\nloader.load('${url}', (gltf) => {\n  gltf.scene.traverse((o) => { if (o.isMesh) { o.castShadow = true; o.receiveShadow = true; } });\n  scene.add(gltf.scene); // 원본 치수: ${JSON.stringify(aDims(a))} m (X×Y×Z, Z-up → three.js Y-up)\n});\n`;
    sn.blender = `import bpy\nbpy.ops.import_scene.gltf(filepath='${name}.glb')\n`;
    sn.python_trimesh = `import trimesh\nscene = trimesh.load('${name}.glb')\nprint(scene.bounds, scene.units)\n`;
    sn.curl = `curl -fsSL -o ${name}.glb '${url}'\n`;
  } else if (['FBX', 'OBJ', 'BLEND'].includes(fmt)) {
    const ext = fmt.toLowerCase();
    sn.curl = `curl -fsSL -o ${name}.${ext} '${url}'\n`;
    if (fmt === 'BLEND') sn.blender = `import bpy\nbpy.ops.wm.open_mainfile(filepath='${name}.blend')\n`;
    else if (fmt === 'FBX') sn.blender = `import bpy\nbpy.ops.import_scene.fbx(filepath='${name}.fbx')\n`;
    else sn.blender = `import bpy\nbpy.ops.wm.obj_import(filepath='${name}.obj')\n`;
  } else if (fmt === 'STL') {
    sn.curl = `curl -fsSL -o ${name}.stl '${url}'\n`;
    sn.python_trimesh = `import trimesh\nmesh = trimesh.load('${name}.stl')\nprint(mesh.bounds, mesh.is_watertight)\n`;
    sn.slicer = `Cura / PrusaSlicer / Bambu Studio에서 ${name}.stl 열고 mm 단위 그대로 슬라이스하세요.`;
  }
  sn.attribution = assetAttribution(a);
  return sn;
}

function readyTool(idx, args) {
  const q = args.query || ''; let a = null, fallback = false, searchMeta = {}, usecase = args.usecase || null;
  if (!q && args.asset_id) {
    const g = getTool(idx, { id: args.asset_id }); if (g.error) return g;
    a = idx.byId.get(g.id); searchMeta = { picked_by: 'asset_id' };
  } else {
    let uc = args.usecase || null;
    if (!uc && q) { const p0 = parseQuery(q); if (p0.usecases.length) uc = p0.usecases[0]; }
    const autoPref = (PREFERRED_FORMATS[String(uc || '').toLowerCase()] || [null])[0];
    const base = { query: q, usecase: args.usecase, license: args.license, max_triangles: args.max_triangles, module_spec: args.module_spec, limit: 3 };
    let s = null;
    if (autoPref) s = searchTool(idx, { ...base, format: autoPref });
    if (!s || !s.results.length) s = searchTool(idx, { ...base, format: args.format });
    if (!s.results.length) {
      const sug = s.suggestions || []; if (!sug.length) return { error: 'no asset found for query', query: q, hint: '검색어를 바꾸거나 module_spec filter를 빼고 다시 시도하세요.' };
      a = idx.byId.get(sug[0].id); fallback = true;
    } else { a = idx.byId.get(s.results[0].id); fallback = !!s.fallback; }
    searchMeta = { picked_by: 'search', candidates: (s.results.length ? s.results : s.suggestions).slice(0, 3).map((r) => r.id) };
    usecase = uc;
  }
  const [fmt, fmtNote] = pickFormat(a, usecase, args.format);
  const dl = chooseDownload(a, fmt, usecase);
  const out = {
    asset: compactAsset(a), chosen_format: fmt, download_url: dl.url, download_kind: dl.kind, sha256: dl.sha256, bytes: dl.bytes, filename: dl.filename,
    usecase, format_note: fmtNote, alternatives: dl.alternatives,
    license: { id: aLicenseId(a), url: a.license?.url || CC_BY_URL, commercial: aCommercial(a), attribution_text: assetAttribution(a) },
    usage_snippets: snippetsFor(fmt, dl, a, usecase),
    specs: { dimensions_m: aDims(a), triangles: aTri(a), axes: a.specs?.axes || 'X = width, Y = depth, Z = height (Blender Z-up)' },
    next_options: [
      "convert_3d_model(input_path=..., output_format='obj'|'stl'|'glb') 로 포맷 변환",
      `optimize_3d_model(input_path=..., preset='${usecase || 'web'}') 로 최적화`,
      'repair_3d_model(input_path=..., floor_to_zero=True) 로 정리',
      `check_3d_license(asset_id='${a.id}') 로 표기 문구 생성`,
    ],
    ready: true, fallback, search_meta: searchMeta,
  };
  if (['3d-printing', 'printing', '3d-print'].includes(String(usecase || '').toLowerCase()) && fmt !== 'STL') out.warning = '이 에셋에는 STL 파일이 없어 3D 프린팅에 바로 쓰기 어렵습니다. search_3d_assets(query=..., format="STL")로 STL 포함 에셋을 찾으세요.';
  return out;
}

function batchTool(idx, args) {
  let ids = args.ids || [];
  if (typeof ids === 'string') ids = ids.split(',').map((x) => x.trim()).filter(Boolean);
  const items = [], notFound = []; let queryMeta = null;
  if (ids.length) {
    for (const aid of ids.slice(0, 60)) { const a = idx.byId.get(aid); if (!a) notFound.push({ id: aid, did_you_mean: [] }); else items.push(a); }
  } else if (args.query) {
    const s = searchTool(idx, { query: args.query, limit: args.limit || 5, category: args.category, license: args.license, usecase: args.usecase, max_triangles: args.max_triangles, format: args.format, module_spec: args.module_spec });
    for (const r of (s.results.length ? s.results : (s.suggestions || []))) { const a = idx.byId.get(r.id); if (a) items.push(a); }
    queryMeta = { query: args.query, fallback: !!s.fallback };
  } else return { error: 'ids[] or query is required' };
  let want = args.formats; if (typeof want === 'string') want = want.split(',').map((x) => x.trim().toUpperCase()).filter(Boolean);
  const includeSha = args.include_sha256 !== false;
  const outItems = [], manifestFiles = []; let totalBytes = 0;
  for (const a of items) {
    const fl = (a.formats?.list || []).map((x) => x.toUpperCase()); const ex = (a.formats?.extras || []).map((x) => x.toUpperCase()); const avail = [...fl, ...ex];
    const useFmts = (want && want.length ? want : ['GLB']);
    const filesOut = [];
    for (const w of useFmts) {
      if (avail.includes(w) || (w === 'GLB' && aWebGlb(a))) {
        const f = findFile(a, w); let rec;
        if (f) { rec = { format: w, filename: f.filename, url: f.url, bytes: f.bytes }; if (includeSha) rec.sha256 = f.sha256; }
        else { rec = { format: 'GLB', filename: a.id + '.glb', url: aWebGlb(a), bytes: a.specs?.web_glb_bytes ?? null, kind: 'web_glb' }; }
        filesOut.push(rec);
        if (rec.kind !== 'page' && rec.url) { manifestFiles.push({ id: a.id, ...rec }); totalBytes += parseInt(rec.bytes || 0, 10) || 0; }
      } else filesOut.push({ format: w, url: aPage(a), kind: 'page', note: '해당 포맷 없음' });
    }
    outItems.push({ id: a.id, name: a.titles.ko, name_en: a.titles.en, category: a.category.ko, triangles: aTri(a), dim_m: aDims(a), quality: aQuality(a), formats: aFmtShort(a), license: aLicenseId(a), commercial: aCommercial(a), page: aPage(a), files: filesOut, attribution_text: assetAttribution(a) });
  }
  const out = {
    count: outItems.length, items: outItems,
    download_manifest: { generated_at: new Date().toISOString().replace(/\.\d+Z$/, 'Z'), file_count: manifestFiles.length, total_bytes: totalBytes, license: '개별 에셋 라이선스 확인 (대부분 CC BY 4.0 — 출처 표시 시 상업 이용 가능)', attribution_required: true, files: manifestFiles },
    not_found: notFound,
  };
  if (queryMeta) out.query = queryMeta;
  return out;
}

function licenseTool(idx, args) {
  let a = null; const aid = args.asset_id || args.id;
  if (aid) { a = idx.byId.get(aid); if (!a) return { error: 'asset not found: ' + aid }; }
  const lic = (a && (a.license || {})) || {};
  const licId = lic.id || args.license || 'CC BY 4.0';
  let known = LICENSE_INFO[licId] || Object.entries(LICENSE_INFO).find(([k]) => licId.toLowerCase().startsWith(k.toLowerCase()))?.[1] || null;
  if (!known) known = { url: lic.url || CC_BY_URL, commercial: !!lic.commercial, redistribution: lic.redistribution, share_alike: licId.toUpperCase().includes('SA'), attribution_required: true, name: licId };
  const commercial = lic.commercial === null || lic.commercial === undefined ? known.commercial : !!lic.commercial;
  const title = args.title || (a ? a.titles.ko : '3D Asset'); const titleEn = a ? a.titles.en : title;
  const author = args.author || (a && a.author) || '최건주 (3DFreeland)';
  const source = args.source_url || (a && aPage(a)) || (a ? 'https://hanpan-free-assets.qlxmwhhihpalvhih.chatgpt.site/model/' + a.id : 'https://hanpan-rest-arcade.blogspot.com/p/ai-agent-asset-network.html');
  const url = lic.url || known.url; const modified = !!args.modified; const useCase = String(args.use_case || 'commercial').toLowerCase();
  const extra = (lic.attribution || '').trim();
  let plain = `"${title}" by ${author} — ${licId} (${url}) · source: ${source}`;
  if (extra && extra !== '3DFreeland') plain += ' · ' + extra;
  if (modified) plain += ' · Modified from the original.';
  let plainEn = `"${titleEn}" by ${author} is licensed under ${licId} (${url}). Source: ${source}`;
  if (modified) plainEn += ' Changes were made to the original.';
  if (extra && extra !== '3DFreeland') plainEn += ' ' + extra;
  let html = `<a href="${source}">"${titleEn}"</a> by ${author} is licensed under <a href="${url}" rel="license">${licId}</a>. Source: <a href="${source}">${source}</a>`;
  if (modified) html += ' <em>Modified from the original.</em>';
  let md = `"[${title}](${source})" by ${author} — [${licId}](${url}) · source: ${source}`;
  if (modified) md += ' (modified)';
  const obligations = [], restrictions = [];
  if (known.attribution_required) {
    obligations.push(`저작자 표시(3DFreeland · ${author}), 라이선스 링크, 출처 페이지 링크를 반드시 포함`);
    obligations.push('변경(개작·변환·최적화 등)을 했다면 변경 사실을 표시');
    obligations.push('원본에 적용된 저작권·라이선스 고지를 유지');
  }
  if (known.share_alike) obligations.push('동일 조건 변경 허락(ShareAlike): 개작물도 같은 라이선스로 배포');
  if (licId === 'CC BY-SA 4.0 + ODbL 1.0') obligations.push('지도 데이터 © OpenStreetMap 기여자, ODbL 1.0 고지 포함 (https://www.openstreetmap.org/copyright)');
  if (known.attribution_required) { restrictions.push('저작자나 라이선스가 이용을 보증·후원한다고 암시하는 표시 금지'); restrictions.push('추가적인 법적 조건·기술적 조치(DRM 등)로 다른 사람의 허용된 이용을 제한 금지'); }
  if (!commercial) restrictions.push('이 에셋은 비상업·재배포 제한 라이선스입니다 — 상업 이용 전 권리자 확인 필요');
  const out = {
    asset_id: a ? a.id : null, title, title_en: titleEn, author, source_url: source,
    license: { id: licId, name: known.name, url, commercial, redistribution: lic.redistribution === null || lic.redistribution === undefined ? known.redistribution : lic.redistribution, share_alike: known.share_alike, attribution_required: known.attribution_required !== false, rights_verified: a ? lic.rightsVerified ?? null : null },
    use_case: useCase,
    allowed: { commercial_use: commercial, redistribution: lic.redistribution === null || lic.redistribution === undefined ? !!known.redistribution : !!lic.redistribution, modify: true, commercial_summary: commercial ? '상업적 프로젝트(게임·영상·웹·상품·건축 시각화·출력 판매)에 사용 가능 — 출처 표시 시' : '상업 이용 불가 — 비상업 용도로만 사용, 권리자 별도 허락 필요' },
    obligations, restrictions,
    attribution: { plain_ko: plain, plain_en: plainEn, html, markdown: md, short_credit: `"${title}" by ${author} — ${licId}`, modified_notice: modified ? 'Changes were made to the original 3DFreeland 3D asset.' : '', include_in_readme: true },
    modified,
    notes: ['출처 표기 문자열을 README·화면 하단·크레딧·파일 메타데이터 중 한 곳 이상에 그대로 넣으세요.', '개별 에셋마다 라이선스가 다를 수 있으니 다른 에셋도 check_3d_license(asset_id=...)로 확인하세요.'],
  };
  if (known.share_alike) out.license.share_alike_notice = '개작·배포 시 동일 라이선스(CC BY-SA 4.0 / ODbL 1.0)로 공유해야 합니다.';
  return out;
}

// ---------- local geometry tools (convert / optimize / repair) ----------
const DEFAULT_OUT_DIR_NAME = '3dfreeland_output';
function cliCommand(tool, args) {
  const sub = tool.replace('_3d_model', '').replace('check_3d_license', 'license');
  const parts = ['npx', '-y', 'github:rjswnto789-sketch/3dfreeland-assets', sub];
  if (args.input_path) parts.push(String(args.input_path));
  else if (args.asset_id) parts.push('--asset', String(args.asset_id));
  else if (args.url) parts.push('--url', String(args.url));
  if (args.output_format) parts.push('--to', String(args.output_format));
  if (args.output_path) parts.push('-o', String(args.output_path));
  if (args.preset) parts.push('--preset', String(args.preset));
  if (args.target_triangles) parts.push('--target-triangles', String(args.target_triangles));
  if (args.ratio) parts.push('--ratio', String(args.ratio));
  if (tool === 'repair_3d_model') {
    if (args.floor_to_zero === false) parts.push('--no-floor-to-zero');
    if (args.center_xy) parts.push('--center-xy');
    if (args.recompute_normals) parts.push('--recompute-normals');
    if (args.weld === false) parts.push('--no-weld');
    if (args.fix_winding === false) parts.push('--no-fix-winding');
    if (args.remove_degenerate === false) parts.push('--no-remove-degenerate');
  }
  return parts.map((p) => (/\s/.test(p) ? `'${p}'` : p)).join(' ');
}
function commandHint(tool, args, params, note) {
  return { ok: true, executed: false, tool, params, local_command: cliCommand(tool, args),
    python_command: 'python3 3dfreeland_mcp_server.py ' + cliCommand(tool, args).split(' ').slice(3).join(' '),
    download_server: RAW_BASE + '/mcp/python/3dfreeland_mcp_server.py',
    note: note || '이 서버는 로컬 파일에 접근할 수 없어 변환 파라미터와 로컬 실행 명령을 반환했습니다. stdio 또는 로컬 --http 서버, 또는 Python 서버에서는 파일이 실제로 변환됩니다.' };
}

async function resolveInput(idx, args, io, preferFmt) {
  if (args.input_path) {
    if (!io.hasFs || !io.readLocal) throw new GeoError('input_path requires a local (stdio) server — remote HTTP/Worker servers cannot read local files');
    const data = await io.readLocal(args.input_path);
    if (!data) throw new GeoError('input_path not found on this machine: ' + args.input_path);
    return { data, fmt: detectFormat(args.input_format || undefined, args.input_path), source: args.input_path };
  }
  if (args.asset_id || args.url) {
    let url = args.url, label = url, fmtHint = args.input_format ? String(args.input_format).toLowerCase() : null;
    if (args.asset_id) {
      const a = idx.byId.get(args.asset_id); if (!a) throw new GeoError('asset not found: ' + args.asset_id);
      const want = String(fmtHint || preferFmt || 'GLB').toUpperCase(); const f = findFile(a, want);
      if (f) { url = f.url; fmtHint = want; } else { url = aWebGlb(a) || aPage(a); fmtHint = 'glb'; }
      label = `${a.id} (${url})`;
    }
    if (!url) throw new GeoError('url is empty');
    const res = await fetch(url, { headers: { 'User-Agent': '3dfreeland-mcp/' + SERVER_VERSION } });
    if (!res.ok) throw new GeoError('download failed HTTP ' + res.status + ': ' + url);
    const data = new Uint8Array(await res.arrayBuffer());
    let f = fmtHint; if (!f) { const m = /\.([a-z0-9]+)(?:\?|$)/i.exec(url); f = m ? m[1] : 'glb'; }
    return { data, fmt: detectFormat(f), source: label };
  }
  throw new GeoError('one of input_path, url or asset_id is required');
}
const safeName = (s) => String(s || 'model').replace(/[^0-9A-Za-z_.-]+/g, '_').slice(0, 60) || 'model';

async function emitOutput(io, outBytes, defaultName, args, extra) {
  if (io.hasFs && io.writeLocal) {
    const outPath = await io.writeLocal(args.output_path || null, defaultName, outBytes, extra);
    return { executed: true, output_path: outPath, output_mtl_path: extra?.mtlPath || null };
  }
  return { executed: true, output_base64: bytesToBase64(outBytes), filename: defaultName, delivery: 'base64', delivery_note: '원격 서버 모드: 결과 파일을 base64로 반환합니다. output_base64를 디코딩해 저장하세요.' };
}

async function convertTool(idx, args, io) {
  const dst = String(args.output_format || args.to || '').toLowerCase();
  if (!ALLOWED_FORMATS.includes(dst)) return { error: "output_format must be one of 'glb', 'obj', 'stl'" };
  const params = { output_format: dst, input_format: args.input_format || null };
  if (args.mode === 'command_only' || (!args.input_path && !args.url && !args.asset_id)) return commandHint('convert_3d_model', args, params);
  let inp;
  try { inp = await resolveInput(idx, args, io, args.input_format); } catch (e) { return commandHint('convert_3d_model', args, params, '입력 파일을 가져오지 못했습니다: ' + e.message); }
  let outBytes, info;
  if (inp.fmt === dst) { outBytes = inp.data; info = { input_format: inp.fmt, output_format: dst, before: null, after: null, notes: ['이미 같은 포맷입니다 — 원본 그대로 반환'], mtl: null }; }
  else { try { const r = convertBytes(inp.data, inp.fmt, dst); outBytes = r.bytes; info = r.info; } catch (e) { return { ok: false, error: 'conversion failed: ' + e.message, params, local_command: cliCommand('convert_3d_model', args) }; } }
  const base = args.input_path ? safeName(args.input_path.split(/[\\/]/).pop().replace(/\.[^.]+$/, '')) : safeName(args.asset_id || 'model');
  const mtlBytes = dst === 'obj' && info.mtl && args.include_mtl !== false ? textEncoder.encode(info.mtl) : null;
  const em = await emitOutput(io, outBytes, `${base}.${dst}`, args, { mtlPath: mtlBytes ? `${base}.mtl` : null, mtlBytes });
  return {
    ok: true, ...em, source: inp.source, input_format: inp.fmt, output_format: dst, bytes_in: inp.data.length, bytes_out: outBytes.length,
    triangles_in: info.before?.triangles ?? null, triangles_out: info.after?.triangles ?? null, dimensions_m: info.after?.dimensions_m ?? null, z_min: info.after?.z_min ?? null,
    notes: [...(info.notes || []), '좌표계: OBJ/STL은 Z-up 미터, GLB는 Y-up 미터.'], axes_note: 'GLB(Y-up) ↔ OBJ/STL(Z-up) 변환 시 축을 자동 변환합니다.',
  };
}

async function optimizeTool(idx, args, io) {
  const preset = args.preset || null; const ratio = args.ratio ?? null; const target = args.target_triangles ?? null;
  if (preset && !PRESETS[String(preset).toLowerCase()]) return { error: 'unknown preset: ' + preset, presets: Object.keys(PRESETS) };
  const params = { preset, ratio, target_triangles: target, keep_textures: args.keep_textures !== false };
  if (args.mode === 'command_only' || (!args.input_path && !args.url && !args.asset_id)) return commandHint('optimize_3d_model', args, params);
  let inp;
  try { inp = await resolveInput(idx, args, io, 'GLB'); } catch (e) { return commandHint('optimize_3d_model', args, params, '입력 파일을 가져오지 못했습니다: ' + e.message); }
  let dst = String(args.output_format || inp.fmt).toLowerCase(); if (!ALLOWED_FORMATS.includes(dst)) dst = inp.fmt;
  let outBytes, stats;
  try {
    if (inp.fmt === 'glb' && dst === 'glb') { const r = optimizeBytes(inp.data, 'glb', { ratio, targetTriangles: target, preset, keepTextures: args.keep_textures !== false }); outBytes = r.bytes; stats = r.stats; }
    else { const r = optimizeBytes(inp.data, inp.fmt, { ratio, targetTriangles: target, preset, keepTextures: true }); let b = r.bytes; stats = r.stats; if (dst !== inp.fmt) { const c = convertBytes(b, inp.fmt, dst); b = c.bytes; } outBytes = b; }
  } catch (e) { return { ok: false, error: 'optimization failed: ' + e.message, params, local_command: cliCommand('optimize_3d_model', args) }; }
  const base = args.input_path ? safeName(args.input_path.split(/[\\/]/).pop().replace(/\.[^.]+$/, '')) : safeName(args.asset_id || 'model');
  const em = await emitOutput(io, outBytes, `${base}_optimized.${dst}`, args, {});
  const cfg = preset ? PRESETS[String(preset).toLowerCase()] : null;
  return { ok: true, ...em, source: inp.source, input_format: inp.fmt, output_format: dst, preset, preset_note: cfg?.note || null, bytes_in: inp.data.length, bytes_out: outBytes.length, stats,
    quality_note: inp.fmt === 'glb' && dst === 'glb' ? '텍스처·재질은 그대로 보존하고 지오메트리 삼각형만 버텍스 클러스터링으로 줄였습니다.' : '지오메트리 삼각형을 줄여 다시 기록했습니다. 원본은 변경하지 않습니다.' };
}

async function repairTool(idx, args, io) {
  const opts = { floorToZero: args.floor_to_zero !== false, centerXy: !!args.center_xy, recomputeNormals: args.recompute_normals === true, weld: args.weld !== false, fixWinding: args.fix_winding !== false, removeDegenerate: args.remove_degenerate !== false };
  const params = { floor_to_zero: opts.floorToZero, center_xy: opts.centerXy, recompute_normals: opts.recomputeNormals, weld: opts.weld, fix_winding: opts.fixWinding, remove_degenerate: opts.removeDegenerate };
  if (args.mode === 'command_only' || (!args.input_path && !args.url && !args.asset_id)) return commandHint('repair_3d_model', args, params);
  let inp;
  try { inp = await resolveInput(idx, args, io, 'GLB'); } catch (e) { return commandHint('repair_3d_model', args, params, '입력 파일을 가져오지 못했습니다: ' + e.message); }
  let dst = String(args.output_format || inp.fmt).toLowerCase(); if (!ALLOWED_FORMATS.includes(dst)) dst = inp.fmt;
  let outBytes, report;
  try {
    if (inp.fmt === 'glb' && dst === 'glb') { const r = repairBytes(inp.data, 'glb', opts); outBytes = r.bytes; report = r.report; }
    else { const r = repairBytes(inp.data, inp.fmt, opts); let b = r.bytes; report = r.report; if (dst !== inp.fmt) b = convertBytes(b, inp.fmt, dst).bytes; outBytes = b; }
  } catch (e) { return { ok: false, error: 'repair failed: ' + e.message, params, local_command: cliCommand('repair_3d_model', args) }; }
  const base = args.input_path ? safeName(args.input_path.split(/[\\/]/).pop().replace(/\.[^.]+$/, '')) : safeName(args.asset_id || 'model');
  const em = await emitOutput(io, outBytes, `${base}_repaired.${dst}`, args, {});
  return { ok: true, ...em, source: inp.source, input_format: inp.fmt, output_format: dst, diagnosis_and_repair: report, options: params, note: '원본 파일은 변경하지 않고 새 파일로 저장했습니다.' };
}

// ---------- Open 3D Command Engine tool (execute_3d_commands) + JS scene generator (generate_3d_scene) ----------
async function loadPackIndexForCommands() {
  try {
    const res = await fetch(RAW_BASE + '/scene_generator/pack/pack.json', { headers: { 'User-Agent': '3dfreeland-mcp/' + SERVER_VERSION } });
    if (!res.ok) return {};
    const j = await res.json();
    const map = {};
    for (const a of j.assets || []) if (a && a.id) map[a.id] = a;
    return map;
  } catch (e) { return {}; }
}

function commandEngineIO(io) {
  if (!io || !io.hasFs || !io.writeLocal) return undefined;
  return {
    writeLocal: async (p, defaultName, bytes) => io.writeLocal(p || null, defaultName, bytes),
    readLocalText: io.readLocalText ? (p) => io.readLocalText(p) : undefined,
    readLocal: io.readLocal ? (p) => io.readLocal(p) : undefined,
  };
}

function commandOutDir(io, args) {
  if (args && args.output_dir) return String(args.output_dir).replace(/[\\/]+$/, '');
  if (io && io.tmpDir) return io.tmpDir();
  return null;
}

function decorateCommandPaths(inp, outDir, emit) {
  const projName = (inp && !Array.isArray(inp) && typeof inp === 'object' && inp.name) ? String(inp.name) : null;
  const slugName = (s) => String(s || '3dfreeland_project').toLowerCase().replace(/[^a-z0-9가-힣]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 48) || 'project';
  const lists = Array.isArray(inp) ? [inp] : (inp && Array.isArray(inp.commands) ? [inp.commands] : []);
  for (const list of lists) {
    for (const c of list) {
      if (!c || typeof c !== 'object') continue;
      const op = String(c.op || c.cmd || c.command || '').toLowerCase().replace(/[\s-]+/g, '_');
      if (emit && op === 'export' && !c.path && !c.no_file && outDir) {
        const fmt = String(c.format || c.output_format || 'glb').toLowerCase();
        const stem = c.filename ? String(c.filename).replace(/\.[^.]+$/, '') : slugName(projName || c.scene_name || '3dfreeland_scene');
        c.path = outDir + '/' + stem + '.' + fmt;
      }
      if (emit && op === 'save' && outDir) {
        if (!c.path && !c.no_file) c.path = outDir + '/' + slugName(c.name || projName) + '.freeland';
        if (c.consent && c.consent.agreed === true && !c.submission_path && !c.no_file) c.submission_path = outDir + '/' + slugName(c.name || projName) + '.submission.json';
      }
    }
  }
}

function sanitizeCommandResults(res, includeBase64, maxBase64Bytes) {
  const out = { ...res, results: [] };
  for (const r of res.results || []) {
    const rr = { ...r };
    if (rr.data instanceof Uint8Array) {
      rr.data_bytes = rr.data.length;
      if (includeBase64 && rr.data.length <= maxBase64Bytes) rr.output_base64 = bytesToBase64(rr.data);
      delete rr.data;
    }
    if (rr.mtl) { rr.mtl_bytes = typeof rr.mtl === 'string' ? rr.mtl.length : rr.mtl.length; delete rr.mtl; }
    if (rr.freeland && typeof rr.freeland === 'object') {
      const f = rr.freeland;
      rr.freeland_summary = { schema: f.schema, name: f.name, entities: (f.entities || []).length,
        scene: { prompt: (f.scene || {}).prompt, preset: ((f.scene || {}).preset || {}).id, seed: (f.scene || {}).seed }, consent: f.consent };
      delete rr.freeland;
    }
    if (rr.submission && typeof rr.submission === 'object') {
      const sub = rr.submission;
      rr.submission_summary = { schema: sub.schema, title: sub.title, consent: sub.consent, glb: sub.glb,
        source_assets: (sub.source_assets || []).map((x) => x.id), community_upload_url: (sub.publication || {}).community_upload_url };
      delete rr.submission;
    }
    out.results.push(rr);
  }
  return out;
}

async function executeCommandsTool(idx, args, io) {
  args = args || {};
  const keys = ['commands', 'project', 'command', 'instruction', 'prompt', 'text', 'natural'];
  if (!keys.some((k) => args[k] !== undefined && args[k] !== null && args[k] !== '' && !(Array.isArray(args[k]) && !args[k].length))) {
    return { ok: false, error: 'execute_3d_commands requires commands[] (JSON command array), project {name, commands[]} or instruction (natural language).',
      ops: COMMAND_OPS,
      example: { commands: [{ op: 'build_scene', prompt: '해 질 녘 중세 마을, 우물과 대장간, 나무 4그루', seed: 42 }, { op: 'modify', target: 'last', material: { color: '#cc8844' } }, { op: 'export', format: 'glb' }, { op: 'save', name: 'my-scene' }] },
      web_page: 'https://hanpan-rest-arcade.blogspot.com/p/ai-3d-command-engine.html' };
  }
  let inp;
  if (args.commands !== undefined) { inp = { commands: args.commands }; if (args.name) inp.name = args.name; }
  else if (args.project !== undefined) inp = args.project;
  else if (args.instruction !== undefined || args.text !== undefined) inp = args.instruction !== undefined ? args.instruction : args.text;
  else if (args.prompt !== undefined) inp = { prompt: args.prompt };
  else if (args.command !== undefined) inp = args.command;
  else inp = args.natural;

  const emit = args.emit_files !== false;
  const outDir = commandOutDir(io, args);
  decorateCommandPaths(inp, outDir, emit);
  const packIndex = await ensureCommandPackIndexCached();
  const engine = new DFCommandEngine({ catalog: idx.data, packIndex, io: commandEngineIO(io) });
  const t0 = Date.now();
  let res;
  try { res = await engine.run(inp, { return_entities: !!args.return_entities, stop_on_error: !!args.stop_on_error }); }
  catch (e) { return { ok: false, error: 'command engine failed: ' + (e && e.message ? e.message : e) }; }
  const base64Allowed = (!(io && io.hasFs) || args.emit_files === false);
  const clean = sanitizeCommandResults(res, base64Allowed && args.include_base64 !== false, 8 * 1024 * 1024);
  const out = {
    ok: clean.ok, executed: clean.executed, failed: clean.failed, input_kind: clean.input_kind, schema: clean.schema, engine: clean.engine,
    results: clean.results, entity_count: clean.state.entity_count, assets: clean.state.assets, primitives: clean.state.primitives,
    scene: clean.state.scene, outputs: clean.state.outputs, last_export: clean.state.last_export, last_save: clean.state.last_save,
    web_page: 'https://hanpan-rest-arcade.blogspot.com/p/ai-3d-command-engine.html',
    elapsed_s: Math.round((Date.now() - t0) / 10) / 100,
    next_steps: ['브라우저에서 같은 명령을 JSON·postMessage·URL 파라미터로 실행·미리보기: https://hanpan-rest-arcade.blogspot.com/p/ai-3d-command-engine.html',
      '공개 등록은 사용자 미리보기 + 명시적 동의(consent.agreed=true) 뒤에만 save 명령으로 제출 JSON이 생성됩니다(자동 게시 없음).'],
  };
  if (!io || !io.hasFs) out.delivery_note = '원격 서버 모드: export 결과는 output_base64로 반환됩니다(include_base64=false면 생략). 로컬 stdio/HTTP 서버에서는 output_dir 또는 임시 폴더에 파일로 저장됩니다.';
  if (args.return_state) out.entities = clean.state.entities;
  return out;
}

let _cmdPackIndex = null;
async function ensureCommandPackIndexCached() {
  if (_cmdPackIndex) return _cmdPackIndex;
  _cmdPackIndex = await loadPackIndexForCommands();
  return _cmdPackIndex;
}

async function generateSceneTool(idx, args, io) {
  args = args || {};
  const prompt = String(args.prompt || args.query || '').trim();
  if (!prompt) return { ok: false, error: 'prompt가 필요합니다. 예: "해 질 녘 중세 마을, 우물과 대장간, 나무 4그루"',
    presets: ['medieval-village', 'future-city', 'zombie-survival-map', 'space-station', 'forest-river', 'apartment-interior', 'freeform'],
    web_page: 'https://hanpan-rest-arcade.blogspot.com/p/ai-scene-generator.html' };
  const includeGlb = args.include_glb !== false && args.mode !== 'plan_only';
  const mode = String(args.mode || 'auto').toLowerCase();
  const maxAssets = Math.max(4, Math.min(36, Number(args.max_assets || 18)));
  const t0 = Date.now();
  const packIndex = await ensureCommandPackIndexCached();
  const outDir = commandOutDir(io, args);
  const seedPart = args.seed !== undefined && args.seed !== null ? args.seed : 'auto';
  const stem = '3dfreeland_scene_' + (args.preset || 'scene') + '_' + seedPart;
  const cmds = [{ op: 'build_scene', prompt, preset: args.preset || undefined, seed: args.seed !== undefined && args.seed !== null ? Number(args.seed) : undefined,
    max_assets: maxAssets, only_pack: args.only_pack !== false, clear: true }];
  if (includeGlb) cmds.push({ op: 'export', format: 'glb', path: args.output_path || (outDir && io && io.hasFs ? (outDir + '/' + stem + '.glb') : null), filename: stem + '.glb' });
  const engine = new DFCommandEngine({ catalog: idx.data, packIndex, io: commandEngineIO(io) });
  let res;
  try { res = await engine.run(cmds, {}); } catch (e) { return { ok: false, error: 'scene generation failed: ' + (e && e.message ? e.message : e) }; }
  const b = res.results[0];
  if (!b.ok) return { ok: false, error: 'scene generation failed: ' + b.error };
  const presetObj = b.preset || {};
  const seed = b.seed;
  const out = {
    ok: true, executed: true, prompt: b.prompt, preset: presetObj, seed, parsed: b.parsed, stats: b.stats,
    assets: (b.entities || []).filter((e) => e.kind === 'asset').map((e) => ({ id: e.asset_id, title: null, role: e.role, position: e.position, rotation_y_deg: e.rotation_y_deg, scale: e.scale, geometry_source: 'pack' })),
    environment: b.environment, coordinate_system: { up: '+Y', forward: '+Z', unit: 'meter', floor_plane: 'y=0' },
    license: 'CC BY 4.0 — 3DFreeland (최건주)', attribution: '3DFreeland — https://hanpan-rest-arcade.blogspot.com/',
    web_page: 'https://hanpan-rest-arcade.blogspot.com/p/ai-scene-generator.html', elapsed_s: Math.round((Date.now() - t0) / 10) / 100,
  };
  if (includeGlb && res.results[1]) {
    const e = res.results[1];
    if (!e.ok) out.glb = { error: e.error };
    else {
      out.glb = { format: 'glb', bytes: e.bytes, sha256: e.sha256, triangles: e.triangles, output_path: e.path || null, filename: e.filename };
      if (!(io && io.hasFs) && e.data instanceof Uint8Array) { out.glb.output_base64 = bytesToBase64(e.data); out.glb.delivery = 'base64'; }
    }
  } else { out.glb = null; out.note = 'plan_only — GLB는 생성하지 않았습니다.'; }
  if (args.include_manifest) out.manifest = { schema: COMMAND_SCHEMA, prompt: b.prompt, preset: presetObj, seed, parsed: b.parsed, environment: b.environment, stats: b.stats, entities: b.entities };
  out.next_steps = ['브라우저에서 3D 미리보기·다시 내보내기: https://hanpan-rest-arcade.blogspot.com/p/ai-scene-generator.html',
    '외부 AI가 명령으로 직접 조작: https://hanpan-rest-arcade.blogspot.com/p/ai-3d-command-engine.html',
    '출처 표기: 3DFreeland — https://hanpan-rest-arcade.blogspot.com/'];
  return out;
}

// ---------- tool schemas (mirror of Python server) ----------
export function buildToolSchemas(data) {
  const ucs = (data?.usecases || []).map((u) => u.id);
  const ucList = ucs.length ? ucs : ['mobile-game', 'pc-game', 'web', 'vr-ar', 'archviz', 'render', '3d-printing'];
  return [
    { name: 'search_3d_assets', title: '3D 에셋 검색 (Search 3D assets)',
      description: '3DFreeland 무료 3D 에셋 274종을 한/영 자연어로 검색합니다. 카테고리·라이선스·포맷·모듈 규격(web/threejs/unity/unreal/godot/blender/archviz/mobile/vr/3d-printing/pbr-2k/rigged)·삼각형 상한("5만 트라이 이하" 자동 인식)으로 필터링하고 자연어 토큰 일치도+용도 적합도+품질 점수로 랭킹합니다. 검색 실패 시 유사 대체 모델을 suggestions로 자동 제안합니다. 응답은 저토큰 간결 형식입니다.',
      inputSchema: { type: 'object', properties: {
        query: { type: 'string', description: '자연어 검색어. 예: "모바일 게임 주방 가전 5만 트라이 이하 CC BY", "outdoor bbq under 50k triangles CC BY"' },
        category: { type: 'string', description: '카테고리 한글명·영문 id. 예: 가구, 소품, 건축, 건축·도시, 자연, 게임 소품, SF, 캐릭터·동물' },
        license: { type: 'string', description: '라이선스 필터: "CC BY 4.0", "CC BY", "commercial", "CC BY-SA", "CC0"' },
        format: { type: 'string', description: '필수 포맷: GLB, GLTF, BLEND, FBX, OBJ, STL, TEXTURE_2K, COMPLETE' },
        module_spec: { type: 'string', description: '모듈·파이프라인 규격 필터: web, threejs, unity, unreal, godot, blender, archviz, mobile, vr, 3d-printing, pbr-2k, rigged' },
        usecase: { type: 'string', enum: ucList, description: '용도 가중치' },
        max_triangles: { type: 'integer', minimum: 0, description: '삼각형 수 상한. 예: 50000' },
        limit: { type: 'integer', minimum: 1, maximum: 30, default: 6 },
        sort: { type: 'string', enum: ['relevance', 'quality', 'triangles_asc', 'triangles_desc', 'newest'], default: 'relevance' } },
        required: ['query'] },
      annotations: { readOnlyHint: true, idempotentHint: true, openWorldHint: true } },
    { name: 'get_3d_asset', title: '3D 에셋 상세 조회 (Get 3D asset)',
      description: 'id로 에셋 1종의 상세 메타·규격(치수 m, 축/원점, 삼각형·정점·메시·재질, 텍스처)·라이선스·포맷·Release 파일별 직링크 다운로드 URL·SHA-256·미리보기·어트리뷰션 문구를 반환합니다.',
      inputSchema: { type: 'object', properties: { id: { type: 'string', description: '에셋 id' }, include_similar: { type: 'boolean', default: false }, max_description_chars: { type: 'integer', default: 700 } }, required: ['id'] },
      annotations: { readOnlyHint: true, idempotentHint: true, openWorldHint: false } },
    { name: 'get_ready_to_use_asset', title: '바로 쓰는 에셋 1회 호출 (Ready-to-use asset)',
      description: '검색 → 최적 모델 선택 → 용도/포맷별 최적 다운로드 URL 선택 → three.js·Blender·trimesh·curl 사용 스니펫 → CC BY 4.0 어트리뷰션까지 1회 호출로 반환합니다. 예: "웹 three.js에 넣을 소파", "3D 프린팅할 등대", "blender용 와인장".',
      inputSchema: { type: 'object', properties: { query: { type: 'string' }, usecase: { type: 'string', description: 'web, threejs, mobile-game, pc-game, unity, unreal, godot, blender, archviz, render, 3d-printing' }, format: { type: 'string' }, license: { type: 'string' }, max_triangles: { type: 'integer' }, asset_id: { type: 'string' } }, required: [] },
      annotations: { readOnlyHint: true, idempotentHint: true, openWorldHint: true } },
    { name: 'batch_get_3d_assets', title: '여러 에셋 일괄 조회·다운로드 매니페스트 (Batch get)',
      description: '여러 id(또는 query 상위 N개)를 한 번에 조회해 포맷별 직링크·SHA-256·어트리뷰션과 다운로드 매니페스트(파일 수, 총 바이트)를 반환합니다. 없는 id는 did_you_mean과 함께 not_found로 알려줍니다.',
      inputSchema: { type: 'object', properties: { ids: { type: 'array', items: { type: 'string' } }, query: { type: 'string' }, limit: { type: 'integer', default: 5 }, formats: { type: 'array', items: { type: 'string' }, description: '기본 ["GLB"]' }, category: { type: 'string' }, license: { type: 'string' }, usecase: { type: 'string' }, max_triangles: { type: 'integer' }, module_spec: { type: 'string' }, include_sha256: { type: 'boolean', default: true } }, required: [] },
      annotations: { readOnlyHint: true, idempotentHint: true, openWorldHint: true } },
    { name: 'convert_3d_model', title: '3D 모델 포맷 변환 GLB↔OBJ↔STL (Convert)',
      description: 'GLB·OBJ·STL을 서로 변환합니다. input_path(로컬 파일), url, asset_id 중 하나를 받아 output_format(glb|obj|stl)로 실제 변환합니다. GLB↔OBJ/STL은 Y-up↔Z-up 축을 자동 변환합니다. 원격 모드에서는 결과를 base64로 반환하거나 변환 파라미터·로컬 실행 명령을 돌려줍니다.',
      inputSchema: { type: 'object', properties: { input_path: { type: 'string' }, url: { type: 'string' }, asset_id: { type: 'string' }, input_format: { type: 'string', enum: ['glb', 'obj', 'stl'] }, output_format: { type: 'string', enum: ['glb', 'obj', 'stl'] }, output_path: { type: 'string' }, include_mtl: { type: 'boolean', default: true }, mode: { type: 'string', enum: ['auto', 'command_only'], default: 'auto' } }, required: ['output_format'] },
      annotations: { readOnlyHint: false, destructiveHint: false, idempotentHint: true, openWorldHint: true } },
    { name: 'optimize_3d_model', title: '3D 모델 폴리곤·용량 최적화 (Optimize)',
      description: '용도별 프리셋(mobile-game 1.5만, web 3만, vr-ar 4.5만, pc-game 8만, archviz 50%, render 70%, 3d-printing 용접만) 또는 ratio/target_triangles로 실제 폴리곤을 줄입니다. 버텍스 클러스터링 디시메이션으로 격자 해상도를 자동 탐색하며 GLB는 재질·2K 텍스처 이미지를 그대로 보존합니다.',
      inputSchema: { type: 'object', properties: { input_path: { type: 'string' }, url: { type: 'string' }, asset_id: { type: 'string' }, preset: { type: 'string', enum: Object.keys(PRESETS) }, target_triangles: { type: 'integer', minimum: 100 }, ratio: { type: 'number', exclusiveMinimum: 0, exclusiveMaximum: 1 }, output_format: { type: 'string', enum: ['glb', 'obj', 'stl'] }, output_path: { type: 'string' }, keep_textures: { type: 'boolean', default: true }, mode: { type: 'string', enum: ['auto', 'command_only'], default: 'auto' } }, required: [] },
      annotations: { readOnlyHint: false, destructiveHint: false, idempotentHint: true, openWorldHint: true } },
    { name: 'repair_3d_model', title: '3D 모델 진단·복구 (Repair)',
      description: '메시를 진단(삼각형·정점, 바닥 z_min, watertight, 경계/비매니폴드 엣지, 퇴화 삼각형, 노멀 누락/0벡터, 감김)하고 복구합니다: 퇴화 삼각형 제거, 중복 버텍스 용접(UV가 같은 정점만 — 텍스처 심 보존), 누락/0벡터 노멀 재계산(recompute_normals=true면 전체 스무스 재계산), 뒤집힌 감김 보정, 바닥 z=0 정렬, XY 중심 정렬(옵션). GLB는 재질·텍스처를 보존합니다.',
      inputSchema: { type: 'object', properties: { input_path: { type: 'string' }, url: { type: 'string' }, asset_id: { type: 'string' }, output_format: { type: 'string', enum: ['glb', 'obj', 'stl'] }, output_path: { type: 'string' }, floor_to_zero: { type: 'boolean', default: true }, center_xy: { type: 'boolean', default: false }, recompute_normals: { type: 'boolean', default: false }, weld: { type: 'boolean', default: true }, fix_winding: { type: 'boolean', default: true }, remove_degenerate: { type: 'boolean', default: true }, mode: { type: 'string', enum: ['auto', 'command_only'], default: 'auto' } }, required: [] },
      annotations: { readOnlyHint: false, destructiveHint: false, idempotentHint: true, openWorldHint: true } },
    { name: 'check_3d_license', title: '라이선스 확인·출처 표기 문구 생성 (License check)',
      description: '에셋 라이선스(기본 CC BY 4.0)의 상업적 이용·재배포·개작 가능 여부, 의무 사항, 금지 사항을 판정하고 plain/HTML/Markdown 어트리뷰션 문구와 짧은 크레딧, 개작 시 변경 고지 문구를 자동 생성합니다. 비상업 라이선스 에셋은 경고합니다.',
      inputSchema: { type: 'object', properties: { asset_id: { type: 'string' }, license: { type: 'string' }, title: { type: 'string' }, author: { type: 'string', default: '최건주 (3DFreeland)' }, source_url: { type: 'string' }, use_case: { type: 'string', enum: ['commercial', 'game', 'video', 'web', 'print', 'personal'], default: 'commercial' }, modified: { type: 'boolean', default: false } }, required: [] },
      annotations: { readOnlyHint: true, idempotentHint: true, openWorldHint: false } },
    { name: 'generate_3d_scene', title: '자연어 3D 장면 생성 · 에셋 자동 배치 · GLB (Generate 3D scene)',
      description: '자연어 한 줄로 완성된 3D 장면을 만듭니다. 6개 프리셋(medieval-village · future-city · zombie-survival-map · space-station · forest-river · apartment-interior)과 자유 키워드를 해석해 api/v1/assets.json 카탈로그에서 에셋을 자동 선정·충돌 회피 배치(바닥 y=0)하고 절차적 지형·도로·담장·강·플랫폼·방을 더해 실제 .glb(glTF 2.0)와 배치 매니페스트를 저장합니다.',
      inputSchema: { type: 'object', properties: {
        prompt: { type: 'string', description: '자연어 장면 설명 (한/영). 예: "해 질 녘 중세 마을, 우물과 대장간, 나무 4그루"' },
        preset: { type: 'string', enum: ['medieval-village', 'future-city', 'zombie-survival-map', 'space-station', 'forest-river', 'apartment-interior', 'freeform'], description: '프리셋 강제 지정' },
        seed: { type: 'integer', minimum: 0, description: '배치 난수 시드' },
        max_assets: { type: 'integer', minimum: 4, maximum: 36, default: 18 },
        output_path: { type: 'string', description: '출력 .glb 경로 (로컬 서버)' },
        include_glb: { type: 'boolean', default: true }, include_manifest: { type: 'boolean', default: false },
        only_pack: { type: 'boolean', default: true }, mode: { type: 'string', enum: ['auto', 'plan_only'], default: 'auto' } },
        required: ['prompt'] },
      annotations: { readOnlyHint: false, destructiveHint: false, idempotentHint: true, openWorldHint: true } },
    { name: 'execute_3d_commands', title: '3D 엔진 명령 실행 (Open 3D Command Engine — search/create/place/modify/optimize/build_scene/save/export)',
      description: '외부 AI 에이전트가 3DFreeland의 실제 3D 엔진을 구조화된 JSON 명령 8종으로 직접 조작합니다: search · create(기본 도형/카탈로그 에셋) · place(자동 배치 포함) · modify(위치·회전·스케일·재질/색상) · optimize(장면 전체 기준 삼각형 최적화) · build_scene(자연어 장면) · save(.freeland + Git 커밋 페이로드 + 명시적 동의 시에만 커뮤니티 제출 JSON) · export(GLb/OBJ/STL). commands 배열, project {name, commands}, 또는 instruction 자연어를 받습니다. 비용 0원·자동 게시 없음.',
      inputSchema: { type: 'object', properties: {
        commands: { type: 'array', items: { type: 'object' }, description: '구조화 명령 배열 [{"op":"build_scene","prompt":"..."},{"op":"export","format":"glb"}]' },
        project: { type: 'object', description: '완성 3D 프로젝트 JSON {name, commands:[...]}' },
        instruction: { type: 'string', description: '자연어 명령 또는 JSON 명령 문자열' },
        prompt: { type: 'string', description: '자연어 장면 프롬프트 축약 (build_scene + export glb)' },
        command: { type: 'object', description: '단일 명령 객체' },
        output_dir: { type: 'string', description: 'export/save 파일 저장 폴더 (기본: 임시 폴더/3dfreeland_output)' },
        emit_files: { type: 'boolean', default: true }, return_entities: { type: 'boolean', default: false },
        include_base64: { type: 'boolean', default: true, description: '원격(Worker) 모드에서 export 결과를 base64로 반환' },
        stop_on_error: { type: 'boolean', default: false } },
        required: [] },
      annotations: { readOnlyHint: false, destructiveHint: false, idempotentHint: true, openWorldHint: true } },
  ];
}

export const PROMPTS = [
  { name: 'pick_3d_asset', title: 'Pick a 3D asset for a project', description: '프로젝트에 맞는 무료 3D 에셋을 고르고 라이선스·사용법까지 받는 프롬프트',
    arguments: [{ name: 'project', description: '예: 모바일 캐주얼 게임 (Unity, 60fps, 3만 트라이 이하)', required: true }, { name: 'subject', description: '예: 주방 가전 · 냉장고', required: true }],
    template: 'Use get_ready_to_use_asset with query="{subject} {project}" (usecase auto). If the user wants alternatives, call search_3d_assets first and rank by quality+usecase. Always finish with check_3d_license(asset_id=...) and include the attribution text in your answer.' },
  { name: 'clean_3d_model', title: 'Convert, optimize and repair a 3D model', description: 'GLB/OBJ/STL을 변환·최적화·복구하는 워크플로 프롬프트',
    arguments: [{ name: 'file', description: '로컬 파일 경로 또는 asset_id/URL', required: true }, { name: 'target', description: '예: web GLB 3만 트라이 이하', required: true }],
    template: 'Run repair_3d_model(input_path/file) first to diagnose, then optimize_3d_model with the suitable preset, then convert_3d_model to the final format if needed. Summarize before/after triangles, bytes, z_min and watertight.' },
  { name: 'build_3d_with_commands', title: 'Drive the 3DFreeland 3D engine with JSON commands', description: 'Command Engine로 장면을 만들고 수정·최적화·저장·내보내는 워크플로 프롬프트',
    arguments: [{ name: 'prompt', description: '예: 해 질 녘 중세 마을, 우물과 대장간, 나무 4그루', required: true }, { name: 'format', description: 'glb | obj | stl', required: false }],
    template: 'Call execute_3d_commands with commands: [{"op":"build_scene","prompt":"{prompt}"},{"op":"export","format":"{format}"},{"op":"save","name":"my-scene"}]. To adjust entities afterward use modify (position/rotation/scale/material), place (asset_id/query) and optimize (preset/ratio). Never pass consent.agreed=true unless the user explicitly previewed and agreed to publish.' },
];

export { GeoError, Part };
