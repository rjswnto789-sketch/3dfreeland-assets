// 3DFreeland geometry engine (JS, zero dependencies) — port of the Python MCP engine.
// GLB / OBJ / STL read+write, vertex-clustering decimation, weld, normals, diagnosis & repair.
// Works in Node 18+ and Cloudflare Workers / browsers (no node:fs imports).

export class GeoError extends Error {}

const COMPONENT = { 5120: ['Int8', 1], 5121: ['Uint8', 1], 5122: ['Int16', 2], 5123: ['Uint16', 2], 5125: ['Uint32', 4], 5126: ['Float32', 4] };
const NCOMP = { SCALAR: 1, VEC2: 2, VEC3: 3, VEC4: 4, MAT2: 4, MAT3: 9, MAT4: 16 };
export const ALLOWED_FORMATS = ['glb', 'obj', 'stl'];

export const PRESETS = {
  'mobile-game': { targetTriangles: 15000, note: '모바일 실시간 렌더링용 — 약 1.5만 삼각형 목표' },
  'web': { targetTriangles: 30000, note: '웹·WebGL 실시간용 — 약 3만 삼각형 목표' },
  'vr-ar': { targetTriangles: 45000, note: 'VR·AR 60fps용 — 약 4.5만 삼각형 목표' },
  'pc-game': { targetTriangles: 80000, note: 'PC·콘솔 게임용 — 약 8만 삼각형 목표' },
  'archviz': { ratio: 0.5, note: '건축 시각화용 — 원본 삼각형의 50%' },
  'render': { ratio: 0.7, note: '렌더·시네마틱용 — 원본 삼각형의 70%' },
  '3d-printing': { ratio: 1.0, weld: true, note: '3D 프린팅용 — 감소 없이 용접·정리만' },
};

export class Part {
  constructor(positions, indices, normals = null, uvs = null, name = 'mesh', material = null) {
    this.positions = positions;
    this.indices = indices;
    this.normals = normals;
    this.uvs = uvs;
    this.name = name;
    this.material = material;
  }
  triCount() { return Math.floor(this.indices.length / 3); }
}

const align4 = (n) => (n + 3) & ~3;
const enc = new TextEncoder();
const dec = new TextDecoder('utf-8');

export function bytesToBase64(bytes) {
  if (typeof Buffer !== 'undefined') return Buffer.from(bytes).toString('base64');
  let bin = '';
  const chunk = 0x8000;
  for (let i = 0; i < bytes.length; i += chunk) bin += String.fromCharCode.apply(null, bytes.subarray(i, i + chunk));
  return btoa(bin);
}

export function base64ToBytes(str) {
  if (typeof Buffer !== 'undefined') return new Uint8Array(Buffer.from(str, 'base64'));
  const bin = atob(str);
  const out = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
  return out;
}

function concatBytes(chunks, total) {
  const out = new Uint8Array(total);
  let off = 0;
  for (const c of chunks) { out.set(c, off); off += c.length; }
  return out;
}

// ---------- GLB container ----------
export function parseGlb(data) {
  const u8 = data instanceof Uint8Array ? data : new Uint8Array(data);
  if (u8.length < 12) throw new GeoError('not a GLB file (too short)');
  const dv = new DataView(u8.buffer, u8.byteOffset, u8.byteLength);
  const magic = String.fromCharCode(u8[0], u8[1], u8[2], u8[3]);
  if (magic !== 'glTF') throw new GeoError('not a GLB file (bad magic)');
  const version = dv.getUint32(4, true);
  const length = dv.getUint32(8, true);
  if (version !== 2) throw new GeoError('unsupported GLB version ' + version);
  let off = 12, gltf = null, bin = new Uint8Array(0);
  const limit = Math.min(length, u8.length);
  while (off + 8 <= limit) {
    const clen = dv.getUint32(off, true);
    const ctype = dv.getUint32(off + 4, true);
    off += 8;
    const chunk = u8.subarray(off, off + clen);
    off += clen;
    if (ctype === 0x4E4F534A) gltf = JSON.parse(dec.decode(chunk));
    else if (ctype === 0x004E4942) bin = chunk.slice();
  }
  if (!gltf) throw new GeoError('GLB has no JSON chunk');
  return { gltf, bin };
}

export function buildGlb(gltf, bin) {
  let jb = enc.encode(JSON.stringify(gltf));
  const jpad = align4(jb.length) - jb.length;
  if (jpad) { const t = new Uint8Array(jb.length + jpad); t.set(jb); for (let i = jb.length; i < t.length; i++) t[i] = 0x20; jb = t; }
  let bb = bin instanceof Uint8Array ? bin : new Uint8Array(bin);
  const bpad = align4(bb.length) - bb.length;
  if (bpad) { const t = new Uint8Array(bb.length + bpad); t.set(bb); bb = t; }
  const total = 12 + 8 + jb.length + 8 + bb.length;
  const out = new Uint8Array(total);
  const dv = new DataView(out.buffer);
  out.set([0x67, 0x6C, 0x54, 0x46], 0);
  dv.setUint32(4, 2, true);
  dv.setUint32(8, total, true);
  dv.setUint32(12, jb.length, true);
  dv.setUint32(16, 0x4E4F534A, true);
  out.set(jb, 20);
  const boff = 20 + jb.length;
  dv.setUint32(boff, bb.length, true);
  dv.setUint32(boff + 4, 0x004E4942, true);
  out.set(bb, boff + 8);
  return out;
}

export function readAccessor(gltf, bin, idx) {
  const acc = gltf.accessors[idx];
  const n = NCOMP[acc.type];
  const [kind, sz] = COMPONENT[acc.componentType];
  const count = acc.count;
  if (acc.bufferView === undefined) {
    if (n === 1) return new Array(count).fill(0);
    return Array.from({ length: count }, () => new Array(n).fill(0));
  }
  const bv = gltf.bufferViews[acc.bufferView];
  const base = (bv.byteOffset || 0) + (acc.byteOffset || 0);
  const stride = bv.byteStride || (n * sz);
  const norm = acc.normalized;
  const div = norm ? ({ 5121: 255, 5123: 65535, 5120: 127, 5122: 32767 }[acc.componentType] || 1) : 1;
  const dv = new DataView(bin.buffer, bin.byteOffset, bin.byteLength);
  const getV = (off) => {
    switch (acc.componentType) {
      case 5126: return dv.getFloat32(off, true);
      case 5123: return dv.getUint16(off, true);
      case 5125: return dv.getUint32(off, true);
      case 5121: return dv.getUint8(off);
      case 5122: return dv.getInt16(off, true);
      case 5120: return dv.getInt8(off);
      default: throw new GeoError('unsupported componentType ' + acc.componentType);
    }
  };
  const out = [];
  if (n === 1) {
    for (let i = 0; i < count; i++) { const v = getV(base + i * stride); out.push(norm ? v / div : v); }
  } else {
    for (let i = 0; i < count; i++) {
      const row = new Array(n);
      const off = base + i * stride;
      for (let k = 0; k < n; k++) { const v = getV(off + k * sz); row[k] = norm ? v / div : v; }
      out.push(row);
    }
  }
  return out;
}

// ---------- matrices (glTF column-major) ----------
function matMul(a, b) {
  const o = new Array(16);
  for (let c = 0; c < 4; c++) for (let r = 0; r < 4; r++) {
    let s = 0;
    for (let k = 0; k < 4; k++) s += a[k * 4 + r] * b[c * 4 + k];
    o[c * 4 + r] = s;
  }
  return o;
}

function trsMatrix(node) {
  if (node.matrix) return node.matrix.map(Number);
  const t = node.translation || [0, 0, 0];
  const q = node.rotation || [0, 0, 0, 1];
  const s = node.scale || [1, 1, 1];
  const [x, y, z, w] = q;
  const m = [1 - 2 * (y * y + z * z), 2 * (x * y + z * w), 2 * (x * z - y * w), 0,
    2 * (x * y - z * w), 1 - 2 * (x * x + z * z), 2 * (y * z + x * w), 0,
    2 * (x * z + y * w), 2 * (y * z - x * w), 1 - 2 * (x * x + y * y), 0,
    0, 0, 0, 1];
  m[0] *= s[0]; m[1] *= s[0]; m[2] *= s[0];
  m[4] *= s[1]; m[5] *= s[1]; m[6] *= s[1];
  m[8] *= s[2]; m[9] *= s[2]; m[10] *= s[2];
  m[12] = t[0]; m[13] = t[1]; m[14] = t[2];
  return m;
}

