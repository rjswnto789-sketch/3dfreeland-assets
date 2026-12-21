// 3DFreeland Open 3D Command Engine (JavaScript, zero dependencies — Node 18+, browsers, Cloudflare Workers).
//
// A structured command layer over the existing 3DFreeland 3D stack so external AI agents can drive the
// real engine with JSON commands or natural language:
//
//   search  create  place  modify  optimize  build_scene  save  export
//
//  - search      : find catalog assets (api/v1/assets.json)
//  - create      : create an entity from a primitive (box/sphere/cylinder/cone/torus/plane) or a catalog asset
//  - place       : place a catalog asset (or move an entity) with optional collision-free auto placement
//  - modify      : change position / rotation / scale / material (color, metalness, roughness, opacity, emissive) / name
//  - optimize    : decimate an entity's (or all entities') geometry with the shared vertex-clustering engine
//  - build_scene : natural language -> scene_generator.mjs plan (catalog assets + procedural environment) -> entities
//  - save        : serialize a .freeland project (JSON) + optional git commit payload + consent-gated submission
//  - export      : build the real scene GLB (or OBJ / STL) from the current entities
//
// Reuses: sdk/js/geometry.mjs (GLB/OBJ/STL parse/write, optimize, convert) and
//         scene_generator/scene_generator.mjs (natural language scene planner).
//
// The browser page /p/ai-3d-command-engine.html inlines this module (leading "export " stripped) together with
// geometry.mjs and scene_generator.mjs — identical semantics to Node / the MCP servers.

import {
  Part,
  GeoError,
  ALLOWED_FORMATS,
  PRESETS as GEO_PRESETS,
  parseGlb,
  buildGlb,
  gltfToParts,
  optimizeBytes,
  convertBytes,
  computeVertexNormals,
  bytesToBase64,
  textEncoder,
} from '../sdk/js/geometry.mjs';

import {
  VERSION as SG_VERSION,
  PRESETS as SG_PRESETS,
  PRESET_ORDER,
  generateScenePlan,
  PACK_BASE,
  PACK_INDEX_URL,
  DEFAULT_CATALOG_URL,
  RAW_BASE,
  LICENSE_TEXT,
  ATTRIBUTION,
  termHit,
  r3,
  hash32,
} from '../scene_generator/scene_generator.mjs';

export const COMMAND_ENGINE_VERSION = '1.0.0';
export const COMMAND_SCHEMA = '3dfreeland.command-engine/1.0';
export const FREELAND_SCHEMA = '3dfreeland.freeland/1.0';
export const SUBMISSION_SCHEMA = '3dfreeland.submission/1.0';
export const ENGINE_NAME = '3DFreeland Command Engine';
export const OPS = ['search', 'create', 'place', 'modify', 'optimize', 'build_scene', 'save', 'export'];
export const PRIMITIVE_SHAPES = ['box', 'sphere', 'cylinder', 'cone', 'torus', 'plane', 'capsule'];
export const COMMUNITY_UPLOAD_URL = 'https://hanpan-free-assets.qlxmwhhihpalvhih.chatgpt.site/community/upload/';
export const COMMUNITY_URL = 'https://hanpan-free-assets.qlxmwhhihpalvhih.chatgpt.site/community/';
export const COMMAND_PAGE_URL = 'https://hanpan-rest-arcade.blogspot.com/p/ai-3d-command-engine.html';
export const COORDINATE_SYSTEM = {
  up: '+Y', forward: '+Z', unit: 'meter', floor_plane: 'y=0 (glTF Y-up; equals Blender z=0)',
  rotation: 'rotation_deg = [rx, ry, rz] Euler degrees (Y-axis yaw is the common case, e.g. rotation_y)',
};

const STOP = new Set(('게임 게임용 장면 장면을 장면으로 만들어줘 만들어 생성해줘 생성해 구성해줘 구성 배치해줘 배치 좀 하나 몇개 제발 부탁 please make create generate scene build with and the a an of in on to for at by '
  + '있는 어울리는 스타일 스타일의 느낌 분위기 분위기의 이하 미만 이상 추천 찾아줘 보여줘 해줘 줘 로서 으로 으로써 free 무료 3d asset assets 모델').split(' '));

// ---------------------------------------------------------------------------
// small utilities
// ---------------------------------------------------------------------------
const num = (v, d = 0) => {
  const n = Number(v);
  return Number.isFinite(n) ? n : d;
};
const r4 = (v) => Math.round(Number(v) * 1e4) / 1e4;
const r6 = (v) => Math.round(Number(v) * 1e6) / 1e6;
const clone = (o) => JSON.parse(JSON.stringify(o));

export function slug(text) {
  return String(text || 'scene').toLowerCase().replace(/[^a-z0-9가-힣]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 48) || 'scene';
}

function normalizeOp(cmd) {
  if (!cmd) return '';
  let raw = cmd.op !== undefined ? cmd.op : (cmd.cmd !== undefined ? cmd.cmd : (cmd.command !== undefined ? cmd.command : (cmd.action !== undefined ? cmd.action : (cmd.type !== undefined ? cmd.type : ''))));
  if (!raw && cmd.name && OPS.includes(String(cmd.name))) raw = cmd.name;
  return String(raw || '').trim().toLowerCase().replace(/[\s-]+/g, '_');
}

function asVec3(v, fallback) {
  if (v === undefined || v === null) return fallback;
  if (typeof v === 'number') return [v, v, v];
  if (Array.isArray(v)) {
    if (v.length === 2) return [num(v[0]), 0, num(v[1])];
    return [num(v[0]), num(v[1]), num(v[2])];
  }
  if (typeof v === 'object') return [num(v.x, 0), num(v.y, 0), num(v.z, 0)];
  return fallback;
}

function asScale(v) {
  if (v === undefined || v === null) return [1, 1, 1];
  if (typeof v === 'number') return [v, v, v];
  if (Array.isArray(v)) {
    if (v.length === 1) return [num(v[0], 1), num(v[0], 1), num(v[0], 1)];
    return [num(v[0], 1), num(v[1], 1), num(v[2], 1)];
  }
  return [1, 1, 1];
}

function asRotationDeg(cmd) {
  if (!cmd) return null;
  if (cmd.rotation_deg !== undefined) return asVec3(cmd.rotation_deg, [0, 0, 0]);
  if (cmd.rotation_y_deg !== undefined) return [0, num(cmd.rotation_y_deg), 0];
  if (cmd.rotation_y !== undefined) return [0, num(cmd.rotation_y), 0];
  if (cmd.yaw !== undefined) return [0, num(cmd.yaw), 0];
  if (cmd.rotation !== undefined) {
    if (typeof cmd.rotation === 'number') return [0, cmd.rotation, 0];
    return asVec3(cmd.rotation, [0, 0, 0]);
  }
  return null;
}

export function parseColor(color, fallback = [0.72, 0.74, 0.78]) {
  if (color === undefined || color === null) return fallback;
  if (Array.isArray(color) && color.length >= 3) return [Math.min(1, num(color[0])), Math.min(1, num(color[1])), Math.min(1, num(color[2]))];
  let s = String(color).trim().toLowerCase();
  if (s.startsWith('#')) s = s.slice(1);
  if (s.length === 3) s = s.split('').map((c) => c + c).join('');
  if (/^[0-9a-f]{6}$/.test(s)) return [parseInt(s.slice(0, 2), 16) / 255, parseInt(s.slice(2, 4), 16) / 255, parseInt(s.slice(4, 6), 16) / 255];
  return fallback;
}

function hexOf(rgb) {
  const h = (v) => Math.max(0, Math.min(255, Math.round(v * 255))).toString(16).padStart(2, '0');
  return '#' + h(rgb[0]) + h(rgb[1]) + h(rgb[2]);
}

// Quaternion helpers — Euler degrees [rx, ry, rz] -> quaternion [x, y, z, w], q = qY * qX * qZ.
// (Identical formula in command_engine.py; a yaw-only rotation reduces to the plain +Y quaternion.)
function quatMul(a, b) {
  return [
    a[3] * b[0] + a[0] * b[3] + a[1] * b[2] - a[2] * b[1],
    a[3] * b[1] - a[0] * b[2] + a[1] * b[3] + a[2] * b[0],
    a[3] * b[2] + a[0] * b[1] - a[1] * b[0] + a[2] * b[3],
    a[3] * b[3] - a[0] * b[0] - a[1] * b[1] - a[2] * b[2],
  ];
}
function quatAxis(axis, deg) {
  const h = (deg * Math.PI) / 360;
  const s = Math.sin(h), c = Math.cos(h);
  if (axis === 'x') return [s, 0, 0, c];
  if (axis === 'y') return [0, s, 0, c];
  return [0, 0, s, c];
}
export function eulerDegToQuat(rot) {
  const [x, y, z] = rot || [0, 0, 0];
  const q = quatMul(quatMul(quatAxis('y', y), quatAxis('x', x)), quatAxis('z', z));
  const maxErr = Math.abs(1 - Math.hypot(q[0], q[1], q[2], q[3]));
  if (maxErr > 1e-9) { const l = Math.hypot(q[0], q[1], q[2], q[3]) || 1; return [q[0] / l, q[1] / l, q[2] / l, q[3] / l]; }
  return q;
}

async function sha256Hex(bytes) {
  const u8 = bytes instanceof Uint8Array ? bytes : new Uint8Array(bytes);
  if (globalThis.crypto && globalThis.crypto.subtle) {
    const d = await globalThis.crypto.subtle.digest('SHA-256', u8);
    return Array.from(new Uint8Array(d)).map((b) => b.toString(16).padStart(2, '0')).join('');
  }
  // Minimal fallback (FNV-1a 64-bit) — only used in runtimes without WebCrypto.
  let h1 = 0x811c9dc5, h2 = 0x01000193;
  for (let i = 0; i < u8.length; i++) { h1 ^= u8[i]; h1 = Math.imul(h1, 0x01000193) >>> 0; h2 = (Math.imul(h2 ^ u8[i], 0x85ebca6b) + i) >>> 0; }
  return 'fnv-' + h1.toString(16).padStart(8, '0') + h2.toString(16).padStart(8, '0');
}

function nowIso() { return new Date().toISOString().replace(/\.\d{3}Z$/, 'Z'); }

// ---------------------------------------------------------------------------
// primitive meshes (centered at the origin, glTF Y-up) — used for create + procedural entities
// ---------------------------------------------------------------------------
function boxMesh(sx, sy, sz) {
  const x = sx / 2, y = sy / 2, z = sz / 2;
  const faces = [
    // normal, 4 corners CCW (as seen from outside)
    [[0, 0, 1], [[-x, -y, z], [x, -y, z], [x, y, z], [-x, y, z]]],
    [[0, 0, -1], [[x, -y, -z], [-x, -y, -z], [-x, y, -z], [x, y, -z]]],
    [[1, 0, 0], [[x, -y, z], [x, -y, -z], [x, y, -z], [x, y, z]]],
    [[-1, 0, 0], [[-x, -y, -z], [-x, -y, z], [-x, y, z], [-x, y, -z]]],
    [[0, 1, 0], [[-x, y, z], [x, y, z], [x, y, -z], [-x, y, -z]]],
    [[0, -1, 0], [[-x, -y, -z], [x, -y, -z], [x, -y, z], [-x, -y, z]]],
  ];
  const positions = [], normals = [], uvs = [], indices = [];
  faces.forEach(([n, quad], fi) => {
    const b = fi * 4;
    quad.forEach((p, i) => {
      positions.push(p); normals.push(n); uvs.push([[0, 0], [1, 0], [1, 1], [0, 1]][i]);
    });
    indices.push(b, b + 1, b + 2, b, b + 2, b + 3);
  });
  return { positions, normals, uvs, indices };
}

