# -*- coding: utf-8 -*-
"""3dfreeland CLI — search / get / ready / batch / license / download / convert / optimize / repair."""
import os, sys, json, argparse

from . import client as _c

VERSION = _c.SDK_VERSION


def _print(obj):
    print(json.dumps(obj, ensure_ascii=False, indent=2))


def _brief(a):
    dm = a.get('dim_m') or (a.get('specs') or {}).get('dimensions_m')
    dim = ''
    if isinstance(dm, dict):
        dim = '%.2f×%.2f×%.2f m' % (dm.get('x', 0), dm.get('y', 0), dm.get('z', 0))
    elif isinstance(dm, (list, tuple)) and len(dm) == 3:
        dim = '%.2f×%.2f×%.2f m' % (dm[0], dm[1], dm[2])
    return '%s — %s · %s tris · %s · 품질 %s · %s · %s' % (
        a.get('id'), a.get('name') or a.get('titles', {}).get('ko'), format(a.get('triangles') or a.get('specs', {}).get('triangles') or 0, ','),
        dim, a.get('quality') if not isinstance(a.get('quality'), dict) else a['quality'].get('score'),
        a.get('license') if not isinstance(a.get('license'), dict) else a['license'].get('id'),
        ','.join(a.get('formats') or (a.get('formats') or {}).get('list') or []))


def build_parser():
    p = argparse.ArgumentParser(prog='3dfreeland', description='3DFreeland SDK CLI — 무료 3D 에셋 검색·다운로드·변환·최적화·복구 v%s' % VERSION)
    p.add_argument('--data-url', default=None, help='assets.json URL 또는 로컬 경로')
    p.add_argument('--version', action='store_true')
    sub = p.add_subparsers(dest='cmd')

    s = sub.add_parser('search', help='자연어 검색')
    s.add_argument('query')
    s.add_argument('--category'); s.add_argument('--license'); s.add_argument('--format')
    s.add_argument('--module-spec'); s.add_argument('--usecase'); s.add_argument('--max-triangles', type=int)
    s.add_argument('--limit', type=int, default=6); s.add_argument('--sort', default='relevance')
    s.add_argument('--json', action='store_true')

    s = sub.add_parser('get', help='에셋 상세')
    s.add_argument('id'); s.add_argument('--similar', action='store_true'); s.add_argument('--json', action='store_true')

    s = sub.add_parser('ready', help='검색→최적 포맷→직링크·스니펫 1회 반환')
    s.add_argument('query', nargs='?')
    s.add_argument('--usecase'); s.add_argument('--format'); s.add_argument('--license')
    s.add_argument('--max-triangles', type=int); s.add_argument('--module-spec'); s.add_argument('--asset')
    s.add_argument('--json', action='store_true')

    s = sub.add_parser('batch', help='여러 에셋 일괄 조회·매니페스트')
    s.add_argument('ids', nargs='?', help='comma separated ids')
    s.add_argument('--query'); s.add_argument('--limit', type=int, default=5)
    s.add_argument('--formats', default='GLB'); s.add_argument('--json', action='store_true')

    s = sub.add_parser('license', help='라이선스 확인·출처 표기 문구')
    s.add_argument('id', nargs='?'); s.add_argument('--license'); s.add_argument('--title'); s.add_argument('--author')
    s.add_argument('--use-case', default='commercial'); s.add_argument('--modified', action='store_true')
    s.add_argument('--json', action='store_true')

    s = sub.add_parser('download', help='에셋 파일 다운로드 + SHA-256 검증')
    s.add_argument('id'); s.add_argument('--format', default='GLB'); s.add_argument('-o', '--output')

    s = sub.add_parser('convert', help='GLB↔OBJ↔STL 변환')
    s.add_argument('input', nargs='?'); s.add_argument('--to', required=True, choices=['glb', 'obj', 'stl'])
    s.add_argument('--asset'); s.add_argument('--url'); s.add_argument('-o', '--output')
    s.add_argument('--no-mtl', dest='include_mtl', action='store_false', default=True)

    s = sub.add_parser('optimize', help='용도별 최적화')
    s.add_argument('input', nargs='?'); s.add_argument('--asset'); s.add_argument('--url')
    s.add_argument('--preset'); s.add_argument('--target-triangles', type=int); s.add_argument('--ratio', type=float)
    s.add_argument('--to', choices=['glb', 'obj', 'stl']); s.add_argument('-o', '--output')

    s = sub.add_parser('repair', help='메시 진단·복구')
    s.add_argument('input', nargs='?'); s.add_argument('--asset'); s.add_argument('--url')
    s.add_argument('--to', choices=['glb', 'obj', 'stl']); s.add_argument('-o', '--output')
    s.add_argument('--no-floor-to-zero', dest='floor_to_zero', action='store_false', default=True)
    s.add_argument('--center-xy', action='store_true')
    s.add_argument('--recompute-normals', action='store_true', default=False)
    s.add_argument('--no-weld', dest='weld', action='store_false', default=True)
    s.add_argument('--no-fix-winding', dest='fix_winding', action='store_false', default=True)
    s.add_argument('--no-remove-degenerate', dest='remove_degenerate', action='store_false', default=True)

    s = sub.add_parser('tools', help='MCP 도구 정의 출력'); s.add_argument('--json', action='store_true')
    s = sub.add_parser('doctor', help='연결·데이터 상태'); s.add_argument('--json', action='store_true')
    return p