const tp = (m, p) => [m[0] * p[0] + m[4] * p[1] + m[8] * p[2] + m[12], m[1] * p[0] + m[5] * p[1] + m[9] * p[2] + m[13], m[2] * p[0] + m[6] * p[1] + m[10] * p[2] + m[14]];
const td = (m, p) => [m[0] * p[0] + m[4] * p[1] + m[8] * p[2], m[1] * p[0] + m[5] * p[1] + m[9] * p[2], m[2] * p[0] + m[6] * p[1] + m[10] * p[2]];

export function iterSceneMeshes(gltf) {
  const nodes = gltf.nodes || [];
  if (!nodes.length) return [];
  let roots;
  const scenes = gltf.scenes || [];
  if (scenes.length) {
    const sc = scenes[(gltf.scene || 0) < scenes.length ? (gltf.scene || 0) : 0];
    roots = sc.nodes || [];
  } else {
    const child = new Set();
    for (const n of nodes) for (const c of n.children || []) child.add(c);
    roots = nodes.map((_, i) => i).filter((i) => !child.has(i));
  }
  const out = [];
  const ident = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1];
  const walk = (ni, parent) => {
    if (ni < 0 || ni >= nodes.length) return;
    const node = nodes[ni];
    const world = matMul(parent, trsMatrix(node));
    if (node.mesh !== undefined) out.push({ meshIndex: node.mesh, world, nodeIndex: ni, node });
    for (const c of node.children || []) walk(c, world);
  };
  for (const r of roots) walk(r, ident);
  return out;
}

export function gltfToParts(gltf, bin) {
  const parts = [];
  const mats = gltf.materials || [];
  const meshes = gltf.meshes || [];
  for (const { meshIndex, world, node } of iterSceneMeshes(gltf)) {
    if (meshIndex >= meshes.length) continue;
    const mesh = meshes[meshIndex];
    (mesh.primitives || []).forEach((prim, pi) => {
      if ((prim.mode === undefined ? 4 : prim.mode) !== 4) return;
      const attrs = prim.attributes || {};
      if (attrs.POSITION === undefined) return;
      const rawPos = readAccessor(gltf, bin, attrs.POSITION);
      const rawN = attrs.NORMAL !== undefined ? readAccessor(gltf, bin, attrs.NORMAL) : null;
      const rawUv = attrs.TEXCOORD_0 !== undefined ? readAccessor(gltf, bin, attrs.TEXCOORD_0) : null;
      const idx = prim.indices !== undefined ? readAccessor(gltf, bin, prim.indices) : rawPos.map((_, i) => i);
      const pos = rawPos.map((p) => { const w = tp(world, p); return [w[0], -w[2], w[1]]; }); // canonical Z-up
      let nrm = null;
      if (rawN) nrm = rawN.map((n) => {
        const d = td(world, n); const d2 = [d[0], -d[2], d[1]];
        const l = Math.hypot(d2[0], d2[1], d2[2]) || 1; return [d2[0] / l, d2[1] / l, d2[2] / l];
      });
      const uv = rawUv ? rawUv.map((u) => [u[0], u[1]]) : null;
      const matName = prim.material !== undefined && mats[prim.material] ? (mats[prim.material].name || ('mat_' + prim.material)) : null;
      parts.push(new Part(pos, Array.from(idx), nrm, uv, node.name || mesh.name || ('mesh_' + meshIndex + '_' + pi), matName));
    });
  }
  return parts;
}

const c2g = (p) => [p[0], p[2], -p[1]];
const g2c = (p) => [p[0], -p[2], p[1]];

// ---------- OBJ ----------
export function parseObj(text) {
  const v = [], vt = [], vn = [];
  const partsByMat = new Map();
  const order = [];
  const remap = new Map();
  let curMat = null, curName = 'mesh';
  const getPart = (mat) => {
    const key = mat === null ? '\u0000' : mat;
    if (!partsByMat.has(key)) {
      const p = new Part([], [], null, null, mat || curName, mat);
      partsByMat.set(key, p); order.push(key);
    }
    return partsByMat.get(key);
  };
  for (const raw of text.split(/\r?\n/)) {
    const line = raw.trim();
    if (!line || line.startsWith('#')) continue;
    if (line.startsWith('v ')) { const p = line.split(/\s+/); v.push([parseFloat(p[1]), parseFloat(p[2]), parseFloat(p[3])]); }
    else if (line.startsWith('vt ')) { const p = line.split(/\s+/); vt.push([parseFloat(p[1]), parseFloat(p[2])]); }
    else if (line.startsWith('vn ')) { const p = line.split(/\s+/); vn.push([parseFloat(p[1]), parseFloat(p[2]), parseFloat(p[3])]); }
    else if (line.startsWith('usemtl ')) curMat = line.slice(7).trim() || null;
    else if (line.startsWith('o ')) curName = line.slice(2).trim() || curName;
    else if (line.startsWith('f ')) {
      const part = getPart(curMat);
      const toks = line.split(/\s+/).slice(1);
      const face = toks.map((t) => {
        const c = t.split('/');
        let vi = parseInt(c[0], 10); vi = vi > 0 ? vi - 1 : v.length + vi;
        let ti = c.length > 1 && c[1] ? parseInt(c[1], 10) : null; if (ti !== null) ti = ti > 0 ? ti - 1 : vt.length + ti;
        let ni = c.length > 2 && c[2] ? parseInt(c[2], 10) : null; if (ni !== null) ni = ni > 0 ? ni - 1 : vn.length + ni;
        return [vi, ti, ni];
      });
      for (let k = 1; k < face.length - 1; k++) {
        for (const [vi, ti, ni] of [face[0], face[k], face[k + 1]]) {
          const rkey = part.positions.length + ':' + vi + '/' + ti + '/' + ni;
          let j = remap.get(part);
          if (!j) { j = new Map(); remap.set(part, j); }
          let idx = j.get(rkey);
          if (idx === undefined) {
            idx = part.positions.length;
            j.set(rkey, idx);
            part.positions.push(v[vi]);
            if (ti !== null) { if (!part.uvs) part.uvs = new Array(idx).fill(null).map(() => [0, 0]); part.uvs.push(vt[ti] || [0, 0]); }
            else if (part.uvs) part.uvs.push([0, 0]);
            if (ni !== null) { if (!part.normals) part.normals = new Array(idx).fill(null).map(() => [0, 0, 1]); part.normals.push(vn[ni] || [0, 0, 1]); }
            else if (part.normals) part.normals.push([0, 0, 1]);
          }
          part.indices.push(idx);
        }
      }
    }
  }
  const parts = order.map((k) => partsByMat.get(k));
  for (const p of parts) {
    if (p.normals && p.normals.length !== p.positions.length) p.normals = null;
    if (p.uvs && p.uvs.length !== p.positions.length) p.uvs = null;
  }
  return parts;
}

const fmtNum = (x, sig = 6) => {
  if (!isFinite(x)) return '0';
  const s = Number(x.toPrecision(sig));
  return Object.is(s, -0) ? '0' : String(s);
};

