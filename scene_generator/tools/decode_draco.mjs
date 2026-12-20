// Decode KHR_draco_mesh_compression primitives of a GLB into plain glTF accessors.
// Usage: node decode_draco.mjs input.glb output.glb
import fs from 'node:fs';
import draco3d from 'draco3d';

const [,, inPath, outPath] = process.argv;
if (!inPath || !outPath) { console.error('usage: node decode_draco.mjs in.glb out.glb'); process.exit(2); }

const buf = fs.readFileSync(inPath);
if (buf.toString('ascii', 0, 4) !== 'glTF') { console.error('not GLB'); process.exit(1); }
const jsonLen = buf.readUInt32LE(12);
const jsonType = buf.readUInt32LE(16);
if (jsonType !== 0x4E4F534A) { console.error('bad json chunk'); process.exit(1); }
const gltf = JSON.parse(buf.toString('utf8', 20, 20 + jsonLen));
let off = 20 + jsonLen;
let bin = Buffer.alloc(0);
if (off + 8 <= buf.length) {
  const blen = buf.readUInt32LE(off);
  const btype = buf.readUInt32LE(off + 4);
  if (btype === 0x004E4942) bin = Buffer.from(buf.subarray(off + 8, off + 8 + blen));
}
const chunks = [bin];
let binLen = bin.length;
function pad4(n) { return (4 - (n % 4)) % 4; }
function appendBytes(bytes) {
  const p = pad4(binLen);
  if (p) { chunks.push(Buffer.alloc(p)); binLen += p; }
  const byteOffset = binLen;
  chunks.push(bytes); binLen += bytes.length;
  return byteOffset;
}

const decoderModule = await draco3d.createDecoderModule({});
const decoder = new decoderModule.Decoder();

let decoded = 0;
for (const mesh of gltf.meshes || []) {
  for (const prim of mesh.primitives || []) {
    const ext = prim.extensions && prim.extensions.KHR_draco_mesh_compression;
    if (!ext) continue;
    const bv = gltf.bufferViews[ext.bufferView];
    const data = bin.subarray(bv.byteOffset || 0, (bv.byteOffset || 0) + bv.byteLength);
    const db = new decoderModule.DecoderBuffer();
    db.Init(new Int8Array(data.buffer, data.byteOffset, data.byteLength), data.length);
    const geomType = decoder.GetEncodedGeometryType(db);
    if (geomType !== decoderModule.TRIANGULAR_MESH) { throw new Error('not triangular mesh'); }
    const dmesh = new decoderModule.Mesh();
    const status = decoder.DecodeBufferToMesh(db, dmesh);
    if (!status.ok()) { throw new Error('draco decode failed: ' + status.error_msg()); }
    const numPoints = dmesh.num_points();
    const numFaces = dmesh.num_faces();

    // indices
    const idx = new Uint32Array(numFaces * 3);
    const face = new decoderModule.DracoInt32Array();
    for (let i = 0; i < numFaces; i++) {
      decoder.GetFaceFromMesh(dmesh, i, face);
      idx[i * 3] = face.GetValue(0);
      idx[i * 3 + 1] = face.GetValue(1);
      idx[i * 3 + 2] = face.GetValue(2);
    }
    decoderModule.destroy(face);

    function addAccessor(arr, compType, type, count, minmax, target) {
      const bytes = Buffer.from(arr.buffer, arr.byteOffset, arr.byteLength);
      const byteOffset = appendBytes(bytes);
      gltf.bufferViews.push({ buffer: 0, byteOffset, byteLength: bytes.length, target });
      const acc = { bufferView: gltf.bufferViews.length - 1, componentType: compType, count, type };
      if (minmax) { acc.min = minmax[0]; acc.max = minmax[1]; }
      gltf.accessors.push(acc);
      return gltf.accessors.length - 1;
    }

    const newAttrs = {};
    const numComp = { POSITION: 3, NORMAL: 3, TEXCOORD_0: 2, TEXCOORD_1: 2, COLOR_0: 4, TANGENT: 4 };
    for (const [name, attrId] of Object.entries(ext.attributes || {})) {
      const nc = numComp[name];
      if (!nc) continue;
      const attr = decoder.GetAttributeByUniqueId(dmesh, attrId);
      const byteSize = numPoints * nc * 4;
      const ptr = decoderModule._malloc(byteSize);
      decoder.GetAttributeDataArrayForAllPoints(dmesh, attr, decoderModule.DT_FLOAT32, byteSize, ptr);
      const out = new Float32Array(decoderModule.HEAPF32.buffer, ptr, numPoints * nc).slice();
      decoderModule._free(ptr);
      let minmax = null;
      if (name === 'POSITION') {
        const mn = [1e30, 1e30, 1e30], mx = [-1e30, -1e30, -1e30];
        for (let i = 0; i < numPoints; i++) for (let k = 0; k < 3; k++) {
          const v = out[i * 3 + k]; if (v < mn[k]) mn[k] = v; if (v > mx[k]) mx[k] = v;
        }
        minmax = [mn, mx];
      }
      newAttrs[name] = addAccessor(out, 5126, nc === 3 ? 'VEC3' : nc === 2 ? 'VEC2' : 'VEC4', numPoints, minmax, 34962);
    }
    // use Uint16 indices when possible
    let idxArr;
    const small = numPoints < 65536;
    if (small) idxArr = new Uint16Array(idx); else idxArr = new Uint32Array(idx);
    prim.attributes = newAttrs;
    prim.indices = addAccessor(idxArr, small ? 5123 : 5125, 'SCALAR', numFaces * 3, null, 34963);
    delete prim.extensions.KHR_draco_mesh_compression;
    if (prim.extensions && Object.keys(prim.extensions).length === 0) delete prim.extensions;

    decoderModule.destroy(db);
    decoderModule.destroy(dmesh);
    decoded++;
  }
}

