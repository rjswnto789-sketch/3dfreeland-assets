#!/usr/bin/env node
// 3dfreeland CLI (Node 18+, zero deps). Run: node sdk/js/cli.mjs <command> ...
import { Client, SDK_VERSION } from './index.mjs';

const argv = process.argv.slice(2);
const cmd = argv[0];
const flags = {};
const pos = [];
for (let i = 1; i < argv.length; i++) {
  const a = argv[i];
  if (a.startsWith('--')) {
    const k = a.slice(2);
    if (['json', 'similar', 'modified', 'center-xy', 'recompute-normals', 'no-floor-to-zero', 'no-weld', 'no-fix-winding', 'no-remove-degenerate', 'version', 'help'].includes(k)) flags[k] = true;
    else { flags[k] = argv[++i]; }
  } else pos.push(a);
}
const out = (o) => console.log(JSON.stringify(o, null, 2));
const brief = (a) => `${a.id} — ${a.name || a.titles?.ko} · ${(a.triangles ?? a.specs?.triangles ?? 0).toLocaleString()} tris · 품질 ${a.quality?.score ?? a.quality} · ${typeof a.license === 'string' ? a.license : a.license?.id}`;

async function main() {
  if (!cmd || cmd === 'help' || flags.help || flags.version) {
    console.log(`3dfreeland-sdk ${SDK_VERSION}\n사용법: 3dfreeland <search|get|ready|batch|license|download|convert|optimize|repair|tools|doctor> ... [--json]`);
    return 0;
  }
  const df = new Client({ dataUrl: flags['data-url'] });
  if (cmd === 'doctor') {
    const info = { sdk_version: SDK_VERSION, data_url: df.dataUrl, assets: await df.assetCount(), tools: (await df.tools()).map((t) => t.name), node: process.version };
    console.log(flags.json ? JSON.stringify(info) : `3dfreeland JS SDK ${SDK_VERSION} · 에셋 ${info.assets}종 · ${df.dataUrl}`);
    return 0;
  }
  if (cmd === 'tools') { const t = await df.tools(); out(t); return 0; }
  if (cmd === 'search') {
    const r = await df.search(pos[0] || '', { category: flags.category, license: flags.license, format: flags.format, module_spec: flags['module-spec'], usecase: flags.usecase, max_triangles: flags['max-triangles'] ? +flags['max-triangles'] : undefined, limit: flags.limit ? +flags.limit : 6, sort: flags.sort });
    if (flags.json) { out(r); return 0; }
    console.log(`${pos[0]} → ${r.count}건${r.fallback ? ' (대체 제안)' : ''}`);
    for (const x of (r.results.length ? r.results : r.suggestions || [])) console.log('  ' + brief(x));
    if (r.hint) console.log('  ⓘ ' + r.hint);
    return 0;
  }
  if (cmd === 'get') { const r = await df.get(pos[0], { includeSimilar: flags.similar }); if (flags.json) { out(r); return 0; } console.log(brief(r)); console.log((r.description_ko || '').slice(0, 200)); for (const f of r.download.files) console.log(`  [${f.format}] ${f.filename} ${f.url}`); console.log('  출처 표기:', r.attribution_text); return 0; }
  if (cmd === 'ready') {
    const r = await df.ready(pos[0] || '', { usecase: flags.usecase, format: flags.format, license: flags.license, assetId: flags.asset });
    if (flags.json) { out(r); return 0; }
    if (r.error) { console.error(r.error); return 1; }
    console.log(`✅ ${r.asset.id} — ${r.asset.name} (${r.chosen_format})\n  다운로드: ${r.download_url}`);
    if (r.format_note) console.log('  포맷 메모:', r.format_note); if (r.warning) console.log('  ⚠️', r.warning);
    console.log('  라이선스:', r.license.attribution_text);
    const k = ['threejs', 'blender', 'python_trimesh', 'curl'].find((x) => r.usage_snippets[x]);
    if (k) console.log(`\n-- ${k} 스니펫 --\n${r.usage_snippets[k]}`);
    return 0;
  }
  if (cmd === 'batch') {
    const r = await df.batch({ ids: pos[0] ? pos[0].split(',') : undefined, query: flags.query, limit: flags.limit ? +flags.limit : 5, formats: flags.formats ? flags.formats.split(',') : undefined });
    if (flags.json) { out(r); return 0; }
    console.log(`일괄 ${r.count}건 · 매니페스트 파일 ${r.download_manifest.file_count}개 · ${(r.download_manifest.total_bytes / 1048576).toFixed(1)} MB`);
    for (const it of r.items) { console.log('  ' + brief(it)); for (const f of it.files) console.log(`    [${f.format}] ${f.url}`); }
    return 0;
  }
  if (cmd === 'license') { const r = await df.license(pos[0], { license: flags.license, title: flags.title, author: flags.author, modified: !!flags.modified, use_case: flags['use-case'] }); if (flags.json) { out(r); return 0; } console.log('라이선스:', r.license.id, '— 상업 이용', r.license.commercial ? '가능' : '불가'); console.log('영문 표기:', r.attribution.plain_en); console.log('HTML 표기:', r.attribution.html); return 0; }
  if (cmd === 'download') { const r = await df.download(pos[0], flags.format || 'GLB', flags.output || null); out(r); return 0; }
  const common = { asset_id: flags.asset, url: flags.url };
  if (cmd === 'convert') { const r = await df.convert(pos[0], flags.to, { ...common, output_path: flags.output, include_mtl: flags['no-mtl'] ? false : true }); out(r); return r.ok ? 0 : 1; }
  if (cmd === 'optimize') { const r = await df.optimize(pos[0], { ...common, preset: flags.preset, ratio: flags.ratio ? +flags.ratio : undefined, target_triangles: flags['target-triangles'] ? +flags['target-triangles'] : undefined, output_format: flags.to, output_path: flags.output }); out(r); return r.ok ? 0 : 1; }
  if (cmd === 'repair') {
    const r = await df.repair(pos[0], { ...common, output_format: flags.to, output_path: flags.output, floor_to_zero: !flags['no-floor-to-zero'], center_xy: !!flags['center-xy'], recompute_normals: !!flags['recompute-normals'], weld: !flags['no-weld'], fix_winding: !flags['no-fix-winding'], remove_degenerate: !flags['no-remove-degenerate'] });
    out(r); return r.ok ? 0 : 1;
  }
  console.error('unknown command: ' + cmd); return 1;
}
main().then((c) => process.exit(c)).catch((e) => { console.error(e); process.exit(1); });