export function writeObjText(parts, includeMtl = true, mtlName = 'material.mtl') {
  const lines = ['# 3DFreeland converted OBJ — units: meter, Z-up (Blender)', 'o 3dfreeland_model'];
  if (includeMtl) lines.push('mtllib ' + mtlName);
  const mats = [];
  let voff = 0, toff = 0, noff = 0;
  for (const part of parts) {
    const pos = part.positions;
    if (!pos.length) continue;
    const nrm = part.normals || computeVertexNormals(pos, part.indices);
    const uv = part.uvs;
    lines.push('o ' + String(part.name || 'mesh').replace(/\s+/g, '_'));
    if (part.material) {
      const mn = part.material.replace(/[^0-9A-Za-z_.-]+/g, '_');
      lines.push('usemtl ' + mn);
      if (!mats.includes(mn)) mats.push(mn);
    }
    for (const p of pos) lines.push(`v ${fmtNum(p[0])} ${fmtNum(p[1])} ${fmtNum(p[2])}`);
    if (uv) for (const u of uv) lines.push(`vt ${fmtNum(u[0])} ${fmtNum(1 - u[1])}`);
    for (const n of nrm) lines.push(`vn ${fmtNum(n[0], 5)} ${fmtNum(n[1], 5)} ${fmtNum(n[2], 5)}`);
    const idx = part.indices;
    for (let k = 0; k + 2 < idx.length; k += 3) {
      const a = idx[k], b = idx[k + 1], c = idx[k + 2];
      if (uv) lines.push(`f ${voff + a + 1}/${toff + a + 1}/${noff + a + 1} ${voff + b + 1}/${toff + b + 1}/${noff + b + 1} ${voff + c + 1}/${toff + c + 1}/${noff + c + 1}`);
      else lines.push(`f ${voff + a + 1}//${noff + a + 1} ${voff + b + 1}//${noff + b + 1} ${voff + c + 1}//${noff + c + 1}`);
    }
    voff += pos.length; if (uv) toff += uv.length; noff += nrm.length;
  }
  let mtl = null;
  if (includeMtl) {
    const ml = ['# 3DFreeland material library (geometry conversion: colors are placeholders)'];
    for (const m of (mats.length ? mats : ['material'])) ml.push('newmtl ' + m, 'Ka 0.2 0.2 0.2', 'Kd 0.8 0.8 0.8', 'Ks 0.1 0.1 0.1', 'd 1.0', 'illum 2', '');
    mtl = ml.join('\n');
  }
  return { obj: lines.join('\n') + '\n', mtl };
}

// ---------- STL ----------
export function parseStl(data) {
  const u8 = data instanceof Uint8Array ? data : new Uint8Array(data);
  if (u8.length >= 84) {
    const dv = new DataView(u8.buffer, u8.byteOffset, u8.byteLength);
    const n = dv.getUint32(80, true);
    if (84 + n * 50 === u8.length) {
      const pos = [], nrm = [], idx = [];
      let off = 84;
      for (let i = 0; i < n; i++) {
        const fn = [dv.getFloat32(off, true), dv.getFloat32(off + 4, true), dv.getFloat32(off + 8, true)];
        const v0 = [dv.getFloat32(off + 12, true), dv.getFloat32(off + 16, true), dv.getFloat32(off + 20, true)];
        const v1 = [dv.getFloat32(off + 24, true), dv.getFloat32(off + 28, true), dv.getFloat32(off + 32, true)];
        const v2 = [dv.getFloat32(off + 36, true), dv.getFloat32(off + 40, true), dv.getFloat32(off + 44, true)];
        off += 50;
        const b = pos.length;
        pos.push(v0, v1, v2); nrm.push(fn, fn, fn); idx.push(b, b + 1, b + 2);
      }
      return [new Part(pos, idx, nrm, null, 'stl', null)];
    }
  }
  const text = dec.decode(u8);
  if (!/facet/i.test(text)) throw new GeoError('not a valid STL (neither binary nor ASCII)');
  const pos = [], nrm = [], idx = [];
  let curN = null, tri = [];
  for (const line of text.split(/\r?\n/)) {
    const s = line.trim().toLowerCase();
    if (s.startsWith('facet normal')) {
      const p = line.trim().split(/\s+/);
      curN = [parseFloat(p[2]), parseFloat(p[3]), parseFloat(p[4])]; tri = [];
    } else if (s.startsWith('vertex')) {
      const p = line.trim().split(/\s+/);
      tri.push([parseFloat(p[1]), parseFloat(p[2]), parseFloat(p[3])]);
      if (tri.length === 3) {
        const b = pos.length; const n = curN || [0, 0, 1];
        pos.push(...tri); nrm.push(n, n, n); idx.push(b, b + 1, b + 2); tri = [];
      }
    }
  }
  return [new Part(pos, idx, nrm, null, 'stl', null)];
}

export function writeStlBytes(parts) {
  let count = 0;
  for (const p of parts) count += Math.floor(p.indices.length / 3);
  const buf = new Uint8Array(84 + count * 50);
  const dv = new DataView(buf.buffer);
  const header = enc.encode('3DFreeland STL binary');
  buf.set(header.subarray(0, 80), 0);
  dv.setUint32(80, count, true);
  let off = 84;
  for (const part of parts) {
    const pos = part.positions, idx = part.indices;
    for (let k = 0; k + 2 < idx.length; k += 3) {
      const a = pos[idx[k]], b = pos[idx[k + 1]], c = pos[idx[k + 2]];
      const e1 = [b[0] - a[0], b[1] - a[1], b[2] - a[2]];
      const e2 = [c[0] - a[0], c[1] - a[1], c[2] - a[2]];
      let nx = e1[1] * e2[2] - e1[2] * e2[1], ny = e1[2] * e2[0] - e1[0] * e2[2], nz = e1[0] * e2[1] - e1[1] * e2[0];
      const l = Math.hypot(nx, ny, nz) || 1; nx /= l; ny /= l; nz /= l;
      const vals = [nx, ny, nz, a[0], a[1], a[2], b[0], b[1], b[2], c[0], c[1], c[2]];
      for (let i = 0; i < 12; i++) dv.setFloat32(off + i * 4, vals[i], true);
      dv.setUint16(off + 48, 0, true);
      off += 50;
    }
  }
  return buf;
}

// ---------- GLB from parts ----------
export function writeGlbFromParts(parts, name = '3dfreeland') {
  const gltf = { asset: { version: '2.0', generator: '3DFreeland MCP 2.0.0 (js)' }, scene: 0, scenes: [{ nodes: [] }], nodes: [], meshes: [], materials: [], accessors: [], bufferViews: [], buffers: [{ byteLength: 0 }] };
  const chunks = []; let blen = 0;
  const matIndex = new Map();
  const addView = (u8, target) => {
    const pad = align4(blen) - blen;
    if (pad) { chunks.push(new Uint8Array(pad)); blen += pad; }
    const off = blen;
    chunks.push(u8); blen += u8.length;
    const bv = { buffer: 0, byteOffset: off, byteLength: u8.length };
    if (target) bv.target = target;
    gltf.bufferViews.push(bv);
    return gltf.bufferViews.length - 1;
  };
  const addAcc = (arr, comp, typ, count, target, minmax) => {
    const [kind, sz] = COMPONENT[comp];
    const nc = NCOMP[typ];
    const buf = new ArrayBuffer(count * nc * sz);
    const dv = new DataView(buf);
    const flat = nc === 1 ? arr : null;
    for (let i = 0; i < count; i++) {
      const base = i * nc * sz;
      for (let k = 0; k < nc; k++) {
        const v = nc === 1 ? arr[i] : arr[i][k];
        switch (comp) {
          case 5126: dv.setFloat32(base + k * 4, v, true); break;
          case 5123: dv.setUint16(base + k * 2, v, true); break;
          case 5125: dv.setUint32(base + k * 4, v, true); break;
        }
      }
    }
    const bv = addView(new Uint8Array(buf), target);
    const acc = { bufferView: bv, componentType: comp, count, type: typ };
    if (minmax) { acc.min = minmax[0]; acc.max = minmax[1]; }
    gltf.accessors.push(acc);
    return gltf.accessors.length - 1;
  };
  parts.forEach((part, i) => {
    if (!part.positions.length || !part.indices.length) return;
    const pos = part.positions.map(c2g);
    const nrm = (part.normals || computeVertexNormals(part.positions, part.indices)).map(c2g);
    const idx = part.indices;
    const mn = [0, 1, 2].map((k) => Math.min(...pos.map((p) => p[k])));
    const mx = [0, 1, 2].map((k) => Math.max(...pos.map((p) => p[k])));
    const attrs = { POSITION: addAcc(pos, 5126, 'VEC3', pos.length, 34962, [mn, mx]), NORMAL: addAcc(nrm, 5126, 'VEC3', nrm.length, 34962) };
    if (part.uvs) attrs.TEXCOORD_0 = addAcc(part.uvs, 5126, 'VEC2', part.uvs.length, 34962);
    let maxIdx = 0; for (const v of idx) if (v > maxIdx) maxIdx = v;
    const idxAcc = maxIdx < 65535 ? addAcc(idx, 5123, 'SCALAR', idx.length, 34963) : addAcc(idx, 5125, 'SCALAR', idx.length, 34963);
    const mname = part.material || 'material';
    if (!matIndex.has(mname)) {
      matIndex.set(mname, gltf.materials.length);
      gltf.materials.push({ name: mname, pbrMetallicRoughness: { baseColorFactor: [0.8, 0.8, 0.8, 1], metallicFactor: 0, roughnessFactor: 0.8 } });
    }
    gltf.meshes.push({ name: part.name || ('mesh_' + i), primitives: [{ attributes: attrs, indices: idxAcc, material: matIndex.get(mname), mode: 4 }] });
    gltf.nodes.push({ mesh: gltf.meshes.length - 1, name: part.name || ('node_' + i) });
    gltf.scenes[0].nodes.push(gltf.nodes.length - 1);
  });
  const pad = align4(blen) - blen;
  if (pad) { chunks.push(new Uint8Array(pad)); blen += pad; }
  gltf.buffers[0].byteLength = blen;
  return buildGlb(gltf, concatBytes(chunks, blen));
}

