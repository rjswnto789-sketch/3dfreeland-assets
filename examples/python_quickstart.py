#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""3DFreeland Python SDK quickstart — search, ready-to-use, batch, license, convert/optimize/repair.

Run:
    pip install "git+https://github.com/rjswnto789-sketch/3dfreeland-assets.git#subdirectory=sdk/python"
    python3 examples/python_quickstart.py
"""
import os, sys, json, tempfile

try:
    from dfreeland import Client
except ImportError:
    # allow running straight from the repo checkout: sdk/python/dfreeland
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'sdk', 'python'))
    from dfreeland import Client


def main():
    df = Client()  # uses DF_ASSETS_URL if set, otherwise GitHub raw assets.json
    print('3DFreeland assets:', df.asset_count, '| tools:', [t['name'] for t in df.tools()])

    # 1) Natural-language search (Korean / English, triangle cap + license auto-parsed)
    res = df.search('모바일 게임 주방 가전 5만 트라이 이하 CC BY', limit=3)
    print('\n[search] count=%s fallback=%s' % (res.count, res.get('fallback')))
    for a in res.results:
        print('  %(id)s · %(name)s · %(triangles)s tris · quality %(quality)s · %(license)s' % a)

    # 2) Search failure -> automatic suggestions (no matches for "냉장괴" typo -> corrected to 냉장고)
    typo = df.search('냉장괴')
    print('\n[did-you-mean]', typo.get('did_you_mean'), '->', [a.id for a in typo.results[:3]])
    none = df.search('등대', module_spec='3d-printing')
    print('[fallback] count=%s' % none.count)
    for s in (none.get('suggestions') or [])[:3]:
        print('  suggestion:', s.id, '—', s.suggested_because)

    # 3) One-call ready-to-use (search -> best format -> direct URL -> usage snippet -> attribution)
    ready = df.ready('웹 three.js에 넣을 소파', usecase='web')
    print('\n[ready]', ready.asset.id, ready.chosen_format, ready.download_url)
    print(ready.usage_snippets['threejs'])
    print('attribution:', ready.license.attribution_text)

    # 4) Batch + download manifest
    batch = df.batch(query='의자', limit=2, formats=['GLB', 'STL'])
    print('\n[batch] items=%s manifest_files=%s total=%.1f MB' % (batch.count, batch.download_manifest.file_count, batch.download_manifest.total_bytes / 1048576))
    for mf in batch.download_manifest.files[:4]:
        print('  ', mf['format'], mf['filename'], mf['url'])

    # 5) License + attribution texts
    lic = df.license(asset_id='wine-cellar-cabinet-oak', modified=True)
    print('\n[license] commercial=%s' % lic.license.commercial)
    print('plain:', lic.attribution.plain_ko)
    print('html :', lic.attribution.html)

    # 6) Download (uncomment to actually fetch a ~7 MB release file)
    # out = df.download('wine-cellar-cabinet-oak', format='GLB', output_path='./wine-cellar.glb')
    # print(out)

    # 7) Local geometry pipeline: build a test GLB -> convert -> repair -> optimize
    tmp = tempfile.mkdtemp(prefix='df_demo_')
    src = os.path.join(tmp, 'sample.glb')
    _write_demo_glb(src)
    obj = df.convert(src, 'obj', output_path=os.path.join(tmp, 'sample.obj'))
    print('\n[convert] ->', obj.output_path, 'tris', obj.triangles_out, 'z_min', obj.z_min)
    fixed = df.repair(src, output_path=os.path.join(tmp, 'sample_fixed.glb'))
    print('[repair]  ops:', fixed.diagnosis_and_repair.operations, '| after z_min', fixed.diagnosis_and_repair.after.z_min, 'floor_at_zero', fixed.diagnosis_and_repair.after.floor_at_zero)
    opt = df.optimize(src, preset='web', ratio=0.5, output_path=os.path.join(tmp, 'sample_opt.glb'))
    print('[optimize]', opt.stats)
    print('\noutputs in', tmp)


def _write_demo_glb(path):
    """A tiny sphere lifted 1 m above the floor with one degenerate triangle (for repair/optimize demo)."""
    import math
    from dfreeland import _server as S
    pos, idx, uvs = [], [], []
    R, seg, rings = 1.0, 16, 10
    for r in range(rings + 1):
        th = math.pi * r / rings
        for s in range(seg + 1):
            ph = 2 * math.pi * s / seg
            pos.append((R * math.sin(th) * math.cos(ph), R * math.sin(th) * math.sin(ph), R * math.cos(th) + 1.0))
            uvs.append((s / seg, 1 - r / rings))
    for r in range(rings):
        for s in range(seg):
            a = r * (seg + 1) + s; b = a + 1; c = a + seg + 1; d = c + 1
            idx += [a, b, c, b, d, c]
    idx += [0, 0, 1]
    part = S.Part(pos, idx, None, uvs, 'demo_sphere', 'matA')
    with open(path, 'wb') as f:
        f.write(S.write_glb_from_parts([part]))


if __name__ == '__main__':
    main()
