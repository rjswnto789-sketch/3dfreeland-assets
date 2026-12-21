# AUTO-GENERATED from mcp/python/3dfreeland_mcp_server.py by scripts/sync_core.py — do not edit here.
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""3DFreeland AI Agent Asset Network — MCP server v2.1.0 (Python 3.9+, standard library only).

Transports:
  stdio                python3 3dfreeland_mcp_server.py
  Streamable HTTP      python3 3dfreeland_mcp_server.py --http --port 8787   (POST /mcp)
  legacy HTTP+SSE      GET /sse  ->  POST /messages?sessionId=...

Tools (9):
  search_3d_assets, get_3d_asset, get_ready_to_use_asset, batch_get_3d_assets,
  convert_3d_model, optimize_3d_model, repair_3d_model, check_3d_license,
  generate_3d_scene   (자연어 -> 카탈로그 에셋 자동 배치 + 절차적 환경 -> 실제 .glb + 배치 매니페스트)

Data: https://raw.githubusercontent.com/rjswnto789-sketch/3dfreeland-assets/main/api/v1/assets.json
Override with env DF_ASSETS_URL (URL or local file path).
"""
import sys, os, json, re, math, io, struct, time, uuid, queue, difflib, tempfile, argparse, urllib.request, urllib.parse, urllib.error, base64
from http.server import BaseHTTPRequestHandler, HTTPServer
from socketserver import ThreadingMixIn

SERVER_NAME = '3dfreeland-assets'
SERVER_TITLE = '3DFreeland AI Agent Asset Network'
SERVER_VERSION = '2.2.0'
PROTOCOL = '2025-06-18'
SUPPORTED_PROTOCOLS = ('2024-11-05', '2025-03-26', '2025-06-18')
DEFAULT_ASSETS_URL = 'https://raw.githubusercontent.com/rjswnto789-sketch/3dfreeland-assets/main/api/v1/assets.json'
RAW_BASE = 'https://raw.githubusercontent.com/rjswnto789-sketch/3dfreeland-assets/main'
REPO_URL = 'https://github.com/rjswnto789-sketch/3dfreeland-assets'
CC_BY_URL = 'https://creativecommons.org/licenses/by/4.0/'

# ---------------------------------------------------------------------------
# Vocabulary / parsing helpers
# ---------------------------------------------------------------------------
SYNONYM_GROUPS = [
    ['냉장고', 'refrigerator', 'fridge'], ['주방', 'kitchen'], ['가전', 'appliance', 'appliances'],
    ['그릴', 'grill', 'bbq', 'barbecue', '바비큐', '바베큐'], ['야외', 'outdoor', 'outside', 'patio', 'garden', '정원', '캠핑', 'camping'],
    ['의자', 'chair', 'seat'], ['테이블', 'table', 'desk'], ['소파', 'sofa', 'couch'], ['침대', 'bed'],
    ['책장', 'bookshelf', 'shelf', '선반'], ['수납', 'cabinet', 'wardrobe', '옷장'], ['조명', 'lamp', 'light', '랜턴', 'lantern', '등', 'lighting'],
    ['문', 'door'], ['창', 'window'], ['계단', 'stairs', 'staircase'], ['집', 'house', 'home'], ['건물', 'building', 'architecture'],
    ['나무', 'tree', 'wood', 'timber'], ['바위', 'rock', 'stone', 'boulder'], ['풀', 'grass', 'plant', '식물'],
    ['우주', 'space', 'sci-fi', 'scifi', 'sf'], ['로봇', 'robot'], ['선박', 'ship', 'boat', '배'], ['우주선', 'spacecraft', 'spaceship'],
    ['차', 'car', 'vehicle', '자동차'], ['기차', 'train'], ['비행기', 'airplane', 'plane'], ['무기', 'weapon', 'sword', '칼', '검'],
    ['상자', 'box', 'crate', 'chest', '보물'], ['화분', 'planter', 'pot'], ['시계', 'clock', 'watch'],
    ['카메라', 'camera'], ['커피', 'coffee', 'espresso'], ['프린터', 'printer'], ['모니터', 'monitor'], ['세탁기', 'washing', 'washer'],
    ['에어컨', 'air conditioner', 'aircon'], ['청소기', 'vacuum'], ['오디오', 'audio', 'speaker', '스피커'], ['악기', 'instrument', 'guitar', '드럼', 'drum', '피아노', 'piano'],
    ['욕실', 'bathroom', '화장실', 'toilet', '변기'], ['싱크대', 'sink'], ['샤워', 'shower'], ['욕조', 'bathtub'],
    ['책상', 'desk', 'table'], ['옷장', 'wardrobe', 'closet'], ['서랍', 'drawer', 'dresser'], ['거울', 'mirror'],
    ['냉동고', 'freezer'], ['오븐', 'oven'], ['렌지', 'range', 'stove'], ['전자레인지', 'microwave'], ['토스터', 'toaster'],
    ['도로', 'road', 'street'], ['다리', 'bridge'], ['등대', 'lighthouse'], ['성', 'castle'], ['탑', 'tower'],
    ['기계', 'machine'], ['공구', 'tool'], ['드론', 'drone'], ['자전거', 'bicycle', 'bike'], ['오토바이', 'motorcycle'],
    ['음식', 'food'], ['케이크', 'cake'], ['피자', 'pizza'], ['빵', 'bread', 'bakery'], ['과일', 'fruit'], ['채소', 'vegetable'],
    ['캐릭터', 'character'], ['동물', 'animal'], ['사람', 'person', 'human'], ['로켓', 'rocket'], ['위성', 'satellite', 'antenna'],
    ['텐트', 'tent'], ['모닥불', 'campfire', 'fire'], ['가방', 'bag', 'backpack'], ['신발', 'shoe'], ['시계탑', 'clock tower'],
]
SYN = {}
for _grp in SYNONYM_GROUPS:
    for _w in _grp:
        SYN.setdefault(_w.lower(), set()).update(g.lower() for g in _grp)

STOP = set('''게임용 게임 에 for with and the a an of in on to or by under below over max maximum up 이하 미만 이상 이하의 트라이 트라이의 삼각형 삼각형수 폴리곤 폴리 모델 모델용 3d asset assets model models free 무료 please 추천 찾아줘 보여줘 해줘 줘 로서 으로 으로써 at cc0 cc cc-by sa by-sa cc-by-4.0 4.0 용도 좋은 저렴 가벼운 가벼운거 작은 큰 정말 좀 하나 몇개 제발'''.split())

USECASE_HINTS = {
    'mobile-game': ['mobile', '모바일', '핸드폰', '폰게임', 'android', 'ios', '안드로이드', '스마트폰'],
    'pc-game': ['pc', '콘솔', 'console', 'steam', '스팀', '데스크톱', '유니티', 'unity', '언리얼', 'unreal', 'godot', '고도'],
    'web': ['web', '웹', 'webgl', '웹게임', '브라우저', 'three.js', 'threejs', 'three', '쓰리js'],
    'vr-ar': ['vr', 'ar', 'xr', 'mr', '메타버스', 'metaverse', '메타', '퀘스트', 'quest'],
    'archviz': ['archviz', '건축시각화', '아키비즈', '인테리어', 'interior', '건축 시각화', '시각화'],
    'render': ['render', 'rendering', '렌더링', '렌더', '시네마틱', 'cinematic', '블렌더', 'blender'],
    '3d-printing': ['3d printing', '3d print', '3d프린팅', '3d 프린팅', '프린팅', 'printing', 'print', 'stl', '출력'],
}
PREFERRED_FORMATS = {
    'web': ['GLB'], 'threejs': ['GLB'], 'three': ['GLB'], 'vr-ar': ['GLB'], 'mobile-game': ['GLB'], 'game': ['GLB'],
    'pc-game': ['FBX', 'GLB'], 'unity': ['FBX', 'GLB'], 'unreal': ['FBX', 'GLB'], 'godot': ['GLB', 'FBX'],
    'blender': ['BLEND', 'GLB'], 'archviz': ['BLEND', 'FBX', 'GLB'], 'render': ['BLEND', 'GLB'],
    '3d-printing': ['STL'], 'printing': ['STL'], '3d-print': ['STL'],
}
FORMAT_ORDER = ['GLB', 'GLTF', 'FBX', 'OBJ', 'BLEND', 'STL', 'MTL', 'TEXTURE_2K', 'COMPLETE']
PRESETS = {
    'mobile-game': {'target_triangles': 15000, 'note': '모바일 실시간 렌더링용 — 약 1.5만 삼각형 목표'},
    'web': {'target_triangles': 30000, 'note': '웹·WebGL 실시간용 — 약 3만 삼각형 목표'},
    'vr-ar': {'target_triangles': 45000, 'note': 'VR·AR 60fps용 — 약 4.5만 삼각형 목표'},
    'pc-game': {'target_triangles': 80000, 'note': 'PC·콘솔 게임용 — 약 8만 삼각형 목표'},
    'archviz': {'ratio': 0.5, 'note': '건축 시각화용 — 원본 삼각형의 50%'},
    'render': {'ratio': 0.7, 'note': '렌더·시네마틱용 — 원본 삼각형의 70%'},
    '3d-printing': {'ratio': 1.0, 'weld': True, 'note': '3D 프린팅용 — 감소 없이 용접·정리만'},
}
MODULE_SPECS = {
    'web': '웹/WebGL·three.js: web GLB 존재 + web 용도',
    'threejs': '웹/WebGL·three.js: web GLB 존재',
    'unity': 'Unity: FBX 또는 GLB 포함',
    'unreal': 'Unreal Engine: FBX 또는 GLB 포함',
    'godot': 'Godot: GLB 포함',
    'blender': 'Blender: .blend 원본 포함',
    'archviz': '건축 시각화: archviz 용도 점수 70 이상',
    'mobile': '모바일 게임: mobile-game 용도 점수 55 이상',
    'vr': 'VR/AR: vr-ar 용도 점수 70 이상',
    '3d-printing': '3D 프린팅: STL 포함',
    'printing': '3D 프린팅: STL 포함',
    'pbr-2k': '2K PBR 텍스처 세트 포함',
    '2k-pbr': '2K PBR 텍스처 세트 포함',
    'rigged': '리깅(rigged) 포함',
}


def _norm(s):
    return (s or '').lower()


def _strip_particle(tok):
    for suf in ('에서는', '으로는', '에서', '으로', '까지', '부터', '에게', '한테', '처럼', '보다', '을', '를', '이', '가', '은', '는', '의', '에', '로', '와', '과', '도', '만'):
        if len(tok) > len(suf) + 1 and tok.endswith(suf):
            return tok[:-len(suf)]
    return tok


def _expand(tokens):
    exp = {}
    for t in tokens:
        variants = set(SYN.get(t, {t}))
        variants.add(t)
        exp[t] = variants
    return exp


def _parse_query(q, usecase=None):
    text = q or ''
    low = _norm(text)
    parsed = {'max_triangles': None, 'license': None, 'usecases': [], 'tokens': [], 'raw': text}
    m = re.search(r'(\d+(?:\.\d+)?)\s*만', low)
    if m:
        parsed['max_triangles'] = int(float(m.group(1)) * 10000)
    if parsed['max_triangles'] is None:
        m = re.search(r'(\d[\d,]*(?:\.\d+)?)\s*(k|천)\s*(?:tri|tris|triangle|triangles|폴리|삼각형|개)?', low)
        if m:
            parsed['max_triangles'] = int(float(m.group(1).replace(',', '')) * 1000)
    if parsed['max_triangles'] is None:
        m = re.search(r'(\d[\d,]{2,})\s*(?:tri|tris|triangle|triangles|삼각형)', low)
        if m:
            parsed['max_triangles'] = int(m.group(1).replace(',', ''))
    if parsed['max_triangles'] is None:
        m = re.search(r'(?:under|below|max|<=|<|이하)\s*(\d[\d,]{2,})', low)
        if m:
            parsed['max_triangles'] = int(m.group(1).replace(',', ''))
    if re.search(r'cc\s*[-‑]?\s*by\s*[-‑]?\s*sa', low):
        parsed['license'] = 'CC BY-SA'
    elif re.search(r'cc\s*[-‑]?\s*by|ccby|씨씨비와이', low):
        parsed['license'] = 'CC BY'
    elif 'cc0' in low or '퍼블릭 도메인' in low or 'public domain' in low:
        parsed['license'] = 'CC0'
    if re.search(r'상업(?:적)?\s*(?:사용|이용)?\s*(?:가능|허용|ok)?', low) and not parsed['license']:
        parsed['license'] = 'commercial'
    uc_hint_words = set()
    for uc, hints in USECASE_HINTS.items():
        for h in hints:
            uc_hint_words.add(h.lower())
    for uc, hints in USECASE_HINTS.items():
        for h in hints:
            if h in low:
                if uc not in parsed['usecases']:
                    parsed['usecases'].append(uc)
                break
    if usecase:
        uc = _canon_usecase(usecase)
        if uc and uc not in parsed['usecases']:
            parsed['usecases'].append(uc)
    raw_tokens = re.findall(r'[0-9a-zA-Z가-힣]+', low)
    toks = []
    for t in raw_tokens:
        if t.isdigit():
            continue
        if t in uc_hint_words or t in STOP or len(t) < 2:
            continue
        if re.fullmatch(r'\d+', t) and int(t) >= 1000:
            continue  # triangle numbers already parsed
        t2 = _strip_particle(t)
        if len(t2) >= 2 and t2 not in STOP and t2 not in toks:
            toks.append(t2)
    parsed['tokens'] = toks[:8]
    return parsed


def _canon_usecase(u):
    if not u:
        return None
    u = u.lower().strip()
    aliases = {'mobile': 'mobile-game', 'mobile_game': 'mobile-game', 'pc': 'pc-game', 'game': 'pc-game',
               'threejs': 'web', 'three': 'web', 'webar': 'vr-ar', 'vr': 'vr-ar', 'ar': 'vr-ar', 'xr': 'vr-ar',
               'arch': 'archviz', 'printing': '3d-printing', '3dprinting': '3d-printing', 'print': '3d-printing',
               'cinematic': 'render', 'blender': 'render'}
    return aliases.get(u, u)


def _canon_category(c):
    if not c:
        return None
    return c.strip().lower()


# ---------------------------------------------------------------------------
# Data access
# ---------------------------------------------------------------------------
_DATA_CACHE = {}


def load_data(url=None, timeout=30):
    url = url or os.environ.get('DF_ASSETS_URL', DEFAULT_ASSETS_URL)
    key = url
    if key in _DATA_CACHE:
        return _DATA_CACHE[key]
    if os.path.exists(url):
        raw = open(url, 'rb').read()
    else:
        req = urllib.request.Request(url, headers={'User-Agent': '3dfreeland-mcp/%s' % SERVER_VERSION})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read()
    d = json.loads(raw.decode('utf-8'))
    idx = {'data': d, 'by_id': {a['id']: a for a in d.get('assets', [])}, 'url': url}
    cats = {}
    for c in d.get('categories', []):
        for k in (c.get('id'), c.get('ko'), c.get('en')):
            if k:
                cats[k.lower()] = c.get('id')
    idx['cat_lookup'] = cats
    _DATA_CACHE[key] = idx
    return idx


def _a_dims(a):
    dm = a.get('specs', {}).get('dimensions_m') or {}
    if not dm:
        return None
    return [round(float(dm.get('x') or 0), 3), round(float(dm.get('y') or 0), 3), round(float(dm.get('z') or 0), 3)]


def _a_fmt_short(a):
    fl = a.get('formats', {}).get('list') or []
    return [f for f in fl if f in ('GLB', 'FBX', 'OBJ', 'STL', 'BLEND', 'GLTF')]


def _a_web_glb(a):
    return (a.get('download') or {}).get('web_glb_url')


def _a_page(a):
    return (a.get('download') or {}).get('page_url')


def _a_tri(a):
    t = (a.get('specs') or {}).get('triangles')
    return int(t) if isinstance(t, (int, float)) else None


def _a_quality(a):
    return int((a.get('quality') or {}).get('score') or 0)


def _a_license_id(a):
    return ((a.get('license') or {}).get('id') or 'CC BY 4.0')


def _a_commercial(a):
    lic = a.get('license') or {}
    c = lic.get('commercial')
    if c is None:
        c = str(lic.get('id', '')).upper().startswith('CC BY')
    return bool(c)


def _compact(a):
    dm = _a_dims(a)
    return {
        'id': a['id'], 'name': a['titles']['ko'], 'name_en': a['titles']['en'],
        'category': a['category']['ko'], 'triangles': _a_tri(a),
        'dim_m': dm, 'quality': _a_quality(a), 'formats': _a_fmt_short(a),
        'license': _a_license_id(a), 'usecases': (a.get('usecases') or [])[:4],
        'glb': _a_web_glb(a), 'page': _a_page(a),
    }


def _asset_files(a):
    return (a.get('download') or {}).get('github_files') or []


def _asset_attr(a):
    lic = a.get('license') or {}
    author = a.get('author') or '최건주 (3DFreeland)'
    lid = lic.get('id') or 'CC BY 4.0'
    title = a['titles']['ko']
    url = lic.get('url') or CC_BY_URL
    page = _a_page(a) or ''
    extra = (lic.get('attribution') or '').strip()
    credit = '"%s" by %s — %s (%s)' % (title, author, lid, url)
    if extra and extra not in ('3DFreeland',):
        credit += ' · ' + extra
    credit += ' · source: ' + page
    return credit


# ---------------------------------------------------------------------------
# Search engine
# ---------------------------------------------------------------------------
def _score_asset(a, tokens, expansions, usecases, query_low=''):
    title = (a['titles']['ko'] + ' ' + a['titles']['en']).lower()
    tags = ' '.join(a.get('tags') or []).lower()
    aid = a['id'].lower()
    cat = ' '.join([a['category'].get('ko', ''), a['category'].get('en', ''), a['category'].get('id', '')]).lower()
    desc = _norm(a.get('descriptions', {}).get('ko', ''))
    score = 0.0
    matched = 0
    matched_tokens = []
    for t in tokens:
        variants = expansions.get(t, {t})
        hit = False
        for v in variants:
            if v in title:
                score += 8
                hit = True
            if v and v in tags:
                score += 6
                hit = True
            if v and v in aid:
                score += 4
                hit = True
            if v and v in cat:
                score += 3
                hit = True
        if not hit:
            for v in variants:
                if len(v) >= 2 and v in desc:
                    score += 1
                    hit = True
                    break
        if hit:
            matched += 1
            matched_tokens.append(t)
            score += 2
    if query_low and len(query_low) >= 3 and query_low in (title + ' ' + tags):
        score += 10
    q = _a_quality(a)
    score += q * 0.05
    for uc in usecases:
        us = (a.get('usecase_scores') or {}).get(uc)
        if us is not None:
            score += float(us) * 0.35
    if q >= 90:
        score += 1
    return score, matched, matched_tokens


def _match_category(a, cat_filter, cat_lookup):
    if not cat_filter:
        return True
    cf = cat_filter.strip().lower()
    cid = cat_lookup.get(cf, cf)
    ac = a['category']
    return cid in (ac.get('id'), _norm(ac.get('ko')), _norm(ac.get('en'))) or cf in (_norm(ac.get('ko')), _norm(ac.get('en')), ac.get('id'))


def _match_license(a, lic_filter):
    if not lic_filter:
        return True
    lf = lic_filter.strip().lower().replace('-', ' ').replace('_', ' ')
    if lf in ('commercial', '상업', '상업용', '상업적 이용', '상업적이용'):
        return _a_commercial(a)
    if lf in ('open', 'free', '무료'):
        return _a_commercial(a)
    lid = _a_license_id(a).lower().replace('-', ' ')
    if 'by sa' in lf or 'by-sa' in lf or 'bysa' in lf:
        return 'by sa' in lid
    if lf in ('cc by', 'ccby', 'cc by 4.0', 'cc by 4'):
        return lid.startswith('cc by 4') or lid.startswith('cc by 4.0')
    if lf == 'cc0':
        return 'cc0' in lid
    return lf in lid


def _match_format(a, fmt_filter):
    if not fmt_filter:
        return True
    ff = fmt_filter.strip().upper()
    fm = a.get('formats') or {}
    fl = [x.upper() for x in (fm.get('list') or [])]
    extras = [x.upper() for x in (fm.get('extras') or [])]
    if ff == 'GLTF' and 'GLB' in fl:
        return True
    if ff == 'MTL':
        return 'OBJ' in fl
    return ff in fl or ff in extras


def _match_module_spec(a, spec):
    if not spec:
        return True
    s = spec.strip().lower()
    fm = a.get('formats') or {}
    fl = [x.upper() for x in (fm.get('list') or [])]
    us = a.get('usecase_scores') or {}
    if s in ('web', 'threejs', 'three', 'webgl'):
        return bool(_a_web_glb(a)) and ('GLB' in fl)
    if s == 'unity':
        return 'FBX' in fl or 'GLB' in fl
    if s == 'unreal':
        return 'FBX' in fl or 'GLB' in fl
    if s == 'godot':
        return 'GLB' in fl
    if s == 'blender':
        return 'BLEND' in fl
    if s == 'archviz':
        return (us.get('archviz') or 0) >= 70
    if s == 'mobile':
        return (us.get('mobile-game') or 0) >= 55
    if s == 'vr':
        return (us.get('vr-ar') or 0) >= 70
    if s in ('3d-printing', 'printing'):
        return 'STL' in fl
    if s in ('pbr-2k', '2k-pbr', '2k', 'pbr'):
        res = str((a.get('specs') or {}).get('texture_resolution') or '').upper()
        return res in ('2K', '4K')
    if s == 'rigged':
        return bool((a.get('specs') or {}).get('rigged'))
    return True


def _did_you_mean(tokens, data):
    vocab = set()
    for a in data['assets']:
        vocab.add(_norm(a['id'].split('-')[0]))
        for w in re.findall(r'[0-9a-zA-Z가-힣]+', _norm(a['titles']['ko'] + ' ' + a['titles']['en'])):
            if len(w) >= 2:
                vocab.add(w)
        for t in a.get('tags') or []:
            for w in re.findall(r'[0-9a-zA-Z가-힣]+', _norm(t)):
                if len(w) >= 2:
                    vocab.add(w)
    out = {}
    for t in tokens:
        if t in vocab:
            continue
        cut = 0.62 if len(t) <= 3 else 0.72
        m = difflib.get_close_matches(t, vocab, n=1, cutoff=cut)
        if m:
            out[t] = m[0]
    return out


def _search_core(idx, args, relax_level=0):
    """relax_level: 0 strict, 1 drop max_triangles/format/license, 2 drop tokens (category/usecase only)."""
    data = idx['data']
    q = args.get('query') or ''
    usecase_arg = args.get('usecase')
    parsed = _parse_query(q, usecase=usecase_arg)
    tokens = parsed['tokens']
    query_low = q.strip().lower()
    usecases = parsed['usecases']
    limits = []
    if usecase_arg:
        uc = _canon_usecase(usecase_arg)
        if uc:
            limits.append(uc)
    for uc in usecases:
        if uc not in limits:
            limits.append(uc)
    max_tri = args.get('max_triangles')
    if max_tri is None:
        max_tri = parsed['max_triangles']
    license_f = args.get('license') or parsed['license']
    cat_f = args.get('category')
    fmt_f = args.get('format')
    mod_f = args.get('module_spec')
    if relax_level >= 1:
        max_tri = None
        fmt_f = None
        mod_f = None
        license_f = None
    expansions = _expand(tokens)
    rows = []
    for a in data['assets']:
        if not _match_category(a, cat_f, idx['cat_lookup']):
            continue
        if not _match_license(a, license_f):
            continue
        if not _match_format(a, fmt_f):
            continue
        if not _match_module_spec(a, mod_f):
            continue
        if max_tri is not None and (_a_tri(a) is None or _a_tri(a) > max_tri):
            continue
        if usecase_arg and _canon_usecase(usecase_arg):
            pass  # usecase is a ranking signal, not a hard filter (matches manifest note)
        score, matched, mtoks = _score_asset(a, tokens, expansions, limits, query_low)
        if relax_level < 2 and tokens and matched == 0:
            continue
        rows.append((score, matched, mtoks, a))
    sort = (args.get('sort') or 'relevance').lower()
    if sort == 'quality':
        rows.sort(key=lambda r: (-_a_quality(r[3]), -r[0]))
    elif sort == 'triangles_asc':
        rows.sort(key=lambda r: (_a_tri(r[3]) if _a_tri(r[3]) is not None else 1 << 60, -_a_quality(r[3])))
    elif sort == 'triangles_desc':
        rows.sort(key=lambda r: (-(_a_tri(r[3]) or 0), -_a_quality(r[3])))
    elif sort == 'newest':
        rows.sort(key=lambda r: (r[3].get('updated_at') or '', -r[0]), reverse=True)
    else:
        if usecase_arg or parsed['usecases']:
            rows.sort(key=lambda r: (-r[0], -_a_quality(r[3])))
        else:
            rows.sort(key=lambda r: (-(r[0] - _a_quality(r[3]) * 0.05), -_a_quality(r[3])))
    return rows, parsed, limits, tokens


def tool_search(idx, args):
    data = idx['data']
    limit = int(args.get('limit') or 6)
    limit = max(1, min(limit, 30))
    rows, parsed, limits, tokens = _search_core(idx, args, 0)
    filters = {k: args.get(k) for k in ('category', 'license', 'format', 'module_spec', 'usecase', 'max_triangles') if args.get(k)}
    out = {'query': args.get('query') or '', 'count': 0, 'total_matches': len(rows), 'results': []}
    if filters:
        out['filters'] = filters
    if parsed['max_triangles'] is not None:
        out['parsed_max_triangles'] = parsed['max_triangles']
    if parsed['usecases'] and 'usecase' not in filters:
        out['parsed_usecase'] = parsed['usecases']

    def _rows_to_results(rws):
        res = []
        for score, matched, mtoks, a in rws[:limit]:
            c = _compact(a)
            if tokens:
                c['match'] = mtoks
            res.append(c)
        return res

    if rows:
        out['results'] = _rows_to_results(rows)
        out['count'] = len(out['results'])
        return out

    # --- search failure -> automatic similar alternatives ---
    out['fallback'] = True
    dym = _did_you_mean(tokens, data) if tokens else {}
    if dym:
        new_q = (args.get('query') or '')
        for k, v in dym.items():
            new_q = re.sub(re.escape(k), v, new_q, flags=re.I)
        args2 = dict(args)
        args2['query'] = new_q
        rows2, parsed2, _l2, tokens2 = _search_core(idx, args2, 0)
        if rows2:
            out['results'] = _rows_to_results(rows2)
            out['count'] = len(out['results'])
            out['total_matches'] = len(rows2)
            out['did_you_mean'] = dym
            out['corrected_query'] = new_q
            out['hint'] = '정확히 일치하는 검색어가 없어 철자를 교정(%s → %s)해 검색했습니다.' % (', '.join(dym.keys()), ', '.join(dym.values()))
            return out
    suggestions = []
    seen = set()

    def _collect(rws, why):
        for score, matched, mtoks, a in rws:
            if a['id'] in seen:
                continue
            seen.add(a['id'])
            c = _compact(a)
            c['suggested_because'] = why
            suggestions.append(c)

    relaxed = None
    r1, _p, _l, _t = _search_core(idx, args, 1)
    if r1:
        _collect(r1, 'filters_relaxed')
        dropped1 = [k for k in ('max_triangles', 'format', 'module_spec', 'license') if filters.get(k)]
        relaxed = {'level': 1, 'dropped': dropped1}
    if len(suggestions) < 3:
        r2, _p, _l, _t = _search_core(idx, args, 2)
        if r2:
            _collect(r2, 'query_or_filters_relaxed')
            relaxed = {'level': 2, 'dropped': ['query_tokens'] + list(filters.keys())}
    if not suggestions:
        cat_f = args.get('category')
        pool = [a for a in data['assets'] if _match_category(a, cat_f, idx['cat_lookup'])] or data['assets']
        uc = _canon_usecase(args.get('usecase')) or (parsed['usecases'][0] if parsed['usecases'] else None)
        pool.sort(key=lambda a: (-_a_quality(a), -((a.get('usecase_scores') or {}).get(uc or '', 0))))
        for a in pool:
            c = _compact(a)
            c['suggested_because'] = 'top_quality'
            suggestions.append(c)
            if len(suggestions) >= 5:
                break
        relaxed = {'level': 3, 'dropped': ['query_tokens'] + list(filters.keys())}
    out['suggestions'] = suggestions[:5]
    if relaxed:
        out['relaxed'] = relaxed
    if dym:
        out['did_you_mean'] = dym
    out['hint'] = '정확히 일치하는 에셋이 없어 유사 대체 모델을 suggestions에 제안했습니다. suggestions에서 고르거나 filters를 완화해 다시 검색하세요.'
    return out


def tool_get(idx, args):
    aid = (args.get('id') or args.get('asset_id') or '').strip()
    if not aid:
        return {'error': 'id is required', 'hint': 'search_3d_assets로 id를 먼저 찾으세요.'}
    a = idx['by_id'].get(aid)
    if not a:
        near = difflib.get_close_matches(aid, list(idx['by_id'].keys()), n=5, cutoff=0.5)
        return {'error': 'asset not found: %s' % aid, 'did_you_mean': near, 'hint': 'search_3d_assets로 검색하거나 did_you_mean의 id를 사용하세요.'}
    sp = a.get('specs') or {}
    dl = a.get('download') or {}
    files = []
    for f in _asset_files(a):
        files.append({'format': f.get('format'), 'filename': f.get('filename'), 'bytes': f.get('bytes'),
                      'sha256': f.get('sha256'), 'url': f.get('url'), 'description': f.get('description')})
    rel = dl.get('github_release') or {}
    desc_ko = (a.get('descriptions') or {}).get('ko') or ''
    desc_en = (a.get('descriptions') or {}).get('en') or ''
    max_desc = int(args.get('max_description_chars') or 700)
    out = {
        'id': a['id'],
        'name': a['titles']['ko'], 'name_en': a['titles']['en'],
        'category': a['category'],
        'license': {
            'id': _a_license_id(a), 'url': (a.get('license') or {}).get('url') or CC_BY_URL,
            'commercial': _a_commercial(a), 'redistribution': (a.get('license') or {}).get('redistribution'),
            'attribution': _asset_attr(a),
        },
        'specs': {
            'dimensions_m': sp.get('dimensions_m'), 'units': sp.get('units') or 'meter',
            'axes': sp.get('axes') or 'X = width, Y = depth, Z = height (Blender Z-up)',
            'origin': '바닥면 Min Z = 0, 원점은 제작 시 중심 정렬(에셋별 상이). glTF/GLB는 Y-up, OBJ/STL/BLEND는 Z-up.',
            'triangles': sp.get('triangles'), 'vertices': sp.get('vertices'), 'meshes': sp.get('meshes'), 'objects': sp.get('objects'),
            'materials': sp.get('materials'), 'texture_resolution': sp.get('texture_resolution'),
            'texture_sets_count': sp.get('texture_sets_count'), 'texture_sets': (sp.get('texture_sets') or [])[:16],
            'rigged': sp.get('rigged'), 'animations': sp.get('animations') or [],
            'web_glb_bytes': sp.get('web_glb_bytes'),
        },
        'quality': a.get('quality'),
        'usecases': a.get('usecases') or [], 'usecase_scores': a.get('usecase_scores') or {},
        'formats': a.get('formats') or {},
        'download': {
            'page_url': dl.get('page_url'), 'web_glb_url': dl.get('web_glb_url'),
            'preview_image_url': (a.get('preview') or {}).get('image_url'),
            'viewer_url': (a.get('preview') or {}).get('viewer_url'),
            'release_tag': rel.get('tag'), 'release_url': rel.get('url') or dl.get('github_release_url'),
            'files': files,
        },
        'tags': (a.get('tags') or [])[:16],
        'description_ko': desc_ko[:max_desc] + ('…' if len(desc_ko) > max_desc else ''),
        'description_en': desc_en[:400] + ('…' if len(desc_en) > 400 else ''),
        'attribution_text': _asset_attr(a),
        'updated_at': a.get('updated_at'),
    }
    if args.get('similar'):
        rows = []
        for b in idx['data']['assets']:
            if b['id'] == a['id']:
                continue
            s = 0
            if b['category'].get('id') == a['category'].get('id'):
                s += 3
            ta = set(a.get('tags') or [])
            s += len(ta & set(b.get('tags') or []))
            if s >= 4:
                rows.append((s, b))
        rows.sort(key=lambda r: (-r[0], -_a_quality(r[1])))
        out['similar'] = [_compact(b) for _, b in rows[:5]]
    return out


def _find_file(a, fmt):
    fmt = fmt.upper()
    for f in _asset_files(a):
        if (f.get('format') or '').upper() == fmt:
            return f
    return None


def _pick_format(a, usecase, want):
    fl = [x.upper() for x in (a.get('formats') or {}).get('list') or []]
    extras = [x.upper() for x in (a.get('formats') or {}).get('extras') or []]
    avail = fl + extras
    if want:
        w = want.strip().upper()
        if w == 'GLTF' and 'GLTF' not in avail and 'GLB' in avail:
            return 'GLB', 'GLTF 요청 → GLB(GLTF 바이너리)로 대체'
        if w in avail or (w == 'GLB' and _a_web_glb(a)):
            return w, None
        for p in ('GLB', 'STL', 'FBX', 'OBJ', 'BLEND'):
            if p in avail:
                return p, '요청 포맷 %s 없음 → %s로 대체' % (w, p)
        return 'GLB', '%s 포맷 없음' % w
    pref = PREFERRED_FORMATS.get((usecase or '').lower(), ['GLB', 'STL', 'FBX', 'BLEND', 'OBJ'])
    for p in pref:
        if p in avail:
            return p, None
    if _a_web_glb(a):
        return 'GLB', '요청 용도(%s)의 %s 포맷이 없어 GLB로 대체합니다.' % (usecase, '/'.join(pref))
    return (avail[0] if avail else 'GLB'), '요청 용도의 포맷이 없어 기본 포맷 사용'


def _choose_download(a, fmt, usecase=None):
    """returns dict(url, kind, sha256, bytes, filename, label, alternatives[])"""
    fmt = fmt.upper()
    dl = a.get('download') or {}
    alts = []
    web_glb = dl.get('web_glb_url')
    f = _find_file(a, fmt)
    primary = None
    if fmt == 'GLB' and (usecase or '').lower() in ('web', 'threejs', 'three', 'vr-ar', 'mobile-game', None, '') and web_glb:
        primary = {'url': web_glb, 'kind': 'web_glb', 'label': '웹 최적화 WebGL 프리뷰 GLB (경량, 브라우저 실시간용)',
                   'sha256': None, 'bytes': (a.get('specs') or {}).get('web_glb_bytes'), 'filename': a['id'] + '.glb'}
    if primary is None and f:
        primary = {'url': f.get('url'), 'kind': 'release', 'label': '%s 원본 (GitHub Releases)' % fmt,
                   'sha256': f.get('sha256'), 'bytes': f.get('bytes'), 'filename': f.get('filename')}
    if primary is None and fmt == 'GLB' and web_glb:
        primary = {'url': web_glb, 'kind': 'web_glb', 'label': '웹 GLB (브라우저용)', 'sha256': None,
                   'bytes': (a.get('specs') or {}).get('web_glb_bytes'), 'filename': a['id'] + '.glb'}
    if primary is None:
        complete = _find_file(a, 'COMPLETE')
        if complete:
            primary = {'url': complete.get('url'), 'kind': 'release_complete', 'label': '통합 키트 ZIP (모든 포맷)',
                       'sha256': complete.get('sha256'), 'bytes': complete.get('bytes'), 'filename': complete.get('filename')}
    if primary is None:
        primary = {'url': dl.get('page_url'), 'kind': 'page', 'label': '에셋 페이지 (직링크 없음)', 'sha256': None, 'bytes': None, 'filename': None}
    if web_glb and primary['url'] != web_glb:
        alts.append({'url': web_glb, 'kind': 'web_glb', 'label': '웹 GLB (브라우저 미리보기/WebGL용)'})
    for ff in _asset_files(a):
        if ff.get('url') != primary['url']:
            alts.append({'url': ff.get('url'), 'kind': 'release', 'format': ff.get('format'), 'bytes': ff.get('bytes'), 'sha256': ff.get('sha256'), 'label': ff.get('description') or ff.get('format')})
    if dl.get('page_url') and dl.get('page_url') != primary['url']:
        alts.append({'url': dl.get('page_url'), 'kind': 'page', 'label': '에셋 페이지'})
    primary['alternatives'] = alts[:8]
    return primary


def _snippet_for(fmt, dl, a, usecase):
    fmt = fmt.upper()
    url = dl.get('url')
    name = a['id']
    snips = {}
    if fmt == 'GLB':
        snips['threejs'] = (
            "import * as THREE from 'three';\n"
            "import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';\n"
            "const loader = new GLTFLoader();\n"
            "loader.load('%s', (gltf) => {\n"
            "  gltf.scene.traverse((o) => { if (o.isMesh) { o.castShadow = true; o.receiveShadow = true; } });\n"
            "  scene.add(gltf.scene); // 원본 치수: %s m (X×Y×Z, Z-up → three.js Y-up)\n"
            "});\n"
        ) % (url, _a_dims(a))
        snips['blender'] = "import bpy\nbpy.ops.import_scene.gltf(filepath='%s.glb')\n" % name
        snips['python_trimesh'] = "import trimesh\nscene = trimesh.load('%s.glb')\nprint(scene.bounds, scene.units)\n" % name
        snips['curl'] = "curl -fsSL -o %s.glb '%s'\n" % (name, url)
    elif fmt in ('FBX', 'OBJ', 'BLEND'):
        ext = fmt.lower()
        snips['curl'] = "curl -fsSL -o %s.%s '%s'\n" % (name, ext, url)
        if fmt == 'BLEND':
            snips['blender'] = "import bpy\nbpy.ops.wm.open_mainfile(filepath='%s.blend')\n" % name
        elif fmt == 'FBX':
            snips['blender'] = "import bpy\nbpy.ops.import_scene.fbx(filepath='%s.fbx')\n" % name
        else:
            snips['blender'] = "import bpy\nbpy.ops.wm.obj_import(filepath='%s.obj')\n" % name
    elif fmt == 'STL':
        snips['curl'] = "curl -fsSL -o %s.stl '%s'\n" % (name, url)
        snips['python_trimesh'] = "import trimesh\nmesh = trimesh.load('%s.stl')\nprint(mesh.bounds, mesh.is_watertight)\n" % name
        snips['slicer'] = 'Cura / PrusaSlicer / Bambu Studio에서 %s.stl 열고 mm 단위 그대로 슬라이스하세요.' % name
    snips['attribution'] = _asset_attr(a)
    return snips


def tool_ready(idx, args):
    q = args.get('query') or ''
    usecase = args.get('usecase')
    if not q and args.get('asset_id'):
        g = tool_get(idx, {'id': args.get('asset_id')})
        if 'error' in g:
            return g
        a = idx['by_id'][g['id']]
        search_meta = {'picked_by': 'asset_id'}
        fallback = False
    else:
        uc = args.get('usecase')
        if not uc and q:
            p0 = _parse_query(q)
            if p0['usecases']:
                uc = p0['usecases'][0]
        auto_pref = PREFERRED_FORMATS.get((uc or '').lower(), [None])[0]
        base = {'query': q, 'usecase': args.get('usecase'), 'license': args.get('license'),
                'max_triangles': args.get('max_triangles'), 'module_spec': args.get('module_spec'), 'limit': 3}
        s = None
        if auto_pref:
            s = tool_search(idx, dict(base, format=auto_pref))
        if not s or not s.get('results'):
            s = tool_search(idx, dict(base, format=args.get('format')))
        if not s.get('results'):
            sug = s.get('suggestions') or []
            if not sug:
                return {'error': 'no asset found for query', 'query': q, 'hint': '검색어를 바꾸거나 module_spec filter를 빼고 다시 시도하세요.'}
            a = idx['by_id'][sug[0]['id']]
            fallback = True
        else:
            a = idx['by_id'][s['results'][0]['id']]
            fallback = bool(s.get('fallback'))
        search_meta = {'picked_by': 'search', 'candidates': [r['id'] for r in (s.get('results') or s.get('suggestions') or [])][:3]}
        usecase = uc
    fmt, fmt_note = _pick_format(a, usecase, args.get('format'))
    dl = _choose_download(a, fmt, usecase)
    snips = _snippet_for(fmt, dl, a, usecase)
    out = {
        'asset': _compact(a),
        'chosen_format': fmt,
        'download_url': dl.get('url'),
        'download_kind': dl.get('kind'),
        'sha256': dl.get('sha256'),
        'bytes': dl.get('bytes'),
        'filename': dl.get('filename'),
        'usecase': usecase,
        'format_note': fmt_note,
        'alternatives': dl.get('alternatives'),
        'license': {'id': _a_license_id(a), 'url': (a.get('license') or {}).get('url') or CC_BY_URL,
                    'commercial': _a_commercial(a), 'attribution_text': _asset_attr(a)},
        'usage_snippets': snips,
        'specs': {'dimensions_m': _a_dims(a), 'triangles': _a_tri(a),
                  'axes': (a.get('specs') or {}).get('axes') or 'X = width, Y = depth, Z = height (Blender Z-up)'},
        'next_options': [
            "convert_3d_model(input_path=..., output_format='obj'|'stl'|'glb') 로 포맷 변환",
            "optimize_3d_model(input_path=..., preset='%s') 로 최적화" % (usecase or 'web'),
            "repair_3d_model(input_path=..., floor_to_zero=True) 로 정리",
            'check_3d_license(asset_id=%r) 로 표기 문구 생성' % a['id'],
        ],
        'ready': True,
        'fallback': fallback,
        'search_meta': search_meta,
    }
    if (usecase or '').lower() in ('3d-printing', 'printing', '3d-print') and fmt != 'STL':
        out['warning'] = '이 에셋에는 STL 파일이 없어 3D 프린팅에 바로 쓰기 어렵습니다. search_3d_assets(query=..., format="STL")로 STL 포함 에셋을 찾으세요.'
    return out


def tool_batch(idx, args):
    ids = args.get('ids') or []
    if isinstance(ids, str):
        ids = [x.strip() for x in ids.split(',') if x.strip()]
    items = []
    not_found = []
    query_meta = None
    if ids:
        for aid in ids[:60]:
            a = idx['by_id'].get(aid)
            if not a:
                not_found.append({'id': aid, 'did_you_mean': difflib.get_close_matches(aid, list(idx['by_id'].keys()), n=3, cutoff=0.5)})
            else:
                items.append(a)
    elif args.get('query'):
        s = tool_search(idx, {'query': args['query'], 'limit': int(args.get('limit') or 5), 'category': args.get('category'),
                              'license': args.get('license'), 'usecase': args.get('usecase'), 'max_triangles': args.get('max_triangles'),
                              'format': args.get('format'), 'module_spec': args.get('module_spec')})
        for r in (s.get('results') or s.get('suggestions') or []):
            a = idx['by_id'].get(r['id'])
            if a:
                items.append(a)
        query_meta = {'query': args['query'], 'fallback': bool(s.get('fallback'))}
    else:
        return {'error': 'ids[] or query is required'}
    want = args.get('formats')
    if isinstance(want, str):
        want = [x.strip().upper() for x in want.split(',') if x.strip()]
    include_sha = args.get('include_sha256', True)
    out_items = []
    manifest_files = []
    total_bytes = 0
    for a in items:
        fl = [x.upper() for x in (a.get('formats') or {}).get('list') or []]
        extras = [x.upper() for x in (a.get('formats') or {}).get('extras') or []]
        avail = fl + extras
        use_fmts = want or ['GLB']
        files_out = []
        for w in use_fmts:
            if w in avail or (w == 'GLB' and _a_web_glb(a)):
                f = _find_file(a, w)
                if f:
                    rec = {'format': w, 'filename': f.get('filename'), 'url': f.get('url'), 'bytes': f.get('bytes')}
                    if include_sha:
                        rec['sha256'] = f.get('sha256')
                elif w == 'GLB' and _a_web_glb(a):
                    rec = {'format': 'GLB', 'filename': a['id'] + '.glb', 'url': _a_web_glb(a), 'bytes': (a.get('specs') or {}).get('web_glb_bytes'), 'kind': 'web_glb'}
                else:
                    rec = {'format': w, 'url': _a_page(a), 'kind': 'page', 'note': '해당 포맷 없음'}
                files_out.append(rec)
                if rec.get('kind') != 'page' and rec.get('url'):
                    manifest_files.append({'id': a['id'], **rec})
                    total_bytes += int(rec.get('bytes') or 0)
        out_items.append({
            'id': a['id'], 'name': a['titles']['ko'], 'name_en': a['titles']['en'], 'category': a['category']['ko'],
            'triangles': _a_tri(a), 'dim_m': _a_dims(a), 'quality': _a_quality(a), 'formats': _a_fmt_short(a),
            'license': _a_license_id(a), 'commercial': _a_commercial(a),
            'page': _a_page(a), 'files': files_out, 'attribution_text': _asset_attr(a),
        })
    out = {
        'count': len(out_items), 'items': out_items,
        'download_manifest': {
            'generated_at': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
            'file_count': len(manifest_files), 'total_bytes': total_bytes,
            'license': '개별 에셋 라이선스 확인 (대부분 CC BY 4.0 — 출처 표시 시 상업 이용 가능)',
            'attribution_required': True, 'files': manifest_files,
        },
        'not_found': not_found,
    }
    if query_meta:
        out['query'] = query_meta
    return out


LICENSE_INFO = {
    'CC BY 4.0': {'url': CC_BY_URL, 'commercial': True, 'redistribution': True, 'share_alike': False, 'attribution_required': True,
                  'name': 'Creative Commons Attribution 4.0 International'},
    'CC BY-SA 4.0 + ODbL 1.0': {'url': 'https://creativecommons.org/licenses/by-sa/4.0/', 'commercial': True, 'redistribution': True,
                                'share_alike': True, 'attribution_required': True, 'name': 'CC BY-SA 4.0 + OpenStreetMap ODbL 1.0'},
    'CC0': {'url': 'https://creativecommons.org/publicdomain/zero/1.0/', 'commercial': True, 'redistribution': True, 'share_alike': False, 'attribution_required': False, 'name': 'CC0 1.0 Public Domain Dedication'},
}


def tool_license(idx, args):
    a = None
    aid = args.get('asset_id') or args.get('id')
    if aid:
        a = idx['by_id'].get(aid)
        if not a:
            return {'error': 'asset not found: %s' % aid, 'did_you_mean': difflib.get_close_matches(aid, list(idx['by_id'].keys()), n=5, cutoff=0.5)}
    lic = (a.get('license') or {}) if a else {}
    lic_id = lic.get('id') or args.get('license') or 'CC BY 4.0'
    known = LICENSE_INFO.get(lic_id)
    if known is None:
        for k, v in LICENSE_INFO.items():
            if lic_id.lower().startswith(k.lower()):
                known = v
                break
    if known is None:
        known = {'url': lic.get('url') or CC_BY_URL, 'commercial': bool(lic.get('commercial')), 'redistribution': lic.get('redistribution'),
                 'share_alike': 'SA' in lic_id.upper(), 'attribution_required': True, 'name': lic_id}
    commercial = known['commercial'] if lic.get('commercial') is None else bool(lic.get('commercial'))
    title = args.get('title') or (a['titles']['ko'] if a else '3D Asset')
    title_en = a['titles']['en'] if a else title
    author = args.get('author') or (a.get('author') if a else None) or '최건주 (3DFreeland)'
    source = args.get('source_url') or (_a_page(a) if a else '') or ('https://hanpan-free-assets.qlxmwhhihpalvhih.chatgpt.site/model/' + a['id'] if a else 'https://hanpan-rest-arcade.blogspot.com/p/ai-agent-asset-network.html')
    url = lic.get('url') or known['url']
    modified = bool(args.get('modified'))
    use_case = (args.get('use_case') or 'commercial').lower()
    extra_attr = (lic.get('attribution') or '').strip()
    plain = '"%s" by %s — %s (%s) · source: %s' % (title, author, lic_id, url, source)
    if extra_attr and extra_attr not in ('3DFreeland',):
        plain += ' · ' + extra_attr
    if modified:
        plain += ' · Modified from the original.'
    plain_en = '"%s" by %s is licensed under %s (%s). Source: %s' % (title_en, author, lic_id, url, source)
    if modified:
        plain_en += ' Changes were made to the original.'
    if extra_attr and extra_attr not in ('3DFreeland',):
        plain_en += ' ' + extra_attr
    html = '<a href="%s">"%s"</a> by %s is licensed under <a href="%s" rel="license">%s</a>. Source: <a href="%s">%s</a>' % (
        source, title_en, author, url, lic_id, source, source)
    if modified:
        html += ' <em>Modified from the original.</em>'
    md = '"[%s](%s)" by %s — [%s](%s) · source: %s' % (title, source, author, lic_id, url, source)
    if modified:
        md += ' (modified)'
    obligations = []
    if known.get('attribution_required'):
        obligations.append('저작자 표시(3DFreeland · %s), 라이선스 링크, 출처 페이지 링크를 반드시 포함' % author)
        obligations.append('변경(개작·변환·최적화 등)을 했다면 변경 사실을 표시')
        obligations.append('원본에 적용된 저작권·라이선스 고지를 유지')
    if known.get('share_alike'):
        obligations.append('동일 조건 변경 허락(ShareAlike): 개작물도 같은 라이선스로 배포')
    if lic_id == 'CC BY-SA 4.0 + ODbL 1.0':
        obligations.append('지도 데이터 © OpenStreetMap 기여자, ODbL 1.0 고지 포함 (https://www.openstreetmap.org/copyright)')
    restrictions = []
    if known.get('attribution_required'):
        restrictions.append('저작자나 라이선스가 이용을 보증·후원한다고 암시하는 표시 금지')
        restrictions.append('추가적인 법적 조건·기술적 조치(DRM 등)로 다른 사람의 허용된 이용을 제한 금지')
    if not commercial:
        restrictions.append('이 에셋은 비상업·재배포 제한 라이선스입니다 — 상업 이용 전 권리자 확인 필요')
    out = {
        'asset_id': a['id'] if a else None,
        'title': title, 'title_en': title_en, 'author': author, 'source_url': source,
        'license': {
            'id': lic_id, 'name': known.get('name'), 'url': url,
            'commercial': commercial, 'redistribution': known.get('redistribution') if lic.get('redistribution') is None else lic.get('redistribution'),
            'share_alike': known.get('share_alike'), 'attribution_required': known.get('attribution_required', True),
            'rights_verified': lic.get('rightsVerified') if a else None,
        },
        'use_case': use_case,
        'allowed': {
            'commercial_use': commercial,
            'redistribution': (known.get('redistribution') if lic.get('redistribution') is None else bool(lic.get('redistribution'))),
            'modify': True,
            'commercial_summary': ('상업적 프로젝트(게임·영상·웹·상품·건축 시각화·출력 판매)에 사용 가능 — 출처 표시 시' if commercial else '상업 이용 불가 — 비상업 용도로만 사용, 권리자 별도 허락 필요'),
        },
        'obligations': obligations,
        'restrictions': restrictions,
        'attribution': {
            'plain_ko': plain, 'plain_en': plain_en, 'html': html, 'markdown': md,
            'short_credit': '"%s" by %s — %s' % (title, author, lic_id),
            'modified_notice': ('Changes were made to the original 3DFreeland 3D asset.' if modified else ''),
            'include_in_readme': True,
        },
        'modified': modified,
        'notes': [
            '출처 표기 문자열을 README·화면 하단·크레딧·파일 메타데이터 중 한 곳 이상에 그대로 넣으세요.',
            '개별 에셋마다 라이선스가 다를 수 있으니 다른 에셋도 check_3d_license(asset_id=...)로 확인하세요.',
        ],
    }
    if known.get('share_alike'):
        out['license']['share_alike_notice'] = '개작·배포 시 동일 라이선스(CC BY-SA 4.0 / ODbL 1.0)로 공유해야 합니다.'
    return out


# === GEOMETRY START ===
# Pure-Python geometry engine (no dependencies): GLB / OBJ / STL read + write,
# vertex-clustering decimation, weld, normal recompute, diagnosis & repair.
COMPONENT = {5120: ('b', 1), 5121: ('B', 1), 5122: ('h', 2), 5123: ('H', 2), 5125: ('I', 4), 5126: ('f', 4)}
NCOMP = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4, 'MAT2': 4, 'MAT3': 9, 'MAT4': 16}
ALLOWED_FORMATS = ('glb', 'obj', 'stl')


class GeoError(Exception):
    pass


class Part:
    __slots__ = ('positions', 'indices', 'normals', 'uvs', 'name', 'material')

    def __init__(self, positions, indices, normals=None, uvs=None, name='mesh', material=None):
        self.positions = positions
        self.indices = indices
        self.normals = normals
        self.uvs = uvs
        self.name = name
        self.material = material

    def tri_count(self):
        return len(self.indices) // 3


def _align4(n):
    return (n + 3) & ~3


# ---------- GLB container ----------
def parse_glb(data):
    if len(data) < 12 or data[:4] != b'glTF':
        raise GeoError('not a GLB file (bad magic)')
    version, length = struct.unpack_from('<II', data, 4)
    if version != 2:
        raise GeoError('unsupported GLB version %s' % version)
    off = 12
    jchunk = None
    binb = bytearray()
    limit = min(length, len(data))
    while off + 8 <= limit:
        clen, ctype = struct.unpack_from('<II', data, off)
        off += 8
        chunk = data[off:off + clen]
        off += clen
        if ctype == 0x4E4F534A:
            jchunk = json.loads(chunk.decode('utf-8'))
        elif ctype == 0x004E4942:
            binb = bytearray(chunk)
    if jchunk is None:
        raise GeoError('GLB has no JSON chunk')
    return jchunk, binb


def build_glb(gltf, binb):
    jb = json.dumps(gltf, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    jb += b' ' * (_align4(len(jb)) - len(jb))
    bb = bytes(binb)
    bb += b'\x00' * (_align4(len(bb)) - len(bb))
    total = 12 + 8 + len(jb) + 8 + len(bb)
    out = bytearray()
    out += struct.pack('<4sII', b'glTF', 2, total)
    out += struct.pack('<II', len(jb), 0x4E4F534A) + jb
    out += struct.pack('<II', len(bb), 0x004E4942) + bb
    return bytes(out)


def read_accessor(gltf, binb, idx):
    acc = gltf['accessors'][idx]
    n = NCOMP[acc['type']]
    fmt, sz = COMPONENT[acc['componentType']]
    count = acc['count']
    if 'bufferView' not in acc:
        if n == 1:
            return [0] * count
        return [(0.0,) * n] * count
    bv = gltf['bufferViews'][acc['bufferView']]
    base = bv.get('byteOffset', 0) + acc.get('byteOffset', 0)
    stride = bv.get('byteStride') or (n * sz)
    norm = acc.get('normalized')
    norm_div = {5121: 255.0, 5123: 65535.0, 5120: 127.0, 5122: 32767.0}.get(acc['componentType']) if norm else None
    out = []
    if stride == n * sz:
        vals = struct.unpack_from('<%d%s' % (count * n, fmt), binb, base)
        if norm_div:
            vals = tuple(v / norm_div for v in vals)
        if n == 1:
            return list(vals)
        return [tuple(vals[i * n:(i + 1) * n]) for i in range(count)]
    for i in range(count):
        vals = struct.unpack_from('<%d%s' % (n, fmt), binb, base + i * stride)
        if norm_div:
            vals = tuple(v / norm_div for v in vals)
        out.append(vals[0] if n == 1 else tuple(vals))
    return out


def _mat_mul(a, b):
    out = [0.0] * 16
    for c in range(4):
        for r in range(4):
            s = 0.0
            for k in range(4):
                s += a[k * 4 + r] * b[c * 4 + k]
            out[c * 4 + r] = s
    return out


def _trs_matrix(node):
    if 'matrix' in node:
        return [float(x) for x in node['matrix']]
    t = node.get('translation', [0, 0, 0])
    q = node.get('rotation', [0, 0, 0, 1])
    s = node.get('scale', [1, 1, 1])
    x, y, z, w = q
    m = [1 - 2 * (y * y + z * z), 2 * (x * y + z * w), 2 * (x * z - y * w), 0.0,
         2 * (x * y - z * w), 1 - 2 * (x * x + z * z), 2 * (y * z + x * w), 0.0,
         2 * (x * z + y * w), 2 * (y * z - x * w), 1 - 2 * (x * x + y * y), 0.0,
         0.0, 0.0, 0.0, 1.0]
    m[0] *= s[0]; m[1] *= s[0]; m[2] *= s[0]
    m[4] *= s[1]; m[5] *= s[1]; m[6] *= s[1]
    m[8] *= s[2]; m[9] *= s[2]; m[10] *= s[2]
    m[12], m[13], m[14] = t[0], t[1], t[2]
    return m


def _transform_point(m, p):
    x, y, z = p[0], p[1], p[2]
    return (m[0] * x + m[4] * y + m[8] * z + m[12],
            m[1] * x + m[5] * y + m[9] * z + m[13],
            m[2] * x + m[6] * y + m[10] * z + m[14])


def _transform_dir(m, n):
    x, y, z = n[0], n[1], n[2]
    return (m[0] * x + m[4] * y + m[8] * z,
            m[1] * x + m[5] * y + m[9] * z,
            m[2] * x + m[6] * y + m[10] * z)


def iter_scene_meshes(gltf):
    """yields (mesh_index, world_matrix, node_index, node)"""
    nodes = gltf.get('nodes') or []
    if not nodes:
        return []
    scenes = gltf.get('scenes') or []
    if scenes:
        sc = scenes[gltf.get('scene', 0) if gltf.get('scene', 0) < len(scenes) else 0]
        roots = sc.get('nodes') or []
    else:
        children = set()
        for n in nodes:
            for c in n.get('children') or []:
                children.add(c)
        roots = [i for i in range(len(nodes)) if i not in children]
    out = []

    def walk(ni, parent_m):
        node = nodes[ni]
        world = _mat_mul(parent_m, _trs_matrix(node))
        if 'mesh' in node:
            out.append((node['mesh'], world, ni, node))
        for c in node.get('children') or []:
            walk(c, world)

    ident = [1.0, 0, 0, 0, 0, 1.0, 0, 0, 0, 0, 1.0, 0, 0, 0, 0, 1.0]
    for r in roots:
        if 0 <= r < len(nodes):
            walk(r, ident)
    return out


def _gltf_to_parts(gltf, binb):
    """Convert GLB (glTF Y-up) to canonical Z-up Parts (Blender coords: x, -z, y)."""
    parts = []
    mats = gltf.get('materials') or []
    meshes = gltf.get('meshes') or []
    for mesh_i, world, ni, node in iter_scene_meshes(gltf):
        if mesh_i >= len(meshes):
            continue
        mesh = meshes[mesh_i]
        for pi, prim in enumerate(mesh.get('primitives') or []):
            if prim.get('mode', 4) != 4:
                continue
            attrs = prim.get('attributes') or {}
            if 'POSITION' not in attrs:
                continue
            raw_pos = read_accessor(gltf, binb, attrs['POSITION'])
            raw_n = read_accessor(gltf, binb, attrs['NORMAL']) if 'NORMAL' in attrs else None
            raw_uv = read_accessor(gltf, binb, attrs['TEXCOORD_0']) if 'TEXCOORD_0' in attrs else None
            if 'indices' in prim:
                idx = read_accessor(gltf, binb, prim['indices'])
            else:
                idx = list(range(len(raw_pos)))
            # canonical: (X, -Z, Y)
            pos = []
            for p in raw_pos:
                w = _transform_point(world, p)
                pos.append((w[0], -w[2], w[1]))
            nrm = None
            if raw_n is not None:
                nrm = []
                for n in raw_n:
                    d = _transform_dir(world, n)
                    d2 = (d[0], -d[2], d[1])
                    l = math.sqrt(d2[0] ** 2 + d2[1] ** 2 + d2[2] ** 2) or 1.0
                    nrm.append((d2[0] / l, d2[1] / l, d2[2] / l))
            uv = [tuple(u[:2]) for u in raw_uv] if raw_uv is not None else None
            mat_name = None
            if 'material' in prim and 0 <= prim['material'] < len(mats):
                mat_name = mats[prim['material']].get('name') or ('mat_%d' % prim['material'])
            parts.append(Part(pos, list(idx), nrm, uv, node.get('name') or mesh.get('name') or ('mesh_%d_%d' % (mesh_i, pi)), mat_name))
    return parts


def _canon_to_gltf(p):
    # Blender Z-up (x, y, z) -> glTF Y-up (x, z, -y)
    return (p[0], p[2], -p[1])


# ---------- OBJ ----------
def parse_obj(text):
    v, vt, vn = [], [], []
    parts_by_mat = {}
    order = []
    cur_mat = None
    cur_name = 'mesh'
    pending_faces = []
    remap = {}

    def get_part(mat):
        if mat not in parts_by_mat:
            parts_by_mat[mat] = Part([], [], None, None, mat or cur_name, mat)
            order.append(mat)
        return parts_by_mat[mat]

    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith('#'):
            continue
        if line.startswith('v '):
            p = line.split()
            v.append((float(p[1]), float(p[2]), float(p[3])))
        elif line.startswith('vt '):
            p = line.split()
            vt.append((float(p[1]), float(p[2])))
        elif line.startswith('vn '):
            p = line.split()
            vn.append((float(p[1]), float(p[2]), float(p[3])))
        elif line.startswith('usemtl '):
            cur_mat = line[7:].strip() or None
        elif line.startswith('o '):
            cur_name = line[2:].strip() or cur_name
        elif line.startswith('g '):
            if not parts_by_mat:
                cur_name = line[2:].strip() or cur_name
        elif line.startswith('f '):
            part = get_part(cur_mat)
            toks = line.split()[1:]
            face = []
            for t in toks:
                comps = t.split('/')
                vi = int(comps[0]); ti = int(comps[1]) if len(comps) > 1 and comps[1] else None
                ni = int(comps[2]) if len(comps) > 2 and comps[2] else None
                vi = vi - 1 if vi > 0 else len(v) + vi
                ti = (ti - 1 if ti > 0 else len(vt) + ti) if ti is not None else None
                ni = (ni - 1 if ni > 0 else len(vn) + ni) if ni is not None else None
                key = (vi, ti, ni)
                j = remap.get(key)
                if j is None or True:
                    pass
                face.append(key)
            # triangulate fan
            for k in range(1, len(face) - 1):
                for key in (face[0], face[k], face[k + 1]):
                    vi, ti, ni = key
                    j = remap.get((id(part), key))
                    if j is None:
                        j = len(part.positions)
                        remap[(id(part), key)] = j
                        part.positions.append(v[vi])
                        if part.uvs is None and vt:
                            part.uvs = []
                        if ti is not None and 0 <= ti < len(vt):
                            if part.uvs is None:
                                part.uvs = [(0.0, 0.0)] * j
                            part.uvs.append(vt[ti])
                        elif part.uvs is not None:
                            part.uvs.append((0.0, 0.0))
                        if part.normals is None and vn:
                            part.normals = []
                        if ni is not None and 0 <= ni < len(vn):
                            if part.normals is None:
                                part.normals = [(0.0, 0.0, 1.0)] * j
                            part.normals.append(vn[ni])
                        elif part.normals is not None:
                            part.normals.append((0.0, 0.0, 1.0))
                    part.indices.append(j)
    parts = [parts_by_mat[m] for m in order]
    for p in parts:
        if p.normals is not None and len(p.normals) != len(p.positions):
            p.normals = None
        if p.uvs is not None and len(p.uvs) != len(p.positions):
            p.uvs = None
    return parts


def write_obj_text(parts, include_mtl=True, mtl_name='material.mtl'):
    lines = ['# 3DFreeland converted OBJ — units: meter, Z-up (Blender)', 'o 3dfreeland_model']
    if include_mtl:
        lines.append('mtllib ' + mtl_name)
    mats = []
    voff = 0
    toff = 0
    noff = 0
    for part in parts:
        pos = part.positions
        if not pos:
            continue
        nrm = part.normals
        if nrm is None:
            nrm = compute_vertex_normals(pos, part.indices)
        uv = part.uvs
        lines.append('o ' + (part.name or 'mesh').replace(' ', '_'))
        if part.material:
            lines.append('usemtl ' + re.sub(r'[^0-9A-Za-z_.-]+', '_', part.material))
            if part.material not in mats:
                mats.append(part.material)
        for p in pos:
            lines.append('v %.6g %.6g %.6g' % (p[0], p[1], p[2]))
        if uv:
            for u in uv:
                lines.append('vt %.6g %.6g' % (u[0], 1.0 - u[1]))
        for n in nrm:
            lines.append('vn %.5g %.5g %.5g' % (n[0], n[1], n[2]))
        idx = part.indices
        for k in range(0, len(idx) - 2, 3):
            a, b, c = idx[k], idx[k + 1], idx[k + 2]
            if uv:
                lines.append('f %d/%d/%d %d/%d/%d %d/%d/%d' % (
                    voff + a + 1, toff + a + 1, noff + a + 1,
                    voff + b + 1, toff + b + 1, noff + b + 1,
                    voff + c + 1, toff + c + 1, noff + c + 1))
            else:
                lines.append('f %d//%d %d//%d %d//%d' % (
                    voff + a + 1, noff + a + 1, voff + b + 1, noff + b + 1, voff + c + 1, noff + c + 1))
        voff += len(pos)
        if uv:
            toff += len(uv)
        noff += len(nrm)
    mtl = None
    if include_mtl:
        ml = ['# 3DFreeland material library (geometry conversion: colors are placeholders)']
        for m in mats or ['material']:
            ml += ['newmtl ' + re.sub(r'[^0-9A-Za-z_.-]+', '_', m), 'Ka 0.2 0.2 0.2', 'Kd 0.8 0.8 0.8', 'Ks 0.1 0.1 0.1', 'd 1.0', 'illum 2', '']
        mtl = '\n'.join(ml)
    return '\n'.join(lines) + '\n', mtl


# ---------- STL ----------
def parse_stl(data):
    if len(data) >= 84:
        n = struct.unpack_from('<I', data, 80)[0]
        if 84 + n * 50 == len(data):
            pos = []
            nrm = []
            idx = []
            off = 84
            for i in range(n):
                vals = struct.unpack_from('<12fH', data, off)
                off += 50
                fn = (vals[0], vals[1], vals[2])
                v0 = (vals[3], vals[4], vals[5]); v1 = (vals[6], vals[7], vals[8]); v2 = (vals[9], vals[10], vals[11])
                base = len(pos)
                pos.extend([v0, v1, v2])
                nrm.extend([fn, fn, fn])
                idx.extend([base, base + 1, base + 2])
            return [Part(pos, idx, nrm, None, 'stl', None)]
    text = data.decode('utf-8', 'ignore')
    if 'facet' not in text.lower():
        raise GeoError('not a valid STL (neither binary nor ASCII)')
    pos, nrm, idx = [], [], []
    cur_n = None
    tri = []
    for line in text.splitlines():
        s = line.strip().lower()
        if s.startswith('facet normal'):
            p = line.split()
            cur_n = (float(p[2]), float(p[3]), float(p[4]))
            tri = []
        elif s.startswith('vertex'):
            p = line.split()
            tri.append((float(p[1]), float(p[2]), float(p[3])))
            if len(tri) == 3:
                base = len(pos)
                pos.extend(tri)
                n = cur_n or (0.0, 0.0, 1.0)
                nrm.extend([n, n, n])
                idx.extend([base, base + 1, base + 2])
                tri = []
    return [Part(pos, idx, nrm, None, 'stl', None)]


def write_stl_bytes(parts, name='3dfreeland'):
    tris = 0
    chunks = []
    for part in parts:
        pos = part.positions
        idx = part.indices
        for k in range(0, len(idx) - 2, 3):
            a, b, c = pos[idx[k]], pos[idx[k + 1]], pos[idx[k + 2]]
            e1 = (b[0] - a[0], b[1] - a[1], b[2] - a[2])
            e2 = (c[0] - a[0], c[1] - a[1], c[2] - a[2])
            nx = e1[1] * e2[2] - e1[2] * e2[1]
            ny = e1[2] * e2[0] - e1[0] * e2[2]
            nz = e1[0] * e2[1] - e1[1] * e2[0]
            l = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
            chunks.append(struct.pack('<12fH', nx / l, ny / l, nz / l, a[0], a[1], a[2], b[0], b[1], b[2], c[0], c[1], c[2], 0))
            tris += 1
    header = (('3DFreeland STL binary - %s' % name).encode('ascii', 'ignore') + b' ' * 80)[:80]
    return header + struct.pack('<I', tris) + b''.join(chunks)


def write_glb_from_parts(parts, name='3dfreeland'):
    gltf = {
        'asset': {'version': '2.0', 'generator': '3DFreeland MCP %s' % SERVER_VERSION},
        'scene': 0, 'scenes': [{'nodes': []}], 'nodes': [], 'meshes': [], 'materials': [],
        'accessors': [], 'bufferViews': [], 'buffers': [{'byteLength': 0}],
    }
    binb = bytearray()
    mat_index = {}

    def add_view(data, target=None):
        while len(binb) % 4:
            binb.append(0)
        off = len(binb)
        binb.extend(data)
        bv = {'buffer': 0, 'byteOffset': off, 'byteLength': len(data)}
        if target:
            bv['target'] = target
        gltf['bufferViews'].append(bv)
        return len(gltf['bufferViews']) - 1

    def add_acc(arr, comp, typ, count, target, minmax=None):
        fmt, sz = COMPONENT[comp]
        flat = []
        if NCOMP[typ] == 1:
            flat = list(arr)
        else:
            for t in arr:
                flat.extend(t[:NCOMP[typ]])
        data = struct.pack('<%d%s' % (len(flat), fmt), *flat)
        bv = add_view(data, target)
        acc = {'bufferView': bv, 'componentType': comp, 'count': count, 'type': typ}
        if minmax:
            acc['min'] = minmax[0]
            acc['max'] = minmax[1]
        gltf['accessors'].append(acc)
        return len(gltf['accessors']) - 1

    for i, part in enumerate(parts):
        if not part.positions or not part.indices:
            continue
        pos = [_canon_to_gltf(p) for p in part.positions]
        nrm = part.normals
        if nrm is None:
            nrm = compute_vertex_normals(part.positions, part.indices)
        nrm = [_canon_to_gltf(n) for n in nrm]
        idx = part.indices
        mn = [min(p[k] for p in pos) for k in range(3)]
        mx = [max(p[k] for p in pos) for k in range(3)]
        attrs = {'POSITION': add_acc(pos, 5126, 'VEC3', len(pos), 34962, (mn, mx))}
        attrs['NORMAL'] = add_acc(nrm, 5126, 'VEC3', len(nrm), 34962)
        if part.uvs:
            attrs['TEXCOORD_0'] = add_acc(part.uvs, 5126, 'VEC2', len(part.uvs), 34962)
        if max(idx) < 65535:
            idx_acc = add_acc(idx, 5123, 'SCALAR', len(idx), 34963)
        else:
            idx_acc = add_acc(idx, 5125, 'SCALAR', len(idx), 34963)
        mname = part.material or 'material'
        if mname not in mat_index:
            mat_index[mname] = len(gltf['materials'])
            gltf['materials'].append({'name': mname, 'pbrMetallicRoughness': {'baseColorFactor': [0.8, 0.8, 0.8, 1.0], 'metallicFactor': 0.0, 'roughnessFactor': 0.8}})
        prim = {'attributes': attrs, 'indices': idx_acc, 'material': mat_index[mname], 'mode': 4}
        gltf['meshes'].append({'name': part.name or ('mesh_%d' % i), 'primitives': [prim]})
        gltf['nodes'].append({'mesh': len(gltf['meshes']) - 1, 'name': part.name or ('node_%d' % i)})
        gltf['scenes'][0]['nodes'].append(len(gltf['nodes']) - 1)
    while len(binb) % 4:
        binb.append(0)
    gltf['buffers'][0]['byteLength'] = len(binb)
    return build_glb(gltf, binb)


# ---------- geometry array operations ----------
def compute_vertex_normals(positions, indices):
    acc = [[0.0, 0.0, 0.0] for _ in range(len(positions))]
    for k in range(0, len(indices) - 2, 3):
        i0, i1, i2 = indices[k], indices[k + 1], indices[k + 2]
        if i0 >= len(positions) or i1 >= len(positions) or i2 >= len(positions):
            continue
        a, b, c = positions[i0], positions[i1], positions[i2]
        e1 = (b[0] - a[0], b[1] - a[1], b[2] - a[2])
        e2 = (c[0] - a[0], c[1] - a[1], c[2] - a[2])
        nx = e1[1] * e2[2] - e1[2] * e2[1]
        ny = e1[2] * e2[0] - e1[0] * e2[2]
        nz = e1[0] * e2[1] - e1[1] * e2[0]
        for ii in (i0, i1, i2):
            acc[ii][0] += nx; acc[ii][1] += ny; acc[ii][2] += nz
    out = []
    for n in acc:
        l = math.sqrt(n[0] * n[0] + n[1] * n[1] + n[2] * n[2])
        out.append((n[0] / l, n[1] / l, n[2] / l) if l > 1e-12 else (0.0, 0.0, 1.0))
    return out


def weld_arrays(positions, normals, uvs, indices, eps=1e-6):
    inv = 1.0 / eps
    kmap = {}
    new_pos = []
    new_n = [] if normals is not None else None
    new_uv = [] if uvs is not None else None
    remap = [0] * len(positions)
    acc_n = []
    acc_uv = []
    cnt = []
    for i, p in enumerate(positions):
        pkey = (int(round(p[0] * inv)), int(round(p[1] * inv)), int(round(p[2] * inv)))
        if uvs is not None and i < len(uvs):
            # UV가 다른 정점은 합치지 않는다 (텍스처 심 보존)
            key = pkey + (int(round(uvs[i][0] * 1e5)), int(round(uvs[i][1] * 1e5)))
        else:
            key = pkey
        j = kmap.get(key)
        if j is None:
            j = len(new_pos)
            kmap[key] = j
            new_pos.append((p[0], p[1], p[2]))
            if new_n is not None:
                nn = normals[i] if i < len(normals) else (0.0, 0.0, 1.0)
                acc_n.append([nn[0], nn[1], nn[2]])
            if new_uv is not None:
                uu = uvs[i] if i < len(uvs) else (0.0, 0.0)
                acc_uv.append([uu[0], uu[1]])
            cnt.append(1)
        else:
            cnt[j] += 1
            if new_n is not None:
                nn = normals[i]
                acc_n[j][0] += nn[0]; acc_n[j][1] += nn[1]; acc_n[j][2] += nn[2]
            if new_uv is not None:
                uu = uvs[i]
                acc_uv[j][0] += uu[0]; acc_uv[j][1] += uu[1]
        remap[i] = j
    if new_n is not None:
        for j in range(len(new_pos)):
            c = cnt[j] or 1
            n = acc_n[j]
            l = math.sqrt(n[0] ** 2 + n[1] ** 2 + n[2] ** 2)
            new_n.append((n[0] / l, n[1] / l, n[2] / l) if l > 1e-12 else (0.0, 0.0, 1.0))
    if new_uv is not None:
        for j in range(len(new_pos)):
            c = cnt[j] or 1
            new_uv.append((acc_uv[j][0] / c, acc_uv[j][1] / c))
    new_idx = []
    for k in range(0, len(indices) - 2, 3):
        a, b, c = remap[indices[k]], remap[indices[k + 1]], remap[indices[k + 2]]
        if a == b or b == c or a == c:
            continue
        new_idx.extend((a, b, c))
    return new_pos, new_n, new_uv, new_idx


def remove_degenerate(indices, positions):
    out = []
    for k in range(0, len(indices) - 2, 3):
        i0, i1, i2 = indices[k], indices[k + 1], indices[k + 2]
        if i0 == i1 or i1 == i2 or i0 == i2:
            continue
        a, b, c = positions[i0], positions[i1], positions[i2]
        nx = (b[1] - a[1]) * (c[2] - a[2]) - (b[2] - a[2]) * (c[1] - a[1])
        ny = (b[2] - a[2]) * (c[0] - a[0]) - (b[0] - a[0]) * (c[2] - a[2])
        nz = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
        if nx * nx + ny * ny + nz * nz < 1e-24:
            continue
        out.extend((i0, i1, i2))
    return out


def _cluster_run(positions, normals, uvs, indices, n):
    if not positions:
        return positions, normals, uvs, indices
    minx = min(p[0] for p in positions); maxx = max(p[0] for p in positions)
    miny = min(p[1] for p in positions); maxy = max(p[1] for p in positions)
    minz = min(p[2] for p in positions); maxz = max(p[2] for p in positions)
    ext = max(maxx - minx, maxy - miny, maxz - minz)
    if ext <= 0:
        return positions, normals, uvs, indices
    inv = n / ext
    kmap = {}
    old_to_new = [0] * len(positions)
    acc_p, cnt = [], []
    acc_n = [] if normals is not None else None
    acc_uv = [] if uvs is not None else None
    for i, p in enumerate(positions):
        key = (int((p[0] - minx) * inv), int((p[1] - miny) * inv), int((p[2] - minz) * inv))
        j = kmap.get(key)
        if j is None:
            j = len(acc_p)
            kmap[key] = j
            acc_p.append([p[0], p[1], p[2]])
            cnt.append(1)
            if acc_n is not None:
                nn = normals[i]
                acc_n.append([nn[0], nn[1], nn[2]])
            if acc_uv is not None:
                uu = uvs[i]
                acc_uv.append([uu[0], uu[1]])
        else:
            cnt[j] += 1
            ap = acc_p[j]
            ap[0] += p[0]; ap[1] += p[1]; ap[2] += p[2]
            if acc_n is not None:
                nn = normals[i]
                acc_n[j][0] += nn[0]; acc_n[j][1] += nn[1]; acc_n[j][2] += nn[2]
            if acc_uv is not None:
                uu = uvs[i]
                acc_uv[j][0] += uu[0]; acc_uv[j][1] += uu[1]
        old_to_new[i] = j
    new_pos = []
    for j in range(len(acc_p)):
        c = cnt[j]
        ap = acc_p[j]
        new_pos.append((ap[0] / c, ap[1] / c, ap[2] / c))
    new_n = None
    if acc_n is not None:
        new_n = []
        for j in range(len(acc_n)):
            a = acc_n[j]
            l = math.sqrt(a[0] ** 2 + a[1] ** 2 + a[2] ** 2)
            new_n.append((a[0] / l, a[1] / l, a[2] / l) if l > 1e-12 else (0.0, 0.0, 1.0))
    new_uv = None
    if acc_uv is not None:
        new_uv = [(acc_uv[j][0] / cnt[j], acc_uv[j][1] / cnt[j]) for j in range(len(acc_uv))]
    new_idx = []
    seen = set()
    for k in range(0, len(indices) - 2, 3):
        a, b, c = old_to_new[indices[k]], old_to_new[indices[k + 1]], old_to_new[indices[k + 2]]
        if a == b or b == c or a == c:
            continue
        tkey = (a, b, c) if a < b and b < c else tuple(sorted((a, b, c)))
        if tkey in seen:
            continue
        seen.add(tkey)
        new_idx.extend((a, b, c))
    return new_pos, new_n, new_uv, new_idx


def decimate_arrays(positions, normals, uvs, indices, target_tris):
    tris = len(indices) // 3
    if tris == 0 or target_tris is None or target_tris >= tris:
        return positions, normals, uvs, indices, {'applied': False, 'before_tris': tris, 'after_tris': tris}
    target_tris = max(1, int(target_tris))
    # continuous grid-resolution binary search: largest n whose clustered triangle count <= target
    lo, hi = 1.0, 8192.0
    best = None
    best_n = None
    fallback = None
    for _ in range(24):
        mid = (lo + hi) / 2.0
        res = _cluster_run(positions, normals, uvs, indices, mid)
        out_tris = len(res[3]) // 3
        if out_tris <= target_tris:
            best = res
            best_n = mid
            if out_tris >= target_tris * 0.92:
                break  # close enough to target — avoid over-reduction
            lo = mid
        else:
            if fallback is None or out_tris < len(fallback[3]) // 3:
                fallback = res
            hi = mid
    if best is None:
        best = fallback if fallback is not None else _cluster_run(positions, normals, uvs, indices, 1.0)
        best_n = 1.0
    out_tris = len(best[3]) // 3
    return best[0], best[1], best[2], best[3], {'applied': True, 'before_tris': tris, 'after_tris': out_tris, 'grid_resolution': round(best_n or 0, 2), 'target_tris': target_tris}


def analyze_parts(parts):
    res = {'parts': len(parts), 'vertices': 0, 'triangles': 0, 'degenerate_triangles': 0, 'boundary_edges': 0,
           'non_manifold_edges': 0, 'normals_missing': 0, 'zero_normals': 0, 'signed_volume': 0.0}
    xs, ys, zs = [], [], []
    for part in parts:
        pos = part.positions
        idx = part.indices
        res['vertices'] += len(pos)
        res['triangles'] += len(idx) // 3
        if not pos:
            continue
        xs.extend(p[0] for p in pos); ys.extend(p[1] for p in pos); zs.extend(p[2] for p in pos)
        if part.normals is None:
            res['normals_missing'] += len(pos)
        else:
            for n in part.normals:
                if abs(n[0]) + abs(n[1]) + abs(n[2]) < 1e-6:
                    res['zero_normals'] += 1
        edges = {}
        vol = 0.0
        # 꼭짓접 위치 기준 토폴로지 (UV 심으로 분리된 정점은 같은 점으로 간주)
        inv = 1e5
        pk = []
        pmap = {}
        for p in pos:
            k = (int(round(p[0] * inv)), int(round(p[1] * inv)), int(round(p[2] * inv)))
            j = pmap.get(k)
            if j is None:
                j = len(pmap)
                pmap[k] = j
            pk.append(j)
        for k in range(0, len(idx) - 2, 3):
            i0, i1, i2 = idx[k], idx[k + 1], idx[k + 2]
            if i0 == i1 or i1 == i2 or i0 == i2 or i0 >= len(pos) or i1 >= len(pos) or i2 >= len(pos):
                res['degenerate_triangles'] += 1
                continue
            a, b, c = pos[i0], pos[i1], pos[i2]
            e1 = (b[0] - a[0], b[1] - a[1], b[2] - a[2])
            e2 = (c[0] - a[0], c[1] - a[1], c[2] - a[2])
            nx = e1[1] * e2[2] - e1[2] * e2[1]
            ny = e1[2] * e2[0] - e1[0] * e2[2]
            nz = e1[0] * e2[1] - e1[1] * e2[0]
            if nx * nx + ny * ny + nz * nz < 1e-24:
                res['degenerate_triangles'] += 1
            vol += (a[0] * (b[1] * c[2] - b[2] * c[1]) + a[1] * (b[2] * c[0] - b[0] * c[2]) + a[2] * (b[0] * c[1] - b[1] * c[0])) / 6.0
            for e in ((pk[i0], pk[i1]), (pk[i1], pk[i2]), (pk[i2], pk[i0])):
                key = (e[0], e[1]) if e[0] < e[1] else (e[1], e[0])
                edges[key] = edges.get(key, 0) + 1
        for c in edges.values():
            if c == 1:
                res['boundary_edges'] += 1
            elif c > 2:
                res['non_manifold_edges'] += 1
        res['signed_volume'] += vol
    if xs:
        res['bbox_min'] = [round(min(xs), 4), round(min(ys), 4), round(min(zs), 4)]
        res['bbox_max'] = [round(max(xs), 4), round(max(ys), 4), round(max(zs), 4)]
        res['dimensions_m'] = {'x': round(max(xs) - min(xs), 4), 'y': round(max(ys) - min(ys), 4), 'z': round(max(zs) - min(zs), 4)}
        res['z_min'] = round(min(zs), 5)
        res['floor_at_zero'] = abs(min(zs)) <= 1e-4
    res['watertight'] = (res['boundary_edges'] == 0 and res['non_manifold_edges'] == 0 and res['triangles'] > 0)
    res['winding_ok'] = (res['signed_volume'] >= 0) if res['watertight'] else None
    res['signed_volume'] = round(res['signed_volume'], 6)
    return res


def _detect_format(fmt, path=''):
    f = (fmt or '').lower().lstrip('.')
    if not f and path:
        f = os.path.splitext(path)[1].lower().lstrip('.')
    if f == 'gltf':
        f = 'glb'
    if f not in ALLOWED_FORMATS:
        raise GeoError('unsupported format: %r (supported: glb, obj, stl)' % (fmt or path))
    return f


def load_parts_bytes(data, fmt):
    """Load any supported format into canonical Z-up Parts."""
    f = _detect_format(fmt)
    if f == 'glb':
        gltf, binb = parse_glb(data)
        parts = _gltf_to_parts(gltf, binb)
        return parts, {'format': 'glb', 'gltf': gltf, 'bin': binb}
    if f == 'obj':
        return parse_obj(data.decode('utf-8', 'ignore')), {'format': 'obj'}
    if f == 'stl':
        return parse_stl(data), {'format': 'stl'}


def convert_bytes(data, src_fmt, dst_fmt):
    src = _detect_format(src_fmt)
    dst = _detect_format(dst_fmt)
    parts, meta = load_parts_bytes(data, src)
    before = analyze_parts(parts)
    notes = []
    mtl_text = None
    if dst == 'glb':
        out = write_glb_from_parts(parts)
        if src == 'glb':
            # re-serialize in canonical roundtrip; prefer original untouched bytes when no change requested
            out = data
    elif dst == 'obj':
        out, mtl_text = write_obj_text(parts, include_mtl=True)
        out = out.encode('utf-8')
        notes.append('OBJ/MTL은 지오메트리·UV·노멀만 담습니다(텍스처 이미지는 GLB 원본에 내장).')
    elif dst == 'stl':
        out = write_stl_bytes(parts)
        notes.append('STL은 지오메트리 전용(UV·재질 없음)이며 Z-up 미터 단위입니다.')
    after_parts = parts
    after = analyze_parts(after_parts)
    return out, {'input_format': src, 'output_format': dst, 'before': before, 'after': after, 'notes': notes, 'mtl': mtl_text}


# ---------- in-place GLB accessors ----------
def _add_glb_accessor(gltf, binb, arr, comp, typ, count, target=None, minmax=None, byte_stride=None):
    fmt, sz = COMPONENT[comp]
    flat = []
    if NCOMP[typ] == 1:
        flat = list(arr)
    else:
        for t in arr:
            flat.extend(t[:NCOMP[typ]])
    data = struct.pack('<%d%s' % (len(flat), fmt), *flat)
    while len(binb) % 4:
        binb.append(0)
    off = len(binb)
    binb.extend(data)
    bv = {'buffer': 0, 'byteOffset': off, 'byteLength': len(data)}
    if target:
        bv['target'] = target
    gltf['bufferViews'].append(bv)
    acc = {'bufferView': len(gltf['bufferViews']) - 1, 'componentType': comp, 'count': count, 'type': typ}
    if minmax:
        acc['min'] = minmax[0]
        acc['max'] = minmax[1]
    gltf['accessors'].append(acc)
    return len(gltf['accessors']) - 1


def _gltf_gc(gltf, binb):
    """Drop unreferenced accessors/bufferViews and rebuild the BIN buffer."""
    # collect referenced accessors
    ref_acc = set()

    def add_acc_ref(i):
        if i is not None:
            ref_acc.add(i)

    for m in gltf.get('meshes') or []:
        for prim in m.get('primitives') or []:
            for v in (prim.get('attributes') or {}).values():
                add_acc_ref(v)
            add_acc_ref(prim.get('indices'))
            for tgt in prim.get('targets') or []:
                for v in tgt.values():
                    add_acc_ref(v)
    for sk in gltf.get('skins') or []:
        add_acc_ref(sk.get('inverseBindMatrices'))
    for an in gltf.get('animations') or []:
        for s in an.get('samplers') or []:
            add_acc_ref(s.get('input'))
            add_acc_ref(s.get('output'))
    old_accs = gltf.get('accessors') or []
    acc_map = {}
    new_accs = []
    for i, a in enumerate(old_accs):
        if i in ref_acc:
            acc_map[i] = len(new_accs)
            new_accs.append(a)

    def map_acc(i):
        return acc_map.get(i, i) if i is not None else None

    for m in gltf.get('meshes') or []:
        for prim in m.get('primitives') or []:
            if 'attributes' in prim:
                prim['attributes'] = {k: map_acc(v) for k, v in prim['attributes'].items()}
            if 'indices' in prim:
                prim['indices'] = map_acc(prim['indices'])
            for tgt in prim.get('targets') or []:
                for k in list(tgt.keys()):
                    tgt[k] = map_acc(tgt[k])
    for sk in gltf.get('skins') or []:
        if 'inverseBindMatrices' in sk:
            sk['inverseBindMatrices'] = map_acc(sk['inverseBindMatrices'])
    for an in gltf.get('animations') or []:
        for s in an.get('samplers') or []:
            s['input'] = map_acc(s['input'])
            s['output'] = map_acc(s['output'])
    gltf['accessors'] = new_accs
    # bufferViews
    ref_bv = set()
    for a in new_accs:
        if 'bufferView' in a:
            ref_bv.add(a['bufferView'])
        sp = a.get('sparse')
        if sp:
            if 'indices' in sp and 'bufferView' in sp['indices']:
                ref_bv.add(sp['indices']['bufferView'])
            if 'values' in sp and 'bufferView' in sp['values']:
                ref_bv.add(sp['values']['bufferView'])
    for img in gltf.get('images') or []:
        if 'bufferView' in img:
            ref_bv.add(img['bufferView'])
    old_bvs = gltf.get('bufferViews') or []
    new_bvs = []
    new_bin = bytearray()
    bv_map = {}
    for i, bv in enumerate(old_bvs):
        if i not in ref_bv:
            continue
        bv_map[i] = len(new_bvs)
        off = bv.get('byteOffset', 0)
        ln = bv.get('byteLength', 0)
        data = bytes(binb[off:off + ln])
        while len(new_bin) % 4:
            new_bin.append(0)
        noff = len(new_bin)
        new_bin.extend(data)
        nbv = dict(bv)
        nbv['buffer'] = 0
        nbv['byteOffset'] = noff
        new_bvs.append(nbv)
    for a in new_accs:
        if 'bufferView' in a and a['bufferView'] in bv_map:
            a['bufferView'] = bv_map[a['bufferView']]
        sp = a.get('sparse')
        if sp:
            if 'indices' in sp and 'bufferView' in sp['indices'] and sp['indices']['bufferView'] in bv_map:
                sp['indices']['bufferView'] = bv_map[sp['indices']['bufferView']]
            if 'values' in sp and 'bufferView' in sp['values'] and sp['values']['bufferView'] in bv_map:
                sp['values']['bufferView'] = bv_map[sp['values']['bufferView']]
    for img in gltf.get('images') or []:
        if 'bufferView' in img and img['bufferView'] in bv_map:
            img['bufferView'] = bv_map[img['bufferView']]
    while len(new_bin) % 4:
        new_bin.append(0)
    gltf['bufferViews'] = new_bvs
    if gltf.get('buffers'):
        gltf['buffers'][0]['byteLength'] = len(new_bin)
    else:
        gltf['buffers'] = [{'byteLength': len(new_bin)}]
    return new_bin


def _gltf_read_prim(gltf, binb, prim):
    attrs = prim.get('attributes') or {}
    pos = read_accessor(gltf, binb, attrs['POSITION']) if 'POSITION' in attrs else []
    nrm = read_accessor(gltf, binb, attrs['NORMAL']) if 'NORMAL' in attrs else None
    uv = [tuple(u[:2]) for u in read_accessor(gltf, binb, attrs['TEXCOORD_0'])] if 'TEXCOORD_0' in attrs else None
    if 'indices' in prim:
        idx = read_accessor(gltf, binb, prim['indices'])
    else:
        idx = list(range(len(pos)))
    pos = [tuple(p[:3]) for p in pos]
    if nrm is not None:
        nrm = [tuple(n[:3]) for n in nrm]
    return pos, nrm, uv, idx


def _gltf_write_prim(gltf, binb, prim, pos, nrm, uv, idx):
    attrs = prim.setdefault('attributes', {})
    mn = [min(p[k] for p in pos) for k in range(3)] if pos else [0, 0, 0]
    mx = [max(p[k] for p in pos) for k in range(3)] if pos else [0, 0, 0]
    attrs['POSITION'] = _add_glb_accessor(gltf, binb, pos, 5126, 'VEC3', len(pos), 34962, (mn, mx))
    if nrm is not None:
        attrs['NORMAL'] = _add_glb_accessor(gltf, binb, nrm, 5126, 'VEC3', len(nrm), 34962)
    else:
        attrs.pop('NORMAL', None)
    if uv is not None:
        attrs['TEXCOORD_0'] = _add_glb_accessor(gltf, binb, uv, 5126, 'VEC2', len(uv), 34962)
    else:
        attrs.pop('TEXCOORD_0', None)
    if max(idx) < 65535 if idx else True:
        prim['indices'] = _add_glb_accessor(gltf, binb, idx, 5123, 'SCALAR', len(idx), 34963)
    else:
        prim['indices'] = _add_glb_accessor(gltf, binb, idx, 5125, 'SCALAR', len(idx), 34963)


def _gltf_prim_stats(gltf):
    total_tris = 0
    total_verts = 0
    for m in gltf.get('meshes') or []:
        for prim in m.get('primitives') or []:
            if prim.get('mode', 4) != 4:
                continue
            acc = gltf['accessors'][prim['attributes']['POSITION']] if 'POSITION' in (prim.get('attributes') or {}) else None
            total_verts += acc['count'] if acc else 0
            if 'indices' in prim:
                total_tris += gltf['accessors'][prim['indices']]['count'] // 3
            elif acc:
                total_tris += acc['count'] // 3
    return total_tris, total_verts


def _gltf_world_y_range(gltf, binb):
    """min/max world Y (glTF up axis = canonical Z)"""
    mn = 1e30
    mx = -1e30
    meshes = gltf.get('meshes') or []
    for mesh_i, world, ni, node in iter_scene_meshes(gltf):
        if mesh_i >= len(meshes):
            continue
        for prim in meshes[mesh_i].get('primitives') or []:
            attrs = prim.get('attributes') or {}
            if 'POSITION' not in attrs:
                continue
            pos = read_accessor(gltf, binb, attrs['POSITION'])
            for p in pos:
                w = _transform_point(world, p)
                if w[1] < mn:
                    mn = w[1]
                if w[1] > mx:
                    mx = w[1]
    return (mn, mx) if mn < 1e29 else (0.0, 0.0)


def _gltf_shift_floor(gltf, delta_y):
    if abs(delta_y) < 1e-9:
        return 0
    nodes = gltf.get('nodes') or []
    scenes = gltf.get('scenes') or []
    if scenes:
        sc = scenes[gltf.get('scene', 0) if gltf.get('scene', 0) < len(scenes) else 0]
        roots = sc.get('nodes') or []
    else:
        roots = list(range(len(nodes)))
    count = 0
    for ri in roots:
        node = nodes[ri]
        if 'matrix' in node:
            node['matrix'][13] = node['matrix'][13] + delta_y
            count += 1
        else:
            t = node.get('translation') or [0, 0, 0]
            node['translation'] = [t[0], t[1] + delta_y, t[2]]
            count += 1
    return count


def glb_optimize(data, ratio=None, target_triangles=None, keep_textures=True):
    gltf, binb = parse_glb(data)
    total_tris_before, total_verts_before = _gltf_prim_stats(gltf)
    if ratio is None and target_triangles is not None and total_tris_before:
        ratio = float(target_triangles) / total_tris_before
    if ratio is None:
        ratio = 0.5
    ratio = max(0.001, min(1.0, float(ratio)))
    if ratio >= 1.0:
        return data, {'applied': False, 'before_tris': total_tris_before, 'after_tris': total_tris_before, 'note': 'ratio>=1 — 변경 없음'}
    meshes = gltf.get('meshes') or []
    prim_results = []
    for mesh_i, mesh in enumerate(meshes):
        for pi, prim in enumerate(mesh.get('primitives') or []):
            if prim.get('mode', 4) != 4 or 'POSITION' not in (prim.get('attributes') or {}):
                continue
            pos, nrm, uv, idx = _gltf_read_prim(gltf, binb, prim)
            ptris = len(idx) // 3
            if ptris == 0:
                continue
            if nrm is None:
                nrm = compute_vertex_normals(pos, idx)
            tgt = max(1, int(round(ptris * ratio)))
            npos, nnrm, nuv, nidx, st = decimate_arrays(pos, nrm, uv, idx, tgt)
            _gltf_write_prim(gltf, binb, prim, npos, nnrm, nuv, nidx)
            prim_results.append(st)
    if not keep_textures:
        for mat in gltf.get('materials') or []:
            pbr = mat.get('pbrMetallicRoughness')
            if pbr:
                pbr.pop('baseColorTexture', None)
                pbr.pop('metallicRoughnessTexture', None)
            mat.pop('normalTexture', None)
            mat.pop('occlusionTexture', None)
            mat.pop('emissiveTexture', None)
        gltf.pop('textures', None)
        gltf.pop('images', None)
        gltf.pop('samplers', None)
    new_bin = _gltf_gc(gltf, binb)
    out = build_glb(gltf, new_bin)
    after_tris, after_verts = _gltf_prim_stats(gltf)
    return out, {
        'applied': True, 'method': 'vertex-clustering-decimation', 'ratio': round(ratio, 4),
        'before_tris': total_tris_before, 'after_tris': after_tris,
        'before_verts': total_verts_before, 'after_verts': after_verts,
        'reduction_pct': round(100.0 * (1 - after_tris / total_tris_before), 2) if total_tris_before else 0,
        'bytes_before': len(data), 'bytes_after': len(out),
        'size_change_pct': round(100.0 * (len(out) - len(data)) / len(data), 2) if data else 0,
        'textures_preserved': bool(keep_textures),
        'primitives_changed': sum(1 for r in prim_results if r.get('applied')),
    }


def _gltf_world_bbox(gltf, binb):
    mn = [1e30, 1e30, 1e30]
    mx = [-1e30, -1e30, -1e30]
    meshes = gltf.get('meshes') or []
    for mesh_i, world, ni, node in iter_scene_meshes(gltf):
        if mesh_i >= len(meshes):
            continue
        for prim in meshes[mesh_i].get('primitives') or []:
            attrs = prim.get('attributes') or {}
            if 'POSITION' not in attrs:
                continue
            for p in read_accessor(gltf, binb, attrs['POSITION']):
                w = _transform_point(world, p)
                c = (w[0], -w[2], w[1])  # canonical Z-up
                for k in range(3):
                    if c[k] < mn[k]:
                        mn[k] = c[k]
                    if c[k] > mx[k]:
                        mx[k] = c[k]
    if mn[0] > 1e29:
        return {'bbox_min': [0, 0, 0], 'bbox_max': [0, 0, 0], 'dimensions_m': {'x': 0, 'y': 0, 'z': 0}, 'z_min': 0.0, 'floor_at_zero': True}
    return {'bbox_min': [round(v, 4) for v in mn], 'bbox_max': [round(v, 4) for v in mx],
            'dimensions_m': {'x': round(mx[0] - mn[0], 4), 'y': round(mx[1] - mn[1], 4), 'z': round(mx[2] - mn[2], 4)},
            'z_min': round(mn[2], 5), 'floor_at_zero': abs(mn[2]) <= 1e-4}


def _gltf_analyze(gltf, binb):
    parts = []
    for mesh in gltf.get('meshes') or []:
        for prim in mesh.get('primitives') or []:
            if prim.get('mode', 4) != 4 or 'POSITION' not in (prim.get('attributes') or {}):
                continue
            pos, nrm, uv, idx = _gltf_read_prim(gltf, binb, prim)
            parts.append(Part(pos, idx, nrm, uv))
    an = analyze_parts(parts)
    wb = _gltf_world_bbox(gltf, binb)
    an.update(wb)
    keys = ('triangles', 'vertices', 'z_min', 'floor_at_zero', 'degenerate_triangles', 'boundary_edges', 'non_manifold_edges',
            'watertight', 'winding_ok', 'normals_missing', 'zero_normals', 'dimensions_m', 'bbox_min', 'bbox_max', 'signed_volume')
    return {k: an.get(k) for k in keys}


def glb_repair(data, floor_to_zero=True, center_xy=False, recompute_normals=False, weld=True, fix_winding=True, remove_degenerate=True):
    gltf, binb = parse_glb(data)
    meshes = gltf.get('meshes') or []
    ops = []
    before_an = _gltf_analyze(gltf, binb)
    y_min_before, _y_max = _gltf_world_y_range(gltf, binb)
    xz = _gltf_world_xz_range(gltf, binb) if center_xy else None
    flip_needed = bool(fix_winding and before_an.get('watertight') and (before_an.get('signed_volume') or 0) < 0)
    if flip_needed:
        ops.append('flipped winding (signed volume was negative — 모델이 안쪽을 향하고 있었음)')
    for mesh in meshes:
        for prim in mesh.get('primitives') or []:
            if prim.get('mode', 4) != 4 or 'POSITION' not in (prim.get('attributes') or {}):
                continue
            pos, nrm, uv, idx = _gltf_read_prim(gltf, binb, prim)
            if not idx:
                continue
            if remove_degenerate:
                nidx = remove_degenerate_tris(idx, pos)
                if len(nidx) != len(idx):
                    ops.append('removed %d degenerate triangles' % ((len(idx) - len(nidx)) // 3))
                idx = nidx
            if weld:
                npos, nnrm, nuv, nidx2 = weld_arrays(pos, nrm, uv, idx)
                if len(npos) != len(pos):
                    ops.append('welded duplicate vertices: %d → %d' % (len(pos), len(npos)))
                pos, nrm, uv, idx = npos, nnrm, nuv, nidx2
            if flip_needed:
                new_idx = []
                for k in range(0, len(idx) - 2, 3):
                    new_idx.extend((idx[k], idx[k + 2], idx[k + 1]))
                idx = new_idx
            if recompute_normals or nrm is None or any(abs(n[0]) + abs(n[1]) + abs(n[2]) < 1e-6 for n in nrm):
                had_bad = nrm is None or any(abs(n[0]) + abs(n[1]) + abs(n[2]) < 1e-6 for n in nrm)
                nrm = compute_vertex_normals(pos, idx)
                if recompute_normals or had_bad:
                    ops.append('recomputed smooth vertex normals' + ('' if recompute_normals else ' (missing/zero normals fixed)'))
            _gltf_write_prim(gltf, binb, prim, pos, nrm, uv, idx)
    shift_y = 0.0
    shift_xz = (0.0, 0.0)
    if floor_to_zero and abs(y_min_before) > 1e-4:
        shift_y = -y_min_before
        _gltf_shift_floor(gltf, shift_y)
        ops.append('moved floor to z=0 (shift %.4f m)' % shift_y)
    if center_xy and xz:
        cx = (xz[0] + xz[1]) / 2.0
        cz = (xz[2] + xz[3]) / 2.0
        scenes = gltf.get('scenes') or [{}]
        sc = scenes[gltf.get('scene', 0) if gltf.get('scene', 0) < len(scenes) else 0]
        for ri in sc.get('nodes') or []:
            node = gltf['nodes'][ri]
            if 'matrix' in node:
                node['matrix'][12] -= cx
                node['matrix'][14] -= cz
            else:
                t = node.get('translation') or [0, 0, 0]
                node['translation'] = [t[0] - cx, t[1], t[2] - cz]
        shift_xz = (-cx, -cz)
        ops.append('centered XY (shift x=%.4f, z_gltf=%.4f)' % (-cx, -cz))
    new_bin = _gltf_gc(gltf, binb)
    out = build_glb(gltf, new_bin)
    after_an = _gltf_analyze(gltf, new_bin)
    report = {
        'changed': bool(ops), 'operations': _dedupe_ops(ops),
        'before': before_an,
        'after': after_an,
        'bytes_before': len(data), 'bytes_after': len(out),
    }
    return out, report


def _dedupe_ops(ops):
    out = []
    removed = 0
    welded_from = 0
    welded_to = 0
    weld_n = 0
    other = {}
    for o in ops:
        if o.startswith('removed '):
            mm = re.match(r'removed (\d+) degenerate', o)
            removed += int(mm.group(1)) if mm else 0
        elif o.startswith('welded duplicate vertices:'):
            mm = re.match(r'welded duplicate vertices: (\d+) → (\d+)', o)
            if mm:
                welded_from += int(mm.group(1)); welded_to += int(mm.group(2)); weld_n += 1
        elif o.startswith('recomputed smooth vertex normals'):
            other[o] = other.get(o, 0) + 1
        else:
            out.append(o)
    if welded_from > welded_to:
        out.append('welded duplicate vertices: %d → %d (%d primitives)' % (welded_from, welded_to, weld_n))
    if removed:
        out.append('removed %d degenerate triangles' % removed)
    for o, c in other.items():
        out.append(o if c == 1 else '%s (x%d primitives)' % (o, c))
    return out


def _gltf_world_xz_range(gltf, binb):
    mnx = 1e30; mxx = -1e30; mnz = 1e30; mxz = -1e30
    meshes = gltf.get('meshes') or []
    for mesh_i, world, ni, node in iter_scene_meshes(gltf):
        if mesh_i >= len(meshes):
            continue
        for prim in meshes[mesh_i].get('primitives') or []:
            attrs = prim.get('attributes') or {}
            if 'POSITION' not in attrs:
                continue
            for p in read_accessor(gltf, binb, attrs['POSITION']):
                w = _transform_point(world, p)
                mnx = min(mnx, w[0]); mxx = max(mxx, w[0]); mnz = min(mnz, w[2]); mxz = max(mxz, w[2])
    if mnx > 1e29:
        return (0.0, 0.0, 0.0, 0.0)
    return (mnx, mxx, mnz, mxz)


def optimize_bytes(data, fmt, ratio=None, target_triangles=None, preset=None, keep_textures=True):
    f = _detect_format(fmt)
    preset_cfg = PRESETS.get((preset or '').lower())
    if preset_cfg:
        if ratio is None and target_triangles is None:
            if 'target_triangles' in preset_cfg:
                target_triangles = preset_cfg['target_triangles']
            if 'ratio' in preset_cfg:
                ratio = preset_cfg['ratio']
        if preset_cfg.get('ratio') == 1.0 and ratio is None and target_triangles is None:
            ratio = 1.0
    if f == 'glb':
        return glb_optimize(data, ratio=ratio, target_triangles=target_triangles, keep_textures=keep_textures)
    parts, meta = load_parts_bytes(data, f)
    before = analyze_parts(parts)
    total = before['triangles']
    if target_triangles is not None:
        ratio = float(target_triangles) / total if total else 1.0
    if ratio is None:
        ratio = 0.5
    ratio = max(0.001, min(1.0, float(ratio)))
    if ratio >= 1.0 and not (preset and PRESETS.get(preset.lower(), {}).get('weld')):
        out, _ = convert_bytes(data, f, f) if False else (None, None)
        return data, {'applied': False, 'before_tris': total, 'after_tris': total, 'note': 'ratio>=1 — 변경 없음'}
    new_parts = []
    for part in parts:
        pos, nrm, uv, idx = part.positions, part.normals, part.uvs, part.indices
        if nrm is None:
            nrm = compute_vertex_normals(pos, idx)
        if preset and PRESETS.get(preset.lower(), {}).get('weld'):
            pos, nrm, uv, idx = weld_arrays(pos, nrm, uv, idx)
        tgt = max(1, int(round(part.tri_count() * ratio)))
        if ratio < 1.0:
            pos, nrm, uv, idx, _st = decimate_arrays(pos, nrm, uv, idx, tgt)
        new_parts.append(Part(pos, idx, nrm, uv, part.name, part.material))
    if f == 'obj':
        out_txt, _ = write_obj_text(new_parts, include_mtl=False)
        out = out_txt.encode('utf-8')
    elif f == 'stl':
        out = write_stl_bytes(new_parts)
    else:
        out = write_glb_from_parts(new_parts)
    after = analyze_parts(new_parts)
    return out, {'applied': True, 'method': 'vertex-clustering-decimation', 'ratio': round(ratio, 4),
                 'before_tris': total, 'after_tris': after['triangles'],
                 'reduction_pct': round(100.0 * (1 - after['triangles'] / total), 2) if total else 0,
                 'bytes_before': len(data), 'bytes_after': len(out),
                 'size_change_pct': round(100.0 * (len(out) - len(data)) / len(data), 2) if data else 0}


def repair_bytes(data, fmt, floor_to_zero=True, center_xy=False, recompute_normals=False, weld=True, fix_winding=True, remove_degenerate=True):
    f = _detect_format(fmt)
    if f == 'glb':
        return glb_repair(data, floor_to_zero=floor_to_zero, center_xy=center_xy, recompute_normals=recompute_normals, weld=weld, fix_winding=fix_winding, remove_degenerate=remove_degenerate)
    parts, meta = load_parts_bytes(data, f)
    before = analyze_parts(parts)
    ops = []
    if fix_winding and before['watertight'] and before['signed_volume'] < 0 and before['winding_ok'] is False:
        for part in parts:
            ni = []
            for k in range(0, len(part.indices) - 2, 3):
                ni.extend((part.indices[k], part.indices[k + 2], part.indices[k + 1]))
            part.indices = ni
        ops.append('flipped winding (signed volume was negative)')
    new_parts = []
    for part in parts:
        pos, nrm, uv, idx = part.positions, part.normals, part.uvs, part.indices
        if remove_degenerate:
            nidx = remove_degenerate_tris(idx, pos)
            if len(nidx) != len(idx):
                ops.append('removed %d degenerate triangles' % ((len(idx) - len(nidx)) // 3))
            idx = nidx
        if weld:
            pos, nrm, uv, idx2 = weld_arrays(pos, nrm, uv, idx)
            if len(pos) != len(part.positions):
                ops.append('welded duplicate vertices: %d → %d' % (len(part.positions), len(pos)))
            idx = idx2
        if recompute_normals or nrm is None or any(abs(n[0]) + abs(n[1]) + abs(n[2]) < 1e-6 for n in nrm):
            had_bad = nrm is None or any(abs(n[0]) + abs(n[1]) + abs(n[2]) < 1e-6 for n in nrm)
            nrm = compute_vertex_normals(pos, idx)
            if recompute_normals or had_bad:
                ops.append('recomputed smooth vertex normals' + ('' if recompute_normals else ' (missing/zero normals fixed)'))
        new_parts.append(Part(pos, idx, nrm, uv, part.name, part.material))
    allpos = [p for part in new_parts for p in part.positions]
    if allpos:
        zmin = min(p[2] for p in allpos)
        if floor_to_zero and abs(zmin) > 1e-4:
            dz = -zmin
            for part in new_parts:
                part.positions = [(p[0], p[1], p[2] + dz) for p in part.positions]
            ops.append('moved floor to z=0 (shift %.4f m)' % dz)
            allpos = [p for part in new_parts for p in part.positions]
        if center_xy:
            xmin = min(p[0] for p in allpos); xmax = max(p[0] for p in allpos)
            ymin = min(p[1] for p in allpos); ymax = max(p[1] for p in allpos)
            cx = (xmin + xmax) / 2.0; cy = (ymin + ymax) / 2.0
            for part in new_parts:
                part.positions = [(p[0] - cx, p[1] - cy, p[2]) for p in part.positions]
            ops.append('centered XY')
    if f == 'obj':
        out_txt, _ = write_obj_text(new_parts, include_mtl=False)
        out = out_txt.encode('utf-8')
    elif f == 'stl':
        out = write_stl_bytes(new_parts)
    else:
        out = write_glb_from_parts(new_parts)
    after = analyze_parts(new_parts)
    report = {
        'changed': bool(ops), 'operations': _dedupe_ops(ops),
        'before': {k: before.get(k) for k in ('triangles', 'vertices', 'z_min', 'floor_at_zero', 'degenerate_triangles', 'boundary_edges', 'non_manifold_edges', 'watertight', 'winding_ok', 'normals_missing', 'zero_normals', 'dimensions_m', 'bbox_min', 'bbox_max', 'signed_volume')},
        'after': {k: after.get(k) for k in ('triangles', 'vertices', 'z_min', 'floor_at_zero', 'degenerate_triangles', 'boundary_edges', 'non_manifold_edges', 'watertight', 'winding_ok', 'normals_missing', 'zero_normals', 'dimensions_m', 'bbox_min', 'bbox_max', 'signed_volume')},
        'bytes_before': len(data), 'bytes_after': len(out),
    }
    return out, report


def remove_degenerate_tris(indices, positions):
    return remove_degenerate(indices, positions)
# === GEOMETRY END ===


# ---------------------------------------------------------------------------
# Tool implementations 5-7 (convert / optimize / repair)
# ---------------------------------------------------------------------------
DEFAULT_OUT_DIR = os.environ.get('DF_OUTPUT_DIR') or os.path.join(tempfile.gettempdir(), '3dfreeland_output')


def _out_path(path, default_name):
    if path:
        path = os.path.expanduser(path)
        d = os.path.dirname(os.path.abspath(path))
        if d and not os.path.isdir(d):
            os.makedirs(d, exist_ok=True)
        return path
    os.makedirs(DEFAULT_OUT_DIR, exist_ok=True)
    return os.path.join(DEFAULT_OUT_DIR, default_name)


def _download_to_temp(url, suffix, timeout=120):
    os.makedirs(DEFAULT_OUT_DIR, exist_ok=True)
    req = urllib.request.Request(url, headers={'User-Agent': '3dfreeland-mcp/%s' % SERVER_VERSION})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = r.read()
    fd, path = tempfile.mkstemp(prefix='df_', suffix=suffix, dir=DEFAULT_OUT_DIR)
    with os.fdopen(fd, 'wb') as f:
        f.write(data)
    return path


def _resolve_model_input(idx, args, prefer_fmt=None):
    """Returns (bytes, fmt, source_label, temp_path_or_None) or raises GeoError"""
    if args.get('input_path'):
        path = os.path.expanduser(args['input_path'])
        if not os.path.exists(path):
            raise GeoError('input_path not found on this machine: %s' % path)
        data = open(path, 'rb').read()
        fmt = _detect_format(args.get('input_format') or os.path.splitext(path)[1].lstrip('.'), path)
        return data, fmt, path, None
    if args.get('asset_id') or args.get('url'):
        url = args.get('url')
        label = url
        fmt_hint = args.get('input_format')
        if args.get('asset_id'):
            a = idx['by_id'].get(args['asset_id'])
            if not a:
                raise GeoError('asset not found: %s' % args['asset_id'])
            want = (fmt_hint or prefer_fmt or 'GLB').upper()
            f = _find_file(a, want)
            if f:
                url = f.get('url')
                fmt_hint = want
            else:
                url = _a_web_glb(a) or _a_page(a)
                fmt_hint = 'glb'
            label = '%s (%s)' % (a['id'], url)
        suffix = '.' + (fmt_hint or url.split('?')[0].rsplit('.', 1)[-1] or 'glb').lower().lstrip('.')
        if not suffix or len(suffix) > 6:
            suffix = '.glb'
        path = _download_to_temp(url, suffix)
        fmt = _detect_format(fmt_hint or suffix.lstrip('.'), path)
        return open(path, 'rb').read(), fmt, label, path
    raise GeoError('one of input_path, url or asset_id is required')


def _cli_command(tool, args):
    sub = tool.replace('_3d_model', '').replace('_3d_assets', '').replace('_3d_license', 'license')
    if sub == 'check_license':
        sub = 'license'
    parts = ['python3', '3dfreeland_mcp_server.py', sub]
    if args.get('input_path'):
        parts.append(os.path.expanduser(str(args['input_path'])))
    elif args.get('asset_id'):
        parts += ['--asset', str(args['asset_id'])]
    elif args.get('url'):
        parts += ['--url', str(args['url'])]
    if args.get('output_format'):
        parts += ['--to', str(args['output_format'])]
    if args.get('output_path'):
        parts += ['-o', str(args['output_path'])]
    if args.get('preset'):
        parts += ['--preset', str(args['preset'])]
    if args.get('target_triangles'):
        parts += ['--target-triangles', str(args['target_triangles'])]
    if args.get('ratio'):
        parts += ['--ratio', str(args['ratio'])]
    if tool == 'repair_3d_model':
        neg = {'floor_to_zero': '--no-floor-to-zero', 'recompute_normals': '--no-recompute-normals', 'weld': '--no-weld',
               'fix_winding': '--no-fix-winding', 'remove_degenerate': '--no-remove-degenerate'}
        for k, flag in neg.items():
            if args.get(k) is False:
                parts.append(flag)
        if args.get('center_xy'):
            parts.append('--center-xy')
    return ' '.join("'%s'" % p if ' ' in p else p for p in parts)


def _command_hint(tool, args, params, note=None):
    cmd = _cli_command(tool, args)
    out = {'ok': True, 'executed': False, 'tool': tool, 'params': params,
           'local_command': cmd,
           'download_server': RAW_BASE + '/mcp/python/3dfreeland_mcp_server.py',
           'sdk_python': 'pip install "git+https://github.com/rjswnto789-sketch/3dfreeland-assets.git#subdirectory=sdk/python" && 3dfreeland %s ...' % tool.replace('_3d_model', '').replace('check_3d_license', 'license'),
           'note': note or '이 MCP 서버는 원격(HTTP) 모드에서 로컬 파일에 접근할 수 없어 변환 파라미터와 로컬 실행 명령을 반환했습니다. stdio 또는 로컬 --http 서버에서는 파일이 실제로 변환됩니다.'}
    return out


def tool_convert(idx, args):
    dst = (args.get('output_format') or args.get('to') or '').lower()
    if dst not in ALLOWED_FORMATS:
        return {'error': "output_format must be one of 'glb', 'obj', 'stl'"}
    params = {'output_format': dst, 'input_format': args.get('input_format')}
    if args.get('mode') == 'command_only' or (not args.get('input_path') and not args.get('url') and not args.get('asset_id')):
        return _command_hint('convert_3d_model', args, params)
    try:
        data, src, source, tmp = _resolve_model_input(idx, args, prefer_fmt=args.get('input_format'))
    except Exception as e:
        return _command_hint('convert_3d_model', args, params, note='입력 파일을 가져오지 못했습니다: %s' % e)
    if src == dst:
        out_bytes = data
        info = {'input_format': src, 'output_format': dst, 'notes': ['이미 같은 포맷입니다 — 원본 그대로 반환'], 'before': None, 'after': None}
    else:
        try:
            out_bytes, info = convert_bytes(data, src, dst)
        except Exception as e:
            return {'ok': False, 'error': 'conversion failed: %s' % e, 'params': params, 'local_command': _cli_command('convert_3d_model', args)}
    default_name = os.path.splitext(os.path.basename(source))[0] if args.get('input_path') else (args.get('asset_id') or 'model')
    if not args.get('input_path'):
        default_name = re.sub(r'[^0-9A-Za-z_.-]+', '_', default_name)[:60] or 'model'
    out_path = _out_path(args.get('output_path'), '%s.%s' % (default_name, dst))
    with open(out_path, 'wb') as f:
        f.write(out_bytes)
    mtl_path = None
    if dst == 'obj' and info.get('mtl') and args.get('include_mtl', True):
        mtl_path = os.path.splitext(out_path)[0] + '.mtl'
        with open(mtl_path, 'w', encoding='utf-8') as f:
            f.write(info['mtl'])
    if tmp:
        try:
            os.remove(tmp)
        except OSError:
            pass
    before = info.get('before') or {}
    out = {
        'ok': True, 'executed': True, 'source': source, 'input_format': src, 'output_format': dst,
        'output_path': out_path, 'mtl_path': mtl_path, 'bytes_in': len(data), 'bytes_out': len(out_bytes),
        'triangles_in': before.get('triangles'), 'triangles_out': (info.get('after') or {}).get('triangles'),
        'dimensions_m': (info.get('after') or {}).get('dimensions_m'), 'z_min': (info.get('after') or {}).get('z_min'),
        'notes': (info.get('notes') or []) + ['좌표계: OBJ/STL은 Z-up 미터, GLB는 Y-up 미터.'],
        'axes_note': 'GLB(Y-up) ↔ OBJ/STL(Z-up) 변환 시 축을 자동 변환합니다.',
    }
    return out


def tool_optimize(idx, args):
    preset = args.get('preset')
    ratio = args.get('ratio')
    target = args.get('target_triangles')
    if preset and preset.lower() not in PRESETS:
        return {'error': 'unknown preset: %s' % preset, 'presets': list(PRESETS.keys())}
    params = {'preset': preset, 'ratio': ratio, 'target_triangles': target, 'keep_textures': args.get('keep_textures', True)}
    if args.get('mode') == 'command_only' or (not args.get('input_path') and not args.get('url') and not args.get('asset_id')):
        return _command_hint('optimize_3d_model', args, params)
    try:
        data, src, source, tmp = _resolve_model_input(idx, args, prefer_fmt='GLB')
    except Exception as e:
        return _command_hint('optimize_3d_model', args, params, note='입력 파일을 가져오지 못했습니다: %s' % e)
    dst = (args.get('output_format') or src).lower()
    if dst not in ALLOWED_FORMATS:
        dst = src
    try:
        if src == 'glb' and dst == 'glb':
            out_bytes, info = optimize_bytes(data, 'glb', ratio=ratio, target_triangles=target, preset=preset, keep_textures=args.get('keep_textures', True))
        else:
            # optimize in source format, then convert if needed
            opt_bytes, info = optimize_bytes(data, src, ratio=ratio, target_triangles=target, preset=preset, keep_textures=True)
            if dst != src:
                out_bytes, cinfo = convert_bytes(opt_bytes, src, dst)
            else:
                out_bytes = opt_bytes
    except Exception as e:
        return {'ok': False, 'error': 'optimization failed: %s' % e, 'params': params, 'local_command': _cli_command('optimize_3d_model', args)}
    default_name = os.path.splitext(os.path.basename(source))[0] if args.get('input_path') else re.sub(r'[^0-9A-Za-z_.-]+', '_', (args.get('asset_id') or 'model'))[:60]
    out_path = _out_path(args.get('output_path'), '%s_optimized.%s' % (default_name or 'model', dst))
    with open(out_path, 'wb') as f:
        f.write(out_bytes)
    if tmp:
        try:
            os.remove(tmp)
        except OSError:
            pass
    cfg = PRESETS.get((preset or '').lower())
    return {
        'ok': True, 'executed': True, 'source': source, 'input_format': src, 'output_format': dst,
        'output_path': out_path, 'preset': preset, 'preset_note': (cfg or {}).get('note'),
        'bytes_in': len(data), 'bytes_out': len(out_bytes), 'stats': info,
        'quality_note': ('텍스처·재질은 그대로 보존하고 지오메트리 삼각형만 버텍스 클러스터링으로 줄였습니다. 프리셋별 목표를 넘지 않도록 격자 해상도를 자동 선택합니다.' if src == 'glb' and dst == 'glb' else '지오메트리 삼각형을 줄여 다시 기록했습니다. 원본은 변경하지 않습니다.'),
    }


def tool_repair(idx, args):
    opts = {
        'floor_to_zero': args.get('floor_to_zero', True),
        'center_xy': args.get('center_xy', False),
        'recompute_normals': args.get('recompute_normals', False),
        'weld': args.get('weld', True),
        'fix_winding': args.get('fix_winding', True),
        'remove_degenerate': args.get('remove_degenerate', True),
    }
    if args.get('mode') == 'command_only' or (not args.get('input_path') and not args.get('url') and not args.get('asset_id')):
        return _command_hint('repair_3d_model', args, opts)
    try:
        data, src, source, tmp = _resolve_model_input(idx, args, prefer_fmt='GLB')
    except Exception as e:
        return _command_hint('repair_3d_model', args, opts, note='입력 파일을 가져오지 못했습니다: %s' % e)
    dst = (args.get('output_format') or src).lower()
    if dst not in ALLOWED_FORMATS:
        dst = src
    try:
        if src == 'glb' and dst == 'glb':
            out_bytes, report = repair_bytes(data, 'glb', **opts)
        else:
            rep_bytes, report = repair_bytes(data, src, **opts)
            if dst != src:
                out_bytes, _c = convert_bytes(rep_bytes, src, dst)
            else:
                out_bytes = rep_bytes
    except Exception as e:
        return {'ok': False, 'error': 'repair failed: %s' % e, 'params': opts, 'local_command': _cli_command('repair_3d_model', args)}
    default_name = os.path.splitext(os.path.basename(source))[0] if args.get('input_path') else re.sub(r'[^0-9A-Za-z_.-]+', '_', (args.get('asset_id') or 'model'))[:60]
    out_path = _out_path(args.get('output_path'), '%s_repaired.%s' % (default_name or 'model', dst))
    with open(out_path, 'wb') as f:
        f.write(out_bytes)
    if tmp:
        try:
            os.remove(tmp)
        except OSError:
            pass
    return {'ok': True, 'executed': True, 'source': source, 'input_format': src, 'output_format': dst,
            'output_path': out_path, 'diagnosis_and_repair': report, 'options': opts,
            'note': '원본 파일은 변경하지 않고 새 파일로 저장했습니다.'}


# ---------------------------------------------------------------------------
# Scene generator — natural language -> catalog assets + procedural env -> real GLB
# (engine: scene_generator/scene_generator.py, shared with the JS twin + browser page)
# ---------------------------------------------------------------------------
_SCENE_ENGINE = None


def _find_repo_subpath(rel):
    """Walk up from this file (and the cwd) to find a repo-relative path such as scene_generator/scene_generator.py."""
    here = os.path.dirname(os.path.abspath(__file__))
    cur = here
    for _ in range(7):
        p = os.path.join(cur, rel)
        if os.path.exists(p):
            return os.path.abspath(p)
        nxt = os.path.dirname(cur)
        if nxt == cur:
            break
        cur = nxt
    p = os.path.join(os.getcwd(), rel)
    return os.path.abspath(p) if os.path.exists(p) else None


def _scene_engine():
    """Load scene_generator/scene_generator.py — local repo copy first, then GitHub raw (single-file installs)."""
    global _SCENE_ENGINE
    if _SCENE_ENGINE is not None:
        return _SCENE_ENGINE
    import importlib.util as _ilu
    src_path = _find_repo_subpath(os.path.join('scene_generator', 'scene_generator.py'))
    if src_path is None:
        cache = os.path.join(tempfile.gettempdir(), 'df_scene_generator.py')
        if not os.path.exists(cache):
            url = RAW_BASE + '/scene_generator/scene_generator.py'
            req = urllib.request.Request(url, headers={'User-Agent': '3dfreeland-mcp/%s' % SERVER_VERSION})
            with urllib.request.urlopen(req, timeout=60) as r:
                with open(cache, 'wb') as f:
                    f.write(r.read())
        src_path = cache
    spec = _ilu.spec_from_file_location('df_scene_generator', src_path)
    mod = _ilu.module_from_spec(spec)
    spec.loader.exec_module(mod)
    _SCENE_ENGINE = mod
    return mod


def _scene_pack_index(eng):
    pj = _find_repo_subpath(os.path.join('scene_generator', 'pack', 'pack.json'))
    if pj:
        pd = os.path.dirname(pj)
        return eng.load_pack_index(pd), pd
    cache_dir = os.path.join(tempfile.gettempdir(), 'df_scene_pack')
    os.makedirs(cache_dir, exist_ok=True)
    pack_json = os.path.join(cache_dir, 'pack.json')
    if not os.path.exists(pack_json):
        try:
            url = RAW_BASE + '/scene_generator/pack/pack.json'
            req = urllib.request.Request(url, headers={'User-Agent': '3dfreeland-mcp/%s' % SERVER_VERSION})
            with urllib.request.urlopen(req, timeout=60) as r:
                with open(pack_json, 'wb') as f:
                    f.write(r.read())
        except Exception:
            return {}, cache_dir
    return eng.load_pack_index(cache_dir), cache_dir


def tool_generate_scene(idx, args):
    prompt = (args.get('prompt') or args.get('query') or '').strip()
    if not prompt:
        return {'ok': False, 'error': 'prompt가 필요합니다. 예: "해 질 녘 중세 마을, 우물과 대장간, 나무 4그루"',
                'presets': ['medieval-village', 'future-city', 'zombie-survival-map', 'space-station', 'forest-river', 'apartment-interior', 'freeform'],
                'web_page': 'https://hanpan-rest-arcade.blogspot.com/p/ai-scene-generator.html'}
    try:
        eng = _scene_engine()
    except Exception as e:
        return {'ok': False, 'error': 'scene_generator engine을 불러오지 못했습니다: %s' % e,
                'local_command': 'python3 scene_generator/scene_generator.py "%s"' % prompt.replace('"', ' ')}
    pack_index, pack_dir = _scene_pack_index(eng)
    mode = str(args.get('mode') or 'auto').lower()
    include_glb = (args.get('include_glb', True) is not False) and mode != 'plan_only'
    options = {
        'preset': args.get('preset') or None,
        'seed': args.get('seed'),
        'max_assets': int(args.get('max_assets') or 18),
        'only_pack': bool(args.get('only_pack', True)),
        'allow_remote_assets': bool(args.get('allow_remote_assets', True)),
    }
    options['max_assets'] = max(4, min(36, options['max_assets']))
    if options['preset'] and options['preset'] not in getattr(eng, 'PRESETS', {}):
        return {'ok': False, 'error': 'unknown preset: %s' % options['preset'], 'presets': list(eng.PRESETS.keys())}
    t0 = time.time()
    try:
        res = eng.generate_scene(prompt, options, catalog=idx['data'], pack_index=pack_index,
                                 include_glb=include_glb, pack_dir=pack_dir)
    except Exception as e:
        return {'ok': False, 'error': 'scene generation failed: %s: %s' % (type(e).__name__, e),
                'local_command': 'python3 scene_generator/scene_generator.py "%s"' % prompt.replace('"', ' ')}
    m = res['manifest']
    preset_id = m['preset']['id']
    seed = m['seed']
    stem = '3dfreeland_scene_%s_%d' % (preset_id, seed)
    out = {'ok': True, 'executed': True, 'prompt': prompt, 'preset': m['preset'], 'seed': seed,
           'parsed': m['parsed'], 'stats': m['stats'],
           'assets': [{'id': a['id'], 'title': a['title'], 'role': a['role'], 'position': a['position'],
                       'rotation_y_deg': a['rotation_y_deg'], 'scale': a['scale'], 'dimensions_m': a['dimensions_m'],
                       'geometry_source': a['geometry_source'], 'page_url': a['page_url']} for a in m['assets']],
           'environment': m['environment'], 'coordinate_system': m['coordinate_system'],
           'license': m['license'], 'attribution': m['attribution'],
           'web_page': 'https://hanpan-rest-arcade.blogspot.com/p/ai-scene-generator.html',
           'elapsed_s': round(time.time() - t0, 2)}
    if include_glb and res.get('glb') is not None:
        out_path = _out_path(args.get('output_path'), stem + '.glb')
        try:
            with open(out_path, 'wb') as f:
                f.write(res['glb'])
        except Exception as e:
            out['ok'] = False
            out['error'] = 'GLB 저장 실패: %s' % e
            out['glb'] = res.get('glb_info')
            return out
        out['glb'] = dict(res['glb_info'], output_path=out_path)
        manifest_path = args.get('manifest_path') or (os.path.splitext(out_path)[0] + '.manifest.json')
        try:
            with open(manifest_path, 'w', encoding='utf-8') as f:
                json.dump(m, f, ensure_ascii=False, indent=2)
            out['manifest_path'] = manifest_path
        except Exception as e:
            out['manifest_path_error'] = str(e)
    else:
        out['glb'] = None
        out['note'] = 'plan_only — GLB는 생성하지 않았습니다.'
    if args.get('include_manifest'):
        out['manifest'] = m
    out['next_steps'] = ['브라우저에서 3D 미리보기·다시 내보내기: https://hanpan-rest-arcade.blogspot.com/p/ai-scene-generator.html',
                         '출처 표기: ' + m['attribution']]
    return out


# ---------------------------------------------------------------------------
# Open 3D Command Engine (command_engine/command_engine.py) — 8 structured ops
#   search · create · place · modify · optimize · build_scene · save · export
# ---------------------------------------------------------------------------
_COMMAND_ENGINE = None


def _command_engine_module():
    """Load command_engine/command_engine.py — local repo copy first, then GitHub raw (single-file installs)."""
    global _COMMAND_ENGINE
    if _COMMAND_ENGINE is not None:
        return _COMMAND_ENGINE
    import importlib.util as _ilu
    src_path = _find_repo_subpath(os.path.join('command_engine', 'command_engine.py'))
    if src_path is None:
        cache_dir = os.path.join(tempfile.gettempdir(), 'df_command_engine')
        os.makedirs(cache_dir, exist_ok=True)
        cache = os.path.join(cache_dir, 'command_engine.py')
        if not os.path.exists(cache):
            url = RAW_BASE + '/command_engine/command_engine.py'
            req = urllib.request.Request(url, headers={'User-Agent': '3dfreeland-mcp/%s' % SERVER_VERSION})
            with urllib.request.urlopen(req, timeout=60) as r:
                with open(cache, 'wb') as f:
                    f.write(r.read())
        src_path = cache
    spec = _ilu.spec_from_file_location('df_command_engine', src_path)
    mod = _ilu.module_from_spec(spec)
    spec.loader.exec_module(mod)
    _COMMAND_ENGINE = mod
    return mod


def _json_safe_command_result(res):
    """Strip binary payloads from an engine run result so it is small and JSON-serializable for MCP."""
    out = dict(res)
    clean = []
    for r in res.get('results', []):
        rr = dict(r)
        rr.pop('data', None)
        if r.get('mtl'):
            rr['mtl_bytes'] = len(r['mtl'].encode('utf-8')) if isinstance(r['mtl'], str) else len(r['mtl'])
            rr.pop('mtl', None)
        if 'freeland' in rr and isinstance(rr['freeland'], dict):
            f = rr['freeland']
            rr['freeland_summary'] = {'schema': f.get('schema'), 'name': f.get('name'), 'entities': len(f.get('entities', [])),
                                       'scene': {'prompt': (f.get('scene') or {}).get('prompt'), 'preset': ((f.get('scene') or {}).get('preset') or {}).get('id'), 'seed': (f.get('scene') or {}).get('seed')},
                                       'consent': f.get('consent')}
            rr.pop('freeland', None)
        if 'submission' in rr and isinstance(rr['submission'], dict):
            sub = rr['submission']
            rr['submission_summary'] = {'schema': sub.get('schema'), 'title': sub.get('title'), 'consent': sub.get('consent'), 'glb': sub.get('glb'),
                                        'source_assets': [x.get('id') for x in sub.get('source_assets') or []],
                                        'community_upload_url': (sub.get('publication') or {}).get('community_upload_url')}
            rr.pop('submission', None)
        clean.append(rr)
    out['results'] = clean
    return out


def tool_execute_commands(idx, args):
    prompt_keys = ('commands', 'project', 'command', 'instruction', 'prompt', 'text', 'natural', 'json')
    if not any(args.get(k) not in (None, '', []) for k in prompt_keys):
        return {'ok': False, 'error': 'execute_3d_commands requires commands[] (JSON command array), project {name, commands[]} or instruction (natural language).',
                'ops': ['search', 'create', 'place', 'modify', 'optimize', 'build_scene', 'save', 'export'],
                'example': {'commands': [{'op': 'build_scene', 'prompt': '해 질 녘 중세 마을, 우물과 대장간, 나무 4그루', 'seed': 42},
                                         {'op': 'modify', 'target': 'last', 'material': {'color': '#cc8844'}},
                                         {'op': 'export', 'format': 'glb'},
                                         {'op': 'save', 'name': 'my-scene'}]},
                'web_page': 'https://hanpan-rest-arcade.blogspot.com/p/ai-3d-command-engine.html'}
    try:
        ce = _command_engine_module()
    except Exception as e:
        return {'ok': False, 'error': 'command_engine engine을 불러오지 못했습니다: %s' % e,
                'local_command': 'python3 command_engine/command_engine.py --project project.json --out-dir out/'}
    # ---- normalize input (commands / project / instruction / single command)
    inp = None
    if args.get('commands') is not None:
        inp = {'commands': args.get('commands')}
        if args.get('name'):
            inp['name'] = args['name']
    elif args.get('project') is not None:
        inp = args.get('project')
    elif args.get('instruction') is not None or args.get('text') is not None:
        inp = args.get('instruction') if args.get('instruction') is not None else args.get('text')
    elif args.get('prompt') is not None:
        inp = {'prompt': args.get('prompt')}
    elif args.get('command') is not None:
        inp = args.get('command')
    elif args.get('natural') is not None:
        inp = args.get('natural')

    out_dir = args.get('output_dir') or os.environ.get('DF_OUTPUT_DIR') or os.path.join(tempfile.gettempdir(), '3dfreeland_commands')
    emit = args.get('emit_files', True) is not False
    # ---- give export/save commands concrete output paths (so files land in output_dir)
    SG = _scene_engine()
    if isinstance(inp, dict) and isinstance(inp.get('commands'), list):
        proj_name = inp.get('name')
        for c in inp['commands']:
            if not isinstance(c, dict):
                continue
            op = str(c.get('op') or c.get('cmd') or c.get('command') or '').lower()
            if emit and op == 'export' and not c.get('path') and not c.get('no_file'):
                fmt = str(c.get('format') or c.get('output_format') or 'glb').lower()
                stem = str(c.get('filename') or '').rsplit('.', 1)[0] if c.get('filename') else None
                if not stem:
                    stem = (proj_name or '3dfreeland_scene').lower().replace(' ', '-')
                c['path'] = os.path.join(out_dir, stem + '.' + fmt)
            if emit and op == 'save':
                if not c.get('path') and not c.get('no_file'):
                    nm = str(c.get('name') or proj_name or '3dfreeland_project')
                    c['path'] = os.path.join(out_dir, re.sub(r'[^a-z0-9가-힣]+', '-', nm.lower()).strip('-')[:48] + '.freeland')
                if c.get('consent') and isinstance(c.get('consent'), dict) and c['consent'].get('agreed') is True and not c.get('submission_path'):
                    nm = str(c.get('name') or proj_name or '3dfreeland_project')
                    c['submission_path'] = os.path.join(out_dir, re.sub(r'[^a-z0-9가-힣]+', '-', nm.lower()).strip('-')[:48] + '.submission.json')
    if isinstance(inp, list):
        proj_name = None
        for c in inp:
            if not isinstance(c, dict):
                continue
            op = str(c.get('op') or c.get('cmd') or c.get('command') or '').lower()
            if emit and op == 'export' and not c.get('path') and not c.get('no_file'):
                fmt = str(c.get('format') or c.get('output_format') or 'glb').lower()
                c['path'] = os.path.join(out_dir, '3dfreeland_scene.' + fmt)
            if emit and op == 'save' and not c.get('path') and not c.get('no_file'):
                nm = str(c.get('name') or '3dfreeland_project')
                c['path'] = os.path.join(out_dir, re.sub(r'[^a-z0-9가-힣]+', '-', nm.lower()).strip('-')[:48] + '.freeland')

    pack_index, pack_dir = _scene_pack_index(SG)
    try:
        engine = ce.CommandEngine(catalog=idx['data'], pack_dir=pack_dir, output_dir=out_dir)
        t0 = time.time()
        res = engine.run(inp, {'return_entities': bool(args.get('return_entities')), 'stop_on_error': bool(args.get('stop_on_error'))})
        res = _json_safe_command_result(res)
    except Exception as e:
        return {'ok': False, 'error': 'command engine failed: %s: %s' % (type(e).__name__, e),
                'local_command': 'python3 command_engine/command_engine.py --project project.json --out-dir out/'}
    out = {
        'ok': res.get('ok'), 'executed': res.get('executed'), 'failed': res.get('failed'), 'input_kind': res.get('input_kind'),
        'schema': res.get('schema'), 'engine': res.get('engine'), 'results': res.get('results'),
        'entity_count': res['state']['entity_count'], 'assets': res['state']['assets'], 'primitives': res['state']['primitives'],
        'scene': res['state'].get('scene'), 'outputs': res['state'].get('outputs'),
        'last_export': res['state'].get('last_export'), 'last_save': res['state'].get('last_save'),
        'web_page': 'https://hanpan-rest-arcade.blogspot.com/p/ai-3d-command-engine.html',
        'elapsed_s': round(time.time() - t0, 2),
        'next_steps': ['브라우저에서 같은 명령을 JSON·postMessage·URL 파라미터로 실행·미리보기: https://hanpan-rest-arcade.blogspot.com/p/ai-3d-command-engine.html',
                       '공개 등록은 사용자 미리보기 + 명시적 동의(consent.agreed=true) 뒤에만 save 명령으로 제출 JSON이 생성됩니다(자동 게시 없음).'],
    }
    if args.get('return_state'):
        out['entities'] = res['state'].get('entities')
    if args.get('include_freeland'):
        # include the saved project JSON when present
        for r in res.get('results', []):
            if r.get('op') == 'save' and r.get('path'):
                try:
                    with open(r['path'], encoding='utf-8') as f:
                        out['freeland'] = json.load(f)
                except Exception:
                    pass
    return out


# ---------------------------------------------------------------------------
# Tool registry (schemas)
# ---------------------------------------------------------------------------
def _tools(idx=None):
    cats = []
    usecases = []
    if idx:
        cats = [c['id'] for c in idx['data'].get('categories', [])]
        usecases = [u['id'] for u in idx['data'].get('usecases', [])]
    return [
        {
            'name': 'search_3d_assets',
            'title': '3D 에셋 검색 (Search 3D assets)',
            'description': ('3DFreeland 무료 3D 에셋 274종을 한/영 자연어로 검색합니다. 카테고리·라이선스·포맷·모듈 규격(web/threejs/unity/unreal/godot/blender/archviz/mobile/vr/3d-printing/pbr-2k/rigged)·삼각형 상한(문장의 "5만 트라이 이하" 자동 인식)으로 필터링하고 '
                            '자연어 토큰 일치도+용도 적합도+품질 점수로 랭킹합니다. 검색 실패 시 유사 대체 모델을 suggestions로 자동 제안합니다. 응답은 저토큰 간결 형식입니다.'),
            'inputSchema': {
                'type': 'object',
                'properties': {
                    'query': {'type': 'string', 'description': '자연어 검색어. 예: "모바일 게임 주방 가전 5만 트라이 이하 CC BY", "outdoor bbq under 50k triangles CC BY", "와인 셀러"'},
                    'category': {'type': 'string', 'description': '카테고리 한글명·영문 id. 예: 가구, 소품, 건축, 건축·도시, 자연, 게임 소품, SF, 캐릭터·동물'},
                    'license': {'type': 'string', 'description': '라이선스 필터: "CC BY 4.0", "CC BY", "commercial", "CC BY-SA", "CC0"'},
                    'format': {'type': 'string', 'description': '필수 포맷: GLB, GLTF, BLEND, FBX, OBJ, STL, TEXTURE_2K, COMPLETE'},
                    'module_spec': {'type': 'string', 'description': '모듈·파이프라인 규격 필터: web, threejs, unity, unreal, godot, blender, archviz, mobile, vr, 3d-printing, pbr-2k, rigged'},
                    'usecase': {'type': 'string', 'enum': usecases or ['mobile-game', 'pc-game', 'web', 'vr-ar', 'archviz', 'render', '3d-printing'], 'description': '용도 가중치'},
                    'max_triangles': {'type': 'integer', 'minimum': 0, 'description': '삼각형 수 상한. 예: 50000'},
                    'limit': {'type': 'integer', 'minimum': 1, 'maximum': 30, 'default': 6},
                    'sort': {'type': 'string', 'enum': ['relevance', 'quality', 'triangles_asc', 'triangles_desc', 'newest'], 'default': 'relevance'},
                },
                'required': ['query'],
            },
            'annotations': {'readOnlyHint': True, 'idempotentHint': True, 'openWorldHint': True},
        },
        {
            'name': 'get_3d_asset',
            'title': '3D 에셋 상세 조회 (Get 3D asset)',
            'description': 'id로 에셋 1종의 상세 메타·규격(치수 m, 축/원점, 삼각형·정점·메시·재질, 텍스처)·라이선스·포맷·Release 파일별 직링크 다운로드 URL·SHA-256·미리보기·어트리뷰션 문구를 반환합니다.',
            'inputSchema': {
                'type': 'object',
                'properties': {
                    'id': {'type': 'string', 'description': '에셋 id (search_3d_assets 결과의 id)'},
                    'include_similar': {'type': 'boolean', 'default': False},
                    'max_description_chars': {'type': 'integer', 'default': 700},
                },
                'required': ['id'],
            },
            'annotations': {'readOnlyHint': True, 'idempotentHint': True, 'openWorldHint': False},
        },
        {
            'name': 'get_ready_to_use_asset',
            'title': '바로 쓰는 에셋 1회 호출 (Ready-to-use asset)',
            'description': ('검색 → 최적 모델 선택 → 용도/포맷별 최적 다운로드 URL 선택 → three.js·Blender·trimesh·curl 사용 스니펫 → CC BY 4.0 어트리뷰션까지 1회 호출로 반환합니다. '
                            '예: "웹 three.js에 넣을 소파", "3D 프린팅할 등대", "blender용 와인장".'),
            'inputSchema': {
                'type': 'object',
                'properties': {
                    'query': {'type': 'string', 'description': '원하는 에셋 설명 (한/영)'},
                    'usecase': {'type': 'string', 'description': 'web, threejs, mobile-game, pc-game, unity, unreal, godot, blender, archviz, render, 3d-printing'},
                    'format': {'type': 'string', 'description': '선호 포맷 (GLB, STL, FBX, OBJ, BLEND). 없으면 용도에 맞춰 자동 선택'},
                    'license': {'type': 'string', 'description': '라이선스 필터'},
                    'max_triangles': {'type': 'integer', 'description': '삼각형 상한'},
                    'asset_id': {'type': 'string', 'description': '검색 없이 id로 바로 받기'},
                },
                'required': [],
            },
            'annotations': {'readOnlyHint': True, 'idempotentHint': True, 'openWorldHint': True},
        },
        {
            'name': 'batch_get_3d_assets',
            'title': '여러 에셋 일괄 조회·다운로드 매니페스트 (Batch get)',
            'description': '여러 id(또는 query 상위 N개)를 한 번에 조회해 포맷별 직링크·SHA-256·어트리뷰션과 다운로드 매니페스트(파일 수, 총 바이트)를 반환합니다. 없는 id는 did_you_mean과 함께 not_found로 알려줍니다.',
            'inputSchema': {
                'type': 'object',
                'properties': {
                    'ids': {'type': 'array', 'items': {'type': 'string'}, 'description': '에셋 id 목록 (최대 60)'},
                    'query': {'type': 'string', 'description': 'ids 대신 검색어로 상위 N개 일괄 조회'},
                    'limit': {'type': 'integer', 'default': 5},
                    'formats': {'type': 'array', 'items': {'type': 'string'}, 'description': '받을 포맷 목록. 기본 ["GLB"]'},
                    'category': {'type': 'string'}, 'license': {'type': 'string'}, 'usecase': {'type': 'string'},
                    'max_triangles': {'type': 'integer'}, 'module_spec': {'type': 'string'},
                    'include_sha256': {'type': 'boolean', 'default': True},
                },
                'required': [],
            },
            'annotations': {'readOnlyHint': True, 'idempotentHint': True, 'openWorldHint': True},
        },
        {
            'name': 'convert_3d_model',
            'title': '3D 모델 포맷 변환 GLB↔OBJ↔STL (Convert)',
            'description': ('GLB·OBJ·STL을 서로 변환합니다. input_path(로컬 파일), url, asset_id(다운로드 후 변환) 중 하나를 받아 output_format(glb|obj|stl)로 실제 변환해 output_path에 저장합니다. '
                            'GLB↔OBJ/STL은 Y-up↔Z-up 축을 자동 변환하고, OBJ는 MTL 동반, STL은 Z-up 미터입니다. 파일에 접근할 수 없는 원격 모드에서는 변환 파라미터와 로컬 실행 명령을 반환합니다.'),
            'inputSchema': {
                'type': 'object',
                'properties': {
                    'input_path': {'type': 'string', 'description': '로컬 파일 경로 (.glb/.obj/.stl)'},
                    'url': {'type': 'string', 'description': '원격 모델 직링크'},
                    'asset_id': {'type': 'string', 'description': '3DFreeland 에셋 id — Release 원본을 받아 변환'},
                    'input_format': {'type': 'string', 'enum': ['glb', 'obj', 'stl']},
                    'output_format': {'type': 'string', 'enum': ['glb', 'obj', 'stl']},
                    'output_path': {'type': 'string', 'description': '출력 파일 경로 (기본: 임시 폴더/<id>.<fmt>)'},
                    'include_mtl': {'type': 'boolean', 'default': True},
                    'mode': {'type': 'string', 'enum': ['auto', 'command_only'], 'default': 'auto'},
                },
                'required': ['output_format'],
            },
            'annotations': {'readOnlyHint': False, 'destructiveHint': False, 'idempotentHint': True, 'openWorldHint': True},
        },
        {
            'name': 'optimize_3d_model',
            'title': '3D 모델 폴리곤·용량 최적화 (Optimize)',
            'description': ('용도별 프리셋(mobile-game 1.5만, web 3만, vr-ar 4.5만, pc-game 8만, archviz 50%, render 70%, 3d-printing 용접만) 또는 ratio/target_triangles로 실제 폴리곤을 줄입니다. '
                            '버텍스 클러스터링 디시메이션으로 격자 해상도를 자동 탐색하며, GLB는 재질·2K 텍스처 이미지를 그대로 보존합니다. 결과는 새 파일로 저장하고 전후 통계를 반환합니다.'),
            'inputSchema': {
                'type': 'object',
                'properties': {
                    'input_path': {'type': 'string'}, 'url': {'type': 'string'}, 'asset_id': {'type': 'string'},
                    'preset': {'type': 'string', 'enum': list(PRESETS.keys())},
                    'target_triangles': {'type': 'integer', 'minimum': 100},
                    'ratio': {'type': 'number', 'exclusiveMinimum': 0, 'exclusiveMaximum': 1},
                    'output_format': {'type': 'string', 'enum': ['glb', 'obj', 'stl']},
                    'output_path': {'type': 'string'},
                    'keep_textures': {'type': 'boolean', 'default': True},
                    'mode': {'type': 'string', 'enum': ['auto', 'command_only'], 'default': 'auto'},
                },
                'required': [],
            },
            'annotations': {'readOnlyHint': False, 'destructiveHint': False, 'idempotentHint': True, 'openWorldHint': True},
        },
        {
            'name': 'repair_3d_model',
            'title': '3D 모델 진단·복구 (Repair)',
            'description': ('메시를 진단(삼각형·정점, 바닥 z_min, watertight, 경계/비매니폴드 엣지, 퇴화 삼각형, 노멀 누락/0벡터, 감김(부피 부호))하고 '
                            '복구합니다: 퇴화 삼각형 제거, 중복 버텍스 용접(UV가 같은 정점만 — 텍스처 심 보존), 누락/0벡터 노멀 재계산(recompute_normals=true면 전체 스무스 재계산), '
                            '뒤집힌 감김 보정, 바닥 z=0 정렬, XY 중심 정렬(옵션). GLB는 재질·텍스처를 보존합니다. 원본은 건드리지 않고 새 파일로 저장합니다.'),
            'inputSchema': {
                'type': 'object',
                'properties': {
                    'input_path': {'type': 'string'}, 'url': {'type': 'string'}, 'asset_id': {'type': 'string'},
                    'output_format': {'type': 'string', 'enum': ['glb', 'obj', 'stl']},
                    'output_path': {'type': 'string'},
                    'floor_to_zero': {'type': 'boolean', 'default': True},
                    'center_xy': {'type': 'boolean', 'default': False},
                    'recompute_normals': {'type': 'boolean', 'default': False, 'description': '모든 노멀을 스무스 재계산 (기본 false: 기존 노멀 유지, 누락·0벡터만 재계산)'},
                    'weld': {'type': 'boolean', 'default': True},
                    'fix_winding': {'type': 'boolean', 'default': True},
                    'remove_degenerate': {'type': 'boolean', 'default': True},
                    'mode': {'type': 'string', 'enum': ['auto', 'command_only'], 'default': 'auto'},
                },
                'required': [],
            },
            'annotations': {'readOnlyHint': False, 'destructiveHint': False, 'idempotentHint': True, 'openWorldHint': True},
        },
        {
            'name': 'check_3d_license',
            'title': '라이선스 확인·출처 표기 문구 생성 (License check)',
            'description': ('에셋 라이선스(기본 CC BY 4.0)의 상업적 이용·재배포·개작 가능 여부, 의무 사항, 금지 사항을 판정하고 '
                            'plain/HTML/Markdown 어트리뷰션 문구와 짧은 크레딧, 개작 시 변경 고지 문구를 자동 생성합니다. 비상업 라이선스 에셋은 경고합니다.'),
            'inputSchema': {
                'type': 'object',
                'properties': {
                    'asset_id': {'type': 'string', 'description': '확인할 에셋 id'},
                    'license': {'type': 'string', 'description': 'asset_id 없이 라이선스 직접 지정 (기본 CC BY 4.0)'},
                    'title': {'type': 'string', 'description': '직접 크레딧 문구를 만들 때 작품 제목'},
                    'author': {'type': 'string', 'default': '최건주 (3DFreeland)'},
                    'source_url': {'type': 'string'},
                    'use_case': {'type': 'string', 'enum': ['commercial', 'game', 'video', 'web', 'print', 'personal'], 'default': 'commercial'},
                    'modified': {'type': 'boolean', 'default': False, 'description': '개작·변환·최적화 여부'},
                },
                'required': [],
            },
            'annotations': {'readOnlyHint': True, 'idempotentHint': True, 'openWorldHint': False},
        },
        {
            'name': 'generate_3d_scene',
            'title': '자연어 3D 장면 생성 · 에셋 자동 배치 · GLB (Generate 3D scene)',
            'description': ('자연어 한 줄로 완성된 3D 장면을 만듭니다. 6개 프리셋(중세 마을 medieval-village · 미래 도시 future-city · '
                            '좀비 생존게임 맵 zombie-survival-map · 우주정거장 space-station · 숲과 강 forest-river · 실사형 아파트 내부 apartment-interior)과 '
                            '자유 키워드 조합을 해석해 api/v1/assets.json 카탈로그에서 알맞은 에셋을 자동 검색·선정하고, 실측 치수 기반 간격·충돌 회피 배치(바닥 y=0)와 '
                            '절차적 지형·도로·광장·담장·강·플랫폼·방 벽체를 생성한 뒤 실제 .glb(glTF 2.0 바이너리, 에셋 포함)와 배치 매니페스트 .json을 저장합니다. '
                            '예: "해 질 녘 중세 마을, 우물과 대장간, 나무 4그루", "노을 지는 미래 도시, 가로등과 충전소", "숲과 강, 나무다리와 모닥불". 비용 0원·외부 AI API 없음.'),
            'inputSchema': {
                'type': 'object',
                'properties': {
                    'prompt': {'type': 'string', 'description': '자연어 장면 설명 (한/영). 예: "중세 마을, 우물과 대장간, 밤, 나무 4그루"'},
                    'preset': {'type': 'string', 'enum': ['medieval-village', 'future-city', 'zombie-survival-map', 'space-station', 'forest-river', 'apartment-interior', 'freeform'], 'description': '프리셋 강제 지정 (없으면 문장에서 자동 감지)'},
                    'seed': {'type': 'integer', 'minimum': 0, 'description': '배치 난수 시드 (같은 프롬프트·시드 = 같은 장면, 없으면 프롬프트 해시)'},
                    'max_assets': {'type': 'integer', 'minimum': 4, 'maximum': 36, 'default': 18, 'description': '최대 배치 에셋 수'},
                    'output_path': {'type': 'string', 'description': '출력 .glb 경로 (기본: DF_OUTPUT_DIR 또는 임시 폴더/3dfreeland_scene_<preset>_<seed>.glb)'},
                    'manifest_path': {'type': 'string', 'description': '배치 매니페스트 .json 경로 (기본: GLB와 같은 이름 + .manifest.json)'},
                    'include_glb': {'type': 'boolean', 'default': True},
                    'include_manifest': {'type': 'boolean', 'default': False, 'description': 'true면 응답에 전체 배치 매니페스트 JSON 포함'},
                    'only_pack': {'type': 'boolean', 'default': True, 'description': 'true(기본)면 GLB에 확실히 포함되는 scene LOD 팩(112종)에서만 선정 — 기본 카탈로그 274종 전체 검색은 false'},
                    'mode': {'type': 'string', 'enum': ['auto', 'plan_only'], 'default': 'auto'},
                },
                'required': ['prompt'],
            },
            'annotations': {'readOnlyHint': False, 'destructiveHint': False, 'idempotentHint': True, 'openWorldHint': True},
        },
        {
            'name': 'execute_3d_commands',
            'title': '3D 엔진 명령 실행 (Open 3D Command Engine — search/create/place/modify/optimize/build_scene/save/export)',
            'description': ('외부 AI 에이전트가 3DFreeland의 실제 3D 엔진을 구조화된 JSON 명령 8종으로 직접 조작합니다: '
                            'search(카탈로그 검색) · create(기본 도형 box/sphere/cylinder/cone/torus/plane/capsule 또는 카탈로그 에셋 생성) · '
                            'place(에셋 배치 — 위치 생략 시 충돌 회피 자동 배치) · modify(위치·회전·스케일·재질/색상·이름·표시 변경) · '
                            'optimize(장면·엔티티 삼각형 최적화 — ratio/target_triangles/preset, scene 전체 기준 비율) · '
                            'build_scene(자연어 장면 → 카탈로그 에셋+절차적 환경 엔티티) · '
                            'save(.freeland 프로젝트 JSON + Git 커밋 페이로드 + 명시적 동의(consent.agreed=true) 시에만 커뮤니티 제출 JSON) · '
                            'export(실제 장면 GLB/OBJ/STL 파일 생성). commands 배열, project {name, commands}, 또는 instruction 자연어("해 질 녘 중세 마을, 우물과 대장간, 나무 4그루, GLB로 내보내기")를 받습니다. '
                            '예: commands=[{"op":"build_scene","prompt":"해 질 녘 중세 마을, 우물과 대장간, 나무 4그루","seed":42},{"op":"place","query":"모닥불","position":[4,0,4]},{"op":"modify","target":"last","material":{"color":"#cc8844","metalness":0.2}},{"op":"optimize","target":"all","preset":"web"},{"op":"export","format":"glb"},{"op":"save","name":"my-scene"}]. 비용 0원·외부 AI API 없음·자동 게시 없음.'),
            'inputSchema': {
                'type': 'object',
                'properties': {
                    'commands': {'type': 'array', 'items': {'type': 'object'}, 'description': '구조화 명령 배열. 각 명령은 {"op": "search|create|place|modify|optimize|build_scene|save|export", ...} 형식. 예: [{"op":"build_scene","prompt":"중세 마을, 우물과 대장간","seed":42},{"op":"export","format":"glb"}]'},
                    'project': {'type': 'object', 'description': '완성 3D 프로젝트 JSON {name, commands:[...]} (또는 명령 배열 자체)'},
                    'instruction': {'type': 'string', 'description': '자연어 명령 또는 JSON 명령 문자열. 예: "해 질 녘 중세 마을, 우물과 대장간, 나무 4그루, 최적화해서 GLB로 내보내고 저장해"'},
                    'prompt': {'type': 'string', 'description': '자연어 장면 프롬프트 축약 (build_scene + export glb)'},
                    'command': {'type': 'object', 'description': '단일 명령 객체'},
                    'output_dir': {'type': 'string', 'description': 'export/save 파일을 저장할 폴더 (기본: DF_OUTPUT_DIR 또는 임시 폴더/3dfreeland_commands)'},
                    'emit_files': {'type': 'boolean', 'default': True, 'description': 'false면 export/save 파일을 쓰지 않고 결과만 반환'},
                    'return_entities': {'type': 'boolean', 'default': False, 'description': 'true면 최종 엔티티 목록 전체 반환'},
                    'include_freeland': {'type': 'boolean', 'default': False, 'description': 'true면 저장된 .freeland 프로젝트 JSON 전체 포함'},
                    'stop_on_error': {'type': 'boolean', 'default': False},
                },
                'required': [],
            },
            'annotations': {'readOnlyHint': False, 'destructiveHint': False, 'idempotentHint': True, 'openWorldHint': True},
        },
    ]


PROMPTS = [
    {
        'name': 'pick_3d_asset',
        'title': 'Pick a 3D asset for a project',
        'description': '프로젝트에 맞는 무료 3D 에셋을 고르고 라이선스·사용법까지 받는 프롬프트',
        'arguments': [
            {'name': 'project', 'description': '예: 모바일 캐주얼 게임 (Unity, 60fps, 3만 트라이 이하)', 'required': True},
            {'name': 'subject', 'description': '예: 주방 가전 · 냉장고', 'required': True},
        ],
        'template': 'Use get_ready_to_use_asset with query="{subject} {project}" (usecase auto). If the user wants alternatives, call search_3d_assets first and rank by quality+usecase. Always finish with check_3d_license(asset_id=...) and include the attribution text in your answer.',
    },
    {
        'name': 'clean_3d_model',
        'title': 'Convert, optimize and repair a 3D model',
        'description': 'GLB/OBJ/STL을 변환·최적화·복구하는 워크플로 프롬프트',
        'arguments': [
            {'name': 'file', 'description': '로컬 파일 경로 또는 asset_id/URL', 'required': True},
            {'name': 'target', 'description': '예: web GLB 3만 트라이 이하', 'required': True},
        ],
        'template': 'Run repair_3d_model(input_path/file) first to diagnose, then optimize_3d_model with the suitable preset, then convert_3d_model to the final format if needed. Summarize before/after triangles, bytes, z_min and watertight.',
    },
]


def _call_tool(idx, name, args):
    args = args or {}
    if name == 'search_3d_assets':
        return tool_search(idx, args)
    if name == 'get_3d_asset':
        if args.get('include_similar') and 'similar' not in args:
            args = dict(args); args['similar'] = True
        return tool_get(idx, args)
    if name == 'get_ready_to_use_asset':
        return tool_ready(idx, args)
    if name == 'batch_get_3d_assets':
        return tool_batch(idx, args)
    if name == 'convert_3d_model':
        return tool_convert(idx, args)
    if name == 'optimize_3d_model':
        return tool_optimize(idx, args)
    if name == 'repair_3d_model':
        return tool_repair(idx, args)
    if name == 'check_3d_license':
        return tool_license(idx, args)
    if name == 'generate_3d_scene':
        return tool_generate_scene(idx, args)
    if name == 'execute_3d_commands':
        return tool_execute_commands(idx, args)
    return {'error': 'unknown tool: %s' % name, 'available_tools': [t['name'] for t in _tools(idx)]}


# ---------------------------------------------------------------------------
# JSON-RPC / MCP handler
# ---------------------------------------------------------------------------
class DFServer:
    def __init__(self, data_url=None):
        self.data_url = data_url or os.environ.get('DF_ASSETS_URL', DEFAULT_ASSETS_URL)

    def idx(self):
        return load_data(self.data_url)

    def rpc(self, req):
        if not isinstance(req, dict):
            return {'jsonrpc': '2.0', 'id': None, 'error': {'code': -32600, 'message': 'Invalid Request: expected a JSON object'}}
        mid = req.get('id')
        method = req.get('method') or ''
        params = req.get('params') or {}
        if not isinstance(params, dict):
            params = {}
        if method == 'initialize':
            client_pv = params.get('protocolVersion')
            pv = client_pv if client_pv in SUPPORTED_PROTOCOLS else PROTOCOL
            result = {
                'protocolVersion': pv,
                'capabilities': {'tools': {'listChanged': False}, 'resources': {'subscribe': False, 'listChanged': False}, 'prompts': {'listChanged': False}, 'logging': {}},
                'serverInfo': {'name': SERVER_NAME, 'title': SERVER_TITLE, 'version': SERVER_VERSION},
                'instructions': ('3DFreeland — 무료 3D 에셋 274종(CC BY 4.0). 검색은 search_3d_assets, 한 방에 받기는 get_ready_to_use_asset, 여러 개는 batch_get_3d_assets, '
                                 '변환/최적화/복구는 convert_3d_model / optimize_3d_model / repair_3d_model, 출처 표기는 check_3d_license, '
                                 '자연어로 완성된 3D 장면(.glb) 생성은 generate_3d_scene을 쓰세요. 모든 다운로드 URL은 로그인이 필요 없습니다.'),
            }
            return {'jsonrpc': '2.0', 'id': mid, 'result': result}
        if method == 'ping':
            return {'jsonrpc': '2.0', 'id': mid, 'result': {}}
        if method.startswith('notifications/'):
            return None
        try:
            idx = self.idx()
        except Exception as e:
            if mid is None:
                return None
            return {'jsonrpc': '2.0', 'id': mid, 'error': {'code': -32603, 'message': 'failed to load assets data: %s' % e}}
        if method == 'tools/list':
            return {'jsonrpc': '2.0', 'id': mid, 'result': {'tools': _tools(idx)}}
        if method == 'tools/call':
            name = params.get('name')
            args = params.get('arguments') or {}
            try:
                out = _call_tool(idx, name, args)
            except Exception as e:
                out = {'error': 'tool execution failed: %s: %s' % (type(e).__name__, e)}
            is_err = isinstance(out, dict) and bool(out.get('error'))
            result = {'content': [{'type': 'text', 'text': json.dumps(out, ensure_ascii=False)}], 'structuredContent': out, 'isError': is_err}
            return {'jsonrpc': '2.0', 'id': mid, 'result': result}
        if method == 'resources/list':
            return {'jsonrpc': '2.0', 'id': mid, 'result': {'resources': [
                {'uri': '3dfreeland://api/v1/assets.json', 'name': '3DFreeland assets.json', 'mimeType': 'application/json', 'description': '에셋 전체 메타데이터'},
                {'uri': '3dfreeland://mcp-manifest.json', 'name': '3DFreeland MCP manifest', 'mimeType': 'application/json', 'description': '도구 정의·설치 안내'},
            ]}}
        if method == 'resources/read':
            uri = params.get('uri', '')
            if uri.endswith('assets.json'):
                return {'jsonrpc': '2.0', 'id': mid, 'result': {'contents': [{'uri': uri, 'mimeType': 'application/json', 'text': json.dumps(idx['data'], ensure_ascii=False)}]}}
            if uri.endswith('mcp-manifest.json'):
                try:
                    raw = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'api', 'v1', 'mcp-manifest.json'), 'rb').read()
                except Exception:
                    raw = b'{}'
                return {'jsonrpc': '2.0', 'id': mid, 'result': {'contents': [{'uri': uri, 'mimeType': 'application/json', 'text': raw.decode('utf-8')}]}}
            return {'jsonrpc': '2.0', 'id': mid, 'error': {'code': -32602, 'message': 'unknown resource: %s' % uri}}
        if method == 'prompts/list':
            return {'jsonrpc': '2.0', 'id': mid, 'result': {'prompts': PROMPTS}}
        if method == 'prompts/get':
            pname = params.get('name')
            pargs = params.get('arguments') or {}
            for p in PROMPTS:
                if p['name'] == pname:
                    txt = p['template']
                    for k, v in pargs.items():
                        txt = txt.replace('{%s}' % k, str(v))
                    return {'jsonrpc': '2.0', 'id': mid, 'result': {'description': p['description'], 'messages': [{'role': 'user', 'content': {'type': 'text', 'text': txt}}]}}
            return {'jsonrpc': '2.0', 'id': mid, 'error': {'code': -32602, 'message': 'unknown prompt: %s' % pname}}
        if mid is None:
            return None
        return {'jsonrpc': '2.0', 'id': mid, 'error': {'code': -32601, 'message': 'method not found: %s' % method}}

    def handle_payload(self, payload):
        """Returns list of response dicts (or None if notification only)."""
        if isinstance(payload, list):
            resps = [self.rpc(r) for r in payload]
            resps = [r for r in resps if r is not None]
            return resps if resps else None
        return self.rpc(payload)


# ---------------------------------------------------------------------------
# stdio transport
# ---------------------------------------------------------------------------
def serve_stdio():
    srv = DFServer()
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except Exception:
            sys.stdout.write(json.dumps({'jsonrpc': '2.0', 'id': None, 'error': {'code': -32700, 'message': 'Parse error'}}) + '\n')
            sys.stdout.flush()
            continue
        resp = srv.handle_payload(req)
        if resp is not None:
            if isinstance(resp, list):
                for r in resp:
                    sys.stdout.write(json.dumps(r, ensure_ascii=False) + '\n')
            else:
                sys.stdout.write(json.dumps(resp, ensure_ascii=False) + '\n')
            sys.stdout.flush()


# ---------------------------------------------------------------------------
# HTTP transport (Streamable HTTP + legacy SSE + REST convenience API)
# ---------------------------------------------------------------------------
SSE_SESSIONS = {}
OPENAPI_PATH = os.environ.get('DF_OPENAPI_PATH', os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'openapi', 'openapi.json'))


class ThreadingHTTPServer(ThreadingMixIn, HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def make_handler(srv):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = 'HTTP/1.1'

        def log_message(self, fmt, *args):
            if os.environ.get('DF_HTTP_LOG'):
                sys.stderr.write('[http] ' + (fmt % args) + '\n')

        def _cors(self):
            self.send_header('Access-Control-Allow-Origin', '*')
            self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
            self.send_header('Access-Control-Allow-Headers', 'Content-Type, Accept, Authorization, Mcp-Session-Id, MCP-Protocol-Version, Last-Event-ID')
            self.send_header('Access-Control-Expose-Headers', 'Mcp-Session-Id, MCP-Protocol-Version')
            self.send_header('Access-Control-Max-Age', '86400')

        def _json(self, code, obj, extra=None):
            body = json.dumps(obj, ensure_ascii=False).encode('utf-8')
            self.send_response(code)
            self._cors()
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            if extra:
                for k, v in extra.items():
                    self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def _text(self, code, text, ctype='text/plain; charset=utf-8'):
            body = text.encode('utf-8') if isinstance(text, str) else text
            self.send_response(code)
            self._cors()
            self.send_header('Content-Type', ctype)
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _read_body(self):
            ln = int(self.headers.get('Content-Length') or 0)
            if ln <= 0:
                return b''
            return self.rfile.read(ln)

        def _query(self):
            u = urllib.parse.urlparse(self.path)
            return u.path, {k: v[-1] for k, v in urllib.parse.parse_qs(u.query).items()}, u.query

        def do_OPTIONS(self):
            self.send_response(204)
            self._cors()
            self.send_header('Content-Length', '0')
            self.end_headers()

        # ---------- GET ----------
        def do_GET(self):
            path, q, rawq = self._query()
            if path in ('/', '/health'):
                try:
                    n = len(srv.idx()['data'].get('assets', []))
                    err = None
                except Exception as e:
                    n = None
                    err = str(e)
                return self._json(200, {'status': 'ok', 'name': SERVER_NAME, 'title': SERVER_TITLE, 'version': SERVER_VERSION,
                                         'mcp_protocol': PROTOCOL, 'transports': ['stdio', 'streamable-http (/mcp)', 'sse (/sse)'],
                                         'assets': n, 'data_url': srv.data_url, 'error': err, 'time': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())})
            if path == '/openapi.json':
                try:
                    data = open(OPENAPI_PATH, 'rb').read()
                    return self._text(200, data, 'application/json; charset=utf-8')
                except Exception:
                    try:
                        req = urllib.request.Request(RAW_BASE + '/openapi/openapi.json', headers={'User-Agent': '3dfreeland-mcp/%s' % SERVER_VERSION})
                        with urllib.request.urlopen(req, timeout=20) as r:
                            return self._text(200, r.read(), 'application/json; charset=utf-8')
                    except Exception:
                        return self._json(404, {'error': 'openapi.json not found at %s (and raw fallback failed)' % OPENAPI_PATH})
            if path == '/api/v1/tools':
                return self._json(200, {'tools': _tools(srv.idx())})
            if path == '/api/v1/search':
                try:
                    args = {'query': q.get('q') or q.get('query') or ''}
                    for k in ('category', 'license', 'format', 'module_spec', 'usecase', 'sort'):
                        if q.get(k):
                            args[k] = q[k]
                    for k in ('max_triangles', 'limit'):
                        if q.get(k):
                            args[k] = int(q[k])
                    return self._json(200, tool_search(srv.idx(), args))
                except Exception as e:
                    return self._json(400, {'error': str(e)})
            if path == '/api/v1/ready':
                try:
                    args = {'query': q.get('q') or q.get('query') or ''}
                    for k in ('usecase', 'format', 'license', 'module_spec', 'asset_id'):
                        if q.get(k):
                            args[k] = q[k]
                    if q.get('max_triangles'):
                        args['max_triangles'] = int(q['max_triangles'])
                    return self._json(200, tool_ready(srv.idx(), args))
                except Exception as e:
                    return self._json(400, {'error': str(e)})
            if path.startswith('/api/v1/assets/'):
                aid = urllib.parse.unquote(path[len('/api/v1/assets/'):]).strip('/')
                return self._json(200, tool_get(srv.idx(), {'id': aid, 'include_similar': q.get('similar') in ('1', 'true')}))
            if path.startswith('/api/v1/license'):
                try:
                    if path.startswith('/api/v1/license/'):
                        aid = urllib.parse.unquote(path[len('/api/v1/license/'):]).strip('/')
                        return self._json(200, tool_license(srv.idx(), {'asset_id': aid, 'modified': q.get('modified') in ('1', 'true')}))
                    return self._json(200, tool_license(srv.idx(), {'license': q.get('license') or 'CC BY 4.0', 'title': q.get('title'), 'modified': q.get('modified') in ('1', 'true')}))
                except Exception as e:
                    return self._json(400, {'error': str(e)})
            if path == '/sse':
                return self._sse()
            if path == '/mcp':
                return self._json(405, {'error': 'Method Not Allowed — Streamable HTTP MCP uses POST /mcp'}, {'Allow': 'POST, OPTIONS'})
            return self._json(404, {'error': 'not found', 'paths': ['/health', '/mcp (POST)', '/sse (GET)', '/messages (POST)', '/openapi.json', '/api/v1/tools', '/api/v1/search?q=', '/api/v1/ready?q=', '/api/v1/assets/{id}', '/api/v1/license/{id}', 'POST /api/v1/commands', 'POST /api/v1/scene']})

        def _sse(self):
            sid = uuid.uuid4().hex
            qq = queue.Queue()
            SSE_SESSIONS[sid] = qq
            self.send_response(200)
            self._cors()
            self.send_header('Content-Type', 'text/event-stream')
            self.send_header('Cache-Control', 'no-cache, no-transform')
            self.send_header('Connection', 'keep-alive')
            self.send_header('X-Accel-Buffering', 'no')
            self.end_headers()
            try:
                self.wfile.write(('event: endpoint\ndata: /messages?sessionId=%s\n\n' % sid).encode('utf-8'))
                self.wfile.flush()
                while True:
                    try:
                        msg = qq.get(timeout=15)
                    except queue.Empty:
                        self.wfile.write(b': ping\n\n')
                        self.wfile.flush()
                        continue
                    self.wfile.write(('event: message\ndata: %s\n\n' % msg).encode('utf-8'))
                    self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError, OSError):
                pass
            finally:
                SSE_SESSIONS.pop(sid, None)

        # ---------- POST ----------
        def do_POST(self):
            path, q, rawq = self._query()
            body = self._read_body()
            if path == '/mcp':
                try:
                    payload = json.loads(body.decode('utf-8'))
                except Exception as e:
                    return self._json(400, {'jsonrpc': '2.0', 'id': None, 'error': {'code': -32700, 'message': 'Parse error: %s' % e}})
                resp = srv.handle_payload(payload)
                headers = {'MCP-Protocol-Version': PROTOCOL}
                if resp is None:
                    self.send_response(202)
                    self._cors()
                    self.send_header('Content-Length', '0')
                    for k, v in headers.items():
                        self.send_header(k, v)
                    self.end_headers()
                    return
                return self._json(200, resp, headers)
            if path == '/messages':
                sid = q.get('sessionId')
                qq = SSE_SESSIONS.get(sid)
                if not qq:
                    return self._json(404, {'error': 'unknown sessionId'})
                try:
                    payload = json.loads(body.decode('utf-8'))
                except Exception:
                    return self._json(400, {'error': 'invalid json'})
                resp = srv.handle_payload(payload)
                if resp is not None:
                    if isinstance(resp, list):
                        for r in resp:
                            qq.put(json.dumps(r, ensure_ascii=False))
                    else:
                        qq.put(json.dumps(resp, ensure_ascii=False))
                self.send_response(202)
                self._cors()
                self.send_header('Content-Length', '0')
                self.end_headers()
                return
            if path in ('/api/v1/batch', '/api/v1/convert', '/api/v1/optimize', '/api/v1/repair', '/api/v1/license', '/api/v1/search', '/api/v1/scene', '/api/v1/commands'):
                try:
                    args = json.loads(body.decode('utf-8')) if body else {}
                except Exception:
                    return self._json(400, {'error': 'invalid json body'})
                try:
                    idx = srv.idx()
                    if path == '/api/v1/batch':
                        out = tool_batch(idx, args)
                    elif path == '/api/v1/convert':
                        out = tool_convert(idx, args)
                    elif path == '/api/v1/optimize':
                        out = tool_optimize(idx, args)
                    elif path == '/api/v1/repair':
                        out = tool_repair(idx, args)
                    elif path == '/api/v1/license':
                        out = tool_license(idx, args)
                    elif path == '/api/v1/scene':
                        out = tool_generate_scene(idx, args)
                    elif path == '/api/v1/commands':
                        out = tool_execute_commands(idx, args)
                    else:
                        out = tool_search(idx, args)
                    return self._json(200, out)
                except Exception as e:
                    return self._json(400, {'error': str(e)})
            return self._json(404, {'error': 'not found'})

    return Handler


def run_http(host='127.0.0.1', port=8787):
    srv = DFServer()
    httpd = ThreadingHTTPServer((host, port), make_handler(srv))
    sys.stderr.write('[3dfreeland-mcp] HTTP server on http://%s:%d  (POST /mcp, GET /sse, GET /health, GET /openapi.json)\n' % (host, port))
    sys.stderr.flush()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def _cli():
    p = argparse.ArgumentParser(prog='3dfreeland_mcp_server.py', description='3DFreeland MCP server v%s — stdio (default), --http, or CLI subcommands.' % SERVER_VERSION)
    p.add_argument('cmd', nargs='?', help='serve (default) | search | get | ready | batch | license | convert | optimize | repair | scene | doctor')
    p.add_argument('query', nargs='?', help='query or id or input path')
    p.add_argument('--http', action='store_true', help='run Streamable HTTP + SSE server')
    p.add_argument('--host', default='127.0.0.1')
    p.add_argument('--port', type=int, default=int(os.environ.get('PORT', '8787')))
    p.add_argument('--data-url', default=None)
    p.add_argument('--asset', default=None)
    p.add_argument('--url', default=None)
    p.add_argument('--to', default=None)
    p.add_argument('-o', '--output', default=None)
    p.add_argument('--preset', default=None)
    p.add_argument('--target-triangles', type=int, default=None)
    p.add_argument('--ratio', type=float, default=None)
    p.add_argument('--limit', type=int, default=6)
    p.add_argument('--seed', type=int, default=None)
    p.add_argument('--max-assets', type=int, default=None)
    p.add_argument('--category', default=None)
    p.add_argument('--license', default=None)
    p.add_argument('--format', default=None)
    p.add_argument('--module-spec', default=None)
    p.add_argument('--usecase', default=None)
    p.add_argument('--max-triangles', type=int, default=None)
    p.add_argument('--modified', action='store_true')
    p.add_argument('--no-floor-to-zero', dest='floor_to_zero', action='store_false', default=True)
    p.add_argument('--center-xy', action='store_true')
    p.add_argument('--no-recompute-normals', dest='recompute_normals', action='store_false', default=False)
    p.add_argument('--recompute-normals', dest='recompute_normals', action='store_true')
    p.add_argument('--no-weld', dest='weld', action='store_false', default=True)
    p.add_argument('--no-fix-winding', dest='fix_winding', action='store_false', default=True)
    p.add_argument('--no-remove-degenerate', dest='remove_degenerate', action='store_false', default=True)
    p.add_argument('--version', action='store_true')
    a = p.parse_args()
    if a.version:
        print('3dfreeland-mcp %s (protocol %s)' % (SERVER_VERSION, PROTOCOL))
        return
    if a.http:
        run_http(a.host, a.port)
        return
    cmd = (a.cmd or '').lower()
    if cmd in ('', 'serve', 'stdio', 'mcp'):
        serve_stdio()
        return
    idx = load_data(a.data_url or os.environ.get('DF_ASSETS_URL') or DEFAULT_ASSETS_URL)
    if cmd == 'search':
        print(json.dumps(tool_search(idx, {'query': a.query or '', 'category': a.category, 'license': a.license, 'format': a.format, 'module_spec': a.module_spec, 'usecase': a.usecase, 'max_triangles': a.max_triangles, 'limit': a.limit}), ensure_ascii=False, indent=2))
    elif cmd == 'get':
        print(json.dumps(tool_get(idx, {'id': a.query or a.asset}), ensure_ascii=False, indent=2))
    elif cmd == 'ready':
        print(json.dumps(tool_ready(idx, {'query': a.query or '', 'usecase': a.usecase, 'format': a.format, 'license': a.license, 'max_triangles': a.max_triangles, 'asset_id': a.asset}), ensure_ascii=False, indent=2))
    elif cmd == 'batch':
        ids = (a.query or '').split(',') if a.query else []
        print(json.dumps(tool_batch(idx, {'ids': ids, 'limit': a.limit}), ensure_ascii=False, indent=2))
    elif cmd == 'license':
        print(json.dumps(tool_license(idx, {'asset_id': a.query or a.asset, 'license': a.license, 'modified': a.modified}), ensure_ascii=False, indent=2))
    elif cmd == 'convert':
        print(json.dumps(tool_convert(idx, {'input_path': a.query, 'asset_id': a.asset, 'url': a.url, 'output_format': a.to, 'output_path': a.output}), ensure_ascii=False, indent=2))
    elif cmd == 'optimize':
        print(json.dumps(tool_optimize(idx, {'input_path': a.query, 'asset_id': a.asset, 'url': a.url, 'preset': a.preset, 'target_triangles': a.target_triangles, 'ratio': a.ratio, 'output_format': a.to, 'output_path': a.output}), ensure_ascii=False, indent=2))
    elif cmd == 'repair':
        print(json.dumps(tool_repair(idx, {'input_path': a.query, 'asset_id': a.asset, 'url': a.url, 'output_format': a.to, 'output_path': a.output, 'floor_to_zero': a.floor_to_zero, 'center_xy': a.center_xy, 'recompute_normals': a.recompute_normals, 'weld': a.weld, 'fix_winding': a.fix_winding, 'remove_degenerate': a.remove_degenerate}), ensure_ascii=False, indent=2))
    elif cmd == 'scene':
        print(json.dumps(tool_generate_scene(idx, {'prompt': a.query or '', 'preset': a.preset, 'seed': a.seed, 'max_assets': a.max_assets, 'output_path': a.output}), ensure_ascii=False, indent=2))
    elif cmd == 'doctor':
        d = idx['data']
        print(json.dumps({'version': SERVER_VERSION, 'assets': len(d.get('assets', [])), 'data_url': idx['url'], 'tools': [t['name'] for t in _tools(idx)],
                          'python': sys.version.split()[0], 'platform': sys.platform}, ensure_ascii=False, indent=2))
    else:
        p.error('unknown command: %s' % a.cmd)


if __name__ == '__main__':
    _cli()