function planeMesh(sx, sz, sxSub = 1, szSub = 1) {
  const positions = [], normals = [], uvs = [], indices = [];
  for (let iz = 0; iz <= szSub; iz++) for (let ix = 0; ix <= sxSub; ix++) {
    const u = ix / sxSub, v = iz / szSub;
    positions.push([(u - 0.5) * sx, 0, (v - 0.5) * sz]); normals.push([0, 1, 0]); uvs.push([u, 1 - v]);
  }
  const row = sxSub + 1;
  for (let iz = 0; iz < szSub; iz++) for (let ix = 0; ix < sxSub; ix++) {
    const a = iz * row + ix, b = a + 1, c = a + row, d = c + 1;
    indices.push(a, c, b, b, c, d);
  }
  return { positions, normals, uvs, indices };
}

function sphereMesh(radius, seg = 16, rings = 12) {
  const positions = [], normals = [], uvs = [], indices = [];
  for (let iy = 0; iy <= rings; iy++) {
    const v = iy / rings, phi = v * Math.PI;
    for (let ix = 0; ix <= seg; ix++) {
      const u = ix / seg, theta = u * Math.PI * 2;
      const nx = Math.sin(phi) * Math.cos(theta), ny = Math.cos(phi), nz = Math.sin(phi) * Math.sin(theta);
      positions.push([nx * radius, ny * radius, nz * radius]); normals.push([nx, ny, nz]); uvs.push([u, 1 - v]);
    }
  }
  const row = seg + 1;
  for (let iy = 0; iy < rings; iy++) for (let ix = 0; ix < seg; ix++) {
    const a = iy * row + ix, b = a + 1, c = a + row, d = c + 1;
    indices.push(a, b, c, b, d, c);
  }
  return { positions, normals, uvs, indices };
}

function cylinderMesh(radius, height, seg = 20, topRadius = radius) {
  const positions = [], normals = [], uvs = [], indices = [];
  const hy = height / 2;
  // side (smooth normals, separate seam vertices)
  for (let i = 0; i <= seg; i++) {
    const u = i / seg, a = u * Math.PI * 2;
    const c = Math.cos(a), s = Math.sin(a);
    const slope = (radius - topRadius) / (height || 1);
    const nl = Math.hypot(1, slope);
    const ny = slope / nl, nr = 1 / nl;
    positions.push([c * radius, -hy, s * radius]); normals.push([c * nr, ny, s * nr]); uvs.push([u, 0]);
    positions.push([c * topRadius, hy, s * topRadius]); normals.push([c * nr, ny, s * nr]); uvs.push([u, 1]);
  }
  for (let i = 0; i < seg; i++) {
    const a = i * 2, b = a + 1, c = a + 2, d = a + 3;
    indices.push(a, b, c, b, d, c);
  }
  // top cap
  const tc = positions.length;
  positions.push([0, hy, 0]); normals.push([0, 1, 0]); uvs.push([0.5, 0.5]);
  for (let i = 0; i <= seg; i++) {
    const a = (i / seg) * Math.PI * 2;
    positions.push([Math.cos(a) * topRadius, hy, Math.sin(a) * topRadius]); normals.push([0, 1, 0]); uvs.push([0.5 + Math.cos(a) * 0.5, 0.5 + Math.sin(a) * 0.5]);
  }
  for (let i = 0; i < seg; i++) indices.push(tc, tc + 2 + i, tc + 1 + i);
  // bottom cap
  if (radius > 0) {
    const bc = positions.length;
    positions.push([0, -hy, 0]); normals.push([0, -1, 0]); uvs.push([0.5, 0.5]);
    for (let i = 0; i <= seg; i++) {
      const a = (i / seg) * Math.PI * 2;
      positions.push([Math.cos(a) * radius, -hy, Math.sin(a) * radius]); normals.push([0, -1, 0]); uvs.push([0.5 + Math.cos(a) * 0.5, 0.5 - Math.sin(a) * 0.5]);
    }
    for (let i = 0; i < seg; i++) indices.push(bc, bc + 1 + i, bc + 2 + i);
  }
  return { positions, normals, uvs, indices };
}

function torusMesh(R, r, seg = 24, tube = 12) {
  const positions = [], normals = [], uvs = [], indices = [];
  for (let i = 0; i <= seg; i++) {
    const u = i / seg, a = u * Math.PI * 2;
    for (let j = 0; j <= tube; j++) {
      const v = j / tube, b = v * Math.PI * 2;
      const nx = Math.cos(a) * Math.cos(b), ny = Math.sin(b), nz = Math.sin(a) * Math.cos(b);
      positions.push([(R + r * Math.cos(b)) * Math.cos(a), r * Math.sin(b), (R + r * Math.cos(b)) * Math.sin(a)]);
      normals.push([nx, ny, nz]); uvs.push([u, v]);
    }
  }
  const row = tube + 1;
  for (let i = 0; i < seg; i++) for (let j = 0; j < tube; j++) {
    const a = i * row + j, b = a + 1, c = a + row, d = c + 1;
    indices.push(a, c, b, b, c, d);
  }
  return { positions, normals, uvs, indices };
}

export function primitiveMesh(ent) {
  const shape = String(ent.shape || 'box').toLowerCase();
  const size = Array.isArray(ent.size) ? ent.size.map((v) => num(v, 1)) : null;
  if (shape === 'box') return boxMesh(size ? size[0] : 1, size ? size[1] : 1, size ? size[2] : 1);
  if (shape === 'plane') return planeMesh(size ? size[0] : 1, size ? size[2] !== undefined ? size[2] : (size[1] || 1) : 1);
  if (shape === 'sphere') {
    const rad = num(ent.radius, size ? size[0] / 2 : 0.5);
    return sphereMesh(rad, shape === 'sphere' ? 20 : 20, 14);
  }
  if (shape === 'cylinder') {
    const rad = num(ent.radius, size ? size[0] / 2 : 0.5), h = num(ent.height, size ? size[1] : 1);
    return cylinderMesh(rad, h, 20, num(ent.radius_top, rad));
  }
  if (shape === 'cone') {
    const rad = num(ent.radius, size ? size[0] / 2 : 0.5), h = num(ent.height, size ? size[1] : 1);
    return cylinderMesh(rad, h, 20, 0);
  }
  if (shape === 'capsule') {
    const rad = num(ent.radius, 0.4), h = Math.max(rad * 2, num(ent.height, size ? size[1] : 1.6));
    const body = cylinderMesh(rad, h - 2 * rad, 16, rad);
    const top = sphereMesh(rad, 16, 8), bot = sphereMesh(rad, 16, 8);
    return mergeMeshes([body, translateMesh(top, [0, h / 2 - rad, 0]), translateMesh(bot, [0, -h / 2 + rad, 0])]);
  }
  if (shape === 'torus') {
    const R = num(ent.radius, num(ent.major_radius, 1.0)), r = num(ent.tube_radius, num(ent.minor_radius, Math.max(0.05, R * 0.25)));
    return torusMesh(R, r, 24, 12);
  }
  throw new Error('unsupported primitive shape: ' + shape + ' (use: ' + PRIMITIVE_SHAPES.join(', ') + ')');
}

function translateMesh(m, d) {
  return { ...m, positions: m.positions.map((p) => [p[0] + d[0], p[1] + d[1], p[2] + d[2]]) };
}
function mergeMeshes(meshes) {
  const positions = [], normals = [], uvs = [], indices = [];
  for (const m of meshes) {
    const base = positions.length;
    positions.push(...m.positions); normals.push(...m.normals); uvs.push(...m.uvs);
    for (const i of m.indices) indices.push(base + i);
  }
  return { positions, normals, uvs, indices };
}

/** Vertical size (height) of a centered primitive before entity scale — used for ground placement. */
export function primitiveHeight(ent) {
  const shape = String(ent.shape || 'box').toLowerCase();
  const size = Array.isArray(ent.size) ? ent.size.map((v) => num(v, 1)) : null;
  if (shape === 'box') return size ? size[1] : 1;
  if (shape === 'plane') return 0;
  if (shape === 'sphere') return num(ent.radius, size ? size[0] / 2 : 0.5) * 2;
  if (shape === 'cylinder' || shape === 'cone') return num(ent.height, size ? size[1] : 1);
  if (shape === 'capsule') return Math.max(num(ent.radius, 0.4) * 2, num(ent.height, size ? size[1] : 1.6));
  if (shape === 'torus') return num(ent.tube_radius, num(ent.minor_radius, num(ent.radius, 1.0) * 0.25)) * 2;
  return 1;
}

