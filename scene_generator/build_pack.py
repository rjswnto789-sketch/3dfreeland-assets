#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build scene_generator/pack/ — lightweight web LOD preview copies of 3DFreeland catalog assets.

The canonical high-resolution originals (2K PBR, 7 formats) stay untouched in the catalog / GitHub Releases.
Each pack file is a derived LOD for browser scene composition: <= ~7k triangles, <= 512 px textures.
Output: scene_generator/pack/<id>.glb + scene_generator/pack/pack.json

Usage:  python3 scene_generator/build_pack.py [--only id1,id2] [--workers 4]
"""
import os, sys, io, json, time, hashlib, argparse, importlib.util, urllib.request, subprocess, shutil
from concurrent.futures import ProcessPoolExecutor, as_completed

NODE_BIN = os.environ.get('DF_NODE') or shutil.which('node') or '/workspace/.local/node/bin/node'
DECODE_DIR = os.environ.get('DF_DRACO_NODE_MODULES', '/workspace/scratch/ai-scene-generator-20261220/npmwork')
# draco3d must be resolvable from the script's own folder (ESM resolves from the script file):
#   cd <dir> && npm i draco3d && cp scene_generator/tools/decode_draco.mjs <dir>/
DECODE_SCRIPT = os.environ.get('DF_DRACO_DECODE') or os.path.join(DECODE_DIR, 'decode_draco.mjs')

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PACK_DIR = os.path.join(HERE, 'pack')
CACHE_DIR = os.environ.get('DF_SCENE_CACHE', '/workspace/scratch/ai-scene-generator-20261220/cache')
MCP_PATH = os.path.join(ROOT, 'mcp', 'python', '3dfreeland_mcp_server.py')
ASSETS_PATH = os.path.join(ROOT, 'api', 'v1', 'assets.json')

TARGET_TRIS = 4800
MAX_TEX = 384
JPEG_Q = 78

PACK_IDS = [
    # --- shared / medieval village ---
    'fieldstone-well-pulley-roof', 'primitive-stone-forge-shelter', 'primitive-timber-thatch-shelter',
    'elevated-timber-granary', 'timber-waterwheel-flume', 'timber-smokehouse-drying-rack',
    'hanok-pavilion-tile-roof', 'wooden-pergola-garden-bench', 'fieldstone-wall-timber-gate',
    'bamboo-resin-torches-stand', 'hp-expedition-crate', 'terracotta-storage-jar-set',
    'oak-barrel-rack-stand', 'campfire-iron-tripod-pot', 'warmblood-bay-horse', 'hp-limestone-arch',
    'clay-pottery-kiln-shelter', 'grey-dun-donkey',
    # --- future city ---
    'hp-glass-office', 'hp-korean-mixed-use', 'hp-brownstone-townhouse', 'hp-paris-corner',
    'hp-modern-house', 'hp-sawtooth-warehouse', 'gas-station-fuel-pump-canopy',
    'ev-fast-charging-canopy-station', 'automatic-car-wash-arch-gate', 'bus-stop-shelter-ad-panel',
    'smart-parcel-locker-station', 'outdoor-vending-machine-snack', 'solar-carport-panel-array', 'smart-solar-bench-charging',
    'playground-slide-swing-set', 'park-drinking-fountain', 'compact-camera-drone-charger',
    'outdoor-solar-street-light', # --- zombie survival map ---
    'timber-watchtower-platform', 'timber-palisade-wall-gate', 'modular-container-popup-booth',
    'camper-caravan-trailer-compact', 'electric-forklift-reach-truck', 'mini-excavator-digger',
    'steel-storage-rack-pallet-truck', 'brick-pallet-cement-sacks', 'hunting-snare-trap-kit',
    'primitive-shield-club-rack', 'popup-event-canopy-tent', 'smart-recycling-sorting-station',
    'food-truck-compact-kitchen',     # --- sci-fi / space station (all 20 + power core) ---
    'hp-sci-fi-power-core', 'orbital-zero-g-treadmill-rig', 'atmospheric-scrubber-filter-tower',
    'planetary-rtg-power-generator', 'planetary-recon-rover-mk2', 'orbital-metal-3d-printer-bay',
    'superconducting-cryo-shield-coil', 'orbital-hydroponic-biodome-rack', 'orbital-lander-probe-module',
    'orbital-cargo-docking-crane', 'plasma-welding-robot-arm-bench', 'eva-spacesuit-helmet-rig',
    'spacecraft-airlock-hatch-door', 'handheld-multispectral-scanner-dock', 'quantum-server-rack-unit',
    'orbital-recon-drone-mk4', 'sci-fi-medbay-capsule-pod', 'cryo-plasma-containment-cylinder',
    'antimatter-gravity-stabilizer', 'cybernetic-holo-data-terminal',
    # --- forest & river nature ---
    'basalt-stepping-stones-stream-pool', 'mossy-granite-boulder-fern', 'snow-dusted-fir-sapling-rocks',
    'felled-pine-timber-pile-stump', 'bioluminescent-forest-mushroom-stump', 'flint-iron-ore-rock-outcrop',
    'ancient-oak-roots-moss-floor', 'autumn-pampas-grass-bramble-bush', 'bamboo-grove-stumps-shoots',
    'silver-birch-trunk-fallen-logs', 'weathered-driftwood-log-succulents', 'amethyst-geode-crystal-cluster',
    'coastal-tidepool-barnacle-rock', 'olive-tree-terracotta-planter', 'hp-ceramic-planter',
    'ancient-pine-bonsai-pot', 'timber-footbridge-rope', 'timber-dock-pier-mooring',
    'primitive-log-raft-paddles', 'woven-wicker-fish-trap-rod', 'hp-camp-lantern', 'camping-folding-roll-table-lantern',
    # --- realistic apartment interior ---
    'modern-fabric-3seat-sofa', 'modern-fullgrain-leather-sofa',
    'king-wood-upholstered-bed', 'three-door-oak-wardrobe', 'five-tier-oak-library-shelf',
    'solid-oak-6seat-dining-table', 'solid-oak-dining-chair', 'round-stone-cafe-table',
    'library-reading-desk-lamp', 'ergonomic-mesh-office-chair',
    'hp-oak-chair', 'hp-walnut-worktable', 'bathroom-vanity-mirror-cabinet', 'kitchen-induction-range-hood',
    'french-door-stainless-refrigerator', 'front-load-drum-washing-machine', 'two-group-espresso-machine',
    '27-inch-4k-studio-monitor', 'upright-piano-bench', 'travertine-steel-coffee-table',
    'nordic-boucle-accent-chair',
    ]


def _load_mcp():
    spec = importlib.util.spec_from_file_location('df_mcp_pack', MCP_PATH)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _download(url, path, timeout=180):
    if os.path.exists(path) and os.path.getsize(path) > 100:
        return path
    os.makedirs(os.path.dirname(path), exist_ok=True)
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 3DFreeland-ScenePack'})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = r.read()
    with open(path, 'wb') as f:
        f.write(data)
    return path


def _gltf_world_bounds(m, gltf, binb):
    mn = [1e30, 1e30, 1e30]
    mx = [-1e30, -1e30, -1e30]
    meshes = gltf.get('meshes') or []
    for mesh_i, world, ni, node in m.iter_scene_meshes(gltf):
        if mesh_i >= len(meshes):
            continue
        for prim in meshes[mesh_i].get('primitives') or []:
            attrs = prim.get('attributes') or {}
            if 'POSITION' not in attrs:
                continue
            for p in m.read_accessor(gltf, binb, attrs['POSITION']):
                w = m._transform_point(world, p)
                for k in range(3):
                    if w[k] < mn[k]:
                        mn[k] = w[k]
                    if w[k] > mx[k]:
                        mx[k] = w[k]
    if mn[0] > 1e29:
        return [0.0, 0.0, 0.0], [0.0, 0.0, 0.0]
    return mn, mx


def _downscale_images(gltf, binb):
    from PIL import Image
    changed = 0
    for img in gltf.get('images') or []:
        bv_idx = img.get('bufferView')
        if bv_idx is None:
            continue
        bv = gltf['bufferViews'][bv_idx]
        off = bv.get('byteOffset', 0)
        ln = bv.get('byteLength', 0)
        raw = bytes(binb[off:off + ln])
        try:
            im = Image.open(io.BytesIO(raw))
            im.load()
        except Exception:
            continue
        w, h = im.size
        has_alpha = im.mode in ('RGBA', 'LA')
        if has_alpha:
            alpha = im.getchannel('A')
            lo, _ = alpha.getextrema()
            has_alpha = lo < 250
        if max(w, h) > MAX_TEX:
            scale = MAX_TEX / float(max(w, h))
            im = im.resize((max(1, int(round(w * scale))), max(1, int(round(h * scale)))), Image.LANCZOS)
        buf = io.BytesIO()
        if has_alpha:
            im.convert('RGBA').save(buf, format='PNG', optimize=True)
            mime = 'image/png'
        else:
            im.convert('RGB').save(buf, format='JPEG', quality=JPEG_Q, optimize=True)
            mime = 'image/jpeg'
        new = buf.getvalue()
        # append new blob & new bufferView, repoint image
        while len(binb) % 4:
            binb.append(0)
        new_off = len(binb)
        binb.extend(new)
        nbv = {'buffer': 0, 'byteOffset': new_off, 'byteLength': len(new)}
        gltf['bufferViews'].append(nbv)
        img['bufferView'] = len(gltf['bufferViews']) - 1
        img['mimeType'] = mime
        img.pop('uri', None)
        changed += 1
    return changed


def _wrap_root_align(gltf, delta):
    """Wrap the asset scene roots in a parent node translated by delta ([-cx, -min_y, -cz]) so the
    footprint is centered on X/Z and the floor sits at Y=0 (glTF Y-up)."""
    nodes = gltf.setdefault('nodes', [])
    scenes = gltf.setdefault('scenes', [{'nodes': []}])
    si = gltf.get('scene', 0) or 0
    roots = scenes[si].get('nodes') or []
    if not roots:
        return
    wrap = {'name': 'PackAlign', 'children': list(roots), 'translation': [round(delta[0], 5), round(delta[1], 5), round(delta[2], 5)]}
    nodes.append(wrap)
    scenes[si]['nodes'] = [len(nodes) - 1]


def _decode_draco_node(in_path, out_path):
    env = dict(os.environ)
    env['NODE_PATH'] = os.path.join(DECODE_DIR, 'node_modules')
    r = subprocess.run([NODE_BIN, DECODE_SCRIPT, in_path, out_path], capture_output=True, text=True, timeout=600, env=env, cwd=DECODE_DIR if os.path.isdir(DECODE_DIR) else None)
    if r.returncode != 0 or not os.path.exists(out_path):
        raise RuntimeError('draco decode failed: %s' % (r.stderr or r.stdout)[-400:])
    return out_path


def _is_draco(gltf):
    if 'KHR_draco_mesh_compression' in (gltf.get('extensionsUsed') or []):
        return True
    for md in gltf.get('meshes') or []:
        for pr in md.get('primitives') or []:
            if 'KHR_draco_mesh_compression' in (pr.get('extensions') or {}):
                return True
    return False


def _process_one(args):
    aid, url, out_path, cache_path = args
    t0 = time.time()
    m = _load_mcp()
    try:
        _download(url, cache_path)
        data = open(cache_path, 'rb').read()
        gltf, binb = m.parse_glb(data)
        try:
            orig_tris, _orig_verts = m._gltf_prim_stats(gltf)
        except Exception:
            orig_tris = 0
        orig_bytes = len(data)
        st = {}
        draco = _is_draco(gltf)
        if draco:
            decoded_path = cache_path[:-4] + '.decoded.glb'
            if not os.path.exists(decoded_path) or os.path.getmtime(decoded_path) < os.path.getmtime(cache_path):
                _decode_draco_node(cache_path, decoded_path)
            data = open(decoded_path, 'rb').read()
            gltf, binb = m.parse_glb(data)
        if orig_tris > TARGET_TRIS:
            data2, st = m.glb_optimize(data, target_triangles=TARGET_TRIS, keep_textures=True)
            gltf, binb = m.parse_glb(data2)
        imgs = _downscale_images(gltf, binb)
        binb = m._gltf_gc(gltf, binb)
        mn, mx = _gltf_world_bounds(m, gltf, binb)
        dx = -((mn[0] + mx[0]) / 2.0)
        dy = -mn[1]
        dz = -((mn[2] + mx[2]) / 2.0)
        if abs(dx) > 1e-4 or abs(dy) > 1e-4 or abs(dz) > 1e-4:
            _wrap_root_align(gltf, [dx, dy, dz])
        binb = m._gltf_gc(gltf, binb)
        out = m.build_glb(gltf, binb)
        with open(out_path, 'wb') as f:
            f.write(out)
        # validate
        g2, b2 = m.parse_glb(out)
        if out[:4] != b'glTF':
            raise ValueError('bad magic')
        try:
            tris, _tv = m._gltf_prim_stats(g2)
        except Exception:
            tris = 0
        mn2, mx2 = _gltf_world_bounds(m, g2, b2)
        return {
            'id': aid, 'ok': True, 'bytes': len(out), 'triangles': tris, 'orig_triangles': orig_tris,
            'orig_bytes': orig_bytes, 'images': len(g2.get('images') or []), 'materials': len(g2.get('materials') or []),
            'nodes': len(g2.get('nodes') or []), 'bounds_min': [round(v, 3) for v in mn2], 'bounds_max': [round(v, 3) for v in mx2],
            'textures_shrunk': imgs, 'draco_decoded': draco, 'seconds': round(time.time() - t0, 1),
        }
    except Exception as e:
        return {'id': aid, 'ok': False, 'error': '%s: %s' % (type(e).__name__, e), 'seconds': round(time.time() - t0, 1)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--only', default='')
    ap.add_argument('--workers', type=int, default=4)
    ap.add_argument('--serve', action='store_true', help='write pack.json only (no rebuild)')
    a = ap.parse_args()
    assets = json.load(open(ASSETS_PATH, encoding='utf-8'))['assets']
    by_id = {x['id']: x for x in assets}
    ids = [x.strip() for x in a.only.split(',') if x.strip()] or PACK_IDS
    os.makedirs(PACK_DIR, exist_ok=True)
    os.makedirs(CACHE_DIR, exist_ok=True)
    jobs = []
    missing = []
    for aid in ids:
        x = by_id.get(aid)
        if not x or not (x.get('download') or {}).get('web_glb_url'):
            missing.append(aid)
            continue
        jobs.append((aid, x['download']['web_glb_url'], os.path.join(PACK_DIR, aid + '.glb'), os.path.join(CACHE_DIR, aid + '.glb')))
    print('jobs', len(jobs), 'missing', missing)
    results = []
    t0 = time.time()
    if a.workers <= 1:
        for j in jobs:
            r = _process_one(j)
            results.append(r)
            print(('OK  ' if r['ok'] else 'FAIL'), r['id'], r.get('bytes'), r.get('triangles'), r.get('seconds'), r.get('error', ''))
    else:
        with ProcessPoolExecutor(max_workers=a.workers) as ex:
            futs = [ex.submit(_process_one, j) for j in jobs]
            for f in as_completed(futs):
                r = f.result()
                results.append(r)
                print(('OK  ' if r['ok'] else 'FAIL'), r['id'], r.get('bytes'), r.get('triangles'), r.get('seconds'), r.get('error', ''))

    # rebuild pack.json from directory + results
    ok = [r for r in results if r['ok']]
    ok_map = {r['id']: r for r in ok}
    entries = []
    for aid in ids:
        p = os.path.join(PACK_DIR, aid + '.glb')
        if not os.path.exists(p):
            continue
        x = by_id.get(aid, {})
        r = ok_map.get(aid)
        if r is None:
            # existing file from a previous run — measure
            m = _load_mcp()
            data = open(p, 'rb').read()
            g, b = m.parse_glb(data)
            try:
                tris, _tv = m._gltf_prim_stats(g)
            except Exception:
                tris = 0
            r = {'bytes': len(data), 'triangles': tris, 'orig_triangles': (x.get('specs') or {}).get('triangles'), 'orig_bytes': (x.get('specs') or {}).get('web_glb_bytes')}
        entries.append({
            'id': aid,
            'file': 'scene_generator/pack/%s.glb' % aid,
            'bytes': os.path.getsize(p),
            'sha256': hashlib.sha256(open(p, 'rb').read()).hexdigest()[:16],
            'triangles': r.get('triangles'),
            'original': {'triangles': r.get('orig_triangles') or (x.get('specs') or {}).get('triangles'), 'web_glb_bytes': r.get('orig_bytes') or (x.get('specs') or {}).get('web_glb_bytes')},
            'title': (x.get('titles') or {}).get('ko', ''),
            'category': (x.get('category') or {}).get('id', ''),
            'license': (x.get('license') or {}).get('id', 'CC BY 4.0'),
            'page_url': ((x.get('download') or {}).get('page_url') or ''),
            'note': 'Derived web LOD for browser scene composition (<= %d tris, <= %d px textures). Full-quality original: catalog page / GitHub Releases.' % (TARGET_TRIS, MAX_TEX),
        })
    pack = {
        'schema': '3dfreeland.scene-pack/1.0',
        'generated_at': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
        'source_catalog': 'api/v1/assets.json',
        'target_triangles': TARGET_TRIS, 'max_texture_px': MAX_TEX,
        'count': len(entries),
        'total_bytes': sum(e['bytes'] for e in entries),
        'assets': entries,
    }
    with open(os.path.join(PACK_DIR, 'pack.json'), 'w', encoding='utf-8') as f:
        json.dump(pack, f, ensure_ascii=False, separators=(',', ':'))
    print('DONE', len(ok), 'ok', len([r for r in results if not r['ok']]), 'fail', 'total MB', round(pack['total_bytes'] / 1e6, 2), 'in', round(time.time() - t0, 1), 's')
    fails = [r for r in results if not r['ok']]
    if fails:
        for f in fails:
            print('  FAILED', f['id'], f.get('error'))


if __name__ == '__main__':
    main()
