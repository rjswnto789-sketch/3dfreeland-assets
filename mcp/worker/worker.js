// 3DFreeland MCP server — Cloudflare Workers (free plan) / edge runtime.
// Streamable HTTP MCP at POST /mcp, REST at GET /api/v1/*, health at GET /health.
// Tools (10): search / get / ready / batch / license / convert / optimize / repair / generate_3d_scene / execute_3d_commands (Open 3D Command Engine).
// In remote mode convert/optimize/repair accept asset_id or url and return the result as base64,
// or return a local command when no input is given.
import { DFCore, buildToolSchemas, PROMPTS, SERVER_NAME, SERVER_TITLE, SERVER_VERSION, PROTOCOL_VERSION, SUPPORTED_PROTOCOLS, DEFAULT_ASSETS_URL, RAW_BASE } from '../../sdk/js/core.mjs';

const WORKER_IO = { hasFs: false };
const corsHeaders = {
  'Access-Control-Allow-Origin': '*',
  'Access-Control-Allow-Methods': 'GET, POST, OPTIONS',
  'Access-Control-Allow-Headers': 'Content-Type, Accept, Authorization, Mcp-Session-Id, MCP-Protocol-Version, Last-Event-ID',
  'Access-Control-Expose-Headers': 'Mcp-Session-Id, MCP-Protocol-Version',
  'Access-Control-Max-Age': '86400',
};
const json = (obj, status = 200, extra = {}) => new Response(JSON.stringify(obj), { status, headers: { 'Content-Type': 'application/json; charset=utf-8', ...corsHeaders, ...extra } });

let cachedCore = null;
function getCore(env) {
  const dataUrl = (env && env.DF_ASSETS_URL) || DEFAULT_ASSETS_URL;
  if (!cachedCore || cachedCore.dataUrl !== dataUrl) cachedCore = new DFCore({ dataUrl, io: WORKER_IO });
  return cachedCore;
}

async function rpc(core, req) {
  if (!req || typeof req !== 'object' || Array.isArray(req)) return { jsonrpc: '2.0', id: null, error: { code: -32600, message: 'Invalid Request' } };
  const id = req.id; const method = req.method || ''; const params = req.params && typeof req.params === 'object' ? req.params : {};
  if (method === 'initialize') {
    const pv = SUPPORTED_PROTOCOLS.includes(params.protocolVersion) ? params.protocolVersion : PROTOCOL_VERSION;
    return { jsonrpc: '2.0', id, result: {
      protocolVersion: pv,
      capabilities: { tools: { listChanged: false }, resources: { subscribe: false, listChanged: false }, prompts: { listChanged: false }, logging: {} },
      serverInfo: { name: SERVER_NAME, title: SERVER_TITLE, version: SERVER_VERSION },
      instructions: '3DFreeland — 무료 3D 에셋 284종(CC BY 4.0). 검색은 search_3d_assets, 한 방에 받기는 get_ready_to_use_asset, 여러 개는 batch_get_3d_assets, 변환/최적화/복구는 convert_3d_model / optimize_3d_model / repair_3d_model, 출처 표기는 check_3d_license, 자연어 장면은 generate_3d_scene, 외부 AI가 3D 엔진을 명령으로 직접 조작하려면 execute_3d_commands를 쓰세요. 모든 다운로드 URL은 로그인이 필요 없습니다.',
    } };
  }
  if (method === 'ping') return { jsonrpc: '2.0', id, result: {} };
  if (method.startsWith('notifications/')) return null;
  let idx;
  try { idx = await core.idx(); } catch (e) { return id === undefined ? null : { jsonrpc: '2.0', id, error: { code: -32603, message: 'failed to load assets data: ' + e.message } }; }
  if (method === 'tools/list') return { jsonrpc: '2.0', id, result: { tools: buildToolSchemas(idx.data) } };
  if (method === 'tools/call') {
    let out;
    try { out = await core.callTool(params.name, params.arguments || {}); } catch (e) { out = { error: 'tool execution failed: ' + e.message }; }
    return { jsonrpc: '2.0', id, result: { content: [{ type: 'text', text: JSON.stringify(out) }], structuredContent: out, isError: !!(out && out.error) } };
  }
  if (method === 'resources/list') return { jsonrpc: '2.0', id, result: { resources: [{ uri: '3dfreeland://api/v1/assets.json', name: '3DFreeland assets.json', mimeType: 'application/json' }, { uri: '3dfreeland://mcp-manifest.json', name: '3DFreeland MCP manifest', mimeType: 'application/json' }] } };
  if (method === 'resources/read') {
    const uri = params.uri || '';
    if (uri.endsWith('assets.json')) return { jsonrpc: '2.0', id, result: { contents: [{ uri, mimeType: 'application/json', text: JSON.stringify(idx.data) }] } };
    return { jsonrpc: '2.0', id, error: { code: -32602, message: 'unknown resource: ' + uri } };
  }
  if (method === 'prompts/list') return { jsonrpc: '2.0', id, result: { prompts: PROMPTS } };
  if (method === 'prompts/get') {
    const p = PROMPTS.find((x) => x.name === params.name);
    if (!p) return { jsonrpc: '2.0', id, error: { code: -32602, message: 'unknown prompt: ' + params.name } };
    let txt = p.template; for (const [k, v] of Object.entries(params.arguments || {})) txt = txt.replaceAll('{' + k + '}', String(v));
    return { jsonrpc: '2.0', id, result: { description: p.description, messages: [{ role: 'user', content: { type: 'text', text: txt } }] } };
  }
  if (id === undefined) return null;
  return { jsonrpc: '2.0', id, error: { code: -32601, message: 'method not found: ' + method } };
}