// ---------------------------------------------------------------------------
// Catalog search (lightweight, deterministic — mirrors command_engine.py)
// ---------------------------------------------------------------------------
export function searchCatalog(catalog, args = {}) {
  const q = String(args.query ?? args.q ?? '').trim();
  const tokens = q.toLowerCase().split(/[\s,]+/).map((t) => t.replace(/[()"'`.,!?]/g, '')).filter((t) => t && !STOP.has(t));
  const category = args.category ? String(args.category).toLowerCase() : null;
  const license = args.license ? String(args.license).toLowerCase() : null;
  const format = args.format ? String(args.format).toUpperCase() : null;
  const maxTri = args.max_triangles !== undefined && args.max_triangles !== null ? num(args.max_triangles, 0) : null;
  const usecase = args.usecase ? String(args.usecase).toLowerCase() : null;
  const limit = Math.max(1, Math.min(50, num(args.limit ?? 5, 5)));
  const sort = String(args.sort || 'relevance').toLowerCase();

  const docs = (catalog && catalog.assets) || [];
  const catAl = {};
  for (const c of (catalog && catalog.categories) || []) {
    for (const k of [c.id, c.ko, c.en]) if (k) catAl[String(k).toLowerCase()] = c.id;
  }
  const out = [];
  for (const a of docs) {
    const sp = a.specs || {}, dm = sp.dimensions_m || {};
    const cat = a.category || {};
    const t = a.titles || {};
    const tri = num(sp.triangles, 0);
    if (maxTri !== null && tri > maxTri) continue;
    if (category) {
      const want = catAl[category] || category;
      if (String(cat.id || '').toLowerCase() !== want && String(cat.ko || '').toLowerCase() !== category) continue;
    }
    if (license) {
      const lid = String((a.license || {}).id || '').toLowerCase();
      if (license === 'commercial') { if (!(a.license || {}).commercial) continue; }
      else if (!lid.includes(license.replace(/-/g, ' ').replace('cc by', 'cc by')) && !lid.replace(/-/g, ' ').includes(license.replace(/-/g, ' '))) continue;
    }
    if (format && !(((a.formats || {}).list || []).map((f) => String(f).toUpperCase())).includes(format)) continue;
    if (usecase && !((a.usecases || []).map((u) => String(u).toLowerCase())).includes(usecase) && num((a.usecase_scores || {})[usecase], 0) < 50) continue;
    const idText = a.id || '';
    const hay = {
      id: idText.toLowerCase().replace(/-/g, ' '),
      title: ((t.ko || '') + ' ' + (t.en || '')).toLowerCase(),
      tags: (a.tags || []).join(' ').toLowerCase(),
      category: ((cat.ko || '') + ' ' + (cat.en || '') + ' ' + (cat.id || '')).toLowerCase(),
      desc: ((a.descriptions || {}).ko || '').toLowerCase().slice(0, 600),
    };
    let score = 0, hits = 0;
    for (const tok of tokens) {
      let s = 0;
      if (hay.id.includes(tok)) s += 9;
      if (hay.title.includes(tok)) s += 7;
      if (hay.tags.includes(tok)) s += 5;
      if (hay.category.includes(tok)) s += 3;
      if (hay.desc.includes(tok)) s += 1;
      if (s > 0) { hits += 1; score += s; }
    }
    if (tokens.length && hits === 0) continue;
    score += num((a.quality || {}).score, 0) * 0.05;
    if (usecase) score += num((a.usecase_scores || {})[usecase], 0) * 0.03;
    out.push({ a, score, hits, tri });
  }
  out.sort((x, y) => {
    if (sort === 'quality') return num((y.a.quality || {}).score, 0) - num((x.a.quality || {}).score, 0);
    if (sort === 'triangles_asc') return x.tri - y.tri;
    if (sort === 'triangles_desc') return y.tri - x.tri;
    if (sort === 'newest') return String(y.a.updated_at || '').localeCompare(String(x.a.updated_at || ''));
    if (tokens.length && y.hits !== x.hits) return y.hits - x.hits;
    if (y.score !== x.score) return y.score - x.score;
    return num((y.a.quality || {}).score, 0) - num((x.a.quality || {}).score, 0);
  });
  const picked = out.slice(0, limit);
  return {
    ok: true, query: q, count: picked.length, total_matched: out.length,
    results: picked.map(({ a, score }) => {
      const sp = a.specs || {}, dm = sp.dimensions_m || {};
      return {
        id: a.id, title: (a.titles || {}).ko || a.id, title_en: (a.titles || {}).en || '',
        category: (a.category || {}).id || '', category_ko: (a.category || {}).ko || '',
        dimensions_m: dm, triangles: num(sp.triangles, 0), quality: num((a.quality || {}).score, 0),
        license: (a.license || {}).id || 'CC BY 4.0', formats: (a.formats || {}).list || [],
        has_web_glb: !!(a.download || {}).web_glb_url, page_url: (a.download || {}).page_url || '',
        score: r4(score),
      };
    }),
  };
}

// ---------------------------------------------------------------------------
// scene GLB builder (merges catalog GLBs with textures + primitive meshes + node TRS)
// ---------------------------------------------------------------------------
const align4 = (n) => (n + 3) & ~3;

class CommandGlbBuilder {
  constructor(name) {
    this.gltf = {
      asset: { version: '2.0', generator: ENGINE_NAME + ' ' + COMMAND_ENGINE_VERSION },
      scene: 0,
      scenes: [{ name: name || '3DFreeland Command Scene', nodes: [] }],
      nodes: [], meshes: [], materials: [], accessors: [], bufferViews: [], buffers: [{ byteLength: 0 }],
    };
    this.chunks = [];
    this.blen = 0;
    this.missing = [];
    this.matCache = new Map();
    this.extensions = new Set();
    this.stats = { entities: 0, asset_entities: 0, primitive_entities: 0, meshes: 0, triangles: 0, materials: 0, images: 0, skipped: 0 };
  }

  _pushBytes(u8, target) {
    const pad = align4(this.blen) - this.blen;
    if (pad) { this.chunks.push(new Uint8Array(pad)); this.blen += pad; }
    const off = this.blen;
    this.chunks.push(u8);
    this.blen += u8.length;
    const bv = { buffer: 0, byteOffset: off, byteLength: u8.length };
    if (target) bv.target = target;
    this.gltf.bufferViews.push(bv);
    return this.gltf.bufferViews.length - 1;
  }

  _addF32(arr, type, count, minmax) {
    const nc = type === 'VEC3' ? 3 : type === 'VEC2' ? 2 : 1;
    const buf = new Float32Array(count * nc);
    for (let i = 0; i < count; i++) {
      if (nc === 1) buf[i] = arr[i];
      else for (let k = 0; k < nc; k++) buf[i * nc + k] = arr[i][k];
    }
    const bv = this._pushBytes(new Uint8Array(buf.buffer, buf.byteOffset, buf.byteLength), 34962);
    const acc = { bufferView: bv, componentType: 5126, count, type };
    if (minmax) { acc.min = minmax[0]; acc.max = minmax[1]; }
    this.gltf.accessors.push(acc);
    return this.gltf.accessors.length - 1;
  }

  _addIndex(arr) {
    let maxIdx = 0;
    for (const v of arr) if (v > maxIdx) maxIdx = v;
    const big = maxIdx >= 65535;
    const buf = big ? new Uint32Array(arr) : new Uint16Array(arr);
    const bv = this._pushBytes(new Uint8Array(buf.buffer, buf.byteOffset, buf.byteLength), 34963);
    const comp = big ? 5125 : 5123;
    this.gltf.accessors.push({ bufferView: bv, componentType: comp, count: arr.length, type: 'SCALAR' });
    return this.gltf.accessors.length - 1;
  }

  _primMaterial(colorHex, mat) {
    const c = parseColor(colorHex);
    const em = mat && mat.emissive !== undefined && mat.emissive !== null ? parseColor(mat.emissive) : null;
    const opacity = mat && mat.opacity !== undefined && mat.opacity !== null ? Math.max(0, Math.min(1, num(mat.opacity, 1))) : 1;
    const metal = mat && mat.metalness !== undefined && mat.metalness !== null ? num(mat.metalness, 0) : 0;
    const rough = mat && mat.roughness !== undefined && mat.roughness !== null ? num(mat.roughness, 0.9) : 0.9;
    const key = JSON.stringify([c.map(r4), metal, rough, opacity, em ? em.map(r4) : null]);
    if (this.matCache.has(key)) return this.matCache.get(key);
    const pbr = { baseColorFactor: [r4(c[0]), r4(c[1]), r4(c[2]), r4(opacity)], metallicFactor: metal, roughnessFactor: rough };
    const material = { name: 'DF_' + hexOf(c).slice(1).toUpperCase() + (opacity < 1 ? '_A' + Math.round(opacity * 100) : ''), pbrMetallicRoughness: pbr };
    if (opacity < 1) { material.alphaMode = 'BLEND'; material.doubleSided = true; }
    if (em) material.emissiveFactor = [r4(em[0]), r4(em[1]), r4(em[2])];
    this.gltf.materials.push(material);
    const idx = this.gltf.materials.length - 1;
    this.matCache.set(key, idx);
    return idx;
  }

  _nodeFor(ent, meshIdx, extras) {
    const rot = eulerDegToQuat(ent.rotation_deg || [0, 0, 0]);
    const q = rot.map(r6);
    const node = {
      name: ent.name || ent.id, mesh: meshIdx,
      translation: (ent.position || [0, 0, 0]).map(r4),
      scale: (ent.scale || [1, 1, 1]).map(r4),
      extras,
    };
    if (Math.abs(q[1]) > 1e-12 && Math.abs(q[0]) < 1e-12 && Math.abs(q[2]) < 1e-12) {
      node.rotation = [0, q[1], 0, q[3]];
    } else if (Math.abs(q[0]) < 1e-12 && Math.abs(q[2]) < 1e-12 && Math.abs(q[1]) < 1e-12) {
      // identity rotation — omit
    } else node.rotation = q;
    this.gltf.nodes.push(node);
    this.gltf.scenes[0].nodes.push(this.gltf.nodes.length - 1);
  }

  addPrimitive(ent) {
    const m = primitiveMesh(ent);
    const pos = m.positions.map((p) => [r4(p[0]), r4(p[1]), r4(p[2])]);
    const nrm = (m.normals || computeVertexNormals(m.positions, m.indices)).map((n) => [r4(n[0]), r4(n[1]), r4(n[2])]);
    const mn = [0, 1, 2].map((k) => Math.min(...pos.map((p) => p[k])));
    const mx = [0, 1, 2].map((k) => Math.max(...pos.map((p) => p[k])));
    const attrs = { POSITION: this._addF32(pos, 'VEC3', pos.length, [mn, mx]), NORMAL: this._addF32(nrm, 'VEC3', nrm.length) };
    if (m.uvs) attrs.TEXCOORD_0 = this._addF32(m.uvs, 'VEC2', m.uvs.length);
    const idxAcc = this._addIndex(m.indices);
    const color = (ent.material && ent.material.color) || ent.color || '#b0b7be';
    const matIdx = this._primMaterial(color, ent.material || {});
    const matName = ent.material && ent.material.name ? ent.material.name : ent.name;
    this.gltf.meshes.push({ name: matName || ent.name, primitives: [{ attributes: attrs, indices: idxAcc, material: matIdx, mode: 4 }] });
    const tris = Math.floor(m.indices.length / 3);
    this._nodeFor(ent, this.gltf.meshes.length - 1, {
      entity_id: ent.id, kind: 'primitive', shape: ent.shape, role: ent.role || null, license: ent.license || LICENSE_TEXT.slice(0, 0) || 'CC BY 4.0', attribution: ATTRIBUTION,
    });
    this.stats.entities += 1; this.stats.primitive_entities += 1; this.stats.meshes += 1; this.stats.triangles += tris;
  }

  addAssetGlb(data, ent) {
    const { gltf: sg, bin: sb } = parseGlb(data);
    if ((sg.extensionsUsed || []).includes('KHR_draco_mesh_compression') || (sg.extensionsRequired || []).includes('KHR_draco_mesh_compression')) {
      throw new GeoError('Draco-compressed GLB is not supported for scene merging (asset ' + (ent.asset_id || ent.name) + ')');
    }
    for (const e of sg.extensionsUsed || []) this.extensions.add(e);

    // binary
    if (this.blen % 4) { const p = 4 - (this.blen % 4); this.chunks.push(new Uint8Array(p)); this.blen += p; }
    const baseOff = this.blen;
    this.chunks.push(sb); this.blen += sb.length;

    const g = this.gltf;
    const bvBase = g.bufferViews.length;
    for (const bv of sg.bufferViews || []) {
      const nb = { ...bv, buffer: 0, byteOffset: num(bv.byteOffset, 0) + baseOff };
      g.bufferViews.push(nb);
    }
    const accBase = g.accessors.length;
    for (const a of sg.accessors || []) {
      const na = clone(a);
      if (na.bufferView !== undefined) na.bufferView += bvBase;
      g.accessors.push(na);
    }
    const imgBase = (g.images || []).length;
    if (sg.images && sg.images.length) {
      g.images = g.images || [];
      for (const im of sg.images) {
        const ni = clone(im);
        if (ni.bufferView !== undefined) ni.bufferView += bvBase;
        g.images.push(ni);
      }
    }
    const smpBase = (g.samplers || []).length;
    if (sg.samplers && sg.samplers.length) {
      g.samplers = g.samplers || [];
      for (const s of sg.samplers) g.samplers.push(clone(s));
    }
    const texBase = (g.textures || []).length;
    if (sg.textures && sg.textures.length) {
      g.textures = g.textures || [];
      for (const t of sg.textures) {
        const nt = clone(t);
        if (typeof nt.source === 'number') nt.source += imgBase;
        if (typeof nt.sampler === 'number') nt.sampler += smpBase;
        g.textures.push(nt);
      }
    }
    const matBase = g.materials.length;
    const override = ent.material || null;
    const ovColor = override && override.color ? parseColor(override.color) : null;
    const ovOpacity = override && override.opacity !== undefined && override.opacity !== null ? Math.max(0, Math.min(1, num(override.opacity, 1))) : null;
    const ovEm = override && override.emissive !== undefined && override.emissive !== null ? parseColor(override.emissive) : null;
    const duri = (mat, base) => {
      if (mat[base] && typeof mat[base].index === 'number') { mat[base] = { ...mat[base], index: mat[base].index + texBase }; }
    };
    for (const m of sg.materials || []) {
      const nm = clone(m);
      if (typeof nm.name === 'string') nm.name = (ent.asset_id || ent.id) + '__' + nm.name;
      const pbr = (nm.pbrMetallicRoughness = nm.pbrMetallicRoughness || {});
      duri(pbr, 'baseColorTexture'); duri(pbr, 'metallicRoughnessTexture');
      duri(nm, 'normalTexture'); duri(nm, 'occlusionTexture'); duri(nm, 'emissiveTexture');
      const bc = Array.isArray(pbr.baseColorFactor) ? pbr.baseColorFactor.slice(0, 4) : [1, 1, 1, 1];
      while (bc.length < 4) bc.push(1);
      if (ovColor) {
        bc[0] = r4(ovColor[0]); bc[1] = r4(ovColor[1]); bc[2] = r4(ovColor[2]);
        delete pbr.baseColorTexture; // explicit color replaces albedo texture (keeps normal / roughness / metal maps)
      }
      if (ovOpacity !== null) { bc[3] = r4(ovOpacity); if (ovOpacity < 1) { nm.alphaMode = 'BLEND'; nm.doubleSided = true; } }
      pbr.baseColorFactor = bc;
      if (override && override.metalness !== undefined && override.metalness !== null) pbr.metallicFactor = num(override.metalness, 0);
      if (override && override.roughness !== undefined && override.roughness !== null) pbr.roughnessFactor = num(override.roughness, 0.9);
      if (ovEm) nm.emissiveFactor = [r4(ovEm[0]), r4(ovEm[1]), r4(ovEm[2])];
      g.materials.push(nm);
    }
    const meshBase = g.meshes.length;
    let tris = 0;
    for (const me of sg.meshes || []) {
      const nme = clone(me);
      for (const pr of nme.primitives || []) {
        const attrs = pr.attributes || {};
        for (const k of Object.keys(attrs)) if (typeof attrs[k] === 'number') attrs[k] += accBase;
        if (typeof pr.indices === 'number') pr.indices += accBase;
        if (typeof pr.material === 'number') pr.material += matBase;
        delete pr.targets;
        if (typeof pr.indices === 'number' && g.accessors[pr.indices]) tris += Math.floor(num(g.accessors[pr.indices].count, 0) / 3);
      }
      g.meshes.push(nme);
    }
    const nodeBase = g.nodes.length;
    for (const nd of sg.nodes || []) {
      const nnd = clone(nd);
      if (typeof nnd.mesh === 'number') nnd.mesh += meshBase;
      if (Array.isArray(nnd.children)) nnd.children = nnd.children.map((c) => c + nodeBase);
      delete nnd.skin; delete nnd.camera;
      g.nodes.push(nnd);
    }
    const srcScene = (sg.scenes || [{}])[num(sg.scene, 0) || 0] || {};
    let roots = (srcScene.nodes || []).map((r) => r + nodeBase);
    if (!roots.length) {
      // nodes without a scene: take nodes without parents
      const childSet = new Set();
      for (const nd of sg.nodes || []) for (const c of nd.children || []) childSet.add(c);
      roots = (sg.nodes || []).map((_, i) => i).filter((i) => !childSet.has(i)).map((i) => i + nodeBase);
    }
    const group = {
      name: 'Entity__' + (ent.name || ent.id) + '__' + (ent.asset_id || 'asset'),
      children: roots,
      translation: (ent.position || [0, 0, 0]).map(r4),
      scale: (ent.scale || [1, 1, 1]).map(r4),
      extras: {
        entity_id: ent.id, asset_id: ent.asset_id || null, title: ent.title || ent.name,
        license: ent.license || 'CC BY 4.0', source: ent.page_url || null, attribution: ATTRIBUTION,
      },
    };
    const q = eulerDegToQuat(ent.rotation_deg || [0, 0, 0]).map(r6);
    if (Math.abs(q[1]) > 1e-12 && Math.abs(q[0]) < 1e-12 && Math.abs(q[2]) < 1e-12) group.rotation = [0, q[1], 0, q[3]];
    else if (Math.abs(q[0]) >= 1e-12 || Math.abs(q[1]) >= 1e-12 || Math.abs(q[2]) >= 1e-12) group.rotation = q;
    g.nodes.push(group);
    g.scenes[0].nodes.push(g.nodes.length - 1);
    this.stats.entities += 1; this.stats.asset_entities += 1; this.stats.meshes += (sg.meshes || []).length; this.stats.triangles += tris;
    this.stats.images += (sg.images || []).length;
  }

  finish(extras) {
    const g = this.gltf;
    if (this.extensions.size) g.extensionsUsed = Array.from(this.extensions).sort();
    if (!g.images || !g.images.length) delete g.images;
    if (!g.textures || !g.textures.length) delete g.textures;
    if (!g.samplers || !g.samplers.length) delete g.samplers;
    if (extras) g.scenes[0].extras = extras;
    const pad = align4(this.blen) - this.blen;
    if (pad) { this.chunks.push(new Uint8Array(pad)); this.blen += pad; }
    g.buffers[0].byteLength = this.blen;
    const out = new Uint8Array(this.blen);
    let off = 0;
    for (const c of this.chunks) { out.set(c, off); off += c.length; }
    this.stats.materials = g.materials.length;
    this.stats.skipped = this.missing.length;
    return buildGlb(g, out);
  }
}

// ---------------------------------------------------------------------------
// Engine
// ---------------------------------------------------------------------------
export class CommandEngine {
  /**
   * @param {object} opts
   *   catalog        : assets.json object (optional — fetched from catalogUrl otherwise)
   *   catalogUrl     : default DEFAULT_CATALOG_URL (raw GitHub)
   *   packIndex      : {id: packMeta} (optional — fetched from packIndexUrl otherwise)
   *   packIndexUrl   : default PACK_INDEX_URL
   *   packBase       : base URL for pack GLBs (default PACK_BASE)
   *   fetchBytes     : async (url) => Uint8Array  (default global fetch)
   *   io             : { writeFile(path, bytes), readLocal(path)? } (Node/local only; browser omits)
   *   resolveAssetUrl: (asset_id, assetMeta, engine) => [urls]
   */
  constructor(opts = {}) {
    this.opts = opts;
    this.catalog = opts.catalog || null;
    this.packIndex = opts.packIndex || null;
    this.catalogById = new Map();
    this.assetBytes = new Map();
    this.state = this._emptyState();
    if (this.catalog) this._indexCatalog();
  }

  _emptyState() {
    return {
      name: null, seq: 0, entities: [], log: [],
      scene: null, outputs: [], last_export: null, last_save: null,
    };
  }

  reset() { this.state = this._emptyState(); }

  _indexCatalog() {
    this.catalogById = new Map();
    for (const a of (this.catalog && this.catalog.assets) || []) this.catalogById.set(a.id, a);
  }

  async ensureCatalog() {
    if (this.catalog) return this.catalog;
    const url = this.opts.catalogUrl || DEFAULT_CATALOG_URL;
    this.catalog = await this._fetchJson(url);
    this._indexCatalog();
    return this.catalog;
  }

  async ensurePackIndex() {
    if (this.packIndex) return this.packIndex;
    try {
      const raw = await this._fetchJson(this.opts.packIndexUrl || PACK_INDEX_URL);
      const map = {};
      for (const a of (raw.assets || raw)) if (a && a.id) map[a.id] = a;
      this.packIndex = map;
    } catch (e) { this.packIndex = this.packIndex || {}; }
    return this.packIndex;
  }

  async _fetchJson(url) {
    const text = await this._fetchText(url);
    return JSON.parse(text);
  }

  async _fetchText(url) {
    if (this.opts.readText) { const t = await this.opts.readText(url); if (t !== null && t !== undefined) return t; }
    if (!/^https?:/i.test(url) && this.opts.io && this.opts.io.readLocalText) {
      const t = await this.opts.io.readLocalText(url);
      if (t !== null && t !== undefined) return t;
    }
    const res = await this._fetchRaw(url);
    if (!res.ok) throw new Error('HTTP ' + res.status + ' for ' + url);
    return await res.text();
  }

  async _fetchRaw(url) {
    const f = this.opts.fetch || globalThis.fetch;
    if (!f) throw new Error('fetch is not available in this runtime');
    return await f(url, { headers: { 'User-Agent': ENGINE_NAME + '/' + COMMAND_ENGINE_VERSION } });
  }

  async _fetchBytes(url) {
    if (this.opts.fetchBytes) { const b = await this.opts.fetchBytes(url); if (b) return b instanceof Uint8Array ? b : new Uint8Array(b); return null; }
    if (!/^https?:/i.test(url) && this.opts.io && this.opts.io.readLocal) {
      const b = await this.opts.io.readLocal(url);
      if (b) return b instanceof Uint8Array ? b : new Uint8Array(b);
      return null;
    }
    const res = await this._fetchRaw(url);
    if (!res.ok) return null;
    return new Uint8Array(await res.arrayBuffer());
  }

  async _writeFile(path, bytes) {
    if (!path) return null;
    const io = this.opts.io;
    if (io && (io.writeFile || io.writeLocal)) {
      if (io.writeFile) { await io.writeFile(path, bytes); return path; }
      if (io.writeLocal) { const p = String(path); const name = p.split(/[\\/]/).pop(); return await io.writeLocal(p, name, bytes); }
    }
    return null;
  }

  assetUrlCandidates(assetId) {
    const a = this.catalogById.get(assetId);
    if (this.opts.resolveAssetUrl) {
      const custom = this.opts.resolveAssetUrl(assetId, a || null, this);
      if (Array.isArray(custom) && custom.length) return custom.filter(Boolean);
    }
    const urls = [];
    const packBase = this.opts.packBase || PACK_BASE;
    if (!this.packIndex || this.packIndex[assetId]) urls.push(packBase + '/' + assetId + '.glb');
    urls.push(PACK_BASE + '/' + assetId + '.glb');
    if (a) {
      const dl = a.download || {};
      const glbFile = (dl.github_files || []).find((f) => String(f.format).toUpperCase() === 'GLB');
      if (glbFile && glbFile.url) urls.push(glbFile.url);
      if (dl.web_glb_url) urls.push(dl.web_glb_url);
    }
    return Array.from(new Set(urls));
  }

  async ensureEntityBytes(ent) {
    if (ent.geometry && ent.geometry.bytes) return ent.geometry.bytes;
    if (!ent.asset_id) return null;
    if (this.assetBytes.has(ent.asset_id)) { ent.geometry = { type: 'glb', bytes: this.assetBytes.get(ent.asset_id), source: 'cache' }; return ent.geometry.bytes; }
    for (const url of this.assetUrlCandidates(ent.asset_id)) {
      try {
        const bytes = await this._fetchBytes(url);
        if (bytes && bytes.length >= 20 && bytes[0] === 0x67 && bytes[1] === 0x6c && bytes[2] === 0x54 && bytes[3] === 0x46) {
          this.assetBytes.set(ent.asset_id, bytes);
          ent.geometry = { type: 'glb', bytes, source: url.includes('/pack/') ? 'pack' : (url.includes('web_glb') || url.includes('/api/media/') ? 'web_glb' : 'release'), url };
          return bytes;
        }
      } catch (e) { /* try next candidate */ }
    }
    return null;
  }

  // ------------------------------------------------------------------- entity helpers
  _nextId(prefix) { this.state.seq += 1; return prefix + this.state.seq; }

  _findEntity(ref) {
    if (ref === undefined || ref === null || ref === '') return null;
    const s = String(ref);
    const list = this.state.entities;
    if (s === 'last') return list[list.length - 1] || null;
    let e = list.find((x) => x.id === s);
    if (e) return e;
    e = list.find((x) => x.name === s);
    if (e) return e;
    const low = s.toLowerCase();
    e = list.find((x) => (x.name || '').toLowerCase() === low || (x.asset_id || '').toLowerCase() === low || (x.title || '').toLowerCase() === low);
    if (e) return e;
    if (/^#\d+$/.test(s)) { const i = parseInt(s.slice(1), 10) - 1; return list[i] || null; }
    return null;
  }

  _resolveTargets(cmd) {
    const ref = cmd.target ?? cmd.entity ?? cmd.id ?? cmd.entity_id ?? cmd.name;
    if (ref === undefined || ref === null) return [];
    const s = String(ref).toLowerCase();
    if (s === 'all' || s === 'scene' || s === '*') return this.state.entities.slice();
    if (Array.isArray(cmd.targets)) return cmd.targets.map((t) => this._findEntity(t)).filter(Boolean);
    const e = this._findEntity(cmd.target ?? cmd.entity ?? cmd.id ?? cmd.entity_id ?? cmd.name);
    return e ? [e] : [];
  }

  _footprint(ent) {
    // half extents on X/Z after rotation (meters), plus height
    const sc = ent.scale || [1, 1, 1];
    let w = 1, d = 1, h = 1;
    if (ent.kind === 'primitive') {
      if (String(ent.shape || 'box') === 'box' && Array.isArray(ent.size)) { w = num(ent.size[0], 1); h = num(ent.size[1], 1); d = num(ent.size[2], 1); }
      else if (String(ent.shape || 'box') === 'plane' && Array.isArray(ent.size)) { w = num(ent.size[0], 1); h = 0; d = num(ent.size[2] !== undefined ? ent.size[2] : ent.size[1], 1); }
      else { const rad = num(ent.radius, 0.5) * 2; w = rad; d = rad; h = primitiveHeight(ent); }
    } else if (ent.dimensions_m) {
      w = num(ent.dimensions_m.x, 1); d = num(ent.dimensions_m.y, 1); h = num(ent.dimensions_m.z, 1);
    }
    w *= Math.abs(sc[0]); d *= Math.abs(sc[2]); h *= Math.abs(sc[1]);
    const ry = ((ent.rotation_deg || [0, 0, 0])[1] || 0) * Math.PI / 180;
    const c = Math.abs(Math.cos(ry)), s = Math.abs(Math.sin(ry));
    return { hx: (c * w + s * d) / 2, hz: (s * w + c * d) / 2, h };
  }

  _autoPlacePosition(w, d, opts = {}) {
    const margin = num(opts.margin, 0.5);
    const hx = w / 2 + margin / 2, hz = d / 2 + margin / 2;
    const boxes = [];
    for (const e of this.state.entities) {
      if (e.visible === false) continue;
      const f = this._footprint(e);
      if (f.h <= 0.001 && e.kind === 'primitive' && String(e.shape) === 'plane') continue; // ground planes don't block
      boxes.push({ x: e.position[0], z: e.position[2], hx: f.hx + margin / 2, hz: f.hz + margin / 2 });
    }
    const fits = (x, z) => {
      for (const b of boxes) {
        if (Math.abs(x - b.x) < hx + b.hx && Math.abs(z - b.z) < hz + b.hz) return false;
      }
      return true;
    };
    if (fits(0, 0)) return [0, 0];
    const step = 0.5;
    for (let ring = 1; ring <= 80; ring++) {
      const rad = ring * step;
      const n = Math.max(8, Math.round(2 * Math.PI * rad / step));
      for (let i = 0; i < n; i++) {
        const a = (i / n) * Math.PI * 2;
        const x = Math.round(rad * Math.cos(a) / step) * step, z = Math.round(rad * Math.sin(a) / step) * step;
        if (fits(x, z)) return [x, z];
      }
    }
    return [r3(60), r3(60)];
  }

  _newEntity(partial) {
    const id = partial.id || this._nextId('e');
    const ent = {
      id, name: partial.name || (partial.asset_id || partial.shape || id),
      kind: partial.kind || (partial.asset_id ? 'asset' : 'primitive'),
      asset_id: partial.asset_id || null, title: partial.title || null,
      shape: partial.shape || null, size: partial.size || null,
      radius: partial.radius !== undefined ? partial.radius : null, height: partial.height !== undefined ? partial.height : null,
      radius_top: partial.radius_top !== undefined ? partial.radius_top : null,
      tube_radius: partial.tube_radius !== undefined ? partial.tube_radius : null,
      color: partial.color || null,
      material: Object.assign({ color: null, metalness: null, roughness: null, opacity: null, emissive: null }, partial.material || {}),
      position: (partial.position || [0, 0, 0]).map(r4),
      rotation_deg: (partial.rotation_deg || [0, 0, 0]).map(r4),
      scale: (partial.scale || [1, 1, 1]).map(r4),
      visible: partial.visible !== false,
      role: partial.role || null, license: partial.license || null, page_url: partial.page_url || null,
      dimensions_m: partial.dimensions_m || null,
      geometry: partial.geometry || null,
      extras: partial.extras || {},
    };
    this.state.entities.push(ent);
    return ent;
  }

  _entitySummary(ent) {
    return {
      id: ent.id, name: ent.name, kind: ent.kind, asset_id: ent.asset_id, title: ent.title,
      shape: ent.shape, size: ent.size, radius: ent.radius, height: ent.height,
      color: ent.color, material: ent.material,
      position: ent.position, rotation_deg: ent.rotation_deg, scale: ent.scale,
      dimensions_m: ent.dimensions_m,
      license: ent.license, page_url: ent.page_url, role: ent.role, visible: ent.visible,
      optimized: ent.geometry && ent.geometry.optimized ? ent.geometry.optimized : null,
      geometry_source: ent.geometry ? ent.geometry.source : null,
    };
  }

  _assetDimensions(a) {
    const dm = ((a.specs || {}).dimensions_m) || {};
    return { x: num(dm.x, 0), y: num(dm.y, 0), z: num(dm.z, 0) };
  }

  _assetPartial(a, cmd, extra = {}) {
    const dm = this._assetDimensions(a);
    const rot = asRotationDeg(cmd) || [0, 0, 0];
    const scale = asScale(cmd.scale);
    return Object.assign({
      kind: 'asset', asset_id: a.id, name: cmd.name || a.id, title: (a.titles || {}).ko || a.id,
      position: asVec3(cmd.position, [0, 0, 0]), rotation_deg: rot, scale,
      license: (a.license || {}).id || 'CC BY 4.0', page_url: (a.download || {}).page_url || '',
      dimensions_m: dm,
      role: cmd.role || null,
      material: cmd.material ? Object.assign({}, cmd.material) : null,
      extras: { title_en: (a.titles || {}).en || '', category: (a.category || {}).id || '' },
    }, extra);
  }

  async _pickAsset(cmd) {
    if (cmd.asset_id || cmd.assetId) {
      const a = this.catalogById.get(String(cmd.asset_id || cmd.assetId));
      if (!a) throw new Error('asset not found: ' + (cmd.asset_id || cmd.assetId));
      return a;
    }
    const q = cmd.query ?? cmd.q ?? cmd.search ?? cmd.prompt ?? cmd.title;
    if (!q) return null;
    const res = searchCatalog(this.catalog, { query: q, category: cmd.category, license: cmd.license_filter, format: cmd.format, usecase: cmd.usecase, max_triangles: cmd.max_triangles, limit: 10 });
    if (!res.results.length) throw new Error('no catalog asset matched: ' + q);
    const rid = this.state.entities.map((e) => e.asset_id).filter(Boolean);
    const fresh = res.results.find((r) => !rid.includes(r.id));
    return this.catalogById.get((fresh || res.results[0]).id);
  }

  // ------------------------------------------------------------------- commands
  async cmd_search(cmd) {
    await this.ensureCatalog();
    return searchCatalog(this.catalog, cmd);
  }

  async cmd_create(cmd) {
    await this.ensureCatalog();
    const rot = asRotationDeg(cmd) || [0, 0, 0];
    const scale = asScale(cmd.scale);
    const shape = cmd.shape ? String(cmd.shape).toLowerCase() : null;

    if (shape && !(cmd.asset_id || cmd.assetId || cmd.query || cmd.q)) {
      if (!PRIMITIVE_SHAPES.includes(shape)) throw new Error('unsupported primitive shape: ' + shape + ' (use: ' + PRIMITIVE_SHAPES.join(', ') + ')');
      const size = Array.isArray(cmd.size) ? cmd.size.map((v) => num(v, 1)) : (cmd.size && typeof cmd.size === 'object' ? [num(cmd.size.x, 1), num(cmd.size.y, 1), num(cmd.size.z, 1)] : null);
      const partial = {
        kind: 'primitive', shape, name: cmd.name, size,
        radius: cmd.radius !== undefined ? num(cmd.radius, 0.5) : (cmd.radius_x !== undefined ? num(cmd.radius_x, 0.5) : null),
        height: cmd.height !== undefined ? num(cmd.height, 1) : null,
        radius_top: cmd.radius_top !== undefined ? num(cmd.radius_top, 0) : null,
        tube_radius: cmd.tube_radius !== undefined ? num(cmd.tube_radius, 0.1) : null,
        color: cmd.color || (cmd.material && cmd.material.color) || '#b0b7be',
        material: cmd.material ? Object.assign({}, cmd.material) : {},
        rotation_deg: rot, scale, role: cmd.role || null, license: 'CC BY 4.0',
      };
      const ent = this._newEntity({ ...partial, position: [0, 0, 0] });
      const base = asVec3(cmd.position, [0, 0, 0]); // position = base (bottom) unless center:true
      const h = primitiveHeight(ent) * Math.abs(ent.scale[1]);
      ent.position = cmd.center ? base.map(r4) : [r4(base[0]), r4(base[1] + h / 2), r4(base[2])];
      if (cmd.auto_place || cmd.auto) { const [x, z] = this._autoPlacePosition(ent.size ? Math.abs(ent.size[0] * ent.scale[0]) : 1, ent.size ? Math.abs(ent.size[2] * ent.scale[2]) : 1, cmd); ent.position = [r4(x), ent.position[1], r4(z)]; }
      return { ok: true, op: 'create', created: this._entitySummary(ent), detail: 'primitive ' + shape };
    }

    const a = await this._pickAsset(cmd);
    if (!a) throw new Error('create requires shape (primitive) or asset_id / query (catalog asset)');
    const partial = this._assetPartial(a, cmd, { name: cmd.name || null });
    if (!cmd.name) partial.name = a.id;
    const base = asVec3(cmd.position, [0, 0, 0]);
    partial.position = base;
    const ent = this._newEntity(partial);
    if (cmd.auto_place || cmd.auto) {
      const dm = ent.dimensions_m || { x: 1, y: 1 };
      const [x, z] = this._autoPlacePosition(dm.x * ent.scale[0], dm.y * ent.scale[2], cmd);
      ent.position = [r4(x), 0, r4(z)];
    }
    return { ok: true, op: 'create', created: this._entitySummary(ent), detail: 'catalog asset ' + a.id };
  }

  async cmd_place(cmd) {
    await this.ensureCatalog();
    // Move an existing entity when target/entity is given without a new asset query
    const hasNewAsset = !!(cmd.asset_id || cmd.assetId || cmd.query || cmd.q || cmd.shape);
    const target = this._findEntity(cmd.target ?? cmd.entity ?? cmd.entity_id ?? cmd.id ?? null);
    if (target && !hasNewAsset) {
      return this.cmd_modify({ ...cmd, op: 'modify', target: target.id });
    }
    let partial;
    if (cmd.shape && !(cmd.asset_id || cmd.assetId || cmd.query || cmd.q)) {
      const r = await this.cmd_create(cmd);
      return { ok: true, op: 'place', placed: r.created, detail: r.detail };
    }
    const a = await this._pickAsset(cmd);
    if (!a) throw new Error('place requires asset_id, query or entity target');
    partial = this._assetPartial(a, cmd);
    const dm = partial.dimensions_m || { x: 1, y: 1, z: 1 };
    const hasPos = cmd.position !== undefined && cmd.position !== null;
    const base = hasPos ? asVec3(cmd.position, [0, 0, 0]) : null;
    const ent = this._newEntity({ ...partial, position: base || [0, 0, 0] });
    if (!hasPos) {
      const [x, z] = this._autoPlacePosition(dm.x * ent.scale[0], dm.y * ent.scale[2], cmd);
      ent.position = [r4(x), r4(base ? base[1] : 0), r4(z)];
    } else if (cmd.on_ground === true) {
      ent.position = [r4(base[0]), 0, r4(base[2])];
    }
    return { ok: true, op: 'place', placed: this._entitySummary(ent), detail: 'catalog asset ' + a.id };
  }

  async cmd_modify(cmd) {
    const ref = cmd.target ?? cmd.entity ?? cmd.entity_id ?? cmd.id ?? cmd.name;
    if (ref === undefined || ref === null) throw new Error('modify requires target (entity id or name)');
    const targets = this._resolveTargets(cmd);
    if (!targets.length) throw new Error('target entity not found: ' + ref);
    const rot = asRotationDeg(cmd);
    const changed = [];
    for (const ent of targets) {
      const fields = [];
      if (cmd.new_name) { ent.name = String(cmd.new_name); fields.push('name'); }
      if (cmd.position !== undefined && cmd.position !== null) {
        const p = asVec3(cmd.position, ent.position);
        if (cmd.relative) ent.position = ent.position.map((v, i) => r4(v + p[i])); else ent.position = p.map(r4);
        fields.push('position');
      }
      if (cmd.rotate_by || cmd.move_by) {
        if (cmd.move_by) { const d = asVec3(cmd.move_by, [0, 0, 0]); ent.position = ent.position.map((v, i) => r4(v + d[i])); }
        if (cmd.rotate_by) { const d = asVec3(cmd.rotate_by, [0, 0, 0]); ent.rotation_deg = ent.rotation_deg.map((v, i) => r4(v + d[i])); }
        fields.push('relative');
      }
      if (rot) {
        if (cmd.relative) ent.rotation_deg = ent.rotation_deg.map((v, i) => r4(v + rot[i])); else ent.rotation_deg = rot.map(r4);
        fields.push('rotation');
      }
      if (cmd.scale !== undefined && cmd.scale !== null) {
        if (cmd.relative && typeof cmd.scale === 'number') ent.scale = ent.scale.map((v) => r4(v * cmd.scale));
        else ent.scale = asScale(cmd.scale).map(r4);
        fields.push('scale');
      }
      if (cmd.visible !== undefined) { ent.visible = !!cmd.visible; fields.push('visible'); }
      if (cmd.color !== undefined && cmd.color !== null) {
        ent.material = ent.material || {}; ent.material.color = cmd.color;
        if (ent.kind === 'primitive') ent.color = cmd.color;
        fields.push('color');
      }
      if (cmd.material !== undefined && cmd.material !== null) {
        if (typeof cmd.material === 'string') { ent.material = Object.assign({}, ent.material, { color: cmd.material }); if (ent.kind === 'primitive') ent.color = cmd.material; }
        else {
          ent.material = Object.assign({}, ent.material || {});
          for (const k of ['color', 'metalness', 'roughness', 'opacity', 'emissive', 'name']) if (cmd.material[k] !== undefined) ent.material[k] = cmd.material[k];
          if (ent.kind === 'primitive' && cmd.material.color !== undefined) ent.color = cmd.material.color;
        }
        fields.push('material');
      }
      if (cmd.replace_material) {
        ent.material = Object.assign({ color: null, metalness: null, roughness: null, opacity: null, emissive: null }, cmd.material || {});
        if (ent.kind === 'primitive' && ent.material.color) ent.color = ent.material.color;
        fields.push('replace_material');
      }
      changed.push({ id: ent.id, name: ent.name, fields });
    }
    return { ok: true, op: 'modify', modified: changed, entity: targets.length === 1 ? this._entitySummary(targets[0]) : undefined };
  }

  async cmd_optimize(cmd) {
    const targets = this._resolveTargets(cmd);
    const list = targets.length ? targets : this.state.entities.filter((e) => e.kind !== 'primitive' || e.geometry);
    if (!list.length) throw new Error('optimize: no target entities');
    const preset = cmd.preset ? String(cmd.preset).toLowerCase() : null;
    if (preset && !GEO_PRESETS[preset]) throw new Error('unknown optimize preset: ' + cmd.preset + ' (use: ' + Object.keys(GEO_PRESETS).join(', ') + ')');
    const keepTextures = cmd.keep_textures !== false;
    // 1) load geometry + count triangles
    const items = [];
    let totalBefore = 0;
    for (const ent of list) {
      const bytes = await this.ensureEntityBytes(ent);
      if (!bytes) { items.push({ ent, bytes: null, tris: 0 }); continue; }
      let tris = 0;
      try { const { gltf } = parseGlb(bytes); for (const me of gltf.meshes || []) for (const pr of me.primitives || []) { const ai = pr.indices; if (ai !== undefined && gltf.accessors[ai]) tris += Math.floor(num(gltf.accessors[ai].count, 0) / 3); else if (pr.attributes && pr.attributes.POSITION !== undefined) tris += Math.floor(num(gltf.accessors[pr.attributes.POSITION].count, 0) / 3); } } catch (e) { tris = 0; }
      items.push({ ent, bytes, tris });
      totalBefore += tris;
    }
    // 2) scene-level ratio: target_triangles / preset apply to the WHOLE target set (not per entity)
    let ratio = cmd.ratio !== undefined && cmd.ratio !== null ? Math.max(0.001, Math.min(1, num(cmd.ratio, 0.5))) : null;
    let targetTotal = cmd.target_triangles !== undefined && cmd.target_triangles !== null ? num(cmd.target_triangles, 0) : null;
    let weld = false;
    if (preset) {
      const p = GEO_PRESETS[preset];
      if (targetTotal === null && ratio === null) {
        if (p.target_triangles !== undefined) targetTotal = p.target_triangles;
        if (p.ratio !== undefined) ratio = p.ratio;
      }
      if (p.weld) weld = true;
    }
    if (ratio === null && targetTotal !== null && totalBefore > 0) ratio = Math.max(0.001, Math.min(1, targetTotal / totalBefore));
    if (ratio === null) ratio = 0.5;
    // 3) decimate each entity with the shared ratio
    const results = [];
    let totalAfter = 0;
    for (const it of items) {
      const ent = it.ent;
      if (!it.bytes) { results.push({ id: ent.id, name: ent.name, applied: false, note: 'geometry not available (primitive or asset bytes missing)' }); continue; }
      const opts = { ratio: weld && ratio >= 1 ? 1 : ratio, keepTextures, preset: weld ? '3d-printing' : null };
      let res;
      try {
        if (weld && ratio >= 1) { res = optimizeBytes(it.bytes, 'glb', { preset: '3d-printing', keepTextures }); }
        else { res = optimizeBytes(it.bytes, 'glb', opts); if (ratio >= 1 && !res.stats.applied) { totalAfter += it.tris; results.push({ id: ent.id, name: ent.name, applied: false, before_tris: it.tris, after_tris: it.tris, reduction_pct: 0, note: '이미 목표 삼각형 수 이하 — 변경 없음' }); continue; } }
      } catch (e) { results.push({ id: ent.id, name: ent.name, applied: false, error: String(e.message || e) }); totalAfter += it.tris; continue; }
      const st = res.stats || {};
      if (res.bytes && res.bytes.length) {
        ent.geometry = { type: 'glb', bytes: res.bytes, source: 'optimized', optimized: { before_tris: st.before_tris, after_tris: st.after_tris, reduction_pct: st.reduction_pct, bytes_before: st.bytes_before, bytes_after: st.bytes_after, ratio: st.ratio, preset } };
      }
      totalAfter += num(st.after_tris, it.tris);
      results.push({ id: ent.id, name: ent.name, applied: !!st.applied, before_tris: st.before_tris, after_tris: st.after_tris, reduction_pct: st.reduction_pct, bytes_before: st.bytes_before, bytes_after: st.bytes_after });
    }
    return { ok: true, op: 'optimize', ratio: r4(ratio), targets: results, total_before_tris: totalBefore, total_after_tris: totalAfter, reduction_pct: totalBefore ? Math.round(10000 * (1 - totalAfter / totalBefore)) / 100 : 0 };
  }

  async cmd_build_scene(cmd) {
    await this.ensureCatalog();
    await this.ensurePackIndex();
    const prompt = String(cmd.prompt ?? cmd.text ?? cmd.query ?? cmd.description ?? '').trim();
    if (!prompt) throw new Error('build_scene requires prompt (natural language scene description)');
    const preset = cmd.preset || null;
    if (preset && !SG_PRESETS[preset]) throw new Error('unknown preset: ' + preset + ' (use: ' + PRESET_ORDER.join(', ') + ', freeform)');
    const options = {
      preset, seed: cmd.seed !== undefined && cmd.seed !== null ? num(cmd.seed) : undefined,
      max_assets: cmd.max_assets !== undefined && cmd.max_assets !== null ? num(cmd.max_assets, 18) : 18,
      only_pack: cmd.only_pack !== false, pack_index: this.packIndex || {},
    };
    const { manifest } = generateScenePlan(prompt, this.catalog, options);
    if (cmd.clear !== false) { this.state.entities = []; this.state.seq = 0; }
    if (cmd.name || !this.state.name) this.state.name = cmd.name || ('3DFreeland Scene — ' + prompt.slice(0, 40));
    // procedural primitives
    for (const p of manifest.procedural || []) {
      const isBox = p.shape === 'box';
      this._newEntity({
        kind: 'primitive', shape: isBox ? 'box' : 'cylinder', name: p.name,
        size: isBox ? p.size : null, radius: isBox ? null : p.radius, height: isBox ? null : p.height,
        color: p.color, material: { roughness: p.material === 'water' ? 0.12 : p.material === 'glass' ? 0.05 : p.material === 'emissive' ? 0.5 : 0.9, metalness: p.material === 'water' ? 0.05 : 0,
          opacity: p.material === 'glass' ? 0.45 : null, emissive: p.material === 'emissive' ? p.color : null },
        position: p.pos, rotation_deg: [0, num(p.rot_y, 0), 0], scale: [1, 1, 1],
        role: 'environment', license: 'CC BY 4.0', extras: { procedural: true, material_preset: p.material || 'standard' },
      });
    }
    // catalog assets
    for (const a of manifest.assets || []) {
      const dims = a.dimensions_m || { x: a.footprint_m ? a.footprint_m[0] : 1, y: a.footprint_m ? a.footprint_m[1] : 1, z: a.height_m || 1 };
      this._newEntity({
        kind: 'asset', asset_id: a.id, name: (a.role ? a.role + '_' : '') + a.id, title: a.title, role: a.role,
        position: a.position, rotation_deg: [0, num(a.rotation_y_deg, 0), 0], scale: [num(a.scale, 1), num(a.scale, 1), num(a.scale, 1)],
        license: a.license || 'CC BY 4.0', page_url: a.page_url || '', dimensions_m: dims,
        extras: { title_en: a.title_en || '', geometry_source: a.geometry_source || 'pack' },
      });
    }
    this.state.scene = {
      prompt: manifest.prompt, preset: manifest.preset, seed: manifest.seed, parsed: manifest.parsed,
      environment: manifest.environment, stats: manifest.stats, schema: manifest.schema, generator: manifest.engine,
    };
    return {
      ok: true, op: 'build_scene', prompt: manifest.prompt, preset: manifest.preset, seed: manifest.seed,
      parsed: manifest.parsed, stats: manifest.stats, environment: manifest.environment,
      entity_count: this.state.entities.length,
      entities: this.state.entities.map((e) => ({ id: e.id, name: e.name, kind: e.kind, asset_id: e.asset_id, shape: e.shape, position: e.position, rotation_y_deg: e.rotation_deg[1], scale: e.scale[0], role: e.role })),
    };
  }

  async cmd_save(cmd) {
    const name = cmd.name || this.state.name || '3DFreeland Project';
    const consent = cmd.consent || null;
    const publish = cmd.publish === true || !!(consent && consent.agreed === true && cmd.submission !== false);
    if (publish && !(consent && consent.agreed === true)) {
      throw new Error('공개 등록에는 명시적 동의가 필요합니다 — consent: { agreed: true, confirmed_by: "user", statement: "..." } 를 포함하세요. (동의 없이 공개 등록되지 않습니다.)');
    }
    const project = {
      schema: FREELAND_SCHEMA,
      name,
      created_at: nowIso(),
      engine: { name: ENGINE_NAME, version: COMMAND_ENGINE_VERSION, command_schema: COMMAND_SCHEMA },
      coordinate_system: COORDINATE_SYSTEM,
      scene: this.state.scene,
      entities: this.state.entities.map((e) => {
        const s = this._entitySummary(e);
        s.extras = e.extras || {};
        return s;
      }),
      commands: this.state.log.map((l) => ({ index: l.index, op: l.op, ok: l.ok, summary: l.summary })),
      stats: { entity_count: this.state.entities.length, asset_count: this.state.entities.filter((e) => e.kind === 'asset').length, primitive_count: this.state.entities.filter((e) => e.kind === 'primitive').length },
      attribution: ATTRIBUTION, license: LICENSE_TEXT,
      consent: { publication: publish ? 'consent_given' : 'not_requested', statement: publish ? String((consent && consent.statement) || '사용자가 미리보기를 확인하고 공개 등록에 명시적으로 동의했습니다.') : null, agreed_at: publish ? nowIso() : null },
    };
    const out = { ok: true, op: 'save', schema: FREELAND_SCHEMA, name, freeland: project, published: publish };
    const filename = cmd.filename || (slug(name) + '.freeland');
    const projectJson = JSON.stringify(project, null, 2);
    const projectBytes = textEncoder.encode(projectJson);
    out.freeland_bytes = projectBytes.length;
    out.freeland_sha256 = await sha256Hex(projectBytes);
    if (cmd.path) {
      const p = await this._writeFile(cmd.path, projectBytes);
      out.path = p; out.filename = String(cmd.path).split(/[\\/]/).pop();
      this.state.outputs.push({ op: 'save', kind: 'freeland', path: p, bytes: projectBytes.length });
    } else out.filename = filename;

    // git commit payload (applied by an external client with repository access — the engine never pushes by itself)
    if (cmd.git || cmd.git_commit) {
      const g = typeof cmd.git === 'object' ? cmd.git : (typeof cmd.git_commit === 'object' ? cmd.git_commit : {});
      const dir = String(g.path || ('projects/' + slug(name))).replace(/\/+$/, '');
      const files = [{ path: dir + '/' + slug(name) + '.freeland', sha256: out.freeland_sha256, bytes: projectBytes.length, encoding: 'utf-8', content: projectJson }];
      out.git_commit = {
        repo: g.repo || 'rjswnto789-sketch/3dfreeland-assets', branch: g.branch || 'main',
        message: g.message || ('command-engine: add project ' + name + ' (.freeland)'),
        path: dir, files,
        note: '토큰 없이 실행 중 자동 푸시하지 않습니다. GitHub API PUT /repos/{owner}/{repo}/contents/{path} 또는 git apply로 커밋하세요.',
        api: 'https://api.github.com/repos/' + (g.repo || 'rjswnto789-sketch/3dfreeland-assets') + '/contents/',
      };
    }

    // consent-gated community submission bundle
    if (publish) {
      const sub = await this._buildSubmission({ ...cmd, consent, name });
      out.submission = sub.submission;
      out.submission_bytes = sub.bytes.length;
      out.submission_sha256 = await sha256Hex(sub.bytes);
      if (cmd.submission_path) {
        const sp = await this._writeFile(cmd.submission_path, sub.bytes);
        out.submission_path = sp;
        this.state.outputs.push({ op: 'save', kind: 'submission', path: sp, bytes: sub.bytes.length });
      } else out.submission_filename = slug(name) + '.submission.json';
    }
    this.state.last_save = { name, schema: FREELAND_SCHEMA, freeland_sha256: out.freeland_sha256, published: publish };
    return out;
  }

  async _buildSubmission(meta) {
    if (!(meta.consent && meta.consent.agreed === true)) throw new Error('명시적 동의(consent.agreed=true) 없이 공개 등록 JSON을 만들 수 없습니다.');
    const name = meta.name || this.state.name || '3DFreeland Project';
    const used = this.state.entities.filter((e) => e.kind === 'asset' && e.asset_id);
    const sourceAssets = [];
    const seen = new Set();
    for (const e of used) {
      if (seen.has(e.asset_id)) continue; seen.add(e.asset_id);
      const a = this.catalogById.get(e.asset_id);
      sourceAssets.push({ id: e.asset_id, title: (a && (a.titles || {}).ko) || e.title || e.asset_id, license: e.license || 'CC BY 4.0', page_url: e.page_url || '', author: '최건주 (3DFreeland)' });
    }
    let glbInfo = null;
    try {
      const ex = await this.buildExport({ format: 'glb', scene_name: name });
      glbInfo = { bytes: ex.bytes.length, sha256: ex.sha256, triangles: ex.triangles, filename: slug(name) + '.glb' };
    } catch (e) { glbInfo = { error: String(e.message || e) }; }
    const submission = {
      schema: SUBMISSION_SCHEMA,
      created_at: nowIso(),
      title: String(meta.title || name).slice(0, 100),
      description: String(meta.description || (this.state.scene && this.state.scene.prompt) || '3DFreeland Command Engine으로 생성한 3D 장면').slice(0, 600),
      category: meta.category || '3D 장면 · AI 생성',
      creator: meta.creator || '최건주',
      license: meta.license || 'CC-BY-4.0',
      attribution: ATTRIBUTION,
      rights_confirmed: true,
      consent: { agreed: true, confirmed_by: String((meta.consent && meta.consent.confirmed_by) || 'user'), statement: String((meta.consent && meta.consent.statement) || '사용자가 미리보기를 확인하고 공개 등록에 명시적으로 동의했습니다.'), agreed_at: nowIso() },
      source_assets: sourceAssets,
      source_credits: sourceAssets.map((s) => ({ title: s.title, author: s.author, license: s.license, source_url: s.page_url })),
      glb: glbInfo,
      engine: { name: ENGINE_NAME, version: COMMAND_ENGINE_VERSION, prompt: this.state.scene ? this.state.scene.prompt : null, preset: this.state.scene ? this.state.scene.preset : null, seed: this.state.scene ? this.state.scene.seed : null },
      publication: {
        community_upload_url: COMMUNITY_UPLOAD_URL,
        community_url: COMMUNITY_URL,
        steps: ['내려받은 GLB 파일을 커뮤니티 작품 올리기 페이지에서 선택합니다.', '위 제목·설명·라이선스·출처(CC BY 4.0)를 입력합니다.', 'ChatGPT 로그인 후 검토 요청을 제출하면 운영자 검토 뒤 공개됩니다.', '공개된 작품은 api/v1/assets.json·MCP 검색에 cm-* 커뮤니티 에셋으로 다시 노출됩니다.'],
        requires_login: 'ChatGPT 로그인 (커뮤니티 제출)', auto_posted: false,
      },
    };
    const bytes = textEncoder.encode(JSON.stringify(submission, null, 2));
    return { submission, bytes };
  }

  async buildExport(cmd = {}) {
    const fmt = String(cmd.format || cmd.output_format || 'glb').toLowerCase().replace(/^\./, '');
    if (!ALLOWED_FORMATS.includes(fmt)) throw new Error('unsupported export format: ' + fmt + ' (use: glb, obj, stl)');
    const name = cmd.scene_name || this.state.name || '3DFreeland Command Scene';
    const b = new CommandGlbBuilder(name);
    const errors = [];
    for (const ent of this.state.entities) {
      if (ent.visible === false) continue;
      try {
        if (ent.kind === 'primitive') b.addPrimitive(ent);
        else {
          const bytes = await this.ensureEntityBytes(ent);
          if (!bytes) { b.missing.push(ent.asset_id || ent.name); errors.push({ id: ent.id, asset_id: ent.asset_id, error: 'asset geometry unavailable (not in pack and no release GLB)' }); continue; }
          b.addAssetGlb(bytes, ent);
        }
      } catch (e) { b.missing.push(ent.asset_id || ent.name); errors.push({ id: ent.id, asset_id: ent.asset_id, error: String(e.message || e) }); }
    }
    if (!b.stats.entities) throw new Error('export: scene has no exportable entities');
    const glb = b.finish({
      schema: COMMAND_SCHEMA, engine: ENGINE_NAME, engine_version: COMMAND_ENGINE_VERSION, name,
      prompt: this.state.scene ? this.state.scene.prompt : null, preset: this.state.scene ? this.state.scene.preset : null, seed: this.state.scene ? this.state.scene.seed : null,
      license: LICENSE_TEXT, attribution: ATTRIBUTION, entities: b.stats.entities, missing_assets: b.missing,
    });
    let bytes = glb, mtl = null, info = { ...b.stats };
    if (fmt !== 'glb') {
      const conv = convertBytes(glb, 'glb', fmt);
      bytes = conv.bytes; mtl = conv.info.mtl || null;
      info.input_glb_bytes = glb.length;
      info.converted = conv.info.after ? { triangles: conv.info.after.triangles, vertices: conv.info.after.vertices } : null;
    }
    const sha = await sha256Hex(bytes);
    return { bytes, mtl, format: fmt, sha256: sha, triangles: info.triangles || 0, stats: info, missing: b.missing, errors };
  }

  async cmd_export(cmd) {
    const ex = await this.buildExport(cmd);
    const stem = slug(cmd.filename ? String(cmd.filename).replace(/\.[^.]+$/, '') : (this.state.name || '3dfreeland_scene'));
    const filename = cmd.filename || (stem + '.' + ex.format);
    const out = {
      ok: true, op: 'export', format: ex.format, bytes: ex.bytes.length, sha256: ex.sha256, triangles: ex.triangles,
      stats: ex.stats, filename, missing_assets: ex.missing, errors: ex.errors,
      data: ex.bytes, // Uint8Array — Node/CLI writes it, browser page creates a download, MCP returns base64/summary
    };
    if (ex.mtl) out.mtl = ex.mtl;
    if (cmd.path) {
      const p = await this._writeFile(cmd.path, ex.bytes);
      out.path = p || null;
      if (ex.mtl && out.path) await this._writeFile(String(cmd.path).replace(/\.obj$/i, '.mtl'), textEncoder.encode(ex.mtl));
    }
    if (cmd.save_state !== false) this.state.outputs.push({ op: 'export', kind: ex.format, filename: out.path || filename, bytes: ex.bytes.length, sha256: ex.sha256 });
    this.state.last_export = { format: ex.format, bytes: ex.bytes.length, sha256: ex.sha256, triangles: ex.triangles, filename: out.path || filename };
    return out;
  }

  // ------------------------------------------------------------------- natural language -> commands
  naturalLanguageToCommands(text, options = {}) {
    const t = String(text || '').trim();
    const cmds = [{ op: 'build_scene', prompt: t }];
    // optional explicit preset
    for (const pid of Object.keys(SG_PRESETS)) if (t.toLowerCase().includes(pid)) cmds[0].preset = pid;
    if (/(최적화|optimize|lightweight|가볍게|용량 줄)/i.test(t)) cmds.push({ op: 'optimize', target: 'all', preset: options.optimize_preset || 'web' });
    let fmt = null;
    if (/\bstl\b/i.test(t)) fmt = 'stl';
    else if (/\bobj\b/i.test(t)) fmt = 'obj';
    else if (/(glb|gltf|내보내|export|다운로드|파일로)/i.test(t)) fmt = 'glb';
    if (fmt || options.auto_export !== false) cmds.push({ op: 'export', format: fmt || options.auto_export_format || 'glb' });
    if (/(저장|save|\.freeland)/i.test(t)) cmds.push({ op: 'save' });
    return cmds;
  }

  _parseInput(input) {
    if (typeof input === 'string') {
      const t = input.trim();
      if (t.startsWith('{') || t.startsWith('[')) {
        try { input = JSON.parse(t); } catch (e) { return { kind: 'natural', commands: this.naturalLanguageToCommands(t) }; }
      } else {
        return { kind: 'natural', commands: this.naturalLanguageToCommands(t) };
      }
    }
    if (Array.isArray(input)) return { kind: 'json', commands: input };
    if (input && typeof input === 'object') {
      if (Array.isArray(input.commands)) {
        if (input.name && !this.state.name) this.state.name = String(input.name);
        return { kind: 'json', commands: input.commands };
      }
      if (input.prompt !== undefined && !input.op) {
        const cmds = [{ op: 'build_scene', prompt: input.prompt }];
        for (const k of ['preset', 'seed', 'max_assets', 'only_pack', 'name', 'clear']) if (input[k] !== undefined) cmds[0][k] = input[k];
        if (input.export !== false) cmds.push({ op: 'export', format: input.export_format || input.format || 'glb' });
        return { kind: 'json', commands: cmds };
      }
      if (input.instruction !== undefined || input.text !== undefined) return { kind: 'natural', commands: this.naturalLanguageToCommands(input.instruction ?? input.text) };
      return { kind: 'json', commands: [input] };
    }
    throw new Error('unsupported input: provide a command array, {commands:[...]}, or a natural-language string');
  }

  async executeCommand(cmd, index = 0) {
    const op = normalizeOp(cmd);
    const started = Date.now();
    let res;
    try {
      await this.ensureCatalog();
      if (op === 'search') res = await this.cmd_search(cmd);
      else if (op === 'create') res = await this.cmd_create(cmd);
      else if (op === 'place') res = await this.cmd_place(cmd);
      else if (op === 'modify') res = await this.cmd_modify(cmd);
      else if (op === 'optimize') res = await this.cmd_optimize(cmd);
      else if (op === 'build_scene' || op === 'build' || op === 'generate_scene') res = await this.cmd_build_scene(cmd);
      else if (op === 'save' || op === 'save_project') res = await this.cmd_save(cmd);
      else if (op === 'export' || op === 'export_scene') res = await this.cmd_export(cmd);
      else throw new Error('unknown command op: "' + op + '" (supported: ' + OPS.join(', ') + ')');
      res = Object.assign({ index, op }, res, { ok: res.ok !== false });
    } catch (e) {
      res = { index, op, ok: false, error: String((e && e.message) || e) };
    }
    const summary = res.ok === false ? ('ERROR: ' + res.error) : summarizeResult(op, res);
    this.state.log.push({ index, op, ok: res.ok !== false, summary, at: nowIso() });
    return Object.assign({}, res, { summary, elapsed_ms: Date.now() - started });
  }

  async run(input, options = {}) {
    const parsed = this._parseInput(input);
    const stopOnError = options.stop_on_error === true;
    const results = [];
    for (let i = 0; i < parsed.commands.length; i++) {
      const r = await this.executeCommand(parsed.commands[i], i);
      results.push(r);
      if (r.ok === false && stopOnError) break;
    }
    const executed = results.filter((r) => r.ok !== false).length;
    const failed = results.length - executed;
    const out = {
      ok: failed === 0, schema: COMMAND_SCHEMA, engine: { name: ENGINE_NAME, version: COMMAND_ENGINE_VERSION }, input_kind: parsed.kind,
      executed, failed, results,
      state: {
        name: this.state.name || '3DFreeland Project', entity_count: this.state.entities.length,
        assets: this.state.entities.filter((e) => e.kind === 'asset').length,
        primitives: this.state.entities.filter((e) => e.kind === 'primitive').length,
        entities: options.return_entities ? this.state.entities.map((e) => this._entitySummary(e)) : undefined,
        scene: this.state.scene ? { prompt: this.state.scene.prompt, preset: this.state.scene.preset.id ? this.state.scene.preset.id : this.state.scene.preset, seed: this.state.scene.seed, stats: this.state.scene.stats } : null,
        outputs: this.state.outputs,
        last_export: this.state.last_export, last_save: this.state.last_save,
      },
    };
    return out;
  }
}

export function summarizeResult(op, res) {
  if (!res) return '';
  if (op === 'search') return (res.count || 0) + ' results' + (res.results && res.results.length ? ': ' + res.results.slice(0, 3).map((r) => r.id).join(', ') : '');
  if (op === 'create' || op === 'place') return (res.created || res.placed ? ((res.created || res.placed).id + ' ' + ((res.created || res.placed).asset_id || (res.created || res.placed).shape) + ' @ ' + JSON.stringify((res.created || res.placed).position)) : res.detail || 'ok');
  if (op === 'modify') return (res.modified || []).map((m) => m.id + '[' + m.fields.join(',') + ']').join(' ');
  if (op === 'optimize') return 'tris ' + res.total_before_tris + ' → ' + res.total_after_tris + ' (' + res.reduction_pct + '%)';
  if (op === 'build_scene') return (res.preset && (res.preset.id || res.preset)) + ' seed ' + res.seed + ', ' + res.entity_count + ' entities, ' + JSON.stringify((res.stats || {}).bounds || null);
  if (op === 'export') return res.format + ' ' + res.bytes + ' bytes, ' + res.triangles + ' tris' + (res.path ? ' → ' + res.path : '');
  if (op === 'save') return res.schema + ' "' + res.name + '"' + (res.published ? ' (consent-given submission included)' : '');
  return 'ok';
}

export async function runCommands(input, options = {}) {
  const engine = new CommandEngine(options);
  const result = await engine.run(input, options);
  return { engine, result };
}

export { buildGlb, parseGlb, gltfToParts, Part, bytesToBase64 };
