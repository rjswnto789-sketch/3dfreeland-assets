#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""3DFreeland Open 3D Command Engine (Python, standard library only).

Structured command layer over the existing 3DFreeland 3D stack so external AI agents can drive the
real engine with JSON commands or natural language:

    search  create  place  modify  optimize  build_scene  save  export

Reuses scene_generator/scene_generator.py (natural-language scene planner + GLB merger) and the
geometry engine inside mcp/python/3dfreeland_mcp_server.py (GLB/OBJ/STL parse/write, optimize, convert).
The JavaScript twin command_engine/command_engine.mjs has identical command semantics.

CLI:
    python3 command_engine/command_engine.py --project project.json --out-dir out/
    python3 command_engine/command_engine.py "해 질 녘 중세 마을, 우물과 대장간, 나무 4그루" --out-dir out/
"""

import os
import sys
import json
import math
import hashlib
import datetime
import importlib.util

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(HERE)

COMMAND_ENGINE_VERSION = '1.0.0'
COMMAND_SCHEMA = '3dfreeland.command-engine/1.0'
FREELAND_SCHEMA = '3dfreeland.freeland/1.0'
SUBMISSION_SCHEMA = '3dfreeland.submission/1.0'
ENGINE_NAME = '3DFreeland Command Engine'
OPS = ['search', 'create', 'place', 'modify', 'optimize', 'build_scene', 'save', 'export']
PRIMITIVE_SHAPES = ['box', 'sphere', 'cylinder', 'cone', 'torus', 'plane', 'capsule']
RAW_BASE = 'https://raw.githubusercontent.com/rjswnto789-sketch/3dfreeland-assets/main'
DEFAULT_CATALOG_URL = RAW_BASE + '/api/v1/assets.json'
PACK_BASE = RAW_BASE + '/scene_generator/pack'
COMMUNITY_UPLOAD_URL = 'https://hanpan-free-assets.qlxmwhhihpalvhih.chatgpt.site/community/upload/'
COMMUNITY_URL = 'https://hanpan-free-assets.qlxmwhhihpalvhih.chatgpt.site/community/'
COMMAND_PAGE_URL = 'https://hanpan-rest-arcade.blogspot.com/p/ai-3d-command-engine.html'
COORDINATE_SYSTEM = {
    'up': '+Y', 'forward': '+Z', 'unit': 'meter', 'floor_plane': 'y=0 (glTF Y-up; equals Blender z=0)',
    'rotation': 'rotation_deg = [rx, ry, rz] Euler degrees (Y-axis yaw is the common case, e.g. rotation_y)',
}
ATTRIBUTION = '3DFreeland — https://hanpan-rest-arcade.blogspot.com/'
LICENSE_TEXT = 'CC BY 4.0 — 3DFreeland (최건주)'
GEO_PRESETS = {
    'mobile-game': {'target_triangles': 15000}, 'web': {'target_triangles': 30000}, 'vr-ar': {'target_triangles': 45000},
    'pc-game': {'target_triangles': 80000}, 'archviz': {'ratio': 0.5}, 'render': {'ratio': 0.7}, '3d-printing': {'ratio': 1.0, 'weld': True},
}

STOP = set(('게임 게임용 장면 장면을 장면으로 만들어줘 만들어 생성해줘 생성해 구성해줘 구성 배치해줘 배치 좀 하나 몇개 제발 부탁 please make create generate scene build with and the a an of in on to for at by '
            '있는 어울리는 스타일 스타일의 느낌 분위기 분위기의 이하 미만 이상 추천 찾아줘 보여줘 해줘 줘 로서 으로 으로써 free 무료 3d asset assets 모델').split(' '))

_MCP = None
_SG = None


def _load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def mcp_module():
    """Geometry engine from mcp/python/3dfreeland_mcp_server.py (or the installed SDK copy)."""
    global _MCP
    if _MCP is not None:
        return _MCP
    cand = os.path.join(REPO_ROOT, 'mcp', 'python', '3dfreeland_mcp_server.py')
    if os.path.exists(cand):
        _MCP = _load_module('df_command_mcp', cand)
        return _MCP
    try:
        from dfreeland import _server as srv
        _MCP = srv
        return _MCP
    except Exception:
        pass
    # single-file installs (Docker / pip-less): fetch the geometry engine from GitHub raw once and cache it
    import tempfile, urllib.request
    cache_dir = os.path.join(tempfile.gettempdir(), 'df_command_engine')
    os.makedirs(cache_dir, exist_ok=True)
    cache = os.path.join(cache_dir, '3dfreeland_mcp_server.py')
    if not os.path.exists(cache):
        req = urllib.request.Request(RAW_BASE + '/mcp/python/3dfreeland_mcp_server.py', headers={'User-Agent': ENGINE_NAME + '/' + COMMAND_ENGINE_VERSION})
        with urllib.request.urlopen(req, timeout=60) as r, open(cache, 'wb') as f:
            f.write(r.read())
    _MCP = _load_module('df_command_mcp', cache)
    return _MCP


def sg_module():
    """Scene generator from scene_generator/scene_generator.py (or the GitHub raw single file)."""
    global _SG
    if _SG is not None:
        return _SG
    cand = os.path.join(REPO_ROOT, 'scene_generator', 'scene_generator.py')
    if os.path.exists(cand):
        _SG = _load_module('df_command_scene', cand)
        return _SG
    import tempfile, urllib.request
    cache = os.path.join(tempfile.gettempdir(), 'df_command_scene_generator.py')
    if not os.path.exists(cache):
        req = urllib.request.Request(RAW_BASE + '/scene_generator/scene_generator.py', headers={'User-Agent': ENGINE_NAME + '/' + COMMAND_ENGINE_VERSION})
        with urllib.request.urlopen(req, timeout=60) as r, open(cache, 'wb') as f:
            f.write(r.read())
    _SG = _load_module('df_command_scene', cache)
    return _SG


# ---------------------------------------------------------------------------
# small utilities (mirror command_engine.mjs)
# ---------------------------------------------------------------------------
def _num(v, d=0.0):
    try:
        n = float(v)
        return n if math.isfinite(n) else d
    except Exception:
        return d


def r4(v):
    return round(float(v) * 10000.0) / 10000.0 + 0.0


def r6(v):
    return round(float(v) * 1000000.0) / 1000000.0 + 0.0


def slug(text):
    import re
    s = re.sub(r'[^a-z0-9가-힣]+', '-', str(text or 'scene').lower()).strip('-')
    return s[:48] or 'scene'


def now_iso():
    return datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def normalize_op(cmd):
    if not isinstance(cmd, dict):
        return ''
    raw = None
    for k in ('op', 'cmd', 'command', 'action', 'type'):
        if cmd.get(k) is not None:
            raw = cmd.get(k)
            break
    if not raw and cmd.get('name') in OPS:
        raw = cmd.get('name')
    import re
    return re.sub(r'[\s-]+', '_', str(raw or '').strip().lower())


def as_vec3(v, fallback):
    if v is None:
        return list(fallback)
    if isinstance(v, (int, float)):
        return [float(v), float(v), float(v)]
    if isinstance(v, (list, tuple)):
        if len(v) == 2:
            return [_num(v[0]), 0.0, _num(v[1])]
        return [_num(v[0]), _num(v[1]) if len(v) > 1 else 0.0, _num(v[2]) if len(v) > 2 else 0.0]
    if isinstance(v, dict):
        return [_num(v.get('x'), 0.0), _num(v.get('y'), 0.0), _num(v.get('z'), 0.0)]
    return list(fallback)


def as_scale(v):
    if v is None:
        return [1.0, 1.0, 1.0]
    if isinstance(v, (int, float)):
        return [float(v), float(v), float(v)]
    if isinstance(v, (list, tuple)):
        if len(v) == 1:
            s = _num(v[0], 1.0)
            return [s, s, s]
        return [_num(v[0], 1.0), _num(v[1], 1.0) if len(v) > 1 else 1.0, _num(v[2], 1.0) if len(v) > 2 else 1.0]
    return [1.0, 1.0, 1.0]


def as_rotation_deg(cmd):
    if not isinstance(cmd, dict):
        return None
    if cmd.get('rotation_deg') is not None:
        return as_vec3(cmd['rotation_deg'], [0, 0, 0])
    for k in ('rotation_y_deg', 'rotation_y', 'yaw'):
        if cmd.get(k) is not None:
            return [0.0, _num(cmd[k]), 0.0]
    if cmd.get('rotation') is not None:
        if isinstance(cmd['rotation'], (int, float)):
            return [0.0, float(cmd['rotation']), 0.0]
        return as_vec3(cmd['rotation'], [0, 0, 0])
    return None


def parse_color(color, fallback=(0.72, 0.74, 0.78)):
    if color is None:
        return list(fallback)
    if isinstance(color, (list, tuple)) and len(color) >= 3:
        return [min(1.0, _num(color[0])), min(1.0, _num(color[1])), min(1.0, _num(color[2]))]
    s = str(color).strip().lower()
    if s.startswith('#'):
        s = s[1:]
    if len(s) == 3:
        s = ''.join(c * 2 for c in s)
    if len(s) == 6:
        try:
            return [int(s[0:2], 16) / 255.0, int(s[2:4], 16) / 255.0, int(s[4:6], 16) / 255.0]
        except Exception:
            pass
    return list(fallback)


def hex_of(rgb):
    def h(v):
        return '%02x' % max(0, min(255, int(round(v * 255))))
    return '#' + h(rgb[0]) + h(rgb[1]) + h(rgb[2])


def _quat_mul(a, b):
    return [
        a[3] * b[0] + a[0] * b[3] + a[1] * b[2] - a[2] * b[1],
        a[3] * b[1] - a[0] * b[2] + a[1] * b[3] + a[2] * b[0],
        a[3] * b[2] + a[0] * b[1] - a[1] * b[0] + a[2] * b[3],
        a[3] * b[3] - a[0] * b[0] - a[1] * b[1] - a[2] * b[2],
    ]


def _quat_axis(axis, deg):
    h = math.radians(deg) / 2.0
    s, c = math.sin(h), math.cos(h)
    if axis == 'x':
        return [s, 0.0, 0.0, c]
    if axis == 'y':
        return [0.0, s, 0.0, c]
    return [0.0, 0.0, s, c]


def euler_deg_to_quat(rot):
    x, y, z = (rot or [0, 0, 0])
    q = _quat_mul(_quat_mul(_quat_axis('y', y), _quat_axis('x', x)), _quat_axis('z', z))
    l = math.sqrt(q[0] ** 2 + q[1] ** 2 + q[2] ** 2 + q[3] ** 2) or 1.0
    return [q[0] / l, q[1] / l, q[2] / l, q[3] / l]


def _quat_json(rot):
    q = [r6(v) for v in euler_deg_to_quat(rot or [0, 0, 0])]
    if abs(q[1]) > 1e-12 and abs(q[0]) < 1e-12 and abs(q[2]) < 1e-12:
        return [0.0, q[1], 0.0, q[3]]
    if abs(q[0]) < 1e-12 and abs(q[1]) < 1e-12 and abs(q[2]) < 1e-12:
        return None
    return q


def sha256_hex(data):
    return hashlib.sha256(data).hexdigest()


# ---------------------------------------------------------------------------
# primitive meshes (centered at origin, glTF Y-up) — same math as the JS twin
# ---------------------------------------------------------------------------
def box_mesh(sx, sy, sz):
    x, y, z = sx / 2.0, sy / 2.0, sz / 2.0
    faces = [
        ([0, 0, 1], [[-x, -y, z], [x, -y, z], [x, y, z], [-x, y, z]]),
        ([0, 0, -1], [[x, -y, -z], [-x, -y, -z], [-x, y, -z], [x, y, -z]]),
        ([1, 0, 0], [[x, -y, z], [x, -y, -z], [x, y, -z], [x, y, z]]),
        ([-1, 0, 0], [[-x, -y, -z], [-x, -y, z], [-x, y, z], [-x, y, -z]]),
        ([0, 1, 0], [[-x, y, z], [x, y, z], [x, y, -z], [-x, y, -z]]),
        ([0, -1, 0], [[-x, -y, -z], [x, -y, -z], [x, -y, z], [-x, -y, z]]),
    ]
    positions, normals, uvs, indices = [], [], [], []
    for fi, (n, quad) in enumerate(faces):
        b = fi * 4
        for i, p in enumerate(quad):
            positions.append(p); normals.append(n); uvs.append([[0, 0], [1, 0], [1, 1], [0, 1]][i])
        indices += [b, b + 1, b + 2, b, b + 2, b + 3]
    return {'positions': positions, 'normals': normals, 'uvs': uvs, 'indices': indices}


def plane_mesh(sx, sz):
    positions = [[-sx / 2.0, 0.0, -sz / 2.0], [sx / 2.0, 0.0, -sz / 2.0], [-sx / 2.0, 0.0, sz / 2.0], [sx / 2.0, 0.0, sz / 2.0]]
    normals = [[0.0, 1.0, 0.0]] * 4
    uvs = [[0, 1], [1, 1], [0, 0], [1, 0]]
    indices = [0, 2, 1, 1, 2, 3]
    return {'positions': positions, 'normals': normals, 'uvs': uvs, 'indices': indices}


def sphere_mesh(radius, seg=16, rings=12):
    positions, normals, uvs, indices = [], [], [], []
    for iy in range(rings + 1):
        v = iy / rings
        phi = v * math.pi
        for ix in range(seg + 1):
            u = ix / seg
            theta = u * math.pi * 2.0
            nx = math.sin(phi) * math.cos(theta)
            ny = math.cos(phi)
            nz = math.sin(phi) * math.sin(theta)
            positions.append([nx * radius, ny * radius, nz * radius]); normals.append([nx, ny, nz]); uvs.append([u, 1.0 - v])
    row = seg + 1
    for iy in range(rings):
        for ix in range(seg):
            a = iy * row + ix; b = a + 1; c = a + row; d = c + 1
            indices += [a, b, c, b, d, c]
    return {'positions': positions, 'normals': normals, 'uvs': uvs, 'indices': indices}


def cylinder_mesh(radius, height, seg=20, top_radius=None):
    if top_radius is None:
        top_radius = radius
    positions, normals, uvs, indices = [], [], [], []
    hy = height / 2.0
    slope = (radius - top_radius) / (height or 1.0)
    nl = math.hypot(1.0, slope)
    ny = slope / nl
    nr = 1.0 / nl
    for i in range(seg + 1):
        u = i / seg; a = u * math.pi * 2.0
        c, s = math.cos(a), math.sin(a)
        positions.append([c * radius, -hy, s * radius]); normals.append([c * nr, ny, s * nr]); uvs.append([u, 0.0])
        positions.append([c * top_radius, hy, s * top_radius]); normals.append([c * nr, ny, s * nr]); uvs.append([u, 1.0])
    for i in range(seg):
        a = i * 2; b = a + 1; c = a + 2; d = a + 3
        indices += [a, b, c, b, d, c]
    tc = len(positions)
    positions.append([0.0, hy, 0.0]); normals.append([0.0, 1.0, 0.0]); uvs.append([0.5, 0.5])
    for i in range(seg + 1):
        a = (i / seg) * math.pi * 2.0
        positions.append([math.cos(a) * top_radius, hy, math.sin(a) * top_radius]); normals.append([0.0, 1.0, 0.0]); uvs.append([0.5 + math.cos(a) * 0.5, 0.5 + math.sin(a) * 0.5])
    for i in range(seg):
        indices += [tc, tc + 2 + i, tc + 1 + i]
    if radius > 0:
        bc = len(positions)
        positions.append([0.0, -hy, 0.0]); normals.append([0.0, -1.0, 0.0]); uvs.append([0.5, 0.5])
        for i in range(seg + 1):
            a = (i / seg) * math.pi * 2.0
            positions.append([math.cos(a) * radius, -hy, math.sin(a) * radius]); normals.append([0.0, -1.0, 0.0]); uvs.append([0.5 + math.cos(a) * 0.5, 0.5 - math.sin(a) * 0.5])
        for i in range(seg):
            indices += [bc, bc + 1 + i, bc + 2 + i]
    return {'positions': positions, 'normals': normals, 'uvs': uvs, 'indices': indices}


def torus_mesh(R, r, seg=24, tube=12):
    positions, normals, uvs, indices = [], [], [], []
    for i in range(seg + 1):
        u = i / seg; a = u * math.pi * 2.0
        for j in range(tube + 1):
            v = j / tube; b = v * math.pi * 2.0
            nx = math.cos(a) * math.cos(b); ny = math.sin(b); nz = math.sin(a) * math.cos(b)
            positions.append([(R + r * math.cos(b)) * math.cos(a), r * math.sin(b), (R + r * math.cos(b)) * math.sin(a)])
            normals.append([nx, ny, nz]); uvs.append([u, v])
    row = tube + 1
    for i in range(seg):
        for j in range(tube):
            a = i * row + j; b = a + 1; c = a + row; d = c + 1
            indices += [a, c, b, b, c, d]
    return {'positions': positions, 'normals': normals, 'uvs': uvs, 'indices': indices}


def _translate_mesh(m, d):
    return {'positions': [[p[0] + d[0], p[1] + d[1], p[2] + d[2]] for p in m['positions']], 'normals': m['normals'], 'uvs': m['uvs'], 'indices': m['indices']}


def _merge_meshes(meshes):
    positions, normals, uvs, indices = [], [], [], []
    for m in meshes:
        base = len(positions)
        positions += m['positions']; normals += m['normals']; uvs += m['uvs']
        indices += [base + i for i in m['indices']]
    return {'positions': positions, 'normals': normals, 'uvs': uvs, 'indices': indices}


def primitive_mesh(ent):
    shape = str(ent.get('shape') or 'box').lower()
    size = ent.get('size')
    if not (isinstance(size, list) and len(size) >= 3):
        size = None
    if shape == 'box':
        return box_mesh(size[0] if size else 1.0, size[1] if size else 1.0, size[2] if size else 1.0)
    if shape == 'plane':
        sx = size[0] if size else 1.0
        sz = (size[2] if len(size) > 2 else size[1]) if size else 1.0
        return plane_mesh(sx, sz)
    if shape == 'sphere':
        rad = _num(ent.get('radius'), size[0] / 2.0 if size else 0.5)
        return sphere_mesh(rad, 20, 14)
    if shape == 'cylinder':
        rad = _num(ent.get('radius'), size[0] / 2.0 if size else 0.5)
        h = _num(ent.get('height'), size[1] if size else 1.0)
        return cylinder_mesh(rad, h, 20, _num(ent.get('radius_top'), rad))
    if shape == 'cone':
        rad = _num(ent.get('radius'), size[0] / 2.0 if size else 0.5)
        h = _num(ent.get('height'), size[1] if size else 1.0)
        return cylinder_mesh(rad, h, 20, 0.0)
    if shape == 'capsule':
        rad = _num(ent.get('radius'), 0.4)
        h = max(rad * 2.0, _num(ent.get('height'), size[1] if size else 1.6))
        body = cylinder_mesh(rad, h - 2 * rad, 16, rad)
        top = sphere_mesh(rad, 16, 8); bot = sphere_mesh(16 * 0 + rad, 16, 8)
        return _merge_meshes([body, _translate_mesh(top, [0.0, h / 2.0 - rad, 0.0]), _translate_mesh(bot, [0.0, -h / 2.0 + rad, 0.0])])
    if shape == 'torus':
        R = _num(ent.get('radius'), _num(ent.get('major_radius'), 1.0))
        r = _num(ent.get('tube_radius'), _num(ent.get('minor_radius'), max(0.05, R * 0.25)))
        return torus_mesh(R, r, 24, 12)
    raise ValueError('unsupported primitive shape: %s (use: %s)' % (shape, ', '.join(PRIMITIVE_SHAPES)))


def primitive_height(ent):
    shape = str(ent.get('shape') or 'box').lower()
    size = ent.get('size')
    if not (isinstance(size, list) and len(size) >= 3):
        size = None
    if shape == 'box':
        return size[1] if size else 1.0
    if shape == 'plane':
        return 0.0
    if shape == 'sphere':
        return _num(ent.get('radius'), size[0] / 2.0 if size else 0.5) * 2.0
    if shape in ('cylinder', 'cone'):
        return _num(ent.get('height'), size[1] if size else 1.0)
    if shape == 'capsule':
        return max(_num(ent.get('radius'), 0.4) * 2.0, _num(ent.get('height'), size[1] if size else 1.6))
    if shape == 'torus':
        return _num(ent.get('tube_radius'), _num(ent.get('minor_radius'), _num(ent.get('radius'), 1.0) * 0.25)) * 2.0
    return 1.0


# ---------------------------------------------------------------------------
# Catalog search (same scoring as the JS twin)
# ---------------------------------------------------------------------------
def search_catalog(catalog, args=None):
    args = args or {}
    q = str(args.get('query', args.get('q', '')) or '').strip()
    import re
    tokens = [re.sub(r'[()"\'`.,!?]', '', t) for t in re.split(r'[\s,]+', q.lower())]
    tokens = [t for t in tokens if t and t not in STOP]
    category = str(args['category']).lower() if args.get('category') else None
    license_f = str(args['license']).lower() if args.get('license') else None
    fmt = str(args['format']).upper() if args.get('format') else None
    max_tri = _num(args['max_triangles']) if args.get('max_triangles') is not None else None
    usecase = str(args['usecase']).lower() if args.get('usecase') else None
    limit = max(1, min(50, int(_num(args.get('limit', 5), 5))))
    sort = str(args.get('sort') or 'relevance').lower()

    cat_al = {}
    for c in (catalog or {}).get('categories', []) or []:
        for k in (c.get('id'), c.get('ko'), c.get('en')):
            if k:
                cat_al[str(k).lower()] = c.get('id')

    out = []
    for a in (catalog or {}).get('assets', []) or []:
        sp = a.get('specs') or {}
        dm = sp.get('dimensions_m') or {}
        cat = a.get('category') or {}
        t = a.get('titles') or {}
        tri = _num(sp.get('triangles'), 0)
        if max_tri is not None and tri > max_tri:
            continue
        if category:
            want = cat_al.get(category, category)
            if str(cat.get('id') or '').lower() != want and str(cat.get('ko') or '').lower() != category:
                continue
        if license_f:
            lic = a.get('license') or {}
            lid = str(lic.get('id') or '').lower()
            if license_f == 'commercial':
                if not lic.get('commercial'):
                    continue
            else:
                norm = license_f.replace('-', ' ')
                if norm not in lid.replace('-', ' ') and license_f not in lid:
                    continue
        if fmt and fmt not in [str(f).upper() for f in ((a.get('formats') or {}).get('list') or [])]:
            continue
        if usecase:
            ucs = [str(u).lower() for u in (a.get('usecases') or [])]
            if usecase not in ucs and _num((a.get('usecase_scores') or {}).get(usecase), 0) < 50:
                continue
        aid = a.get('id') or ''
        hay = {
            'id': aid.lower().replace('-', ' '),
            'title': ((t.get('ko') or '') + ' ' + (t.get('en') or '')).lower(),
            'tags': ' '.join(a.get('tags') or []).lower(),
            'category': ((cat.get('ko') or '') + ' ' + (cat.get('en') or '') + ' ' + (cat.get('id') or '')).lower(),
            'desc': ((a.get('descriptions') or {}).get('ko') or '').lower()[:600],
        }
        score = 0.0
        hits = 0
        for tok in tokens:
            s = 0
            if tok in hay['id']:
                s += 9
            if tok in hay['title']:
                s += 7
            if tok in hay['tags']:
                s += 5
            if tok in hay['category']:
                s += 3
            if tok in hay['desc']:
                s += 1
            if s > 0:
                hits += 1
                score += s
        if tokens and hits == 0:
            continue
        score += _num((a.get('quality') or {}).get('score'), 0) * 0.05
        if usecase:
            score += _num((a.get('usecase_scores') or {}).get(usecase), 0) * 0.03
        out.append({'a': a, 'score': score, 'hits': hits, 'tri': tri})

    def sk(x):
        if sort == 'quality':
            return -_num((x['a'].get('quality') or {}).get('score'), 0)
        if sort == 'triangles_asc':
            return x['tri']
        if sort == 'triangles_desc':
            return -x['tri']
        if sort == 'newest':
            return str(x['a'].get('updated_at') or '')
        return (-(x['hits'] if tokens else 0), -x['score'], -_num((x['a'].get('quality') or {}).get('score'), 0))

    if sort == 'newest':
        out.sort(key=lambda x: str(x['a'].get('updated_at') or ''), reverse=True)
    else:
        out.sort(key=sk)
    picked = out[:limit]
    results = []
    for x in picked:
        a = x['a']; sp = a.get('specs') or {}; dm = sp.get('dimensions_m') or {}
        dl = a.get('download') or {}
        results.append({
            'id': a['id'], 'title': (a.get('titles') or {}).get('ko') or a['id'], 'title_en': (a.get('titles') or {}).get('en') or '',
            'category': (a.get('category') or {}).get('id') or '', 'category_ko': (a.get('category') or {}).get('ko') or '',
            'dimensions_m': dm, 'triangles': int(_num(sp.get('triangles'), 0)), 'quality': int(_num((a.get('quality') or {}).get('score'), 0)),
            'license': (a.get('license') or {}).get('id') or 'CC BY 4.0', 'formats': (a.get('formats') or {}).get('list') or [],
            'has_web_glb': bool(dl.get('web_glb_url')), 'page_url': dl.get('page_url') or '', 'score': r4(x['score']),
        })
    return {'ok': True, 'query': q, 'count': len(results), 'total_matched': len(out), 'results': results}


# ---------------------------------------------------------------------------
# Scene GLB builder (extends SceneGlbBuilder with primitives + entity transforms + material overrides)
# ---------------------------------------------------------------------------
def _builder_class():
    SG = sg_module()
    M = mcp_module()

    class CommandGlbBuilder(SG.SceneGlbBuilder):
        def __init__(self, name='3DFreeland Command Scene'):
            super().__init__(name)
            self.gltf['asset'] = {'version': '2.0', 'generator': ENGINE_NAME + ' ' + COMMAND_ENGINE_VERSION}
            self.stats = {'entities': 0, 'asset_entities': 0, 'primitive_entities': 0, 'meshes': 0, 'triangles': 0, 'materials': 0, 'images': 0, 'skipped': 0}
            self.missing = []
            self._prim_cache = {}

        def _prim_material(self, color_hex, mat):
            c = parse_color(color_hex)
            mat = mat or {}
            em = parse_color(mat['emissive']) if mat.get('emissive') is not None else None
            opacity = max(0.0, min(1.0, _num(mat.get('opacity'), 1.0))) if mat.get('opacity') is not None else 1.0
            metal = _num(mat.get('metalness'), 0.0) if mat.get('metalness') is not None else 0.0
            rough = _num(mat.get('roughness'), 0.9) if mat.get('roughness') is not None else 0.9
            key = json.dumps([[r4(v) for v in c], metal, rough, opacity, [r4(v) for v in em] if em else None])
            if key in self._prim_cache:
                return self._prim_cache[key]
            pbr = {'baseColorFactor': [r4(c[0]), r4(c[1]), r4(c[2]), r4(opacity)], 'metallicFactor': metal, 'roughnessFactor': rough}
            material = {'name': 'DF_' + hex_of(c)[1:].upper() + ('_A%d' % round(opacity * 100) if opacity < 1 else ''), 'pbrMetallicRoughness': pbr}
            if opacity < 1:
                material['alphaMode'] = 'BLEND'
                material['doubleSided'] = True
            if em:
                material['emissiveFactor'] = [r4(em[0]), r4(em[1]), r4(em[2])]
            self.gltf['materials'].append(material)
            idx = len(self.gltf['materials']) - 1
            self._prim_cache[key] = idx
            return idx

        def _add_node(self, ent, mesh_idx, extras):
            node = {
                'name': ent.get('name') or ent.get('id'), 'mesh': mesh_idx,
                'translation': [r4(v) for v in (ent.get('position') or [0, 0, 0])],
                'scale': [r4(v) for v in (ent.get('scale') or [1, 1, 1])],
                'extras': extras,
            }
            q = _quat_json(ent.get('rotation_deg') or [0, 0, 0])
            if q:
                node['rotation'] = q
            self.gltf['nodes'].append(node)
            self.gltf['scenes'][0]['nodes'].append(len(self.gltf['nodes']) - 1)

        def add_primitive(self, ent):
            m = primitive_mesh(ent)
            pos = [[r4(p[0]), r4(p[1]), r4(p[2])] for p in m['positions']]
            nrm = [[r4(n[0]), r4(n[1]), r4(n[2])] for n in m['normals']]
            pflat = [c for xyz in pos for c in xyz]
            nflat = [c for xyz in nrm for c in xyz]
            xs = [p[0] for p in pos]; ys = [p[1] for p in pos]; zs = [p[2] for p in pos]
            acc_pos = self._add_accessor(pflat, 5126, 'VEC3', len(pos), [[r4(min(xs)), r4(min(ys)), r4(min(zs))], [r4(max(xs)), r4(max(ys)), r4(max(zs))]], 34962)
            acc_nrm = self._add_accessor(nflat, 5126, 'VEC3', len(nrm), None, 34962)
            attrs = {'POSITION': acc_pos, 'NORMAL': acc_nrm}
            if m.get('uvs'):
                uflat = [r4(c) for uv in m['uvs'] for c in uv]
                attrs['TEXCOORD_0'] = self._add_accessor(uflat, 5126, 'VEC2', len(m['uvs']), None, 34962)
            idx = m['indices']
            comp = 5123 if (max(idx) if idx else 0) < 65535 else 5125
            acc_idx = self._add_accessor(idx, comp, 'SCALAR', len(idx), None, 34963)
            mat = ent.get('material') or {}
            color = mat.get('color') or ent.get('color') or '#b0b7be'
            mat_idx = self._prim_material(color, mat)
            self.gltf['meshes'].append({'name': mat.get('name') or ent.get('name'), 'primitives': [{
                'attributes': attrs, 'indices': acc_idx, 'material': mat_idx, 'mode': 4}]})
            self._add_node(ent, len(self.gltf['meshes']) - 1, {
                'entity_id': ent.get('id'), 'kind': 'primitive', 'shape': ent.get('shape'),
                'role': ent.get('role'), 'license': ent.get('license') or 'CC BY 4.0', 'attribution': ATTRIBUTION,
            })
            tris = len(idx) // 3
            self.stats['entities'] += 1; self.stats['primitive_entities'] += 1; self.stats['meshes'] += 1; self.stats['triangles'] += tris

        def add_asset_glb(self, data, placement):
            src_gltf, src_bin = SG.parse_glb_bytes(data)
            if 'KHR_draco_mesh_compression' in (src_gltf.get('extensionsUsed') or []) or 'KHR_draco_mesh_compression' in (src_gltf.get('extensionsRequired') or []):
                raise ValueError('Draco-compressed GLB is not supported for scene merging')
            for ext in src_gltf.get('extensionsUsed', []) or []:
                self.extensions_used.add(ext)
            base_off = len(self.bin)
            self.bin += src_bin
            while len(self.bin) % 4:
                self.bin.append(0)
            g = self.gltf

            bv_base = len(g['bufferViews'])
            for bv in src_gltf.get('bufferViews', []) or []:
                nb = dict(bv); nb['buffer'] = 0; nb['byteOffset'] = int(bv.get('byteOffset', 0)) + base_off
                g['bufferViews'].append(nb)
            acc_base = len(g['accessors'])
            for a in src_gltf.get('accessors', []) or []:
                na = json.loads(json.dumps(a))
                if 'bufferView' in na:
                    na['bufferView'] = na['bufferView'] + bv_base
                g['accessors'].append(na)
            img_base = len(g.get('images', []))
            if src_gltf.get('images'):
                g.setdefault('images', [])
                for im in src_gltf['images']:
                    ni = json.loads(json.dumps(im))
                    if 'bufferView' in ni:
                        ni['bufferView'] = ni['bufferView'] + bv_base
                    g['images'].append(ni)
            smp_base = len(g.get('samplers', []))
            if src_gltf.get('samplers'):
                g.setdefault('samplers', [])
                g['samplers'].extend(json.loads(json.dumps(src_gltf['samplers'])))
            if src_gltf.get('textures'):
                g.setdefault('textures', [])
                for t in src_gltf['textures']:
                    nt = json.loads(json.dumps(t))
                    if isinstance(nt.get('source'), int):
                        nt['source'] += img_base
                    if isinstance(nt.get('sampler'), int):
                        nt['sampler'] += smp_base
                    g['textures'].append(nt)
            mat_base = len(g.get('materials', []))
            override = placement.get('material') or {}
            ov_color = parse_color(override['color']) if override.get('color') is not None else None
            ov_opacity = max(0.0, min(1.0, _num(override.get('opacity'), 1.0))) if override.get('opacity') is not None else None
            ov_em = parse_color(override['emissive']) if override.get('emissive') is not None else None
            if src_gltf.get('materials'):
                g.setdefault('materials', [])
                for m in src_gltf['materials']:
                    nm = json.loads(json.dumps(m))
                    if isinstance(nm.get('name'), str):
                        nm['name'] = (placement.get('asset_id') or '') + '__' + nm['name']
                    pbr = nm.setdefault('pbrMetallicRoughness', {})
                    bc = list(pbr.get('baseColorFactor') or [1.0, 1.0, 1.0, 1.0])
                    while len(bc) < 4:
                        bc.append(1.0)
                    if ov_color is not None:
                        bc[0], bc[1], bc[2] = r4(ov_color[0]), r4(ov_color[1]), r4(ov_color[2])
                        pbr.pop('baseColorTexture', None)
                    if ov_opacity is not None:
                        bc[3] = r4(ov_opacity)
                        if ov_opacity < 1:
                            nm['alphaMode'] = 'BLEND'; nm['doubleSided'] = True
                    pbr['baseColorFactor'] = bc
                    if override.get('metalness') is not None:
                        pbr['metallicFactor'] = _num(override['metalness'], 0.0)
                    if override.get('roughness') is not None:
                        pbr['roughnessFactor'] = _num(override['roughness'], 0.9)
                    if ov_em is not None:
                        nm['emissiveFactor'] = [r4(ov_em[0]), r4(ov_em[1]), r4(ov_em[2])]
                    g['materials'].append(nm)
            mesh_base = len(g.get('meshes', []))
            tris = 0
            for me in src_gltf.get('meshes', []) or []:
                nme = json.loads(json.dumps(me))
                for pr in nme.get('primitives', []) or []:
                    attrs = pr.get('attributes', {})
                    for k in list(attrs.keys()):
                        if isinstance(attrs[k], int):
                            attrs[k] += acc_base
                    if isinstance(pr.get('indices'), int):
                        pr['indices'] += acc_base
                    if isinstance(pr.get('material'), int):
                        pr['material'] += mat_base
                    pr.pop('targets', None)
                    if isinstance(pr.get('indices'), int) and pr['indices'] < len(g['accessors']):
                        tris += int(_num(g['accessors'][pr['indices']].get('count'), 0)) // 3
                g['meshes'].append(nme)
            node_base = len(g.get('nodes', []))
            for nd in src_gltf.get('nodes', []) or []:
                nnd = json.loads(json.dumps(nd))
                if isinstance(nnd.get('mesh'), int):
                    nnd['mesh'] += mesh_base
                if 'children' in nnd:
                    nnd['children'] = [c + node_base for c in nnd['children']]
                nnd.pop('skin', None); nnd.pop('camera', None)
                g['nodes'].append(nnd)
            src_scene = (src_gltf.get('scenes') or [{}])[int(src_gltf.get('scene', 0) or 0)] if src_gltf.get('scenes') else {}
            roots = [r + node_base for r in (src_scene.get('nodes') or [])]
            if not roots:
                child = set()
                for nd in src_gltf.get('nodes', []) or []:
                    for c in nd.get('children', []) or []:
                        child.add(c)
                roots = [i + node_base for i in range(len(src_gltf.get('nodes', []) or [])) if i not in child]
            group = {
                'name': 'Entity__%s__%s' % (placement.get('name') or placement.get('id'), placement.get('asset_id') or 'asset'),
                'children': roots,
                'translation': [r4(v) for v in (placement.get('position') or [0, 0, 0])],
                'scale': [r4(v) for v in (placement.get('scale') or [1, 1, 1])],
                'extras': {
                    'entity_id': placement.get('id'), 'asset_id': placement.get('asset_id'), 'title': placement.get('title'),
                    'license': placement.get('license') or 'CC BY 4.0', 'source': placement.get('page_url'), 'attribution': ATTRIBUTION,
                },
            }
            q = _quat_json(placement.get('rotation_deg') or [0, 0, 0])
            if q:
                group['rotation'] = q
            g['nodes'].append(group)
            g['scenes'][0]['nodes'].append(len(g['nodes']) - 1)
            self.stats['entities'] += 1; self.stats['asset_entities'] += 1; self.stats['meshes'] += len(src_gltf.get('meshes', []) or [])
            self.stats['triangles'] += tris; self.stats['images'] += len(src_gltf.get('images', []) or [])

        def finish(self, extras=None):
            glb = super().finish(extras=extras)
            self.stats['materials'] = len(self.gltf.get('materials', []))
            self.stats['skipped'] = len(self.missing)
            return glb

    return CommandGlbBuilder


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------
class CommandEngine:
    def __init__(self, catalog=None, catalog_url=None, pack_dir=None, pack_base=None, output_dir=None, allow_remote=True):
        self.catalog = catalog
        self.catalog_url = catalog_url or DEFAULT_CATALOG_URL
        self.pack_dir = pack_dir
        self.pack_base = (pack_base or PACK_BASE).rstrip('/')
        self.output_dir = output_dir
        self.allow_remote = allow_remote
        self._catalog_by_id = {}
        if self.catalog:
            self._index_catalog()
        self.pack_index = None
        self.asset_bytes = {}
        self.state = self._empty_state()

    def _empty_state(self):
        return {'name': None, 'seq': 0, 'entities': [], 'log': [], 'scene': None, 'outputs': [], 'last_export': None, 'last_save': None}

    def reset(self):
        self.state = self._empty_state()

    def _index_catalog(self):
        self._catalog_by_id = {a['id']: a for a in (self.catalog or {}).get('assets', []) or []}

    def ensure_catalog(self):
        if self.catalog:
            return self.catalog
        SG = sg_module()
        self.catalog = SG.load_catalog(self.catalog_url)
        self._index_catalog()
        return self.catalog

    def ensure_pack_index(self):
        if self.pack_index is not None:
            return self.pack_index
        SG = sg_module()
        pd = self.pack_dir
        if pd is None:
            cand = os.path.join(REPO_ROOT, 'scene_generator', 'pack')
            if os.path.exists(os.path.join(cand, 'pack.json')):
                pd = cand
        self.pack_index = SG.load_pack_index(pd) if pd else {}
        return self.pack_index

    def _pack_file(self, asset_id):
        if self.pack_dir:
            p = os.path.join(self.pack_dir, asset_id + '.glb')
            if os.path.exists(p):
                with open(p, 'rb') as f:
                    return f.read()
        cand = os.path.join(REPO_ROOT, 'scene_generator', 'pack', asset_id + '.glb')
        if os.path.exists(cand):
            with open(cand, 'rb') as f:
                return f.read()
        return None

    def ensure_entity_bytes(self, ent):
        geo = ent.get('geometry')
        if geo and geo.get('bytes'):
            return geo['bytes']
        aid = ent.get('asset_id')
        if not aid:
            return None
        if aid in self.asset_bytes:
            ent['geometry'] = {'type': 'glb', 'bytes': self.asset_bytes[aid], 'source': 'cache'}
            return self.asset_bytes[aid]
        data = self._pack_file(aid)
        src = 'pack'
        if data is None and self.allow_remote:
            SG = sg_module()
            data = SG.default_pack_loader(aid, self.pack_dir, allow_remote=True)
        if data is None:
            a = self._catalog_by_id.get(aid) or {}
            dl = a.get('download') or {}
            urls = []
            for f in dl.get('github_files') or []:
                if str(f.get('format', '')).upper() == 'GLB' and f.get('url'):
                    urls.append(f['url'])
            if dl.get('web_glb_url'):
                urls.append(dl['web_glb_url'])
            import urllib.request
            for url in urls:
                try:
                    req = urllib.request.Request(url, headers={'User-Agent': ENGINE_NAME + '/' + COMMAND_ENGINE_VERSION})
                    with urllib.request.urlopen(req, timeout=90) as r:
                        b = r.read()
                    if b[:4] == b'glTF':
                        data = b
                        src = 'release' if 'releases/' in url else 'web_glb'
                        break
                except Exception:
                    continue
        if data:
            if data[:4] != b'glTF':
                return None
            self.asset_bytes[aid] = data
            ent['geometry'] = {'type': 'glb', 'bytes': data, 'source': src}
            return data
        return None

    # ------------------------------------------------------------------- entity helpers
    def _next_id(self, prefix='e'):
        self.state['seq'] += 1
        return prefix + str(self.state['seq'])

    def _find_entity(self, ref):
        if ref is None or ref == '':
            return None
        s = str(ref)
        lst = self.state['entities']
        if s == 'last':
            return lst[-1] if lst else None
        for e in lst:
            if e['id'] == s:
                return e
        for e in lst:
            if e['name'] == s:
                return e
        low = s.lower()
        for e in lst:
            if (e.get('name') or '').lower() == low or (e.get('asset_id') or '').lower() == low or (e.get('title') or '').lower() == low:
                return e
        import re
        m = re.match(r'^#(\d+)$', s)
        if m:
            i = int(m.group(1)) - 1
            return lst[i] if 0 <= i < len(lst) else None
        return None

    def _resolve_targets(self, cmd):
        ref = None
        for k in ('target', 'entity', 'id', 'entity_id', 'name'):
            if cmd.get(k) is not None:
                ref = cmd.get(k)
                break
        if ref is None:
            return []
        s = str(ref).lower()
        if s in ('all', 'scene', '*'):
            return list(self.state['entities'])
        if isinstance(cmd.get('targets'), list):
            return [e for e in (self._find_entity(t) for t in cmd['targets']) if e]
        e = self._find_entity(ref)
        return [e] if e else []

    def _footprint(self, ent):
        sc = ent.get('scale') or [1, 1, 1]
        w = d = h = 1.0
        if ent.get('kind') == 'primitive':
            size = ent.get('size')
            shape = str(ent.get('shape') or 'box')
            if shape == 'box' and isinstance(size, list) and len(size) >= 3:
                w, h, d = _num(size[0], 1), _num(size[1], 1), _num(size[2], 1)
            elif shape == 'plane' and isinstance(size, list) and len(size) >= 2:
                w, h, d = _num(size[0], 1), 0.0, _num(size[2] if len(size) > 2 else size[1], 1)
            else:
                rad = _num(ent.get('radius'), 0.5) * 2.0
                w = d = rad; h = primitive_height(ent)
        elif ent.get('dimensions_m'):
            dm = ent['dimensions_m']
            w, d, h = _num(dm.get('x'), 1), _num(dm.get('y'), 1), _num(dm.get('z'), 1)
        w *= abs(sc[0]); d *= abs(sc[2]); h *= abs(sc[1])
        ry = math.radians((ent.get('rotation_deg') or [0, 0, 0])[1] or 0)
        c, s = abs(math.cos(ry)), abs(math.sin(ry))
        return {'hx': (c * w + s * d) / 2.0, 'hz': (s * w + c * d) / 2.0, 'h': h}

    def _auto_place_position(self, w, d, opts=None):
        opts = opts or {}
        margin = _num(opts.get('margin'), 0.5)
        hx = w / 2.0 + margin / 2.0; hz = d / 2.0 + margin / 2.0
        boxes = []
        for e in self.state['entities']:
            if e.get('visible') is False:
                continue
            f = self._footprint(e)
            if f['h'] <= 0.001 and e.get('kind') == 'primitive' and str(e.get('shape')) == 'plane':
                continue
            boxes.append((e['position'][0], e['position'][2], f['hx'] + margin / 2.0, f['hz'] + margin / 2.0))

        def fits(x, z):
            for bx, bz, bhx, bhz in boxes:
                if abs(x - bx) < hx + bhx and abs(z - bz) < hz + bhz:
                    return False
            return True

        if fits(0.0, 0.0):
            return [0.0, 0.0]
        step = 0.5
        for ring in range(1, 81):
            rad = ring * step
            n = max(8, int(round(2 * math.pi * rad / step)))
            for i in range(n):
                a = (i / n) * math.pi * 2.0
                x = round(rad * math.cos(a) / step) * step
                z = round(rad * math.sin(a) / step) * step
                if fits(x, z):
                    return [x, z]
        return [60.0, 60.0]

    def _new_entity(self, partial):
        ent = {
            'id': partial.get('id') or self._next_id('e'),
            'name': partial.get('name') or partial.get('asset_id') or partial.get('shape') or '',
            'kind': partial.get('kind') or ('asset' if partial.get('asset_id') else 'primitive'),
            'asset_id': partial.get('asset_id'), 'title': partial.get('title'),
            'shape': partial.get('shape'), 'size': partial.get('size'),
            'radius': partial.get('radius'), 'height': partial.get('height'),
            'radius_top': partial.get('radius_top'), 'tube_radius': partial.get('tube_radius'),
            'color': partial.get('color'),
            'material': dict({'color': None, 'metalness': None, 'roughness': None, 'opacity': None, 'emissive': None}, **(partial.get('material') or {})),
            'position': [r4(v) for v in (partial.get('position') or [0, 0, 0])],
            'rotation_deg': [r4(v) for v in (partial.get('rotation_deg') or [0, 0, 0])],
            'scale': [r4(v) for v in (partial.get('scale') or [1, 1, 1])],
            'visible': partial.get('visible', True) is not False,
            'role': partial.get('role'), 'license': partial.get('license'), 'page_url': partial.get('page_url'),
            'dimensions_m': partial.get('dimensions_m'), 'geometry': partial.get('geometry'), 'extras': partial.get('extras') or {},
        }
        self.state['entities'].append(ent)
        return ent

    def _entity_summary(self, ent):
        geo = ent.get('geometry') or {}
        out = {k: ent.get(k) for k in ('id', 'name', 'kind', 'asset_id', 'title', 'shape', 'size', 'radius', 'height', 'color', 'material',
                                       'position', 'rotation_deg', 'scale', 'dimensions_m', 'license', 'page_url', 'role', 'visible')}
        out['optimized'] = geo.get('optimized')
        out['geometry_source'] = geo.get('source')
        return out

    def _asset_partial(self, a, cmd, extra=None):
        dm = ((a.get('specs') or {}).get('dimensions_m')) or {}
        dims = {'x': _num(dm.get('x'), 0), 'y': _num(dm.get('y'), 0), 'z': _num(dm.get('z'), 0)}
        rot = as_rotation_deg(cmd) or [0.0, 0.0, 0.0]
        scale = as_scale(cmd.get('scale'))
        p = {
            'kind': 'asset', 'asset_id': a['id'], 'name': cmd.get('name') or a['id'], 'title': (a.get('titles') or {}).get('ko') or a['id'],
            'position': as_vec3(cmd.get('position'), [0, 0, 0]), 'rotation_deg': rot, 'scale': scale,
            'license': (a.get('license') or {}).get('id') or 'CC BY 4.0', 'page_url': (a.get('download') or {}).get('page_url') or '',
            'dimensions_m': dims, 'role': cmd.get('role'),
            'material': dict(cmd['material']) if isinstance(cmd.get('material'), dict) else None,
            'extras': {'title_en': (a.get('titles') or {}).get('en') or '', 'category': (a.get('category') or {}).get('id') or ''},
        }
        if extra:
            p.update(extra)
        return p

    def _pick_asset(self, cmd):
        aid = cmd.get('asset_id') or cmd.get('assetId')
        if aid:
            a = self._catalog_by_id.get(str(aid))
            if not a:
                raise ValueError('asset not found: ' + str(aid))
            return a
        q = None
        for k in ('query', 'q', 'search', 'prompt', 'title'):
            if cmd.get(k):
                q = cmd[k]
                break
        if not q:
            return None
        res = search_catalog(self.catalog, {'query': q, 'category': cmd.get('category'), 'license': cmd.get('license_filter'), 'format': cmd.get('format'),
                                            'usecase': cmd.get('usecase'), 'max_triangles': cmd.get('max_triangles'), 'limit': 10})
        if not res['results']:
            raise ValueError('no catalog asset matched: ' + str(q))
        used = {e.get('asset_id') for e in self.state['entities'] if e.get('asset_id')}
        fresh = next((r for r in res['results'] if r['id'] not in used), None)
        return self._catalog_by_id[(fresh or res['results'][0])['id']]

    # ------------------------------------------------------------------- commands
    def cmd_search(self, cmd):
        self.ensure_catalog()
        return search_catalog(self.catalog, cmd)

    def cmd_create(self, cmd):
        self.ensure_catalog()
        rot = as_rotation_deg(cmd) or [0.0, 0.0, 0.0]
        scale = as_scale(cmd.get('scale'))
        shape = str(cmd['shape']).lower() if cmd.get('shape') else None
        if shape and not (cmd.get('asset_id') or cmd.get('assetId') or cmd.get('query') or cmd.get('q')):
            if shape not in PRIMITIVE_SHAPES:
                raise ValueError('unsupported primitive shape: %s (use: %s)' % (shape, ', '.join(PRIMITIVE_SHAPES)))
            size = None
            if isinstance(cmd.get('size'), list):
                size = [_num(v, 1.0) for v in cmd['size'][:3]]
            elif isinstance(cmd.get('size'), dict):
                size = [_num(cmd['size'].get('x'), 1.0), _num(cmd['size'].get('y'), 1.0), _num(cmd['size'].get('z'), 1.0)]
            partial = {
                'kind': 'primitive', 'shape': shape, 'name': cmd.get('name'), 'size': size,
                'radius': _num(cmd['radius'], 0.5) if cmd.get('radius') is not None else (_num(cmd['radius_x'], 0.5) if cmd.get('radius_x') is not None else None),
                'height': _num(cmd['height'], 1.0) if cmd.get('height') is not None else None,
                'radius_top': _num(cmd['radius_top'], 0.0) if cmd.get('radius_top') is not None else None,
                'tube_radius': _num(cmd['tube_radius'], 0.1) if cmd.get('tube_radius') is not None else None,
                'color': cmd.get('color') or ((cmd.get('material') or {}).get('color') if isinstance(cmd.get('material'), dict) else None) or '#b0b7be',
                'material': dict(cmd['material']) if isinstance(cmd.get('material'), dict) else {},
                'rotation_deg': rot, 'scale': scale, 'role': cmd.get('role') or None, 'license': 'CC BY 4.0', 'position': [0, 0, 0],
            }
            if not partial.get('color'):
                partial['color'] = '#b0b7be'
            ent = self._new_entity(partial)
            base = as_vec3(cmd.get('position'), [0, 0, 0])
            h = primitive_height(ent) * abs(ent['scale'][1])
            ent['position'] = [r4(v) for v in base] if cmd.get('center') else [r4(base[0]), r4(base[1] + h / 2.0), r4(base[2])]
            if cmd.get('auto_place') or cmd.get('auto'):
                w = abs(ent['size'][0] * ent['scale'][0]) if ent.get('size') else 1.0
                d = abs(ent['size'][2] * ent['scale'][2]) if ent.get('size') else 1.0
                x, z = self._auto_place_position(w, d, cmd)
                ent['position'] = [r4(x), ent['position'][1], r4(z)]
            return {'ok': True, 'op': 'create', 'created': self._entity_summary(ent), 'detail': 'primitive ' + shape}

        a = self._pick_asset(cmd)
        if not a:
            raise ValueError('create requires shape (primitive) or asset_id / query (catalog asset)')
        partial = self._asset_partial(a, cmd)
        if not cmd.get('name'):
            partial['name'] = a['id']
        partial['position'] = as_vec3(cmd.get('position'), [0, 0, 0])
        ent = self._new_entity(partial)
        if cmd.get('auto_place') or cmd.get('auto'):
            dm = ent.get('dimensions_m') or {'x': 1, 'y': 1}
            x, z = self._auto_place_position(dm['x'] * ent['scale'][0], dm['y'] * ent['scale'][2], cmd)
            ent['position'] = [r4(x), 0.0, r4(z)]
        return {'ok': True, 'op': 'create', 'created': self._entity_summary(ent), 'detail': 'catalog asset ' + a['id']}

    def cmd_place(self, cmd):
        self.ensure_catalog()
        has_new = bool(cmd.get('asset_id') or cmd.get('assetId') or cmd.get('query') or cmd.get('q') or cmd.get('shape'))
        target = None
        for k in ('target', 'entity', 'entity_id', 'id'):
            if cmd.get(k) is not None:
                target = self._find_entity(cmd[k])
                break
        if target and not has_new:
            return self.cmd_modify(dict(cmd, op='modify', target=target['id']))
        if cmd.get('shape') and not (cmd.get('asset_id') or cmd.get('assetId') or cmd.get('query') or cmd.get('q')):
            r = self.cmd_create(cmd)
            return {'ok': True, 'op': 'place', 'placed': r['created'], 'detail': r['detail']}
        a = self._pick_asset(cmd)
        if not a:
            raise ValueError('place requires asset_id, query or entity target')
        partial = self._asset_partial(a, cmd)
        dm = partial.get('dimensions_m') or {'x': 1, 'y': 1, 'z': 1}
        has_pos = cmd.get('position') is not None
        base = as_vec3(cmd.get('position'), [0, 0, 0]) if has_pos else None
        partial['position'] = base or [0, 0, 0]
        ent = self._new_entity(partial)
        if not has_pos:
            x, z = self._auto_place_position(dm['x'] * ent['scale'][0], dm['y'] * ent['scale'][2], cmd)
            ent['position'] = [r4(x), r4(base[1]) if base else 0.0, r4(z)]
        elif cmd.get('on_ground') is True:
            ent['position'] = [r4(base[0]), 0.0, r4(base[2])]
        return {'ok': True, 'op': 'place', 'placed': self._entity_summary(ent), 'detail': 'catalog asset ' + a['id']}

    def cmd_modify(self, cmd):
        ref = None
        for k in ('target', 'entity', 'entity_id', 'id', 'name'):
            if cmd.get(k) is not None:
                ref = cmd[k]
                break
        if ref is None:
            raise ValueError('modify requires target (entity id or name)')
        targets = self._resolve_targets(cmd)
        if not targets:
            raise ValueError('target entity not found: ' + str(ref))
        rot = as_rotation_deg(cmd)
        changed = []
        for ent in targets:
            fields = []
            if cmd.get('new_name'):
                ent['name'] = str(cmd['new_name']); fields.append('name')
            if cmd.get('position') is not None:
                p = as_vec3(cmd['position'], ent['position'])
                if cmd.get('relative'):
                    ent['position'] = [r4(v + p[i]) for i, v in enumerate(ent['position'])]
                else:
                    ent['position'] = [r4(v) for v in p]
                fields.append('position')
            if cmd.get('move_by') or cmd.get('rotate_by'):
                if cmd.get('move_by'):
                    d = as_vec3(cmd['move_by'], [0, 0, 0])
                    ent['position'] = [r4(v + d[i]) for i, v in enumerate(ent['position'])]
                if cmd.get('rotate_by'):
                    d = as_vec3(cmd['rotate_by'], [0, 0, 0])
                    ent['rotation_deg'] = [r4(v + d[i]) for i, v in enumerate(ent['rotation_deg'])]
                fields.append('relative')
            if rot:
                if cmd.get('relative'):
                    ent['rotation_deg'] = [r4(v + rot[i]) for i, v in enumerate(ent['rotation_deg'])]
                else:
                    ent['rotation_deg'] = [r4(v) for v in rot]
                fields.append('rotation')
            if cmd.get('scale') is not None:
                if cmd.get('relative') and isinstance(cmd['scale'], (int, float)):
                    ent['scale'] = [r4(v * cmd['scale']) for v in ent['scale']]
                else:
                    ent['scale'] = [r4(v) for v in as_scale(cmd['scale'])]
                fields.append('scale')
            if cmd.get('visible') is not None:
                ent['visible'] = bool(cmd['visible']); fields.append('visible')
            if cmd.get('color') is not None:
                ent['material']['color'] = cmd['color']
                if ent['kind'] == 'primitive':
                    ent['color'] = cmd['color']
                fields.append('color')
            if cmd.get('material') is not None:
                m = cmd['material']
                if isinstance(m, str):
                    ent['material']['color'] = m
                    if ent['kind'] == 'primitive':
                        ent['color'] = m
                else:
                    for k in ('color', 'metalness', 'roughness', 'opacity', 'emissive', 'name'):
                        if m.get(k) is not None:
                            ent['material'][k] = m[k]
                    if ent['kind'] == 'primitive' and m.get('color') is not None:
                        ent['color'] = m['color']
                fields.append('material')
            if cmd.get('replace_material'):
                ent['material'] = dict({'color': None, 'metalness': None, 'roughness': None, 'opacity': None, 'emissive': None}, **(cmd.get('material') or {}))
                if ent['kind'] == 'primitive' and ent['material'].get('color'):
                    ent['color'] = ent['material']['color']
                fields.append('replace_material')
            changed.append({'id': ent['id'], 'name': ent['name'], 'fields': fields})
        out = {'ok': True, 'op': 'modify', 'modified': changed}
        if len(targets) == 1:
            out['entity'] = self._entity_summary(targets[0])
        return out

    def cmd_optimize(self, cmd):
        M = mcp_module()
        targets = self._resolve_targets(cmd)
        lst = targets if targets else [e for e in self.state['entities'] if e['kind'] != 'primitive' or e.get('geometry')]
        if not lst:
            raise ValueError('optimize: no target entities')
        preset = str(cmd['preset']).lower() if cmd.get('preset') else None
        if preset and preset not in GEO_PRESETS:
            raise ValueError('unknown optimize preset: %s (use: %s)' % (cmd['preset'], ', '.join(GEO_PRESETS.keys())))
        keep_tex = cmd.get('keep_textures') is not False
        items, total_before = [], 0
        for ent in lst:
            data = self.ensure_entity_bytes(ent)
            if not data:
                items.append((ent, None, 0))
                continue
            try:
                gltf, _bin = M.parse_glb(data)
                tris = int(M._gltf_prim_stats(gltf)[0])
            except Exception:
                tris = 0
            items.append((ent, data, tris))
            total_before += tris
        ratio = max(0.001, min(1.0, _num(cmd['ratio'], 0.5))) if cmd.get('ratio') is not None else None
        target_total = int(_num(cmd['target_triangles'], 0)) if cmd.get('target_triangles') is not None else None
        weld = False
        if preset:
            p = GEO_PRESETS[preset]
            if target_total is None and ratio is None:
                if 'target_triangles' in p:
                    target_total = p['target_triangles']
                if 'ratio' in p:
                    ratio = p['ratio']
            if p.get('weld'):
                weld = True
        if ratio is None and target_total is not None and total_before > 0:
            ratio = max(0.001, min(1.0, float(target_total) / total_before))
        if ratio is None:
            ratio = 0.5
        results = []
        total_after = 0
        for ent, data, tris in items:
            if not data:
                results.append({'id': ent['id'], 'name': ent['name'], 'applied': False, 'note': 'geometry not available (primitive or asset bytes missing)'})
                continue
            try:
                if weld and ratio >= 1.0:
                    out, st = M.optimize_bytes(data, 'glb', preset='3d-printing', keep_textures=keep_tex)
                else:
                    out, st = M.optimize_bytes(data, 'glb', ratio=ratio, keep_textures=keep_tex)
                    if ratio >= 1.0 and not st.get('applied'):
                        total_after += tris
                        results.append({'id': ent['id'], 'name': ent['name'], 'applied': False, 'before_tris': tris, 'after_tris': tris, 'reduction_pct': 0, 'note': '이미 목표 삼각형 수 이하 — 변경 없음'})
                        continue
            except Exception as e:
                results.append({'id': ent['id'], 'name': ent['name'], 'applied': False, 'error': str(e)})
                total_after += tris
                continue
            if out:
                ent['geometry'] = {'type': 'glb', 'bytes': out, 'source': 'optimized', 'optimized': {
                    'before_tris': st.get('before_tris'), 'after_tris': st.get('after_tris'), 'reduction_pct': st.get('reduction_pct'),
                    'bytes_before': st.get('bytes_before'), 'bytes_after': st.get('bytes_after'), 'ratio': st.get('ratio'), 'preset': preset}}
            total_after += int(_num(st.get('after_tris'), tris))
            results.append({'id': ent['id'], 'name': ent['name'], 'applied': bool(st.get('applied')), 'before_tris': st.get('before_tris'), 'after_tris': st.get('after_tris'),
                            'reduction_pct': st.get('reduction_pct'), 'bytes_before': st.get('bytes_before'), 'bytes_after': st.get('bytes_after')})
        return {'ok': True, 'op': 'optimize', 'ratio': r4(ratio), 'targets': results, 'total_before_tris': total_before, 'total_after_tris': total_after,
                'reduction_pct': round(100.0 * (1 - total_after / total_before), 2) if total_before else 0}

    def cmd_build_scene(self, cmd):
        self.ensure_catalog()
        self.ensure_pack_index()
        SG = sg_module()
        prompt = str(cmd.get('prompt', cmd.get('text', cmd.get('query', cmd.get('description', '')))) or '').strip()
        if not prompt:
            raise ValueError('build_scene requires prompt (natural language scene description)')
        preset = cmd.get('preset') or None
        if preset and preset not in SG.PRESETS:
            raise ValueError('unknown preset: %s (use: freeform, %s)' % (preset, ', '.join(SG.PRESET_ORDER)))
        options = {'preset': preset, 'seed': int(cmd['seed']) if cmd.get('seed') is not None else None,
                   'max_assets': int(_num(cmd.get('max_assets'), 18)), 'only_pack': cmd.get('only_pack') is not False,
                   'allow_remote_assets': self.allow_remote}
        res = SG.generate_scene(prompt, options, catalog=self.catalog, pack_index=self.pack_index, include_glb=False, pack_dir=self.pack_dir)
        manifest = res['manifest']
        if cmd.get('clear') is not False:
            self.state['entities'] = []
            self.state['seq'] = 0
        if cmd.get('name') or not self.state.get('name'):
            self.state['name'] = cmd.get('name') or ('3DFreeland Scene — ' + prompt[:40])
        for p in manifest.get('procedural', []):
            is_box = p.get('shape') == 'box'
            mat = p.get('material', 'standard')
            self._new_entity({
                'kind': 'primitive', 'shape': 'box' if is_box else 'cylinder', 'name': p.get('name'),
                'size': p.get('size') if is_box else None, 'radius': None if is_box else p.get('radius'), 'height': None if is_box else p.get('height'),
                'color': p.get('color'),
                'material': {'roughness': 0.12 if mat == 'water' else (0.05 if mat == 'glass' else (0.5 if mat == 'emissive' else 0.9)),
                             'metalness': 0.05 if mat == 'water' else 0.0,
                             'opacity': 0.45 if mat == 'glass' else None, 'emissive': p.get('color') if mat == 'emissive' else None},
                'position': p.get('pos'), 'rotation_deg': [0.0, _num(p.get('rot_y'), 0.0), 0.0], 'scale': [1, 1, 1],
                'role': 'environment', 'license': 'CC BY 4.0', 'extras': {'procedural': True, 'material_preset': mat},
            })
        for a in manifest.get('assets', []):
            dims = a.get('dimensions_m') or {'x': (a.get('footprint_m') or [1, 1])[0], 'y': (a.get('footprint_m') or [1, 1])[1], 'z': a.get('height_m', 1)}
            s = _num(a.get('scale'), 1.0)
            self._new_entity({
                'kind': 'asset', 'asset_id': a['id'], 'name': ((a.get('role') + '_') if a.get('role') else '') + a['id'], 'title': a.get('title'), 'role': a.get('role'),
                'position': a.get('position'), 'rotation_deg': [0.0, _num(a.get('rotation_y_deg'), 0.0), 0.0], 'scale': [s, s, s],
                'license': a.get('license') or 'CC BY 4.0', 'page_url': a.get('page_url') or '', 'dimensions_m': dims,
                'extras': {'title_en': a.get('title_en') or '', 'geometry_source': a.get('geometry_source') or 'pack'},
            })
        self.state['scene'] = {'prompt': manifest['prompt'], 'preset': manifest['preset'], 'seed': manifest['seed'], 'parsed': manifest.get('parsed'),
                               'environment': manifest.get('environment'), 'stats': manifest.get('stats'), 'schema': manifest.get('schema'), 'generator': manifest.get('engine')}
        return {'ok': True, 'op': 'build_scene', 'prompt': manifest['prompt'], 'preset': manifest['preset'], 'seed': manifest['seed'],
                'parsed': manifest.get('parsed'), 'stats': manifest.get('stats'), 'environment': manifest.get('environment'),
                'entity_count': len(self.state['entities']),
                'entities': [{'id': e['id'], 'name': e['name'], 'kind': e['kind'], 'asset_id': e['asset_id'], 'shape': e['shape'], 'position': e['position'],
                              'rotation_y_deg': e['rotation_deg'][1], 'scale': e['scale'][0], 'role': e['role']} for e in self.state['entities']]}

    def _out_path(self, path, filename):
        if path:
            return path
        if self.output_dir:
            os.makedirs(self.output_dir, exist_ok=True)
            return os.path.join(self.output_dir, filename)
        return None

    def _write(self, path, data):
        if not path:
            return None
        d = os.path.dirname(os.path.abspath(path))
        if d:
            os.makedirs(d, exist_ok=True)
        with open(path, 'wb') as f:
            f.write(data if isinstance(data, (bytes, bytearray)) else data.encode('utf-8'))
        return path

    def cmd_save(self, cmd):
        name = cmd.get('name') or self.state.get('name') or '3DFreeland Project'
        consent = cmd.get('consent') or {}
        publish = cmd.get('publish') is True or (consent.get('agreed') is True and cmd.get('submission') is not False)
        if publish and not consent.get('agreed') is True:
            raise ValueError('공개 등록에는 명시적 동의가 필요합니다 — consent: { agreed: true, confirmed_by: "user", statement: "..." } 를 포함하세요. (동의 없이 공개 등록되지 않습니다.)')
        entities = []
        for e in self.state['entities']:
            s = self._entity_summary(e)
            s['extras'] = e.get('extras') or {}
            entities.append(s)
        project = {
            'schema': FREELAND_SCHEMA, 'name': name, 'created_at': now_iso(),
            'engine': {'name': ENGINE_NAME, 'version': COMMAND_ENGINE_VERSION, 'command_schema': COMMAND_SCHEMA},
            'coordinate_system': COORDINATE_SYSTEM, 'scene': self.state.get('scene'), 'entities': entities,
            'commands': [{'index': l['index'], 'op': l['op'], 'ok': l['ok'], 'summary': l['summary']} for l in self.state['log']],
            'stats': {'entity_count': len(entities), 'asset_count': sum(1 for e in entities if e['kind'] == 'asset'), 'primitive_count': sum(1 for e in entities if e['kind'] == 'primitive')},
            'attribution': ATTRIBUTION, 'license': LICENSE_TEXT,
            'consent': {'publication': 'consent_given' if publish else 'not_requested',
                        'statement': str(consent.get('statement') or '사용자가 미리보기를 확인하고 공개 등록에 명시적으로 동의했습니다.') if publish else None,
                        'agreed_at': now_iso() if publish else None},
        }
        pj = json.dumps(project, ensure_ascii=False, indent=2)
        pb = pj.encode('utf-8')
        out = {'ok': True, 'op': 'save', 'schema': FREELAND_SCHEMA, 'name': name, 'freeland': project, 'published': publish,
               'freeland_bytes': len(pb), 'freeland_sha256': sha256_hex(pb)}
        path = self._out_path(cmd.get('path'), slug(name) + '.freeland')
        out['filename'] = os.path.basename(path) if path else slug(name) + '.freeland'
        if path:
            self._write(path, pb)
            out['path'] = path
            self.state['outputs'].append({'op': 'save', 'kind': 'freeland', 'path': path, 'bytes': len(pb)})
        if cmd.get('git') or cmd.get('git_commit'):
            g = cmd.get('git') if isinstance(cmd.get('git'), dict) else (cmd.get('git_commit') if isinstance(cmd.get('git_commit'), dict) else {})
            d = str(g.get('path') or ('projects/' + slug(name))).rstrip('/')
            repo = g.get('repo') or 'rjswnto789-sketch/3dfreeland-assets'
            out['git_commit'] = {
                'repo': repo, 'branch': g.get('branch') or 'main',
                'message': g.get('message') or ('command-engine: add project ' + name + ' (.freeland)'),
                'path': d,
                'files': [{'path': d + '/' + slug(name) + '.freeland', 'sha256': out['freeland_sha256'], 'bytes': len(pb), 'encoding': 'utf-8', 'content': project}],
                'note': '토큰 없이 실행 중 자동 푸시하지 않습니다. GitHub API PUT /repos/{owner}/{repo}/contents/{path} 또는 git apply로 커밋하세요.',
                'api': 'https://api.github.com/repos/' + repo + '/contents/',
            }
        if publish:
            sub, sb = self._build_submission(dict(cmd, consent=consent, name=name))
            out['submission'] = sub
            out['submission_bytes'] = len(sb)
            out['submission_sha256'] = sha256_hex(sb)
            sp = cmd.get('submission_path') or (os.path.join(self.output_dir, slug(name) + '.submission.json') if self.output_dir else None)
            out['submission_filename'] = os.path.basename(sp) if sp else slug(name) + '.submission.json'
            if sp:
                self._write(sp, sb)
                out['submission_path'] = sp
                self.state['outputs'].append({'op': 'save', 'kind': 'submission', 'path': sp, 'bytes': len(sb)})
        self.state['last_save'] = {'name': name, 'schema': FREELAND_SCHEMA, 'freeland_sha256': out['freeland_sha256'], 'published': publish}
        return out

    def _build_submission(self, meta):
        consent = meta.get('consent') or {}
        if consent.get('agreed') is not True:
            raise ValueError('명시적 동의(consent.agreed=true) 없이 공개 등록 JSON을 만들 수 없습니다.')
        name = meta.get('name') or self.state.get('name') or '3DFreeland Project'
        used, seen, source_assets = [], set(), []
        for e in self.state['entities']:
            aid = e.get('asset_id')
            if e['kind'] != 'asset' or not aid or aid in seen:
                continue
            seen.add(aid)
            a = self._catalog_by_id.get(aid) or {}
            source_assets.append({'id': aid, 'title': (a.get('titles') or {}).get('ko') or e.get('title') or aid, 'license': e.get('license') or 'CC BY 4.0',
                                  'page_url': e.get('page_url') or '', 'author': '최건주 (3DFreeland)'})
        try:
            ex = self.build_export({'format': 'glb', 'scene_name': name})
            glb_info = {'bytes': len(ex['bytes']), 'sha256': ex['sha256'], 'triangles': ex['triangles'], 'filename': slug(name) + '.glb'}
        except Exception as e:
            glb_info = {'error': str(e)}
        sc = self.state.get('scene') or {}
        submission = {
            'schema': SUBMISSION_SCHEMA, 'created_at': now_iso(),
            'title': str(meta.get('title') or name)[:100],
            'description': str(meta.get('description') or sc.get('prompt') or '3DFreeland Command Engine으로 생성한 3D 장면')[:600],
            'category': meta.get('category') or '3D 장면 · AI 생성', 'creator': meta.get('creator') or '최건주',
            'license': meta.get('license') or 'CC-BY-4.0', 'attribution': ATTRIBUTION, 'rights_confirmed': True,
            'consent': {'agreed': True, 'confirmed_by': str(consent.get('confirmed_by') or 'user'),
                        'statement': str(consent.get('statement') or '사용자가 미리보기를 확인하고 공개 등록에 명시적으로 동의했습니다.'), 'agreed_at': now_iso()},
            'source_assets': source_assets,
            'source_credits': [{'title': s['title'], 'author': s['author'], 'license': s['license'], 'source_url': s['page_url']} for s in source_assets],
            'glb': glb_info,
            'engine': {'name': ENGINE_NAME, 'version': COMMAND_ENGINE_VERSION, 'prompt': sc.get('prompt'), 'preset': (sc.get('preset') or {}).get('id'), 'seed': sc.get('seed')},
            'publication': {
                'community_upload_url': COMMUNITY_UPLOAD_URL, 'community_url': COMMUNITY_URL,
                'steps': ['내려받은 GLB 파일을 커뮤니티 작품 올리기 페이지에서 선택합니다.', '위 제목·설명·라이선스·출처(CC BY 4.0)를 입력합니다.',
                          'ChatGPT 로그인 후 검토 요청을 제출하면 운영자 검토 뒤 공개됩니다.', '공개된 작품은 api/v1/assets.json·MCP 검색에 cm-* 커뮤니티 에셋으로 다시 노출됩니다.'],
                'requires_login': 'ChatGPT 로그인 (커뮤니티 제출)', 'auto_posted': False,
            },
        }
        return submission, json.dumps(submission, ensure_ascii=False, indent=2).encode('utf-8')

    def build_export(self, cmd=None):
        cmd = cmd or {}
        M = mcp_module()
        fmt = str(cmd.get('format', cmd.get('output_format', 'glb'))).lower().lstrip('.')
        if fmt not in ('glb', 'obj', 'stl'):
            raise ValueError('unsupported export format: %s (use: glb, obj, stl)' % fmt)
        name = cmd.get('scene_name') or self.state.get('name') or '3DFreeland Command Scene'
        B = _builder_class()
        b = B(name)
        errors = []
        for ent in self.state['entities']:
            if ent.get('visible') is False:
                continue
            try:
                if ent['kind'] == 'primitive':
                    b.add_primitive(ent)
                else:
                    data = self.ensure_entity_bytes(ent)
                    if not data:
                        b.missing_assets.append(ent.get('asset_id') or ent.get('name'))
                        errors.append({'id': ent['id'], 'asset_id': ent.get('asset_id'), 'error': 'asset geometry unavailable (not in pack and no release GLB)'})
                        continue
                    b.add_asset_glb(data, ent)
            except Exception as e:
                b.missing_assets.append(ent.get('asset_id') or ent.get('name'))
                errors.append({'id': ent['id'], 'asset_id': ent.get('asset_id'), 'error': str(e)})
        if not b.stats['entities']:
            raise ValueError('export: scene has no exportable entities')
        glb = b.finish(extras={'schema': COMMAND_SCHEMA, 'engine': ENGINE_NAME, 'engine_version': COMMAND_ENGINE_VERSION, 'name': name,
                               'prompt': (self.state.get('scene') or {}).get('prompt'), 'preset': ((self.state.get('scene') or {}).get('preset') or {}).get('id'),
                               'seed': (self.state.get('scene') or {}).get('seed'), 'license': LICENSE_TEXT, 'attribution': ATTRIBUTION,
                               'entities': b.stats['entities'], 'missing_assets': b.missing_assets})
        data = glb
        mtl = None
        info = dict(b.stats)
        if fmt != 'glb':
            conv = M.convert_bytes(glb, 'glb', fmt)
            if isinstance(conv, tuple):
                data = conv[0]
                cinfo = conv[1] if len(conv) > 1 and isinstance(conv[1], dict) else {}
            else:
                data, cinfo = conv, {}
            mtl = cinfo.get('mtl') if isinstance(cinfo, dict) else None
            info['input_glb_bytes'] = len(glb)
        return {'bytes': data, 'mtl': mtl, 'format': fmt, 'sha256': sha256_hex(data), 'triangles': info.get('triangles', 0), 'stats': info, 'missing': b.missing_assets, 'errors': errors}

    def cmd_export(self, cmd):
        ex = self.build_export(cmd)
        stem = slug(os.path.splitext(str(cmd.get('filename') or (self.state.get('name') or '3dfreeland_scene')))[0])
        filename = cmd.get('filename') or (stem + '.' + ex['format'])
        out = {'ok': True, 'op': 'export', 'format': ex['format'], 'bytes': len(ex['bytes']), 'sha256': ex['sha256'], 'triangles': ex['triangles'],
               'stats': ex['stats'], 'filename': filename, 'missing_assets': ex['missing'], 'errors': ex['errors'], 'data': ex['bytes']}
        if ex.get('mtl'):
            out['mtl'] = ex['mtl']
        path = self._out_path(cmd.get('path'), filename)
        if path:
            self._write(path, ex['bytes'])
            out['path'] = path
            if ex.get('mtl'):
                self._write(os.path.splitext(path)[0] + '.mtl', ex['mtl'])
        self.state['outputs'].append({'op': 'export', 'kind': ex['format'], 'filename': out.get('path') or filename, 'bytes': len(ex['bytes']), 'sha256': ex['sha256']})
        self.state['last_export'] = {'format': ex['format'], 'bytes': len(ex['bytes']), 'sha256': ex['sha256'], 'triangles': ex['triangles'], 'filename': out.get('path') or filename}
        return out

    # ------------------------------------------------------------------- natural language -> commands
    def natural_language_to_commands(self, text, options=None):
        import re
        options = options or {}
        t = str(text or '').strip()
        SG = sg_module()
        cmds = [{'op': 'build_scene', 'prompt': t}]
        for pid in SG.PRESETS:
            if pid in t.lower():
                cmds[0]['preset'] = pid
        if re.search(r'(최적화|optimize|lightweight|가볍게|용량 줄)', t, re.I):
            cmds.append({'op': 'optimize', 'target': 'all', 'preset': options.get('optimize_preset') or 'web'})
        fmt = None
        if re.search(r'\bstl\b', t, re.I):
            fmt = 'stl'
        elif re.search(r'\bobj\b', t, re.I):
            fmt = 'obj'
        elif re.search(r'(glb|gltf|내보내|export|다운로드|파일로)', t, re.I):
            fmt = 'glb'
        if fmt or options.get('auto_export', True) is not False:
            cmds.append({'op': 'export', 'format': fmt or options.get('auto_export_format') or 'glb'})
        if re.search(r'(저장|save|\.freeland)', t, re.I):
            cmds.append({'op': 'save'})
        return cmds

    def _parse_input(self, inp):
        if isinstance(inp, str):
            t = inp.strip()
            if t.startswith('{') or t.startswith('['):
                try:
                    inp = json.loads(t)
                except Exception:
                    return 'natural', self.natural_language_to_commands(t)
            else:
                return 'natural', self.natural_language_to_commands(t)
        if isinstance(inp, list):
            return 'json', inp
        if isinstance(inp, dict):
            if isinstance(inp.get('commands'), list):
                if inp.get('name') and not self.state.get('name'):
                    self.state['name'] = str(inp['name'])
                return 'json', inp['commands']
            if inp.get('prompt') is not None and not inp.get('op'):
                cmds = [{'op': 'build_scene', 'prompt': inp['prompt']}]
                for k in ('preset', 'seed', 'max_assets', 'only_pack', 'name', 'clear'):
                    if inp.get(k) is not None:
                        cmds[0][k] = inp[k]
                if inp.get('export') is not False:
                    cmds.append({'op': 'export', 'format': inp.get('export_format') or inp.get('format') or 'glb'})
                return 'json', cmds
            if inp.get('instruction') is not None or inp.get('text') is not None:
                return 'natural', self.natural_language_to_commands(inp.get('instruction') if inp.get('instruction') is not None else inp.get('text'))
            return 'json', [inp]
        raise ValueError('unsupported input: provide a command array, {commands:[...]}, or a natural-language string')

    def execute_command(self, cmd, index=0):
        import time
        op = normalize_op(cmd)
        t0 = time.time()
        try:
            self.ensure_catalog()
            if op == 'search':
                res = self.cmd_search(cmd)
            elif op == 'create':
                res = self.cmd_create(cmd)
            elif op == 'place':
                res = self.cmd_place(cmd)
            elif op == 'modify':
                res = self.cmd_modify(cmd)
            elif op == 'optimize':
                res = self.cmd_optimize(cmd)
            elif op in ('build_scene', 'build', 'generate_scene'):
                res = self.cmd_build_scene(cmd)
            elif op in ('save', 'save_project'):
                res = self.cmd_save(cmd)
            elif op in ('export', 'export_scene'):
                res = self.cmd_export(cmd)
            else:
                raise ValueError('unknown command op: "%s" (supported: %s)' % (op, ', '.join(OPS)))
            res = dict({'index': index, 'op': op}, **res)
            res['ok'] = res.get('ok', True) is not False
        except Exception as e:
            res = {'index': index, 'op': op, 'ok': False, 'error': '%s: %s' % (type(e).__name__, e) if not str(e) else str(e)}
        res['elapsed_ms'] = int((time.time() - t0) * 1000)
        summary = ('ERROR: ' + res['error']) if res['ok'] is False else summarize_result(op, res)
        res['summary'] = summary
        self.state['log'].append({'index': index, 'op': op, 'ok': res['ok'] is not False, 'summary': summary, 'at': now_iso()})
        return res

    def run(self, inp, options=None):
        options = options or {}
        kind, cmds = self._parse_input(inp)
        stop_on_error = options.get('stop_on_error') is True
        results = []
        for i, c in enumerate(cmds):
            r = self.execute_command(c, i)
            # binary payload is returned separately from the JSON-serializable summary
            results.append(r)
            if r.get('ok') is False and stop_on_error:
                break
        executed = sum(1 for r in results if r.get('ok') is not False)
        failed = len(results) - executed
        clean = []
        for r in results:
            rr = {k: v for k, v in r.items() if k not in ('data', 'mtl')}
            if isinstance(r.get('data'), (bytes, bytearray)):
                rr['data_bytes'] = len(r['data'])
            clean.append(rr)
        scene = self.state.get('scene')
        out = {
            'ok': failed == 0, 'schema': COMMAND_SCHEMA, 'engine': {'name': ENGINE_NAME, 'version': COMMAND_ENGINE_VERSION}, 'input_kind': kind,
            'executed': executed, 'failed': failed, 'results': clean,
            'state': {
                'name': self.state.get('name') or '3DFreeland Project', 'entity_count': len(self.state['entities']),
                'assets': sum(1 for e in self.state['entities'] if e['kind'] == 'asset'),
                'primitives': sum(1 for e in self.state['entities'] if e['kind'] == 'primitive'),
                'entities': [self._entity_summary(e) for e in self.state['entities']] if options.get('return_entities') else None,
                'scene': {'prompt': scene.get('prompt'), 'preset': (scene.get('preset') or {}).get('id'), 'seed': scene.get('seed'), 'stats': scene.get('stats')} if scene else None,
                'outputs': self.state['outputs'], 'last_export': self.state.get('last_export'), 'last_save': self.state.get('last_save'),
            },
        }
        return out


def summarize_result(op, res):
    if not res:
        return ''
    if op == 'search':
        return '%d results%s' % (res.get('count') or 0, (': ' + ', '.join(x['id'] for x in res.get('results', [])[:3])) if res.get('results') else '')
    if op in ('create', 'place'):
        ent = res.get('created') or res.get('placed')
        if ent:
            return '%s %s @ %s' % (ent.get('id'), ent.get('asset_id') or ent.get('shape'), json.dumps(ent.get('position')))
        return res.get('detail') or 'ok'
    if op == 'modify':
        return ' '.join('%s[%s]' % (m['id'], ','.join(m['fields'])) for m in res.get('modified', []))
    if op == 'optimize':
        return 'tris %s → %s (%s%%)' % (res.get('total_before_tris'), res.get('total_after_tris'), res.get('reduction_pct'))
    if op == 'build_scene':
        pr = res.get('preset')
        pr = pr.get('id') if isinstance(pr, dict) else pr
        return '%s seed %s, %s entities, %s' % (pr, res.get('seed'), res.get('entity_count'), json.dumps((res.get('stats') or {}).get('bounds')))
    if op == 'export':
        return '%s %s bytes, %s tris%s' % (res.get('format'), res.get('bytes'), res.get('triangles'), (' → ' + res['path']) if res.get('path') else '')
    if op == 'save':
        return '%s "%s"%s' % (res.get('schema'), res.get('name'), ' (consent-given submission included)' if res.get('published') else '')
    return 'ok'


def _cli():
    import argparse
    ap = argparse.ArgumentParser(description='3DFreeland Open 3D Command Engine (JSON commands / natural language -> GLB/OBJ/STL/.freeland)')
    ap.add_argument('instruction', nargs='?', help='natural-language scene prompt or JSON command sequence')
    ap.add_argument('--project', help='project JSON file {name, commands:[...]} or [ ... ]')
    ap.add_argument('--out-dir', default=None, help='output directory for export/save files')
    ap.add_argument('--format', default=None, help='export format for natural language mode (glb|obj|stl)')
    ap.add_argument('--return-entities', action='store_true')
    args = ap.parse_args()
    eng = CommandEngine(output_dir=args.out_dir)
    if args.project:
        with open(args.project, encoding='utf-8') as f:
            data = json.load(f)
        if args.out_dir and isinstance(data, dict) and isinstance(data.get('commands'), list):
            for c in data['commands']:
                if isinstance(c, dict) and c.get('op') == 'export' and not c.get('path') and c.get('filename') is None:
                    c['path'] = os.path.join(args.out_dir, '%s.%s' % (slug(data.get('name') or 'scene'), c.get('format') or 'glb'))
                if isinstance(c, dict) and c.get('op') == 'save' and not c.get('path'):
                    c['path'] = os.path.join(args.out_dir, slug(c.get('name') or data.get('name') or 'scene') + '.freeland')
        res = eng.run(data, {'return_entities': args.return_entities})
    else:
        text = args.instruction
        if not text:
            ap.error('provide an instruction or --project')
        opts = {}
        if args.format:
            opts['auto_export_format'] = args.format
        cmds = eng.natural_language_to_commands(text, opts)
        if args.out_dir:
            for c in cmds:
                if c['op'] == 'export':
                    c['path'] = os.path.join(args.out_dir, 'scene.' + c['format'])
                if c['op'] == 'save':
                    c['path'] = os.path.join(args.out_dir, 'scene.freeland')
        res = eng.run(cmds, {'return_entities': args.return_entities})
    print(json.dumps(res, ensure_ascii=False, indent=2))
    sys.exit(0 if res.get('ok') else 1)


if __name__ == '__main__':
    _cli()