gltf.extensionsUsed = (gltf.extensionsUsed || []).filter(x => x !== 'KHR_draco_mesh_compression');
gltf.extensionsRequired = (gltf.extensionsRequired || []).filter(x => x !== 'KHR_draco_mesh_compression');
if (gltf.extensionsRequired && gltf.extensionsRequired.length === 0) delete gltf.extensionsRequired;
if (gltf.extensionsUsed && gltf.extensionsUsed.length === 0) delete gltf.extensionsUsed;

// rebuild BIN
const p = pad4(binLen);
if (p) { chunks.push(Buffer.alloc(p)); binLen += p; }
const newBin = Buffer.concat(chunks, binLen);
if (gltf.buffers && gltf.buffers[0]) gltf.buffers[0].byteLength = newBin.length;
else gltf.buffers = [{ byteLength: newBin.length }];
gltf.buffers[0].uri = undefined; delete gltf.buffers[0].uri;

let jsonBuf = Buffer.from(JSON.stringify(gltf), 'utf8');
const jp = pad4(jsonBuf.length);
if (jp) jsonBuf = Buffer.concat([jsonBuf, Buffer.alloc(jp, 0x20)]);
const total = 12 + 8 + jsonBuf.length + 8 + newBin.length;
const head = Buffer.alloc(12);
head.write('glTF', 0, 'ascii');
head.writeUInt32LE(2, 4);
head.writeUInt32LE(total, 8);
const jh = Buffer.alloc(8); jh.writeUInt32LE(jsonBuf.length, 0); jh.writeUInt32LE(0x4E4F534A, 4);
const bh = Buffer.alloc(8); bh.writeUInt32LE(newBin.length, 0); bh.writeUInt32LE(0x004E4942, 4);
fs.writeFileSync(outPath, Buffer.concat([head, jh, jsonBuf, bh, newBin]));
console.log('decoded primitives:', decoded, '->', outPath, total, 'bytes');