async function handlePayload(core, payload) {
  if (Array.isArray(payload)) { const out = await Promise.all(payload.map((r) => rpc(core, r))); const f = out.filter((x) => x !== null); return f.length ? f : null; }
  return rpc(core, payload);
}

export async function handleRequest(request, env) {
  const u = new URL(request.url);
  const p = u.pathname;
  const q = Object.fromEntries(u.searchParams.entries());
  if (request.method === 'OPTIONS') return new Response(null, { status: 204, headers: corsHeaders });
  const core = getCore(env || {});
  try {
    if (request.method === 'GET') {
      if (p === '/' || p === '/health') {
        let n = null, err = null; try { const idx = await core.idx(); n = idx.data.assets.length; } catch (e) { err = e.message; }
        return json({ status: 'ok', name: SERVER_NAME, title: SERVER_TITLE, version: SERVER_VERSION, runtime: 'cloudflare-worker', mcp_protocol: PROTOCOL_VERSION, transports: ['streamable-http (/mcp)'], assets: n, data_url: core.dataUrl, error: err, time: new Date().toISOString() });
      }
      if (p === '/openapi.json') {
        const r = await fetch(RAW_BASE + '/openapi/openapi.json', { headers: { 'User-Agent': '3dfreeland-mcp/' + SERVER_VERSION } });
        if (!r.ok) return json({ error: 'openapi.json unavailable' }, 502);
        return new Response(await r.text(), { status: 200, headers: { 'Content-Type': 'application/json; charset=utf-8', ...corsHeaders } });
      }
      if (p === '/api/v1/tools') { const idx = await core.idx(); return json({ tools: buildToolSchemas(idx.data) }); }
      if (p === '/api/v1/search') { const args = { query: q.q || q.query || '' }; for (const k of ['category', 'license', 'format', 'module_spec', 'usecase', 'sort']) if (q[k]) args[k] = q[k]; for (const k of ['max_triangles', 'limit']) if (q[k]) args[k] = +q[k]; return json(await core.callTool('search_3d_assets', args)); }
      if (p === '/api/v1/ready') { const args = { query: q.q || q.query || '' }; for (const k of ['usecase', 'format', 'license', 'module_spec', 'asset_id']) if (q[k]) args[k] = q[k]; if (q.max_triangles) args.max_triangles = +q.max_triangles; return json(await core.callTool('get_ready_to_use_asset', args)); }
      if (p.startsWith('/api/v1/assets/')) { const id = decodeURIComponent(p.slice('/api/v1/assets/'.length)).replace(/^\/+|\/+$/g, ''); return json(await core.callTool('get_3d_asset', { id, include_similar: q.similar === '1' || q.similar === 'true' })); }
      if (p === '/api/v1/license' || p.startsWith('/api/v1/license/')) { const id = p.startsWith('/api/v1/license/') ? decodeURIComponent(p.slice('/api/v1/license/'.length)) : null; return json(await core.callTool('check_3d_license', id ? { asset_id: id } : { license: q.license || 'CC BY 4.0', title: q.title, modified: q.modified === '1' || q.modified === 'true' })); }
      if (p === '/mcp') return json({ error: 'Method Not Allowed — Streamable HTTP MCP uses POST /mcp' }, 405, { Allow: 'POST, OPTIONS' });
      return json({ error: 'not found', paths: ['/health', '/mcp (POST)', '/openapi.json', '/api/v1/tools', '/api/v1/search?q=', '/api/v1/ready?q=', '/api/v1/assets/{id}', '/api/v1/license/{id}', 'POST /api/v1/commands', 'POST /api/v1/scene'] }, 404);
    }
    if (request.method === 'POST') {
      if (p === '/mcp') {
        let payload; try { payload = await request.json(); } catch (e) { return json({ jsonrpc: '2.0', id: null, error: { code: -32700, message: 'Parse error: ' + e.message } }, 400); }
        const resp = await handlePayload(core, payload);
        const headers = { 'MCP-Protocol-Version': PROTOCOL_VERSION };
        if (resp === null) return new Response(null, { status: 202, headers: { ...corsHeaders, ...headers } });
        return json(resp, 200, headers);
      }
      const map = { '/api/v1/batch': 'batch_get_3d_assets', '/api/v1/search': 'search_3d_assets', '/api/v1/convert': 'convert_3d_model', '/api/v1/optimize': 'optimize_3d_model', '/api/v1/repair': 'repair_3d_model', '/api/v1/license': 'check_3d_license', '/api/v1/scene': 'generate_3d_scene', '/api/v1/commands': 'execute_3d_commands' };
      if (map[p]) {
        let args = {}; try { args = await request.json(); } catch { return json({ error: 'invalid json body' }, 400); }
        return json(await core.callTool(map[p], args));
      }
      return json({ error: 'not found' }, 404);
    }
    return json({ error: 'method not allowed' }, 405);
  } catch (e) {
    return json({ error: e.message }, 500);
  }
}

export default { fetch(request, env, ctx) { return handleRequest(request, env); } };
