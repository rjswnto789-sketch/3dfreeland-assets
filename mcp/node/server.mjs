#!/usr/bin/env node
// 3DFreeland MCP server v2.2.0 — Node 18+ (zero dependencies).
// Transports: stdio (default) · Streamable HTTP POST /mcp · legacy SSE GET /sse + POST /messages · REST /api/v1/*
// Tools (10): search_3d_assets, get_3d_asset, get_ready_to_use_asset, batch_get_3d_assets,
//            convert_3d_model, optimize_3d_model, repair_3d_model, check_3d_license,
//            generate_3d_scene, execute_3d_commands (Open 3D Command Engine)
// Run:  npx -y github:rjswnto789-sketch/3dfreeland-assets            (stdio)
//       npx -y github:rjswnto789-sketch/3dfreeland-assets --http --port 8787
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import readline from 'node:readline';
import { fileURLToPath } from 'node:url';
import { DFCore, buildToolSchemas, PROMPTS, SERVER_NAME, SERVER_TITLE, SERVER_VERSION, PROTOCOL_VERSION, SUPPORTED_PROTOCOLS, DEFAULT_ASSETS_URL, RAW_BASE } from '../../sdk/js/core.mjs';
import { makeNodeIO } from '../../sdk/js/index.mjs';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const OPENAPI_PATH = process.env.DF_OPENAPI_PATH || path.join(HERE, '..', '..', 'openapi', 'openapi.json');
const DATA_URL = process.env.DF_ASSETS_URL || DEFAULT_ASSETS_URL;

function createCore(opts = {}) {
  return new DFCore({ dataUrl: opts.dataUrl || DATA_URL, io: makeNodeIO() });
}