def main(argv=None):
    p = build_parser()
    a = p.parse_args(argv)
    if a.version:
        print('3dfreeland-sdk %s' % VERSION); return 0
    if not a.cmd:
        p.print_help(); return 0
    df = _c.Client(a.data_url)
    if a.cmd == 'search':
        r = df.search(a.query, category=a.category, license=a.license, format=a.format, module_spec=a.module_spec, usecase=a.usecase, max_triangles=a.max_triangles, limit=a.limit, sort=a.sort)
        if a.json:
            _print(r); return 0
        items = r.results or r.get('suggestions') or []
        print('%s → %d건%s' % (a.query, r.count, ' (대체 제안)' if r.get('fallback') else ''))
        for x in items:
            print('  ' + _brief(x))
        if r.get('hint'):
            print('  ⓘ ' + r['hint'])
        return 0
    if a.cmd == 'get':
        out = df.get(a.id, include_similar=a.similar)
        if a.json:
            _print(out); return 0
        print(_brief(out))
        print('  설명:', (out.description_ko or '')[:200])
        for f in out.download.files:
            print('  [%s] %s (%s bytes) %s' % (f.format, f.filename, f.bytes, f.url))
        print('  출처 표기:', out.attribution_text)
        return 0
    if a.cmd == 'ready':
        out = df.ready(query=a.query, usecase=a.usecase, format=a.format, license=a.license, max_triangles=a.max_triangles, module_spec=a.module_spec, asset_id=a.asset)
        if a.json:
            _print(out); return 0
        print('✅ %s — %s (%s)' % (out.asset.id, out.asset.name, out.chosen_format))
        print('  다운로드:', out.download_url)
        if out.get('format_note'):
            print('  포맷 메모:', out['format_note'])
        if out.get('warning'):
            print('  ⚠️', out['warning'])
        print('  라이선스:', out.license.attribution_text)
        sn = out.usage_snippets
        key = next((k for k in ('threejs', 'blender', 'python_trimesh', 'curl') if k in sn), None)
        if key:
            print('\n-- %s 스니펫 --\n%s' % (key, sn[key]))
        return 0
    if a.cmd == 'batch':
        ids = [x.strip() for x in (a.ids or '').split(',') if x.strip()] or None
        fmts = [x.strip() for x in (a.formats or 'GLB').split(',') if x.strip()]
        out = df.batch(ids=ids, query=a.query, limit=a.limit, formats=fmts)
        if a.json:
            _print(out); return 0
        print('일괄 %d건 · 매니페스트 파일 %d개 · 총 %.1f MB' % (out.count, out.download_manifest.file_count, out.download_manifest.total_bytes / 1048576.0))
        for it in out.items:
            print('  ' + _brief(it))
            for f in it.files:
                print('    [%s] %s' % (f.format, f.url))
        if out.not_found:
            print('  없는 id:', out.not_found)
        return 0
    if a.cmd == 'license':
        out = df.license(asset_id=a.id, license=a.license, title=a.title, author=a.author, use_case=a.use_case, modified=a.modified)
        if a.json:
            _print(out); return 0
        print('라이선스:', out.license.id, '— 상업 이용', '가능' if out.license.commercial else '불가')
        print('영문 표기:', out.attribution.plain_en)
        print('HTML 표기:', out.attribution.html)
        for o in out.obligations:
            print('  •', o)
        return 0
    if a.cmd == 'download':
        out = df.download(a.id, format=a.format, output_path=a.output)
        print(json.dumps(out, ensure_ascii=False, indent=2)); return 0
    if a.cmd == 'convert':
        out = df.convert(input_path=a.input, output_format=a.to, output_path=a.output, asset_id=a.asset, url=a.url, include_mtl=a.include_mtl)
        _print(out); return 0 if out.get('ok') else 1
    if a.cmd == 'optimize':
        out = df.optimize(input_path=a.input, preset=a.preset, target_triangles=a.target_triangles, ratio=a.ratio, output_format=a.to, output_path=a.output, asset_id=a.asset, url=a.url)
        _print(out); return 0 if out.get('ok') else 1
    if a.cmd == 'repair':
        out = df.repair(input_path=a.input, output_format=a.to, output_path=a.output, asset_id=a.asset, url=a.url,
                        floor_to_zero=a.floor_to_zero, center_xy=a.center_xy, recompute_normals=a.recompute_normals,
                        weld=a.weld, fix_winding=a.fix_winding, remove_degenerate=a.remove_degenerate)
        _print(out); return 0 if out.get('ok') else 1
    if a.cmd == 'tools':
        t = df.tools()
        if a.json:
            _print(t); return 0
        for x in t:
            print('- %s: %s' % (x['name'], x['description'][:110]))
        return 0
    if a.cmd == 'doctor':
        out = {'sdk_version': VERSION, 'data_url': df.data_url, 'assets': df.asset_count, 'categories': [c['id'] for c in df.categories],
               'tools': [t['name'] for t in df.tools()], 'python': sys.version.split()[0]}
        if a.json:
            _print(out); return 0
        print('3dfreeland SDK %s · 에셋 %d종 · 데이터 %s' % (VERSION, df.asset_count, df.data_url))
        return 0
    return 1


if __name__ == '__main__':
    sys.exit(main())