// ---------- geometry array ops ----------
export function computeVertexNormals(positions, indices) {
  const acc = positions.map(() => [0, 0, 0]);
  for (let k = 0; k + 2 < indices.length; k += 3) {
    const i0 = indices[k], i1 = indices[k + 1], i2 = indices[k + 2];
    if (i0 >= positions.length || i1 >= positions.length || i2 >= positions.length) continue;
    const a = positions[i0], b = positions[i1], c = positions[i2];
    const e1 = [b[0] - a[0], b[1] - a[1], b[2] - a[2]];
    const e2 = [c[0] - a[0], c[1] - a[1], c[2] - a[2]];
    const nx = e1[1] * e2[2] - e1[2] * e2[1], ny = e1[2] * e2[0] - e1[0] * e2[2], nz = e1[0] * e2[1] - e1[1] * e2[0];
    for (const ii of [i0, i1, i2]) { acc[ii][0] += nx; acc[ii][1] += ny; acc[ii][2] += nz; }
  }
  return acc.map((n) => { const l = Math.hypot(n[0], n[1], n[2]); return l > 1e-12 ? [n[0] / l, n[1] / l, n[2] / l] : [0, 0, 1]; });
}

export function removeDegenerate(indices, positions) {
  const out = [];
  for (let k = 0; k + 2 < indices.length; k += 3) {
    const i0 = indices[k], i1 = indices[k + 1], i2 = indices[k + 2];
    if (i0 === i1 || i1 === i2 || i0 === i2) continue;
    const a = positions[i0], b = positions[i1], c = positions[i2];
    const nx = (b[1] - a[1]) * (c[2] - a[2]) - (b[2] - a[2]) * (c[1] - a[1]);
    const ny = (b[2] - a[2]) * (c[0] - a[0]) - (b[0] - a[0]) * (c[2] - a[2]);
    const nz = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]);
    if (nx * nx + ny * ny + nz * nz < 1e-24) continue;
    out.push(i0, i1, i2);
  }
  return out;
}

export function weldArrays(positions, normals, uvs, indices, eps = 1e-6) {
  const inv = 1.0 / eps;
  const kmap = new Map();
  const newPos = [], accN = [], accUv = [], cnt = [];
  const remap = new Array(positions.length);
  for (let i = 0; i < positions.length; i++) {
    const p = positions[i];
    let key = Math.round(p[0] * inv) + ',' + Math.round(p[1] * inv) + ',' + Math.round(p[2] * inv);
    if (uvs && i < uvs.length) key += ',' + Math.round(uvs[i][0] * 1e5) + ',' + Math.round(uvs[i][1] * 1e5);
    let j = kmap.get(key);
    if (j === undefined) {
      j = newPos.length; kmap.set(key, j);
      newPos.push([p[0], p[1], p[2]]); cnt.push(1);
      if (normals) { const n = normals[i] || [0, 0, 1]; accN.push([n[0], n[1], n[2]]); }
      if (uvs) { const u = uvs[i] || [0, 0]; accUv.push([u[0], u[1]]); }
    } else {
      cnt[j]++;
      if (normals) { const n = normals[i] || [0, 0, 1]; accN[j][0] += n[0]; accN[j][1] += n[1]; accN[j][2] += n[2]; }
      if (uvs) { const u = uvs[i] || [0, 0]; accUv[j][0] += u[0]; accUv[j][1] += u[1]; }
    }
    remap[i] = j;
  }
  let newN = null, newUv = null;
  if (normals) newN = accN.map((n) => { const l = Math.hypot(n[0], n[1], n[2]); return l > 1e-12 ? [n[0] / l, n[1] / l, n[2] / l] : [0, 0, 1]; });
  if (uvs) newUv = accUv.map((u, j) => [u[0] / cnt[j], u[1] / cnt[j]]);
  const newIdx = [];
  for (let k = 0; k + 2 < indices.length; k += 3) {
    const a = remap[indices[k]], b = remap[indices[k + 1]], c = remap[indices[k + 2]];
    if (a === b || b === c || a === c) continue;
    newIdx.push(a, b, c);
  }
  return { positions: newPos, normals: newN, uvs: newUv, indices: newIdx };
}

function clusterRun(positions, normals, uvs, indices, n) {
  if (!positions.length) return { positions, normals, uvs, indices };
  let minx = Infinity, maxx = -Infinity, miny = Infinity, maxy = -Infinity, minz = Infinity, maxz = -Infinity;
  for (const p of positions) {
    if (p[0] < minx) minx = p[0]; if (p[0] > maxx) maxx = p[0];
    if (p[1] < miny) miny = p[1]; if (p[1] > maxy) maxy = p[1];
    if (p[2] < minz) minz = p[2]; if (p[2] > maxz) maxz = p[2];
  }
  const ext = Math.max(maxx - minx, maxy - miny, maxz - minz);
  if (ext <= 0) return { positions, normals, uvs, indices };
  const inv = n / ext;
  const kmap = new Map();
  const oldToNew = new Array(positions.length);
  const accP = [], cnt = [], accN = normals ? [] : null, accUv = uvs ? [] : null;
  for (let i = 0; i < positions.length; i++) {
    const p = positions[i];
    const ix = Math.floor((p[0] - minx) * inv), iy = Math.floor((p[1] - miny) * inv), iz = Math.floor((p[2] - minz) * inv);
    const key = (ix * 65536 + iy) * 65536 + iz;
    let j = kmap.get(key);
    if (j === undefined) {
      j = accP.length; kmap.set(key, j);
      accP.push([p[0], p[1], p[2]]); cnt.push(1);
      if (accN) { const nn = normals[i]; accN.push([nn[0], nn[1], nn[2]]); }
      if (accUv) { const uu = uvs[i]; accUv.push([uu[0], uu[1]]); }
    } else {
      cnt[j]++; accP[j][0] += p[0]; accP[j][1] += p[1]; accP[j][2] += p[2];
      if (accN) { const nn = normals[i]; accN[j][0] += nn[0]; accN[j][1] += nn[1]; accN[j][2] += nn[2]; }
      if (accUv) { const uu = uvs[i]; accUv[j][0] += uu[0]; accUv[j][1] += uu[1]; }
    }
    oldToNew[i] = j;
  }
  const newPos = accP.map((p, j) => [p[0] / cnt[j], p[1] / cnt[j], p[2] / cnt[j]]);
  const newN = accN ? accN.map((n) => { const l = Math.hypot(n[0], n[1], n[2]); return l > 1e-12 ? [n[0] / l, n[1] / l, n[2] / l] : [0, 0, 1]; }) : null;
  const newUv = accUv ? accUv.map((u, j) => [u[0] / cnt[j], u[1] / cnt[j]]) : null;
  const newIdx = []; const seen = new Set();
  for (let k = 0; k + 2 < indices.length; k += 3) {
    const a = oldToNew[indices[k]], b = oldToNew[indices[k + 1]], c = oldToNew[indices[k + 2]];
    if (a === b || b === c || a === c) continue;
    const tkey = a < b && b < c ? (a * 4294967296 + b) * 65536 + c : ((Math.min(a, b, c) * 4294967296 + (a + b + c - Math.min(a, b, c) - Math.max(a, b, c))) * 65536 + Math.max(a, b, c));
    if (seen.has(tkey)) continue;
    seen.add(tkey);
    newIdx.push(a, b, c);
  }
  return { positions: newPos, normals: newN, uvs: newUv, indices: newIdx };
}

