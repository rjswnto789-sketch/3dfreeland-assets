#!/usr/bin/env node
// 3DFreeland Open 3D Command Engine — 외부 AI 연동 예제 (Node 18+, 의존성 0).
//
// 완성 3D 프로젝트 JSON(명령 시퀀스)을 실제 Command Engine으로 실행해 GLB/OBJ/STL과 .freeland 파일을 만듭니다.
// 사용법 (저장소 루트에서):
//   node examples/command_engine/js_ai_commands.mjs
//   node examples/command_engine/js_ai_commands.mjs --project examples/command_engine/projects/primitive-showcase.project.json
//   node examples/command_engine/js_ai_commands.mjs --instruction "해 질 녘 중세 마을, 우물과 대장간, 나무 4그루, GLB로 내보내기"
//   node examples/command_engine/js_ai_commands.mjs --out-dir /tmp/my_scene
//
// 같은 엔진이 브라우저 페이지(https://hanpan-rest-arcade.blogspot.com/p/ai-3d-command-engine.html)와
// MCP 도구 execute_3d_commands(mcp/node/server.mjs · mcp/worker/worker.js)에서 동일하게 동작합니다.

import fs from 'node:fs';
import fsp from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { CommandEngine, COMMAND_ENGINE_VERSION, slug } from '../../command_engine/command_engine.mjs';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const REPO = path.resolve(HERE, '..', '..');

function arg(name, def = null) {
  const i = process.argv.indexOf('--' + name);
  if (i >= 0 && i + 1 < process.argv.length) return process.argv[i + 1];
  return def;
}
const flag = (name) => process.argv.includes('--' + name);

const outDir = path.resolve(arg('out-dir', path.join(HERE, 'results')));
const catalogPath = arg('catalog', path.join(REPO, 'api', 'v1', 'assets.json'));
const packDir = arg('pack-dir', path.join(REPO, 'scene_generator', 'pack'));
await fsp.mkdir(outDir, { recursive: true });

const catalog = JSON.parse(fs.readFileSync(catalogPath, 'utf8'));
const packIndex = {};
const packJson = path.join(packDir, 'pack.json');
if (fs.existsSync(packJson)) for (const a of JSON.parse(fs.readFileSync(packJson, 'utf8')).assets) packIndex[a.id] = a;

// Local IO + offline pack bytes (pack/*.glb)
const io = { async writeFile(p, bytes) { await fsp.mkdir(path.dirname(path.resolve(p)), { recursive: true }); await fsp.writeFile(p, bytes); } };
const fetchBytes = async (url) => {
  const name = decodeURIComponent(String(url).split('/').pop().split('?')[0]);
  const p = path.join(packDir, name);
  if (fs.existsSync(p)) return new Uint8Array(await fsp.readFile(p));
  if (flag('allow-remote')) { try { const r = await fetch(url); if (r.ok) return new Uint8Array(await r.arrayBuffer()); } catch (e) {} }
  return null;
};

let input;
const instruction = arg('instruction');
if (instruction) {
  input = instruction;
} else {
  const projectPath = path.resolve(arg('project', path.join(HERE, 'projects', 'medieval-well-plaza.project.json')));
  input = JSON.parse(fs.readFileSync(projectPath, 'utf8'));
  const name = (input && input.name) || '3dfreeland_scene';
  if (input && Array.isArray(input.commands)) {
    for (const c of input.commands) {
      if (!c || typeof c !== 'object') continue;
      const op = String(c.op || '').toLowerCase();
      if (op === 'export' && !c.path) {
        const fmt = String(c.format || 'glb').toLowerCase();
        const stem = path.basename(String(c.filename || name), path.extname(String(c.filename || name)));
        c.path = path.join(outDir, stem + '.' + fmt);
      }
      if (op === 'save' && !c.path) c.path = path.join(outDir, slug(c.name || name) + '.freeland');
    }
  }
}

const engine = new CommandEngine({ catalog, packIndex, fetchBytes, io });
const result = await engine.run(input);

console.log(`3DFreeland Command Engine ${COMMAND_ENGINE_VERSION} — ${result.input_kind} mode`);
for (const r of result.results) {
  console.log(`  [${r.ok === false ? 'ERR' : 'OK '}] #${r.index} ${String(r.op).padEnd(11)} ${r.ok === false ? r.error : (r.summary || '')}`);
}
console.log(`entities ${result.state.entity_count} (assets ${result.state.assets} · primitives ${result.state.primitives})`);
for (const o of result.state.outputs) console.log(`  file: ${o.path || o.filename} (${o.bytes} bytes)`);
process.exit(result.ok ? 0 : 1);
