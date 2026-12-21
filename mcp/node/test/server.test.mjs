import test from 'node:test';
import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import net from 'node:net';
import { fileURLToPath } from 'node:url';
import { Part } from '../../../sdk/js/geometry.mjs';
import * as geo from '../../../sdk/js/geometry.mjs';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const REPO = path.resolve(HERE, '..', '..', '..');
const SERVER = path.join(REPO, 'mcp', 'node', 'server.mjs');
const ASSETS = path.join(REPO, 'api', 'v1', 'assets.json');
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'df_node_mcp_'));
const env = { ...process.env, DF_ASSETS_URL: ASSETS };

function makeGlb() {
  const pos = [], idx = [], uvs = [];
  const R = 1, seg = 12, rings = 8;
  for (let r = 0; r <= rings; r++) { const th = Math.PI * r / rings; for (let s = 0; s <= seg; s++) { const ph = 2 * Math.PI * s / seg; pos.push([R * Math.sin(th) * Math.cos(ph), R * Math.sin(th) * Math.sin(ph), R * Math.cos(th) + 2]); uvs.push([s / seg, 1 - r / rings]); } }
  for (let r = 0; r < rings; r++) for (let s = 0; s < seg; s++) { const a = r * (seg + 1) + s, b = a + 1, c = a + seg + 1, d = c + 1; idx.push(a, b, c, b, d, c); }
  idx.push(0, 0, 1);
  const p = path.join(tmp, 'sphere.glb');
  fs.writeFileSync(p, geo.writeGlbFromParts([new Part(pos, idx, null, uvs, 'sphere', 'matA')]));
  return p;
}
const glbPath = makeGlb();
const ASSET_COUNT = JSON.parse(fs.readFileSync(ASSETS, 'utf8')).assets.length;
const ALL_TOOLS = ['search_3d_assets', 'get_3d_asset', 'get_ready_to_use_asset', 'batch_get_3d_assets', 'convert_3d_model', 'optimize_3d_model', 'repair_3d_model', 'check_3d_license', 'generate_3d_scene', 'execute_3d_commands'];

function freePort() { return new Promise((resolve) => { const s = net.createServer(); s.listen(0, '127.0.0.1', () => { const p = s.address().port; s.close(() => resolve(p)); }); }); }

test('stdio transport: initialize, tools/list (10), all 10 tools/call', async () => {
  const p = spawn(process.execPath, [SERVER], { env, stdio: ['pipe', 'pipe', 'pipe'] });
  const lines = [];
  let buf = '';
  p.stdout.on('data', (d) => { buf += d.toString(); let i; while ((i = buf.indexOf('\n')) >= 0) { const l = buf.slice(0, i).trim(); buf = buf.slice(i + 1); if (l) lines.push(JSON.parse(l)); } });
  const send = (o) => p.stdin.write(JSON.stringify(o) + '\n');
  const waitFor = async (id) => { const t0 = Date.now(); while (Date.now() - t0 < 20000) { const f = lines.find((l) => l.id === id); if (f) return f; await new Promise((r) => setTimeout(r, 20)); } throw new Error('timeout waiting id ' + id); };
  try {
    send({ jsonrpc: '2.0', id: 1, method: 'initialize', params: { protocolVersion: '2025-06-18', capabilities: {}, clientInfo: { name: 't', version: '1' } } });
    send({ jsonrpc: '2.0', method: 'notifications/initialized' });
    const r1 = await waitFor(1);
    assert.equal(r1.result.serverInfo.name, '3dfreeland-assets');
    send({ jsonrpc: '2.0', id: 2, method: 'tools/list' });
    const r2 = await waitFor(2);
    const names = r2.result.tools.map((t) => t.name);
    assert.deepEqual(names, ALL_TOOLS);
    let id = 10;
    const call = async (name, args) => { const my = id++; send({ jsonrpc: '2.0', id: my, method: 'tools/call', params: { name, arguments: args } }); const r = await waitFor(my); return r.result; };
    let r = await call('search_3d_assets', { query: '모바일 게임 주방 가전 5만 트라이 이하 CC BY', limit: 3 });
    assert.ok(r.structuredContent.count > 0);
    r = await call('search_3d_assets', { query: '냉장괴' });
    assert.deepEqual(r.structuredContent.did_you_mean, { '냉장괴': '냉장고' });
    r = await call('get_3d_asset', { id: 'wine-cellar-cabinet-oak' });
    assert.ok(r.structuredContent.download.files.length >= 7);
    r = await call('get_ready_to_use_asset', { query: '웹 three.js에 넣을 소파', usecase: 'web' });
    assert.equal(r.structuredContent.chosen_format, 'GLB'); assert.ok(r.structuredContent.usage_snippets.threejs);
    r = await call('batch_get_3d_assets', { ids: ['wine-cellar-cabinet-oak', 'modern-fabric-3seat-sofa'], formats: ['GLB'] });
    assert.equal(r.structuredContent.download_manifest.file_count, 2);
    r = await call('convert_3d_model', { input_path: glbPath, output_format: 'obj', output_path: path.join(tmp, 's.obj') });
    assert.equal(r.structuredContent.ok, true); assert.equal(r.structuredContent.executed, true);
    assert.ok(fs.existsSync(path.join(tmp, 's.obj'))); assert.equal(r.structuredContent.triangles_out, 193);
    r = await call('optimize_3d_model', { input_path: glbPath, ratio: 0.5, output_path: path.join(tmp, 's_opt.glb') });
    assert.equal(r.structuredContent.stats.applied, true); assert.ok(r.structuredContent.stats.after_tris < 193);
    r = await call('repair_3d_model', { input_path: glbPath, output_path: path.join(tmp, 's_fixed.glb') });
    assert.equal(r.structuredContent.diagnosis_and_repair.after.floor_at_zero, true);
    r = await call('check_3d_license', { asset_id: 'wine-cellar-cabinet-oak', modified: true });
    assert.ok(r.structuredContent.attribution.plain_en.includes('Changes were made'));
    r = await call('generate_3d_scene', { prompt: '중세 마을, 우물', seed: 11, max_assets: 6, output_path: path.join(tmp, 'scene.glb') });
    assert.equal(r.structuredContent.ok, true); assert.equal(r.structuredContent.preset.id, 'medieval-village'); assert.ok(fs.existsSync(path.join(tmp, 'scene.glb')));
    r = await call('execute_3d_commands', { commands: [{ op: 'create', shape: 'box', size: [2, 1, 2], color: '#ff8800', position: [0, 0, 0], name: 'crate' }, { op: 'modify', target: 'crate', material: { color: '#00ccff' } }, { op: 'export', format: 'glb' }], output_dir: tmp });
    assert.equal(r.structuredContent.ok, true); assert.equal(r.structuredContent.executed, 3); assert.ok(r.structuredContent.last_export.bytes > 0); assert.ok(fs.existsSync(r.structuredContent.last_export.filename));
  } finally { p.kill(); }
});

