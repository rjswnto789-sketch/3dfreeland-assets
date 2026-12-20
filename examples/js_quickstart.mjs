#!/usr/bin/env node
// 3DFreeland JS/TS SDK quickstart — run: node examples/js_quickstart.mjs
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { Client } from '../sdk/js/index.mjs';
import * as geo from '../sdk/js/geometry.mjs';

const df = new Client(); // DF_ASSETS_URL env or GitHub raw default
console.log('3DFreeland assets:', await df.assetCount(), '| tools:', (await df.tools()).map((t) => t.name).join(', '));

// 1) natural-language search
const res = await df.search('모바일 게임 주방 가전 5만 트라이 이하 CC BY', { limit: 3 });
console.log(`\n[search] count=${res.count} fallback=${res.fallback || false}`);
for (const a of res.results) console.log(`  ${a.id} · ${a.name} · ${a.triangles} tris · quality ${a.quality} · ${a.license}`);

// 2) typo correction + fallback suggestions
const typo = await df.search('냉장괴');
console.log('\n[did-you-mean]', typo.did_you_mean, '->', typo.results.slice(0, 3).map((a) => a.id));
const none = await df.search('등대', { module_spec: '3d-printing' });
console.log(`[fallback] count=${none.count} suggestions=${(none.suggestions || []).length}`);

// 3) ready-to-use in one call
const ready = await df.ready('웹 three.js에 넣을 소파', { usecase: 'web' });
console.log(`\n[ready] ${ready.asset.id} ${ready.chosen_format} ${ready.download_url}`);
console.log(ready.usage_snippets.threejs);
console.log('attribution:', ready.license.attribution_text);

// 4) batch + manifest
const batch = await df.batch({ query: '의자', limit: 2, formats: ['GLB', 'STL'] });
console.log(`\n[batch] items=${batch.count} manifest_files=${batch.download_manifest.file_count} total=${(batch.download_manifest.total_bytes / 1048576).toFixed(1)} MB`);

// 5) license
const lic = await df.license('wine-cellar-cabinet-oak', { modified: true });
console.log('\n[license] commercial=', lic.license.commercial);
console.log('plain:', lic.attribution.plain_ko);

// 6) local geometry pipeline on a demo GLB
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'df_demo_'));
const src = path.join(tmp, 'sample.glb');
{
  const pos = [], idx = [], uvs = []; const R = 1, seg = 16, rings = 10;
  for (let r = 0; r <= rings; r++) { const th = Math.PI * r / rings; for (let s = 0; s <= seg; s++) { const ph = 2 * Math.PI * s / seg; pos.push([R * Math.sin(th) * Math.cos(ph), R * Math.sin(th) * Math.sin(ph), R * Math.cos(th) + 1]); uvs.push([s / seg, 1 - r / rings]); } }
  for (let r = 0; r < rings; r++) for (let s = 0; s < seg; s++) { const a = r * (seg + 1) + s, b = a + 1, c = a + seg + 1, d = c + 1; idx.push(a, b, c, b, d, c); }
  idx.push(0, 0, 1);
  fs.writeFileSync(src, geo.writeGlbFromParts([new geo.Part(pos, idx, null, uvs, 'demo_sphere', 'matA')]));
}
const conv = await df.convert(src, 'obj', { output_path: path.join(tmp, 'sample.obj') });
console.log('\n[convert]', conv.output_path, 'tris', conv.triangles_out, 'z_min', conv.z_min);
const fixed = await df.repair(src, { output_path: path.join(tmp, 'sample_fixed.glb') });
console.log('[repair] ops:', fixed.diagnosis_and_repair.operations, '| z_min', fixed.diagnosis_and_repair.after.z_min);
const opt = await df.optimize(src, { ratio: 0.5, output_path: path.join(tmp, 'sample_opt.glb') });
console.log('[optimize]', opt.stats);
console.log('\noutputs in', tmp);
