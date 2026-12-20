# -*- coding: utf-8 -*-
"""Import a 3DFreeland asset straight into Blender (headless or GUI) and print its CC BY 4.0 credit.

Usage (Blender 3.6 / 4.x / 5.x):
    blender --background --python examples/blender_import.py -- wine-cellar-cabinet-oak glb
    blender --python examples/blender_import.py -- modern-fabric-3seat-sofa fbx

Supported formats: glb (default), fbx, obj, stl, blend. Files are downloaded from the
GitHub Releases assets recorded in api/v1/assets.json (no login required).
"""
import sys, os, json, tempfile, urllib.request

ASSETS_URL = os.environ.get('DF_ASSETS_URL', 'https://raw.githubusercontent.com/rjswnto789-sketch/3dfreeland-assets/main/api/v1/assets.json')


def argv_after_dashes():
    return sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []


def main():
    args = argv_after_dashes()
    if not args:
        print('usage: blender --background --python examples/blender_import.py -- <asset_id> [glb|fbx|obj|stl|blend]')
        return
    asset_id = args[0]
    fmt = (args[1] if len(args) > 1 else 'glb').lower()
    with urllib.request.urlopen(ASSETS_URL, timeout=60) as r:
        data = json.loads(r.read().decode('utf-8'))
    a = next((x for x in data['assets'] if x['id'] == asset_id), None)
    if not a:
        print('asset not found:', asset_id)
        print('hint:', [x['id'] for x in data['assets'] if asset_id[:4] in x['id']][:5])
        return
    files = a['download'].get('github_files') or []
    f = next((x for x in files if (x.get('format') or '').lower() == fmt), None)
    url = f['url'] if f else (a['download'].get('web_glb_url') if fmt == 'glb' else None)
    if not url:
        print('no %s file for %s — available formats: %s' % (fmt, asset_id, [x['format'] for x in files]))
        return
    ext = '.' + (f['filename'].rsplit('.', 1)[-1] if f else 'glb')
    path = os.path.join(tempfile.mkdtemp(prefix='df_blender_'), asset_id + ext)
    print('downloading', url)
    urllib.request.urlretrieve(url, path)

    import bpy
    if fmt == 'glb':
        bpy.ops.import_scene.gltf(filepath=path)
    elif fmt == 'fbx':
        bpy.ops.import_scene.fbx(filepath=path)
    elif fmt == 'obj':
        bpy.ops.wm.obj_import(filepath=path)
    elif fmt == 'stl':
        bpy.ops.wm.stl_import(filepath=path)
    elif fmt == 'blend':
        bpy.ops.wm.open_mainfile(filepath=path)
    else:
        print('unsupported format:', fmt)
        return

    lic = a.get('license') or {}
    print('\n=== 3DFreeland asset imported ===')
    print('id      :', a['id'])
    print('title   : %s / %s' % (a['titles']['ko'], a['titles']['en']))
    print('license : %s (%s) — commercial: %s' % (lic.get('id', 'CC BY 4.0'), lic.get('url', 'https://creativecommons.org/licenses/by/4.0/'), lic.get('commercial', True)))
    print('credit  : "%s" by %s — %s · source: %s' % (a['titles']['ko'], a.get('author', '최건주 (3DFreeland)'), lic.get('id', 'CC BY 4.0'), a['download'].get('page_url')))
    print('tip     : Blender로 변형했다면 "Modified from the original." 고지를 추가하세요.')


if __name__ == '__main__':
    main()