export function decimateArrays(positions, normals, uvs, indices, targetTris) {
  const tris = Math.floor(indices.length / 3);
  if (tris === 0 || targetTris === null || targetTris === undefined || targetTris >= tris) return { positions, normals, uvs, indices, stats: { applied: false, before_tris: tris, after_tris: tris } };
  targetTris = Math.max(1, Math.floor(targetTris));
  let lo = 1.0, hi = 8192.0, best = null, bestN = null, fallback = null;
  for (let it = 0; it < 24; it++) {
    const mid = (lo + hi) / 2;
    const res = clusterRun(positions, normals, uvs, indices, mid);
    const outTris = Math.floor(res.indices.length / 3);
    if (outTris <= targetTris) {
      best = res; bestN = mid;
      if (outTris >= targetTris * 0.92) break;
      lo = mid;
    } else {
      if (!fallback || outTris < Math.floor(fallback.indices.length / 3)) fallback = res;
      hi = mid;
    }
  }
  if (!best) { best = fallback || clusterRun(positions, normals, uvs, indices, 1.0); bestN = 1.0; }
  const outTris = Math.floor(best.indices.length / 3);
  return { ...best, stats: { applied: true, before_tris: tris, after_tris: outTris, grid_resolution: Math.round((bestN || 0) * 100) / 100, target_tris: targetTris } };
}

export function analyzeParts(parts) {
  const res = { parts: parts.length, vertices: 0, triangles: 0, degenerate_triangles: 0, boundary_edges: 0, non_manifold_edges: 0, normals_missing: 0, zero_normals: 0, signed_volume: 0 };
  let minx = Infinity, maxx = -Infinity, miny = Infinity, maxy = -Infinity, minz = Infinity, maxz = -Infinity;
  for (const part of parts) {
    const pos = part.positions, idx = part.indices;
    res.vertices += pos.length; res.triangles += Math.floor(idx.length / 3);
    if (!pos.length) continue;
    for (const p of pos) {
      if (p[0] < minx) minx = p[0]; if (p[0] > maxx) maxx = p[0];
      if (p[1] < miny) miny = p[1]; if (p[1] > maxy) maxy = p[1];
      if (p[2] < minz) minz = p[2]; if (p[2] > maxz) maxz = p[2];
    }
    if (!part.normals) res.normals_missing += pos.length;
    else for (const n of part.normals) if (Math.abs(n[0]) + Math.abs(n[1]) + Math.abs(n[2]) < 1e-6) res.zero_normals++;
    // position-quantized topology ids
    const pmap = new Map(); const pk = new Array(pos.length);
    for (let i = 0; i < pos.length; i++) {
      const p = pos[i]; const k = Math.round(p[0] * 1e5) + ',' + Math.round(p[1] * 1e5) + ',' + Math.round(p[2] * 1e5);
      let j = pmap.get(k); if (j === undefined) { j = pmap.size; pmap.set(k, j); } pk[i] = j;
    }
    const edges = new Map(); let vol = 0;
    for (let k = 0; k + 2 < idx.length; k += 3) {
      const i0 = idx[k], i1 = idx[k + 1], i2 = idx[k + 2];
      if (i0 === i1 || i1 === i2 || i0 === i2 || i0 >= pos.length || i1 >= pos.length || i2 >= pos.length) { res.degenerate_triangles++; continue; }
      const a = pos[i0], b = pos[i1], c = pos[i2];
      const nx = (b[1] - a[1]) * (c[2] - a[2]) - (b[2] - a[2]) * (c[1] - a[1]);
      const ny = (b[2] - a[2]) * (c[0] - a[0]) - (b[0] - a[0]) * (c[2] - a[2]);
      const nz = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]);
      if (nx * nx + ny * ny + nz * nz < 1e-24) res.degenerate_triangles++;
      vol += (a[0] * (b[1] * c[2] - b[2] * c[1]) + a[1] * (b[2] * c[0] - b[0] * c[2]) + a[2] * (b[0] * c[1] - b[1] * c[0])) / 6;
      for (const [u, v] of [[pk[i0], pk[i1]], [pk[i1], pk[i2]], [pk[i2], pk[i0]]]) {
        const key = u < v ? u * 1e7 + v : v * 1e7 + u;
        edges.set(key, (edges.get(key) || 0) + 1);
      }
    }
    for (const c of edges.values()) { if (c === 1) res.boundary_edges++; else if (c > 2) res.non_manifold_edges++; }
    res.signed_volume += vol;
  }
  if (minx < Infinity) {
    res.bbox_min = [minx, miny, minz].map((v) => Math.round(v * 1e4) / 1e4);
    res.bbox_max = [maxx, maxy, maxz].map((v) => Math.round(v * 1e4) / 1e4);
    res.dimensions_m = { x: Math.round((maxx - minx) * 1e4) / 1e4, y: Math.round((maxy - miny) * 1e4) / 1e4, z: Math.round((maxz - minz) * 1e4) / 1e4 };
    res.z_min = Math.round(minz * 1e5) / 1e5;
    res.floor_at_zero = Math.abs(minz) <= 1e-4;
  }
  res.watertight = res.boundary_edges === 0 && res.non_manifold_edges === 0 && res.triangles > 0;
  res.winding_ok = res.watertight ? res.signed_volume >= 0 : null;
  res.signed_volume = Math.round(res.signed_volume * 1e6) / 1e6;
  return res;
}

export function detectFormat(fmt, path = '') {
  let f = String(fmt || '').toLowerCase().replace(/^\./, '');
  if (!f && path) { const m = /\.([a-z0-9]+)$/i.exec(path); f = m ? m[1].toLowerCase() : ''; }
  if (f === 'gltf') f = 'glb';
  if (!ALLOWED_FORMATS.includes(f)) throw new GeoError(`unsupported format: ${fmt || path} (supported: glb, obj, stl)`);
  return f;
}

export function loadPartsBytes(data, fmt) {
  const f = detectFormat(fmt);
  if (f === 'glb') { const { gltf, bin } = parseGlb(data); return { parts: gltfToParts(gltf, bin), meta: { format: 'glb', gltf, bin } }; }
  if (f === 'obj') return { parts: parseObj(typeof data === 'string' ? data : dec.decode(data)), meta: { format: 'obj' } };
  return { parts: parseStl(data), meta: { format: 'stl' } };
}

export function convertBytes(data, srcFmt, dstFmt) {
  const src = detectFormat(srcFmt), dst = detectFormat(dstFmt);
  const { parts } = loadPartsBytes(data, src);
  const before = analyzeParts(parts);
  const notes = []; let out, mtl = null;
  if (dst === 'glb') out = src === 'glb' ? data : writeGlbFromParts(parts);
  else if (dst === 'obj') { const o = writeObjText(parts, true); out = enc.encode(o.obj); mtl = o.mtl; notes.push('OBJ/MTL은 지오메트리·UV·노멀만 담습니다(텍스처 이미지는 GLB 원본에 내장).'); }
  else { out = writeStlBytes(parts); notes.push('STL은 지오메트리 전용(UV·재질 없음)이며 Z-up 미터 단위입니다.'); }
  const after = analyzeParts(parts);
  return { bytes: out, info: { input_format: src, output_format: dst, before, after, notes, mtl } };
}

// ---------- in-place GLB accessors ----------
function addGlbAccessor(gltf, state, arr, comp, typ, count, target, minmax) {
  const [, sz] = COMPONENT[comp]; const nc = NCOMP[typ];
  const buf = new ArrayBuffer(count * nc * sz); const dv = new DataView(buf);
  for (let i = 0; i < count; i++) for (let k = 0; k < nc; k++) {
    const v = nc === 1 ? arr[i] : arr[i][k]; const off = (i * nc + k) * sz;
    if (comp === 5126) dv.setFloat32(off, v, true);
    else if (comp === 5123) dv.setUint16(off, v, true);
    else if (comp === 5125) dv.setUint32(off, v, true);
  }
  const pad = align4(state.blen) - state.blen;
  if (pad) { state.chunks.push(new Uint8Array(pad)); state.blen += pad; }
  const off = state.blen; const u8 = new Uint8Array(buf);
  state.chunks.push(u8); state.blen += u8.length;
  const bv = { buffer: 0, byteOffset: off, byteLength: u8.length }; if (target) bv.target = target;
  gltf.bufferViews.push(bv);
  const acc = { bufferView: gltf.bufferViews.length - 1, componentType: comp, count, type: typ };
  if (minmax) { acc.min = minmax[0]; acc.max = minmax[1]; }
  gltf.accessors.push(acc);
  return gltf.accessors.length - 1;
}