test('HTTP transport: /mcp streamable, REST, legacy SSE', async () => {
  const port = await freePort();
  const p = spawn(process.execPath, [SERVER, '--http', '--port', String(port)], { env, stdio: ['ignore', 'pipe', 'pipe'] });
  const base = `http://127.0.0.1:${port}`;
  try {
    let health = null;
    for (let i = 0; i < 80; i++) { try { const r = await fetch(base + '/health'); health = await r.json(); break; } catch { await new Promise((r) => setTimeout(r, 100)); } }
    assert.ok(health, 'server should start'); assert.equal(health.status, 'ok'); assert.equal(health.assets, ASSET_COUNT);
    const post = async (pth, payload) => { const r = await fetch(base + pth, { method: 'POST', headers: { 'Content-Type': 'application/json', Accept: 'application/json, text/event-stream' }, body: JSON.stringify(payload) }); return { status: r.status, headers: r.headers, body: r.status === 202 ? null : await r.json() }; };
    let r = await post('/mcp', { jsonrpc: '2.0', id: 1, method: 'initialize', params: { protocolVersion: '2025-06-18', capabilities: {}, clientInfo: { name: 't', version: '1' } } });
    assert.equal(r.status, 200); assert.equal(r.headers.get('access-control-allow-origin'), '*'); assert.equal(r.body.result.protocolVersion, '2025-06-18');
    r = await post('/mcp', { jsonrpc: '2.0', id: 2, method: 'tools/call', params: { name: 'get_ready_to_use_asset', arguments: { query: '의자', usecase: 'web' } } });
    assert.equal(r.body.result.structuredContent.ready, true);
    r = await post('/mcp', { jsonrpc: '2.0', method: 'notifications/initialized' });
    assert.equal(r.status, 202);
    let res = await fetch(base + '/api/v1/search?q=' + encodeURIComponent('등대') + '&limit=2'); let d = await res.json(); assert.ok(d.count > 0);
    res = await fetch(base + '/api/v1/assets/wine-cellar-cabinet-oak'); d = await res.json(); assert.equal(d.id, 'wine-cellar-cabinet-oak');
    res = await fetch(base + '/api/v1/ready?q=' + encodeURIComponent('소파') + '&usecase=web'); d = await res.json(); assert.equal(d.ready, true);
    res = await fetch(base + '/api/v1/tools'); d = await res.json(); assert.equal(d.tools.length, 10);
    // legacy SSE
    const ac = new AbortController();
    const sseRes = await fetch(base + '/sse', { headers: { Accept: 'text/event-stream' }, signal: ac.signal });
    const reader = sseRes.body.getReader(); const dec = new TextDecoder();
    let text = '';
    const readUntil = async (needle) => { const t0 = Date.now(); while (!text.includes(needle) && Date.now() - t0 < 8000) { const { value, done } = await reader.read(); if (done) break; text += dec.decode(value, { stream: true }); } return text; };
    await readUntil('event: endpoint');
    const m = /data: (\/messages\?sessionId=[a-f0-9]+)/.exec(text); assert.ok(m, 'endpoint event: ' + text.slice(0, 200));
    const pr = await post(m[1], { jsonrpc: '2.0', id: 9, method: 'ping' });
    assert.equal(pr.status, 202);
    await readUntil('"id":9'); assert.ok(text.includes('"id":9'));
    ac.abort();
  } finally { p.kill(); }
});
