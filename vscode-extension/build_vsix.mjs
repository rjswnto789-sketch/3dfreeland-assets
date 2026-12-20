#!/usr/bin/env node
// Build the installable VS Code extension package (.vsix) with @vscode/vsce.
//
//   node vscode-extension/build_vsix.mjs
//
// Requires the `vsce` CLI (env VSCE_BIN, ./node_modules/.bin/vsce, or npx @vscode/vsce).
// Outputs (vscode-extension/dist/):
//   3dfreeland_vscode_extension-<version>.vsix
//   SHA256SUMS_vscode.txt
import { spawnSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import { fileURLToPath } from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
const pkg = JSON.parse(fs.readFileSync(path.join(here, 'package.json'), 'utf8'));
const outDir = path.join(here, 'dist');
fs.mkdirSync(outDir, { recursive: true });
const out = path.join(outDir, `3dfreeland_vscode_extension-${pkg.version}.vsix`);

const candidates = [
  process.env.VSCE_BIN,
  path.join(here, 'node_modules', '.bin', 'vsce'),
  '/workspace/tools/vsce-deps/node_modules/.bin/vsce'
].filter(Boolean);
let vsce = candidates.find((c) => fs.existsSync(c));
if (!vsce) {
  console.error('vsce CLI not found. Set VSCE_BIN or run: npm install --no-save @vscode/vsce');
  process.exit(1);
}

const env = Object.assign({}, process.env, {
  PATH: path.dirname(process.execPath) + path.delimiter + (process.env.PATH || '')
});
const args = ['package', '--no-dependencies', '--out', out];
const res = spawnSync(vsce, args, { cwd: here, stdio: 'inherit', env });
if (res.status !== 0) process.exit(res.status || 1);

const buf = fs.readFileSync(out);
const sha = crypto.createHash('sha256').update(buf).digest('hex');
const sumsPath = path.join(outDir, 'SHA256SUMS_vscode.txt');
fs.writeFileSync(sumsPath, `${sha}  ${path.basename(out)}\n`, 'utf8');
console.log(JSON.stringify({ vsix: out, bytes: buf.length, sha256: sha, sums: sumsPath }, null, 2));
