// 3DFreeland JavaScript/TypeScript SDK (Node 18+, ESM). Zero dependencies.
// Usage:
//   import { Client } from '3dfreeland';
//   const df = new Client();
//   const hit = await df.search('모바일 게임 주방 가전 5만 트라이 이하', { limit: 3 });
//   const ready = await df.ready('웹 three.js에 넣을 소파', { usecase: 'web' });
//   console.log(ready.download_url, ready.usage_snippets.threejs);
import fs from 'node:fs/promises';
import path from 'node:path';
import os from 'node:os';
import crypto from 'node:crypto';
import { DFCore, DEFAULT_ASSETS_URL, SERVER_VERSION, PROTOCOL_VERSION } from './core.mjs';

export const SDK_VERSION = '2.2.0';

export function makeNodeIO() {
  return {
    hasFs: true,
    async readLocal(p) {
      try { return new Uint8Array(await fs.readFile(p)); } catch (e) { if (e.code === 'ENOENT') return null; throw e; }
    },
    async readLocalText(p) { return fs.readFile(p, 'utf8'); },
    async writeLocal(outputPath, defaultName, bytes, extra) {
      const out = outputPath ? path.resolve(outputPath) : path.join(os.tmpdir(), '3dfreeland_output', defaultName);
      await fs.mkdir(path.dirname(out), { recursive: true });
      await fs.writeFile(out, bytes);
      if (extra && extra.mtlBytes && /\.obj$/i.test(out)) await fs.writeFile(out.replace(/\.obj$/i, '.mtl'), extra.mtlBytes);
      return out;
    },
    tmpDir() { return path.join(os.tmpdir(), '3dfreeland_output'); },
  };
}

export class Client {
  constructor(opts = {}) {
    const dataUrl = opts.dataUrl || process.env.DF_ASSETS_URL || DEFAULT_ASSETS_URL;
    this.core = new DFCore({ dataUrl, data: opts.data || null, io: opts.io || makeNodeIO() });
    this.dataUrl = dataUrl;
  }

  async init() { await this.core.idx(); return this; }
  async assetCount() { return (await this.core.idx()).data.assets.length; }
  async categories() { return (await this.core.idx()).data.categories || []; }
  async usecases() { return (await this.core.idx()).data.usecases || []; }
  async tools() { const idx = await this.core.idx(); return this.core.tools(idx.data); }

  async callTool(name, args = {}) { return this.core.callTool(name, args); }

  async search(query, opts = {}) {
    const a = { query, limit: opts.limit ?? 6, sort: opts.sort || 'relevance' };
    for (const k of ['category', 'license', 'format', 'module_spec', 'usecase', 'max_triangles']) if (opts[k] !== undefined && opts[k] !== null) a[k] = opts[k];
    return this.callTool('search_3d_assets', a);
  }
  async get(assetId, opts = {}) { return this.callTool('get_3d_asset', { id: assetId, include_similar: !!opts.includeSimilar, max_description_chars: opts.maxDescriptionChars }); }
  async ready(query, opts = {}) {
    const args = { query: query ?? '', usecase: opts.usecase, format: opts.format, license: opts.license, max_triangles: opts.max_triangles, module_spec: opts.module_spec, asset_id: opts.assetId };
    for (const k of Object.keys(args)) if (args[k] === undefined) delete args[k];
    return this.callTool('get_ready_to_use_asset', args);
  }
  async batch(opts = {}) { return this.callTool('batch_get_3d_assets', opts); }
  async license(assetIdOrOpts, opts = {}) {
    const args = typeof assetIdOrOpts === 'string' ? { asset_id: assetIdOrOpts, ...opts } : (assetIdOrOpts || {});
    return this.callTool('check_3d_license', args);
  }
  async convert(inputPath, outputFormat, opts = {}) {
    return this.callTool('convert_3d_model', { input_path: inputPath || undefined, ...opts, output_format: outputFormat });
  }
  async optimize(inputPath, opts = {}) {
    return this.callTool('optimize_3d_model', { input_path: inputPath || undefined, ...opts });
  }
  async repair(inputPath, opts = {}) {
    return this.callTool('repair_3d_model', { input_path: inputPath || undefined, ...opts });
  }
  async generateScene(prompt, opts = {}) {
    const args = { prompt, preset: opts.preset, seed: opts.seed, max_assets: opts.maxAssets, output_path: opts.outputPath, include_glb: opts.includeGlb, include_manifest: opts.includeManifest, only_pack: opts.onlyPack, mode: opts.mode };
    for (const k of Object.keys(args)) if (args[k] === undefined) delete args[k];
    return this.callTool('generate_3d_scene', args);
  }
  /** Open 3D Command Engine: JSON commands / project / natural-language instruction. */
  async commands(input, opts = {}) {
    const args = typeof input === 'string' ? { instruction: input } : (Array.isArray(input) ? { commands: input } : { project: input });
    for (const k of ['output_dir', 'emit_files', 'return_entities', 'include_freeland', 'stop_on_error']) if (opts[k] !== undefined) args[k] = opts[k];
    return this.callTool('execute_3d_commands', args);
  }