function gltfReadPrim(gltf, bin, prim) {
  const attrs = prim.attributes || {};
  let pos = attrs.POSITION !== undefined ? readAccessor(gltf, bin, attrs.POSITION).map((p) => [p[0], p[1], p[2]]) : [];
  let nrm = attrs.NORMAL !== undefined ? readAccessor(gltf, bin, attrs.NORMAL).map((n) => [n[0], n[1], n[2]]) : null;
  const uv = attrs.TEXCOORD_0 !== undefined ? readAccessor(gltf, bin, attrs.TEXCOORD_0).map((u) => [u[0], u[1]]) : null;
  const idx = prim.indices !== undefined ? Array.from(readAccessor(gltf, bin, prim.indices)) : pos.map((_, i) => i);
  return { pos, nrm, uv, idx };
}

function gltfWritePrim(gltf, state, prim, pos, nrm, uv, idx) {
  const attrs = prim.attributes || (prim.attributes = {});
  const mn = [0, 1, 2].map((k) => Math.min(...pos.map((p) => p[k])));
  const mx = [0, 1, 2].map((k) => Math.max(...pos.map((p) => p[k])));
  attrs.POSITION = addGlbAccessor(gltf, state, pos, 5126, 'VEC3', pos.length, 34962, [mn, mx]);
  if (nrm) attrs.NORMAL = addGlbAccessor(gltf, state, nrm, 5126, 'VEC3', nrm.length, 34962); else delete attrs.NORMAL;
  if (uv) attrs.TEXCOORD_0 = addGlbAccessor(gltf, state, uv, 5126, 'VEC2', uv.length, 34962); else delete attrs.TEXCOORD_0;
  let maxIdx = 0; for (const v of idx) if (v > maxIdx) maxIdx = v;
  prim.indices = maxIdx < 65535 ? addGlbAccessor(gltf, state, idx, 5123, 'SCALAR', idx.length, 34963) : addGlbAccessor(gltf, state, idx, 5125, 'SCALAR', idx.length, 34963);
}

function gltfGc(gltf, bin) {
  const refAcc = new Set();
  const addAcc = (i) => { if (i !== undefined && i !== null) refAcc.add(i); };
  for (const m of gltf.meshes || []) for (const prim of m.primitives || []) {
    for (const v of Object.values(prim.attributes || {})) addAcc(v);
    addAcc(prim.indices);
    for (const tgt of prim.targets || []) for (const v of Object.values(tgt)) addAcc(v);
  }
  for (const sk of gltf.skins || []) addAcc(sk.inverseBindMatrices);
  for (const an of gltf.animations || []) for (const s of an.samplers || []) { addAcc(s.input); addAcc(s.output); }
  const accMap = new Map(); const newAccs = [];
  (gltf.accessors || []).forEach((a, i) => { if (refAcc.has(i)) { accMap.set(i, newAccs.length); newAccs.push(a); } });
  const mapAcc = (i) => (i === undefined || i === null) ? i : (accMap.has(i) ? accMap.get(i) : i);
  for (const m of gltf.meshes || []) for (const prim of m.primitives || []) {
    if (prim.attributes) for (const k of Object.keys(prim.attributes)) prim.attributes[k] = mapAcc(prim.attributes[k]);
    if (prim.indices !== undefined) prim.indices = mapAcc(prim.indices);
    for (const tgt of prim.targets || []) for (const k of Object.keys(tgt)) tgt[k] = mapAcc(tgt[k]);
  }
  for (const sk of gltf.skins || []) if (sk.inverseBindMatrices !== undefined) sk.inverseBindMatrices = mapAcc(sk.inverseBindMatrices);
  for (const an of gltf.animations || []) for (const s of an.samplers || []) { s.input = mapAcc(s.input); s.output = mapAcc(s.output); }
  gltf.accessors = newAccs;
  const refBv = new Set();
  for (const a of newAccs) {
    if (a.bufferView !== undefined) refBv.add(a.bufferView);
    if (a.sparse) { if (a.sparse.indices && a.sparse.indices.bufferView !== undefined) refBv.add(a.sparse.indices.bufferView); if (a.sparse.values && a.sparse.values.bufferView !== undefined) refBv.add(a.sparse.values.bufferView); }
  }
  for (const img of gltf.images || []) if (img.bufferView !== undefined) refBv.add(img.bufferView);
  const oldBvs = gltf.bufferViews || [];
  const bvMap = new Map(); const newBvs = []; const chunks = []; let blen = 0;
  oldBvs.forEach((bv, i) => {
    if (!refBv.has(i)) return;
    bvMap.set(i, newBvs.length);
    const off = bv.byteOffset || 0, ln = bv.byteLength || 0;
    const data = bin.subarray(off, off + ln);
    const pad = align4(blen) - blen;
    if (pad) { chunks.push(new Uint8Array(pad)); blen += pad; }
    const noff = blen; chunks.push(data); blen += data.length;
    const nbv = { ...bv, buffer: 0, byteOffset: noff }; newBvs.push(nbv);
  });
  for (const a of newAccs) {
    if (a.bufferView !== undefined && bvMap.has(a.bufferView)) a.bufferView = bvMap.get(a.bufferView);
    if (a.sparse) {
      if (a.sparse.indices && bvMap.has(a.sparse.indices.bufferView)) a.sparse.indices.bufferView = bvMap.get(a.sparse.indices.bufferView);
      if (a.sparse.values && bvMap.has(a.sparse.values.bufferView)) a.sparse.values.bufferView = bvMap.get(a.sparse.values.bufferView);
    }
  }
  for (const img of gltf.images || []) if (img.bufferView !== undefined && bvMap.has(img.bufferView)) img.bufferView = bvMap.get(img.bufferView);
  const pad = align4(blen) - blen;
  if (pad) { chunks.push(new Uint8Array(pad)); blen += pad; }
  gltf.bufferViews = newBvs;
  if (gltf.buffers && gltf.buffers.length) gltf.buffers[0].byteLength = blen; else gltf.buffers = [{ byteLength: blen }];
  return concatBytes(chunks, blen);
}

function primStats(gltf) {
  let tris = 0, verts = 0;
  for (const m of gltf.meshes || []) for (const prim of m.primitives || []) {
    if ((prim.mode === undefined ? 4 : prim.mode) !== 4) continue;
    const pa = prim.attributes && prim.attributes.POSITION;
    const acc = pa !== undefined ? gltf.accessors[pa] : null;
    verts += acc ? acc.count : 0;
    if (prim.indices !== undefined) tris += Math.floor(gltf.accessors[prim.indices].count / 3);
    else if (acc) tris += Math.floor(acc.count / 3);
  }
  return { tris, verts };
}

function gltfWorldBBox(gltf, bin) {
  const mn = [Infinity, Infinity, Infinity], mx = [-Infinity, -Infinity, -Infinity];
  const meshes = gltf.meshes || [];
  for (const { meshIndex, world } of iterSceneMeshes(gltf)) {
    if (meshIndex >= meshes.length) continue;
    for (const prim of meshes[meshIndex].primitives || []) {
      const attrs = prim.attributes || {}; if (attrs.POSITION === undefined) continue;
      const dv = bin.buffer, view = new Uint8Array(bin);
      for (const p of readAccessor(gltf, bin, attrs.POSITION)) {
        const w = tp(world, p); const c = [w[0], -w[2], w[1]];
        for (let k = 0; k < 3; k++) { if (c[k] < mn[k]) mn[k] = c[k]; if (c[k] > mx[k]) mx[k] = c[k]; }
      }
    }
  }
  if (mn[0] === Infinity) return { bbox_min: [0, 0, 0], bbox_max: [0, 0, 0], dimensions_m: { x: 0, y: 0, z: 0 }, z_min: 0, floor_at_zero: true };
  return {
    bbox_min: mn.map((v) => Math.round(v * 1e4) / 1e4), bbox_max: mx.map((v) => Math.round(v * 1e4) / 1e4),
    dimensions_m: { x: Math.round((mx[0] - mn[0]) * 1e4) / 1e4, y: Math.round((mx[1] - mn[1]) * 1e4) / 1e4, z: Math.round((mx[2] - mn[2]) * 1e4) / 1e4 },
    z_min: Math.round(mn[2] * 1e5) / 1e5, floor_at_zero: Math.abs(mn[2]) <= 1e-4,
  };
}

