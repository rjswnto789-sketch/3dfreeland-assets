import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const REPO = path.resolve(HERE, '..', '..', '..');
const ASSETS = path.join(REPO, 'api', 'v1', 'assets.json');
const rawAssets = fs.readFileSync(ASSETS, 'utf8');

const origFetch = globalThis.fetch;
globalThis.fetch = async (input, init) => {
  const url = typeof input === 'string' ? input : input.url;
  if (url === 'http://assets.local/assets.json') return new Response(rawAssets, { status: 200, headers: { 'Content-Type': 'application/json' } });
  return origFetch(input, init);
};

const worker = (await import('../worker.js')).default;
const env = { DF_ASSETS_URL: 'http://assets.local/assets.json' };
const call = (pth, init) => worker.fetch(new Request('https://3dfreeland.example' + pth, init), env, {});

test('worker GET /health + /api/v1/tools + search + ready + license', async () => {
  let r = await call('/health'); let d = await r.json();
  assert.equal(r.status, 200); assert.equal(d.status, 'ok'); assert.equal(d.assets, 274); assert.equal(d.runtime, 'cloudflare-worker');
  assert.equal(r.headers.get('access-control-allow-origin'), '*');
  r = await call('/api/v1/tools'); d = await r.json(); assert.equal(d.tools.length, 8);
  r = await call('/api/v1/search?q=' + encodeURIComponent('모바일 게임 주방 가전 5만 트라이 이하 CC BY') + '&limit=2'); d = await r.json(); assert.ok(d.count > 0);
  r = await call('/api/v1/ready?q=' + encodeURIComponent('웹 three.js에 넣을 소파') + '&usecase=web'); d = await r.json(); assert.equal(d.ready, true); assert.equal(d.chosen_format, 'GLB');
  r = await call('/api/v1/assets/wine-cellar-cabinet-oak'); d = await r.json(); assert.ok(d.download.files.length >= 7);
  r = await call('/api/v1/license/wine-cellar-cabinet-oak'); d = await r.json(); assert.equal(d.license.commercial, true);
  r = await call('/api/v1/search?q=' + encodeURIComponent('냉장괴')); d = await r.json(); assert.deepEqual(d.did_you_mean, { '냉장괴': '냉장고' });
});

test('worker POST /mcp streamable HTTP: initialize, tools/list, all info tools + geometry command hint', async () => {
  const post = async (payload) => { const r = await call('/mcp', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) }); return { status: r.status, body: r.status === 202 ? null : await r.json() }; };
  let r = await post({ jsonrpc: '2.0', id: 1, method: 'initialize', params: { protocolVersion: '2025-06-18', capabilities: {}, clientInfo: { name: 't', version: '1' } } });
  assert.equal(r.status, 200); assert.equal(r.body.result.serverInfo.name, '3dfreeland-assets'); assert.equal(r.body.result.protocolVersion, '2025-06-18');
  r = await post({ jsonrpc: '2.0', id: 2, method: 'tools/list' });
  assert.deepEqual(r.body.result.tools.map((t) => t.name), ['search_3d_assets', 'get_3d_asset', 'get_ready_to_use_asset', 'batch_get_3d_assets', 'convert_3d_model', 'optimize_3d_model', 'repair_3d_model', 'check_3d_license']);
  r = await post({ jsonrpc: '2.0', method: 'notifications/initialized' }); assert.equal(r.status, 202);
  const callTool = async (id, name, args) => { const x = await post({ jsonrpc: '2.0', id, method: 'tools/call', params: { name, arguments: args } }); assert.equal(x.body.result.isError, false, JSON.stringify(x.body.result.structuredContent).slice(0, 200)); return x.body.result.structuredContent; };
  let out = await callTool(10, 'search_3d_assets', { query: '등대', limit: 2 }); assert.ok(out.count > 0);
  out = await callTool(11, 'get_3d_asset', { id: 'wine-cellar-cabinet-oak' }); assert.equal(out.id, 'wine-cellar-cabinet-oak');
  out = await callTool(12, 'get_ready_to_use_asset', { query: '의자', usecase: 'web' }); assert.equal(out.ready, true);
  out = await callTool(13, 'batch_get_3d_assets', { ids: ['wine-cellar-cabinet-oak'], formats: ['GLB', 'STL'] }); assert.equal(out.download_manifest.file_count, 2);
  out = await callTool(14, 'check_3d_license', { asset_id: 'wine-cellar-cabinet-oak', modified: true }); assert.ok(out.attribution.plain_en.includes('Changes were made'));
  out = await callTool(15, 'convert_3d_model', { asset_id: 'wine-cellar-cabinet-oak', output_format: 'stl', mode: 'command_only' });
  assert.equal(out.executed, false); assert.ok(out.local_command.includes('convert'));
  out = await callTool(16, 'optimize_3d_model', { asset_id: 'wine-cellar-cabinet-oak', preset: 'web', mode: 'command_only' }); assert.equal(out.executed, false);
  out = await callTool(17, 'repair_3d_model', { asset_id: 'wine-cellar-cabinet-oak', mode: 'command_only' }); assert.equal(out.executed, false);
  out = await callTool(18, 'convert_3d_model', { output_format: 'obj' }); assert.ok(out.params);
});