  /** Download an asset file (GLB/STL/FBX/OBJ/BLEND/COMPLETE), verify sha256 when present. */
  async download(assetId, format = 'GLB', outputPath = null, opts = {}) {
    const idx = await this.core.idx();
    const a = idx.byId.get(assetId);
    if (!a) throw new Error('asset not found: ' + assetId);
    const fmt = format.toUpperCase();
    let url = null, sha = null, fname = null;
    const f = (a.download?.github_files || []).find((x) => String(x.format).toUpperCase() === fmt);
    if (f) { url = f.url; sha = f.sha256; fname = f.filename; }
    else if (fmt === 'GLB' && a.download?.web_glb_url) { url = a.download.web_glb_url; fname = assetId + '.glb'; }
    else throw new Error(`format ${fmt} not available for ${assetId} (available: ${(a.formats?.list || []).join(', ')})`);
    const out = outputPath ? path.resolve(outputPath) : path.join(process.cwd(), fname || `${assetId}.${fmt.toLowerCase()}`);
    await fs.mkdir(path.dirname(out), { recursive: true });
    const res = await fetch(url, { headers: { 'User-Agent': '3dfreeland-sdk/' + SDK_VERSION } });
    if (!res.ok) throw new Error('download failed HTTP ' + res.status);
    const buf = Buffer.from(await res.arrayBuffer());
    await fs.writeFile(out, buf);
    const digest = crypto.createHash('sha256').update(buf).digest('hex');
    return { ok: true, asset_id: assetId, format: fmt, path: out, bytes: buf.length, sha256: digest, sha256_expected: sha, verified: sha ? digest === sha : null, url };
  }

  /** Minimal MCP Streamable HTTP client. */
  mcpHttp(endpoint) { return new MCPHttpClient(endpoint); }
}

export class MCPHttpClient {
  constructor(endpoint, timeoutMs = 60000) { this.endpoint = endpoint; this.timeoutMs = timeoutMs; this._id = 0; }
  async _post(payload) {
    const ac = new AbortController(); const t = setTimeout(() => ac.abort(), this.timeoutMs);
    try {
      const res = await fetch(this.endpoint, { method: 'POST', headers: { 'Content-Type': 'application/json', Accept: 'application/json, text/event-stream', 'MCP-Protocol-Version': PROTOCOL_VERSION }, body: JSON.stringify(payload), signal: ac.signal });
      const text = await res.text();
      return text.trim() ? JSON.parse(text) : null;
    } finally { clearTimeout(t); }
  }
  async initialize() {
    const r = await this._post({ jsonrpc: '2.0', id: ++this._id, method: 'initialize', params: { protocolVersion: PROTOCOL_VERSION, capabilities: {}, clientInfo: { name: '3dfreeland-js-sdk', version: SDK_VERSION } } });
    await this._post({ jsonrpc: '2.0', method: 'notifications/initialized' });
    return r?.result || null;
  }
  async listTools() { return (await this._post({ jsonrpc: '2.0', id: ++this._id, method: 'tools/list' }))?.result?.tools || []; }
  async callTool(name, args = {}) {
    const r = await this._post({ jsonrpc: '2.0', id: ++this._id, method: 'tools/call', params: { name, arguments: args } });
    if (r?.error) throw new Error(r.error.message || JSON.stringify(r.error));
    return r?.result?.structuredContent ?? r?.result;
  }
}

export { DEFAULT_ASSETS_URL, SERVER_VERSION, PROTOCOL_VERSION, DFCore };
export { GeoError, PRESETS, ALLOWED_FORMATS, Part } from './geometry.mjs';
export default Client;