function makeServer(core) {
  const rpc = async (req) => {
    if (!req || typeof req !== 'object' || Array.isArray(req)) return { jsonrpc: '2.0', id: null, error: { code: -32600, message: 'Invalid Request' } };
    const id = req.id;
    const method = req.method || '';
    const params = req.params && typeof req.params === 'object' ? req.params : {};
    if (method === 'initialize') {
      const pv = SUPPORTED_PROTOCOLS.includes(params.protocolVersion) ? params.protocolVersion : PROTOCOL_VERSION;
      return { jsonrpc: '2.0', id, result: {
        protocolVersion: pv,
        capabilities: { tools: { listChanged: false }, resources: { subscribe: false, listChanged: false }, prompts: { listChanged: false }, logging: {} },
        serverInfo: { name: SERVER_NAME, title: SERVER_TITLE, version: SERVER_VERSION },
        instructions: '3DFreeland — 무료 3D 에셋 284종(CC BY 4.0). 검색은 search_3d_assets, 한 방에 받기는 get_ready_to_use_asset, 여러 개는 batch_get_3d_assets, 변환/최적화/복구는 convert_3d_model / optimize_3d_model / repair_3d_model, 출처 표기는 check_3d_license, 자연어 장면은 generate_3d_scene, 외부 AI가 3D 엔진을 명령(search/create/place/modify/optimize/build_scene/save/export)으로 직접 조작하려면 execute_3d_commands를 쓰세요. 모든 다운로드 URL은 로그인이 필요 없습니다.',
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
      const isError = !!(out && typeof out === 'object' && out.error);
      return { jsonrpc: '2.0', id, result: { content: [{ type: 'text', text: JSON.stringify(out) }], structuredContent: out, isError } };
    }
    if (method === 'resources/list') return { jsonrpc: '2.0', id, result: { resources: [
      { uri: '3dfreeland://api/v1/assets.json', name: '3DFreeland assets.json', mimeType: 'application/json', description: '에셋 전체 메타데이터' },
      { uri: '3dfreeland://mcp-manifest.json', name: '3DFreeland MCP manifest', mimeType: 'application/json', description: '도구 정의·설치 안내' },
    ] } };
    if (method === 'resources/read') {
      const uri = params.uri || '';
      if (uri.endsWith('assets.json')) return { jsonrpc: '2.0', id, result: { contents: [{ uri, mimeType: 'application/json', text: JSON.stringify(idx.data) }] } };
      if (uri.endsWith('mcp-manifest.json')) {
        try { const raw = fs.readFileSync(path.join(HERE, '..', '..', 'api', 'v1', 'mcp-manifest.json'), 'utf8'); return { jsonrpc: '2.0', id, result: { contents: [{ uri, mimeType: 'application/json', text: raw }] } }; } catch { return { jsonrpc: '2.0', id, result: { contents: [{ uri, mimeType: 'application/json', text: '{}' }] } }; }
      }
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
  };
  const handlePayload = async (payload) => {
    if (Array.isArray(payload)) { const out = await Promise.all(payload.map(rpc)); const f = out.filter((x) => x !== null); return f.length ? f : null; }
    return rpc(payload);
  };
  return { rpc, handlePayload, core };
}

// ---------- stdio ----------
function serveStdio(core) {
  const srv = makeServer(core);
  const rl = readline.createInterface({ input: process.stdin, crlfDelay: Infinity });
  rl.on('line', async (line) => {
    line = line.trim(); if (!line) return;
    let req;
    try { req = JSON.parse(line); } catch { process.stdout.write(JSON.stringify({ jsonrpc: '2.0', id: null, error: { code: -32700, message: 'Parse error' } }) + '\n'); return; }
    const resp = await srv.handlePayload(req);
    if (resp !== null) { if (Array.isArray(resp)) resp.forEach((r) => process.stdout.write(JSON.stringify(r) + '\n')); else process.stdout.write(JSON.stringify(resp) + '\n'); }
  });
}

// ---------- HTTP ----------
function cors(res) {
  res.setHeader('Access-Control-Allow-Origin', '*');
  res.setHeader('Access-Control-Allow-Methods', 'GET, POST, OPTIONS');
  res.setHeader('Access-Control-Allow-Headers', 'Content-Type, Accept, Authorization, Mcp-Session-Id, MCP-Protocol-Version, Last-Event-ID');
  res.setHeader('Access-Control-Expose-Headers', 'Mcp-Session-Id, MCP-Protocol-Version');
  res.setHeader('Access-Control-Max-Age', '86400');
}
function sendJson(res, code, obj, extra = {}) {
  const body = Buffer.from(JSON.stringify(obj), 'utf8');
  cors(res); res.writeHead(code, { 'Content-Type': 'application/json; charset=utf-8', 'Content-Length': body.length, ...extra }); res.end(body);
}
function sendText(res, code, buf, ctype = 'text/plain; charset=utf-8') { cors(res); res.writeHead(code, { 'Content-Type': ctype, 'Content-Length': buf.length }); res.end(buf); }
const readBody = (req) => new Promise((resolve) => { const chunks = []; req.on('data', (c) => chunks.push(c)); req.on('end', () => resolve(Buffer.concat(chunks))); });

function runHttp(core, host = '127.0.0.1', port = 8787) {
  const srv = makeServer(core);
  const sse = new Map();
  const server = http.createServer(async (req, res) => {
    const u = new URL(req.url, 'http://localhost');
    const p = u.pathname; const q = Object.fromEntries(u.searchParams.entries());
    if (req.method === 'OPTIONS') { cors(res); res.writeHead(204); res.end(); return; }
    try {
      if (req.method === 'GET') {
        if (p === '/' || p === '/health') {
          let n = null, err = null; try { const idx = await core.idx(); n = idx.data.assets.length; } catch (e) { err = e.message; }
          return sendJson(res, 200, { status: 'ok', name: SERVER_NAME, title: SERVER_TITLE, version: SERVER_VERSION, runtime: 'node ' + process.version, mcp_protocol: PROTOCOL_VERSION, transports: ['stdio', 'streamable-http (/mcp)', 'sse (/sse)'], assets: n, data_url: core.dataUrl, error: err, time: new Date().toISOString() });
        }
        if (p === '/openapi.json') {
          try { return sendText(res, 200, fs.readFileSync(OPENAPI_PATH), 'application/json; charset=utf-8'); }
          catch {
            try { const r = await fetch(RAW_BASE + '/openapi/openapi.json', { headers: { 'User-Agent': '3dfreeland-mcp/' + SERVER_VERSION } }); if (r.ok) return sendText(res, 200, Buffer.from(await r.arrayBuffer()), 'application/json; charset=utf-8'); } catch {}
            return sendJson(res, 404, { error: 'openapi.json not found at ' + OPENAPI_PATH + ' (and raw fallback failed)' });
          }
        }
        if (p === '/api/v1/tools') { const idx = await core.idx(); return sendJson(res, 200, { tools: buildToolSchemas(idx.data) }); }
        if (p === '/api/v1/search') {
          const args = { query: q.q || q.query || '' }; for (const k of ['category', 'license', 'format', 'module_spec', 'usecase', 'sort']) if (q[k]) args[k] = q[k]; for (const k of ['max_triangles', 'limit']) if (q[k]) args[k] = +q[k];
          return sendJson(res, 200, await core.callTool('search_3d_assets', args));
        }
        if (p === '/api/v1/ready') {
          const args = { query: q.q || q.query || '' }; for (const k of ['usecase', 'format', 'license', 'module_spec', 'asset_id']) if (q[k]) args[k] = q[k]; if (q.max_triangles) args.max_triangles = +q.max_triangles;
          return sendJson(res, 200, await core.callTool('get_ready_to_use_asset', args));
        }
        if (p.startsWith('/api/v1/assets/')) { const id = decodeURIComponent(p.slice('/api/v1/assets/'.length)).replace(/^\/+|\/+$/g, ''); return sendJson(res, 200, await core.callTool('get_3d_asset', { id, include_similar: q.similar === '1' || q.similar === 'true' })); }
        if (p === '/api/v1/license' || p.startsWith('/api/v1/license/')) {
          const id = p.startsWith('/api/v1/license/') ? decodeURIComponent(p.slice('/api/v1/license/'.length)) : null;
          return sendJson(res, 200, await core.callTool('check_3d_license', id ? { asset_id: id } : { license: q.license || 'CC BY 4.0', title: q.title, modified: q.modified === '1' || q.modified === 'true' }));
        }
        if (p === '/sse') {
          const sid = crypto.randomBytes(16).toString('hex');
          cors(res); res.writeHead(200, { 'Content-Type': 'text/event-stream', 'Cache-Control': 'no-cache, no-transform', 'Connection': 'keep-alive', 'X-Accel-Buffering': 'no' });
          sse.set(sid, res);
          res.write(`event: endpoint\ndata: /messages?sessionId=${sid}\n\n`);
          const ping = setInterval(() => { try { res.write(': ping\n\n'); } catch {} }, 15000);
          req.on('close', () => { clearInterval(ping); sse.delete(sid); });
          return;
        }
        if (p === '/mcp') return sendJson(res, 405, { error: 'Method Not Allowed — Streamable HTTP MCP uses POST /mcp' }, { Allow: 'POST, OPTIONS' });
        return sendJson(res, 404, { error: 'not found', paths: ['/health', '/mcp (POST)', '/sse (GET)', '/messages (POST)', '/openapi.json', '/api/v1/tools', '/api/v1/search?q=', '/api/v1/ready?q=', '/api/v1/assets/{id}', '/api/v1/license/{id}', 'POST /api/v1/commands', 'POST /api/v1/scene'] });
      }
      if (req.method === 'POST') {
        const body = await readBody(req);
        if (p === '/mcp') {
          let payload; try { payload = JSON.parse(body.toString('utf8')); } catch (e) { return sendJson(res, 400, { jsonrpc: '2.0', id: null, error: { code: -32700, message: 'Parse error: ' + e.message } }); }
          const resp = await srv.handlePayload(payload);
          const headers = { 'MCP-Protocol-Version': PROTOCOL_VERSION };
          if (resp === null) { cors(res); res.writeHead(202, headers); res.end(); return; }
          return sendJson(res, 200, resp, headers);
        }
        if (p === '/messages') {
          const sid = q.sessionId; const stream = sse.get(sid);
          if (!stream) return sendJson(res, 404, { error: 'unknown sessionId' });
          let payload; try { payload = JSON.parse(body.toString('utf8')); } catch { return sendJson(res, 400, { error: 'invalid json' }); }
          const resp = await srv.handlePayload(payload);
          if (resp !== null) { const arr = Array.isArray(resp) ? resp : [resp]; for (const r of arr) stream.write(`event: message\ndata: ${JSON.stringify(r)}\n\n`); }
          cors(res); res.writeHead(202); res.end(); return;
        }
        const map = { '/api/v1/batch': 'batch_get_3d_assets', '/api/v1/search': 'search_3d_assets', '/api/v1/convert': 'convert_3d_model', '/api/v1/optimize': 'optimize_3d_model', '/api/v1/repair': 'repair_3d_model', '/api/v1/license': 'check_3d_license', '/api/v1/scene': 'generate_3d_scene', '/api/v1/commands': 'execute_3d_commands' };
        if (map[p]) {
          let args = {}; try { args = body.length ? JSON.parse(body.toString('utf8')) : {}; } catch { return sendJson(res, 400, { error: 'invalid json body' }); }
          return sendJson(res, 200, await core.callTool(map[p], args));
        }
        return sendJson(res, 404, { error: 'not found' });
      }
      return sendJson(res, 405, { error: 'method not allowed' });
    } catch (e) {
      return sendJson(res, 500, { error: e.message });
    }
  });
  server.listen(port, host, () => process.stderr.write(`[3dfreeland-mcp] HTTP server on http://${host}:${port}  (POST /mcp, GET /sse, GET /health, GET /openapi.json)\n`));
}

// ---------- CLI subcommands ----------
async function runCli(args) {
  const cmd = (args[0] || '').toLowerCase();
  const flags = {}; const pos = [];
  const bools = new Set(['json', 'similar', 'modified', 'center-xy', 'recompute-normals', 'no-floor-to-zero', 'no-weld', 'no-fix-winding', 'no-remove-degenerate', 'http', 'version']);
  if (args.includes('--http')) flags.http = true;
  for (let i = 1; i < args.length; i++) {
    const a = args[i];
    if (a === '--http') { flags.http = true; continue; }
    if (a.startsWith('--')) { const k = a.slice(2); if (bools.has(k)) flags[k] = true; else flags[k] = args[++i]; }
    else if (a === '-o') flags.output = args[++i];
    else pos.push(a);
  }
  if (flags.version || cmd === '--version') { console.log(`3dfreeland-mcp ${SERVER_VERSION} (node ${process.version})`); return 0; }
  const core = createCore({ dataUrl: flags['data-url'] });
  if (flags.http || cmd === 'http') { runHttp(core, flags.host || '127.0.0.1', +(flags.port || process.env.PORT || 8787)); return null; }
  if (cmd === 'serve' || cmd === '' || cmd === 'stdio') {
    serveStdio(core); return null;
  }
  const print = (o) => console.log(JSON.stringify(o, null, 2));
  if (cmd === 'search') { const a = { query: pos[0] || '', limit: +flags.limit || 6, sort: flags.sort || 'relevance' }; for (const k of ['category', 'license', 'format', 'usecase']) if (flags[k]) a[k] = flags[k]; if (flags['module-spec']) a.module_spec = flags['module-spec']; if (flags['max-triangles']) a.max_triangles = +flags['max-triangles']; print(await core.callTool('search_3d_assets', a)); return 0; }
  if (cmd === 'get') { print(await core.callTool('get_3d_asset', { id: pos[0] || flags.asset, include_similar: !!flags.similar })); return 0; }
  if (cmd === 'ready') { const a = { query: pos[0] || '' }; for (const k of ['usecase', 'format', 'license', 'module-spec']) { const kk = k === 'module-spec' ? 'module_spec' : k; if (flags[k]) a[kk] = flags[k]; } if (flags.asset) a.asset_id = flags.asset; print(await core.callTool('get_ready_to_use_asset', a)); return 0; }
  if (cmd === 'batch') { print(await core.callTool('batch_get_3d_assets', { ids: pos[0] ? pos[0].split(',') : undefined, query: flags.query, limit: +flags.limit || 5, formats: flags.formats ? flags.formats.split(',') : undefined })); return 0; }
  if (cmd === 'license') { print(await core.callTool('check_3d_license', { asset_id: pos[0] || flags.asset, license: flags.license, title: flags.title, modified: !!flags.modified })); return 0; }
  if (cmd === 'convert') { print(await core.callTool('convert_3d_model', { input_path: pos[0], asset_id: flags.asset, url: flags.url, output_format: flags.to, output_path: flags.output, include_mtl: !flags['no-mtl'] })); return 0; }
  if (cmd === 'optimize') { print(await core.callTool('optimize_3d_model', { input_path: pos[0], asset_id: flags.asset, url: flags.url, preset: flags.preset, target_triangles: flags['target-triangles'] ? +flags['target-triangles'] : undefined, ratio: flags.ratio ? +flags.ratio : undefined, output_format: flags.to, output_path: flags.output })); return 0; }
  if (cmd === 'repair') { print(await core.callTool('repair_3d_model', { input_path: pos[0], asset_id: flags.asset, url: flags.url, output_format: flags.to, output_path: flags.output, floor_to_zero: !flags['no-floor-to-zero'], center_xy: !!flags['center-xy'], recompute_normals: !!flags['recompute-normals'], weld: !flags['no-weld'], fix_winding: !flags['no-fix-winding'], remove_degenerate: !flags['no-remove-degenerate'] })); return 0; }
  if (cmd === 'doctor') { const idx = await core.idx(); print({ version: SERVER_VERSION, runtime: 'node ' + process.version, assets: idx.data.assets.length, data_url: core.dataUrl, tools: buildToolSchemas(idx.data).map((t) => t.name) }); return 0; }
  if (cmd === 'tools') { const idx = await core.idx(); print(buildToolSchemas(idx.data)); return 0; }
  console.error('unknown command: ' + cmd); return 1;
}

const args = process.argv.slice(2);
runCli(args).then((code) => { if (code !== null && code !== undefined) process.exit(code); }).catch((e) => { console.error(e); process.exit(1); });