function gltfAnalyze(gltf, bin) {
  const parts = [];
  for (const m of gltf.meshes || []) for (const prim of m.primitives || []) {
    if ((prim.mode === undefined ? 4 : prim.mode) !== 4 || !(prim.attributes && prim.attributes.POSITION !== undefined)) continue;
    const { pos, nrm, uv, idx } = gltfReadPrim(gltf, bin, prim);
    parts.push(new Part(pos, idx, nrm, uv));
  }
  const an = { ...analyzeParts(parts), ...gltfWorldBBox(gltf, bin) };
  const keys = ['triangles', 'vertices', 'z_min', 'floor_at_zero', 'degenerate_triangles', 'boundary_edges', 'non_manifold_edges', 'watertight', 'winding_ok', 'normals_missing', 'zero_normals', 'dimensions_m', 'bbox_min', 'bbox_max', 'signed_volume'];
  const out = {}; for (const k of keys) out[k] = an[k] === undefined ? null : an[k];
  return out;
}

function gltfShiftFloor(gltf, deltaY) {
  if (Math.abs(deltaY) < 1e-9) return 0;
  const nodes = gltf.nodes || [];
  const scenes = gltf.scenes || [];
  let roots;
  if (scenes.length) { const sc = scenes[(gltf.scene || 0) < scenes.length ? (gltf.scene || 0) : 0]; roots = sc.nodes || []; }
  else roots = nodes.map((_, i) => i);
  let count = 0;
  for (const ri of roots) {
    const node = nodes[ri];
    if (node.matrix) { node.matrix[13] += deltaY; } else { const t = node.translation || [0, 0, 0]; node.translation = [t[0], t[1] + deltaY, t[2]]; }
    count++;
  }
  return count;
}

function dedupeOps(ops) {
  const out = []; let removed = 0, wf = 0, wt = 0, wn = 0; const other = new Map();
  for (const o of ops) {
    let m;
    if (o.startsWith('removed ') && (m = /removed (\d+) degenerate/.exec(o))) removed += parseInt(m[1], 10);
    else if (o.startsWith('welded duplicate vertices:') && (m = /welded duplicate vertices: (\d+) → (\d+)/.exec(o))) { wf += parseInt(m[1], 10); wt += parseInt(m[2], 10); wn++; }
    else if (o.startsWith('recomputed smooth vertex normals')) other.set(o, (other.get(o) || 0) + 1);
    else out.push(o);
  }
  if (wf > wt) out.push(`welded duplicate vertices: ${wf} → ${wt} (${wn} primitives)`);
  if (removed) out.push(`removed ${removed} degenerate triangles`);
  for (const [o, c] of other) out.push(c === 1 ? o : `${o} (x${c} primitives)`);
  return out;
}

function gltfOptimize(data, { ratio = null, targetTriangles = null, keepTextures = true } = {}) {
  const { gltf, bin } = parseGlb(data);
  const before = primStats(gltf);
  let r = ratio;
  if (r === null && targetTriangles !== null && before.tris) r = targetTriangles / before.tris;
  if (r === null) r = 0.5;
  r = Math.max(0.001, Math.min(1.0, r));
  if (r >= 1.0) return { bytes: data, stats: { applied: false, before_tris: before.tris, after_tris: before.tris, note: 'ratio>=1 — 변경 없음' } };
  const state = { chunks: [bin], blen: bin.length };
  const gltf2 = gltf;
  let changed = 0;
  for (const mesh of gltf2.meshes || []) for (const prim of mesh.primitives || []) {
    if ((prim.mode === undefined ? 4 : prim.mode) !== 4 || !(prim.attributes && prim.attributes.POSITION !== undefined)) continue;
    let { pos, nrm, uv, idx } = gltfReadPrim(gltf, bin, prim);
    const ptris = Math.floor(idx.length / 3);
    if (!ptris) continue;
    if (!nrm) nrm = computeVertexNormals(pos, idx);
    const tgt = Math.max(1, Math.round(ptris * r));
    const d = decimateArrays(pos, nrm, uv, idx, tgt);
    gltfWritePrim(gltf, state, prim, d.positions, d.normals, d.uvs, d.indices);
    if (d.stats.applied) changed++;
  }
  if (!keepTextures) {
    for (const mat of gltf.materials || []) {
      if (mat.pbrMetallicRoughness) { delete mat.pbrMetallicRoughness.baseColorTexture; delete mat.pbrMetallicRoughness.metallicRoughnessTexture; }
      delete mat.normalTexture; delete mat.occlusionTexture; delete mat.emissiveTexture;
    }
    delete gltf.textures; delete gltf.images; delete gltf.samplers;
  }
  const chunkBytes = concatBytes(state.chunks, state.blen);
  const newBin = gltfGc(gltf, chunkBytes);
  const out = buildGlb(gltf, newBin);
  const after = primStats(gltf);
  return {
    bytes: out,
    stats: {
      applied: true, method: 'vertex-clustering-decimation', ratio: Math.round(r * 1e4) / 1e4,
      before_tris: before.tris, after_tris: after.tris, before_verts: before.verts, after_verts: after.verts,
      reduction_pct: before.tris ? Math.round(10000 * (1 - after.tris / before.tris)) / 100 : 0,
      bytes_before: data.length, bytes_after: out.length,
      size_change_pct: data.length ? Math.round(10000 * (out.length - data.length) / data.length) / 100 : 0,
      textures_preserved: !!keepTextures, primitives_changed: changed,
    },
  };
}

function glbRepair(data, opts = {}) {
  const { floorToZero = true, centerXy = false, recomputeNormals = false, weld = true, fixWinding = true, removeDegenerate: rmDeg = true } = opts;
  const { gltf, bin } = parseGlb(data);
  const ops = [];
  const before = gltfAnalyze(gltf, bin);
  const bboxBefore = gltfWorldBBox(gltf, bin);
  const flipNeeded = !!(fixWinding && before.watertight && (before.signed_volume || 0) < 0);
  if (flipNeeded) ops.push('flipped winding (signed volume was negative — 모델이 안쪽을 향하고 있었음)');
  const state = { chunks: [bin], blen: bin.length };
  for (const mesh of gltf.meshes || []) for (const prim of mesh.primitives || []) {
    if ((prim.mode === undefined ? 4 : prim.mode) !== 4 || !(prim.attributes && prim.attributes.POSITION !== undefined)) continue;
    let { pos, nrm, uv, idx } = gltfReadPrim(gltf, bin, prim);
    if (!idx.length) continue;
    if (rmDeg) { const ni = removeDegenerate(idx, pos); if (ni.length !== idx.length) ops.push(`removed ${(idx.length - ni.length) / 3} degenerate triangles`); idx = ni; }
    if (weld) { const w = weldArrays(pos, nrm, uv, idx); if (w.positions.length !== pos.length) ops.push(`welded duplicate vertices: ${pos.length} → ${w.positions.length}`); pos = w.positions; nrm = w.normals; uv = w.uvs; idx = w.indices; }
    if (flipNeeded) { const ni = []; for (let k = 0; k + 2 < idx.length; k += 3) ni.push(idx[k], idx[k + 2], idx[k + 1]); idx = ni; }
    const zeroBad = !nrm || nrm.some((n) => Math.abs(n[0]) + Math.abs(n[1]) + Math.abs(n[2]) < 1e-6);
    if (recomputeNormals || zeroBad) { nrm = computeVertexNormals(pos, idx); ops.push('recomputed smooth vertex normals' + (recomputeNormals ? '' : ' (missing/zero normals fixed)')); }
    gltfWritePrim(gltf, state, prim, pos, nrm, uv, idx);
  }
  // floor shift (canonical z = gltf y)
  if (floorToZero && Math.abs(bboxBefore.z_min) > 1e-4) {
    gltfShiftFloor(gltf, -bboxBefore.z_min);
    ops.push(`moved floor to z=0 (shift ${(-bboxBefore.z_min).toFixed(4)} m)`);
  }
  if (centerXy) {
    // canonical x = gltf x, canonical y = -gltf z -> shift x and gltf z on scene roots
    const wb = gltfWorldBBox(gltf, bin);
    const cx = (wb.bbox_min[0] + wb.bbox_max[0]) / 2, cyC = (wb.bbox_min[1] + wb.bbox_max[1]) / 2; const czG = -cyC;
    const nodes = gltf.nodes || []; const scenes = gltf.scenes || [];
    const roots = scenes.length ? (scenes[(gltf.scene || 0) < scenes.length ? (gltf.scene || 0) : 0].nodes || []) : nodes.map((_, i) => i);
    for (const ri of roots) {
      const node = nodes[ri];
      if (node.matrix) { node.matrix[12] -= cx; node.matrix[14] -= czG; }
      else { const t = node.translation || [0, 0, 0]; node.translation = [t[0] - cx, t[1], t[2] - czG]; }
    }
    ops.push(`centered XY (shift x=${(-cx).toFixed(4)}, z_gltf=${(-czG).toFixed(4)})`);
  }
  const chunkBytes = concatBytes(state.chunks, state.blen);
  const newBin = gltfGc(gltf, chunkBytes);
  const out = buildGlb(gltf, newBin);
  const after = gltfAnalyze(gltf, newBin);
  return { bytes: out, report: { changed: ops.length > 0, operations: dedupeOps(ops), before, after, bytes_before: data.length, bytes_after: out.length } };
}

export function optimizeBytes(data, fmt, opts = {}) {
  const f = detectFormat(fmt);
  const presetName = opts.preset ? String(opts.preset).toLowerCase() : null;
  const preset = presetName ? PRESETS[presetName] : null;
  if (presetName && !preset) throw new GeoError('unknown preset: ' + opts.preset + ' (use: ' + Object.keys(PRESETS).join(', ') + ')');
  let { ratio = null, targetTriangles = null, keepTextures = true } = opts;
  if (preset && ratio === null && targetTriangles === null) {
    if (preset.targetTriangles !== undefined) targetTriangles = preset.targetTriangles;
    if (preset.ratio !== undefined) ratio = preset.ratio;
  }
  if (f === 'glb') return gltfOptimize(data, { ratio, targetTriangles, keepTextures });
  const { parts } = loadPartsBytes(data, f);
  const before = analyzeParts(parts);
  if (targetTriangles !== null && before.triangles) ratio = targetTriangles / before.triangles;
  if (ratio === null) ratio = 0.5;
  ratio = Math.max(0.001, Math.min(1.0, ratio));
  if (ratio >= 1.0 && !(preset && preset.weld)) return { bytes: data, stats: { applied: false, before_tris: before.triangles, after_tris: before.triangles, note: 'ratio>=1 — 변경 없음' } };
  const newParts = parts.map((part) => {
    let pos = part.positions, nrm = part.normals || computeVertexNormals(pos, part.indices), uv = part.uvs, idx = part.indices;
    if (preset && preset.weld) ({ positions: pos, normals: nrm, uvs: uv, indices: idx } = weldArrays(pos, nrm, uv, idx));
    if (ratio < 1.0) { const d = decimateArrays(pos, nrm, uv, idx, Math.max(1, Math.round((idx.length / 3) * ratio))); pos = d.positions; nrm = d.normals; uv = d.uvs; idx = d.indices; }
    return new Part(pos, idx, nrm, uv, part.name, part.material);
  });
  let out;
  if (f === 'obj') out = enc.encode(writeObjText(newParts, false).obj);
  else if (f === 'stl') out = writeStlBytes(newParts);
  else out = writeGlbFromParts(newParts);
  const after = analyzeParts(newParts);
  return { bytes: out, stats: { applied: true, method: 'vertex-clustering-decimation', ratio: Math.round(ratio * 1e4) / 1e4, before_tris: before.triangles, after_tris: after.triangles, reduction_pct: before.triangles ? Math.round(10000 * (1 - after.triangles / before.triangles)) / 100 : 0, bytes_before: data.length, bytes_after: out.length, size_change_pct: data.length ? Math.round(10000 * (out.length - data.length) / data.length) / 100 : 0 } };
}

export function repairBytes(data, fmt, opts = {}) {
  const f = detectFormat(fmt);
  if (f === 'glb') return glbRepair(data, opts);
  const { floorToZero = true, centerXy = false, recomputeNormals = false, weld = true, fixWinding = true, removeDegenerate: rmDeg = true } = opts;
  const { parts } = loadPartsBytes(data, f);
  const before = analyzeParts(parts);
  const ops = [];
  if (fixWinding && before.watertight && before.signed_volume < 0 && before.winding_ok === false) {
    for (const part of parts) { const ni = []; for (let k = 0; k + 2 < part.indices.length; k += 3) ni.push(part.indices[k], part.indices[k + 2], part.indices[k + 1]); part.indices = ni; }
    ops.push('flipped winding (signed volume was negative)');
  }
  const newParts = parts.map((part) => {
    let pos = part.positions, nrm = part.normals, uv = part.uvs, idx = part.indices;
    if (rmDeg) { const ni = removeDegenerate(idx, pos); if (ni.length !== idx.length) ops.push(`removed ${(idx.length - ni.length) / 3} degenerate triangles`); idx = ni; }
    if (weld) { const w = weldArrays(pos, nrm, uv, idx); if (w.positions.length !== pos.length) ops.push(`welded duplicate vertices: ${part.positions.length} → ${w.positions.length}`); pos = w.positions; nrm = w.normals; uv = w.uvs; idx = w.indices; }
    const zeroBad = !nrm || nrm.some((n) => Math.abs(n[0]) + Math.abs(n[1]) + Math.abs(n[2]) < 1e-6);
    if (recomputeNormals || zeroBad) { nrm = computeVertexNormals(pos, idx); ops.push('recomputed smooth vertex normals' + (recomputeNormals ? '' : ' (missing/zero normals fixed)')); }
    return new Part(pos, idx, nrm, uv, part.name, part.material);
  });
  let allpos = []; for (const p of newParts) allpos = allpos.concat(p.positions);
  if (allpos.length) {
    let zmin = Math.min(...allpos.map((p) => p[2]));
    if (floorToZero && Math.abs(zmin) > 1e-4) { const dz = -zmin; for (const p of newParts) p.positions = p.positions.map((q) => [q[0], q[1], q[2] + dz]); ops.push(`moved floor to z=0 (shift ${dz.toFixed(4)} m)`); allpos = []; for (const p of newParts) allpos = allpos.concat(p.positions); }
    if (centerXy) {
      const xs = allpos.map((p) => p[0]), ys = allpos.map((p) => p[1]);
      const cx = (Math.min(...xs) + Math.max(...xs)) / 2, cy = (Math.min(...ys) + Math.max(...ys)) / 2;
      for (const p of newParts) p.positions = p.positions.map((q) => [q[0] - cx, q[1] - cy, q[2]]);
      ops.push('centered XY');
    }
  }
  let out;
  if (f === 'obj') out = enc.encode(writeObjText(newParts, false).obj);
  else if (f === 'stl') out = writeStlBytes(newParts);
  else out = writeGlbFromParts(newParts);
  const after = analyzeParts(newParts);
  const pick = (a) => ({ triangles: a.triangles, vertices: a.vertices, z_min: a.z_min, floor_at_zero: a.floor_at_zero, degenerate_triangles: a.degenerate_triangles, boundary_edges: a.boundary_edges, non_manifold_edges: a.non_manifold_edges, watertight: a.watertight, winding_ok: a.winding_ok, normals_missing: a.normals_missing, zero_normals: a.zero_normals, dimensions_m: a.dimensions_m, bbox_min: a.bbox_min, bbox_max: a.bbox_max, signed_volume: a.signed_volume });
  return { bytes: out, report: { changed: ops.length > 0, operations: dedupeOps(ops), before: pick(before), after: pick(after), bytes_before: data.length, bytes_after: out.length } };
}

export { enc as textEncoder, dec as textDecoder };
