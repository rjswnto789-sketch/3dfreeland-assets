#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""3DFreeland AI Agent Asset Network — MCP stdio server (Python 3.8+, standard library only).

Tools (see api/v1/mcp-manifest.json):
  search_3d_assets, get_asset_spec, recommend_by_usecase, get_download_links

Data: https://raw.githubusercontent.com/rjswnto789-sketch/3dfreeland-assets/main/api/v1/assets.json
Override with env DF_ASSETS_URL (or a local file path).
Run:   python3 3dfreeland_mcp_server.py      (speaks JSON-RPC 2.0 over stdin/stdout)
"""
import sys, os, json, re, urllib.request

ASSETS_URL = os.environ.get('DF_ASSETS_URL', 'https://raw.githubusercontent.com/rjswnto789-sketch/3dfreeland-assets/main/api/v1/assets.json')
SERVER_NAME = '3dfreeland-assets'
SERVER_VERSION = '1.0.0'
PROTOCOL = '2025-06-18'

_cache = {}

SYNONYM_GROUPS = [
    ['냉장고', 'refrigerator', 'fridge'], ['주방', 'kitchen'], ['가전', 'appliance', 'appliances'],
    ['그릴', 'grill', 'bbq', 'barbecue', '바비큐', '바베큐'], ['야외', 'outdoor', 'outside', 'patio', 'garden', '정원', '캠핑', 'camping'],
    ['의자', 'chair', 'seat'], ['테이블', 'table', 'desk'], ['소파', 'sofa', 'couch'], ['침대', 'bed'],
    ['책장', 'bookshelf', 'shelf', '선반'], ['수납', 'cabinet', 'wardrobe', '옷장'], ['조명', 'lamp', 'light', '랜턴', 'lantern'],
    ['문', 'door'], ['창', 'window'], ['계단', 'stairs', 'staircase'], ['집', 'house', 'home'], ['건물', 'building', 'architecture'],
    ['나무', 'tree', 'wood', 'timber'], ['바위', 'rock', 'stone', 'boulder'], ['풀', 'grass', 'plant', '식물'],
    ['우주', 'space', 'sci-fi', 'scifi', 'sf'], ['로봇', 'robot'], ['선박', 'ship', 'boat'], ['우주선', 'spacecraft', 'spaceship'],
    ['차', 'car', 'vehicle'], ['기차', 'train'], ['비행기', 'airplane', 'plane'], ['무기', 'weapon', 'sword', '칼', '검'],
    ['상자', 'box', 'crate', 'chest', '보물'], ['화분', 'planter', 'pot'], ['시계', 'clock', 'watch'],
    ['카메라', 'camera'], ['커피', 'coffee', 'espresso'], ['프린터', 'printer'], ['모니터', 'monitor'], ['세탁기', 'washing', 'washer'],
    ['에어컨', 'air conditioner', 'aircon'], ['청소기', 'vacuum'], ['오디오', 'audio', 'speaker', '스피커'], ['악기', 'instrument', 'guitar', '드럼', 'drum', '피아노', 'piano'],
]
SYN = {}
for grp in SYNONYM_GROUPS:
    for w in grp:
        SYN.setdefault(w.lower(), set()).update(g.lower() for g in grp)

STOP = set('''용 게임용 게임 에 for with and the a an of in on to or by under below over max maximum up 이하 미만 이상 이하의 트라이 트라이의 삼각형 삼각형수 폴리곤 폴리 모델 모델용 3d asset assets model models free 무료 please 추천 찾아줘 보여줘 해줘 줘 로서 으로 으로써 at under_ cc0 cc-by cc-by-4.0 4.0'''.split())
USECASE_HINTS = {
    'mobile-game': ['mobile', '모바일', '핸드폰', '폰게임', 'android', 'ios', '안드로이드'],
    'pc-game': ['pc', '콘솔', 'console', 'steam', '스팀', '데스크톱'],
    'web': ['web', '웹', 'webgl', '웹게임', '브라우저', 'three.js', 'threejs'],
    'vr-ar': ['vr', 'ar', 'xr', 'mr', '메타버스', 'metaverse'],
    'archviz': ['archviz', '건축시각화', '아키비즈', '인테리어', 'interior', '건축 시각화'],
    'render': ['render', 'rendering', '렌더링', '렌더', '시네마틱', 'cinematic', 'blender'],
    '3d-printing': ['3d printing', '3d print', '3d프린팅', '3d 프린팅', '프린팅', 'printing', 'print', 'stl'],
}

TOOLS = [
    {'name': 'search_3d_assets', 'description': 'Search 3DFreeland 3D assets with a natural-language query (Korean/English). Understands use case, triangle cap ("5만 트라이 이하" -> 50000) and license ("CC BY").'},
    {'name': 'get_asset_spec', 'description': 'Get the full spec (dimensions X/Y/Z m, triangles, vertices, meshes, quality score, formats, license) of one asset by id.'},
    {'name': 'recommend_by_usecase', 'description': 'Recommend assets for a use case: mobile-game, pc-game, web, vr-ar, archviz, render, 3d-printing.'},
    {'name': 'get_download_links', 'description': 'Get no-login direct download links: /model/{id} page, web GLB URL and GitHub Releases files with SHA-256.'},
]
TOOL_SCHEMAS = {
    'search_3d_assets': {'type': 'object', 'properties': {'query': {'type': 'string'}, 'usecase': {'type': 'string'}, 'max_triangles': {'type': 'integer'}, 'license': {'type': 'string'}, 'category': {'type': 'string'}, 'format': {'type': 'string'}, 'limit': {'type': 'integer'}, 'sort': {'type': 'string'}}, 'required': ['query']},
    'get_asset_spec': {'type': 'object', 'properties': {'id': {'type': 'string'}}, 'required': ['id']},
    'recommend_by_usecase': {'type': 'object', 'properties': {'usecase': {'type': 'string'}, 'max_triangles': {'type': 'integer'}, 'license': {'type': 'string'}, 'category': {'type': 'string'}, 'limit': {'type': 'integer'}}, 'required': ['usecase']},
    'get_download_links': {'type': 'object', 'properties': {'id': {'type': 'string'}, 'format': {'type': 'string'}}, 'required': ['id']},
}


def load_data():
    if 'data' in _cache:
        return _cache['data']
    if os.path.exists(ASSETS_URL):
        raw = open(ASSETS_URL, 'rb').read()
    else:
        req = urllib.request.Request(ASSETS_URL, headers={'User-Agent': '3dfreeland-mcp/1.0'})
        with urllib.request.urlopen(req, timeout=30) as r:
            raw = r.read()
    d = json.loads(raw.decode('utf-8'))
    _cache['data'] = d
    _cache['by_id'] = {a['id']: a for a in d['assets']}
    return d


def _norm(s):
    return (s or '').lower()


def _parse_query(q):
    text = q or ''
    low = _norm(text)
    parsed = {'max_triangles': None, 'license': None, 'usecases': [], 'tokens': [], 'raw': text}
    # triangle caps: "5만 트라이 이하", "50k tris", "50,000 triangles", "3만개 이하"
    m = re.search(r'(\d+(?:\.\d+)?)\s*만', low)
    if m:
        parsed['max_triangles'] = int(float(m.group(1)) * 10000)
    if parsed['max_triangles'] is None:
        m = re.search(r'(\d[\d,]*(?:\.\d+)?)\s*(k|천)\s*(?:tri|tris|triangle|triangles|폴리|삼각형|개)?', low)
        if m:
            parsed['max_triangles'] = int(float(m.group(1).replace(',', '')) * 1000)
    if parsed['max_triangles'] is None:
        m = re.search(r'(\d[\d,]{2,})\s*(?:tri|tris|triangle|triangles|삼각형|tris\b)', low)
        if m:
            parsed['max_triangles'] = int(m.group(1).replace(',', ''))
    # license
    if re.search(r'cc\s*[-‑]?\s*by\s*[-‑]?\s*sa', low):
        parsed['license'] = 'CC BY-SA'
    elif re.search(r'cc\s*[-‑]?\s*by|ccby|씨씨비와이', low):
        parsed['license'] = 'CC BY'
    elif 'cc0' in low or '퍼블릭 도메인' in low or 'public domain' in low:
        parsed['license'] = 'CC0'
    # usecases
    for uc, hints in USECASE_HINTS.items():
        for h in hints:
            if h in low:
                if uc not in parsed['usecases']:
                    parsed['usecases'].append(uc)
                break
    # tokens
    uc_hint_words = set()
    for hints in USECASE_HINTS.values():
        uc_hint_words.update(h.lower() for h in hints)
    raw_tokens = re.findall(r'[0-9a-zA-Z가-힣\-]+', low)
    toks = []
    for t in raw_tokens:
        if t in uc_hint_words:
            continue
        t = t.strip('-')
        if not t or t in STOP:
            continue
        if re.fullmatch(r'[\d,\.]+', t):
            continue
        if t in ('cc', 'by', 'cc-by', 'cc-by-4.0', '4.0', 'tris', 'tri', 'triangle', 'triangles', '이하', '미만', '트라이', '삼각형', '만', 'k'):
            continue
        if t in ('3d', 'model', 'asset', 'free', '무료', '추천', '찾아줘', '보여줘', '해줘'):
            continue
        # Korean particle stripping (용/의/를/에 etc.) done at match time too
        toks.append(t)
        if t in SYN:
            for s in SYN[t]:
                if s not in toks and s not in STOP:
                    toks.append(s)
    # dedupe keep order
    parsed['tokens'] = list(dict.fromkeys(toks))
    return parsed


def _hay(a):
    return {
        'title': _norm(a['titles'].get('ko', '') + ' ' + a['titles'].get('en', '')),
        'tags': _norm(' '.join(a.get('tags') or [])),
        'cat': _norm(a['category'].get('ko', '') + ' ' + a['category'].get('en', '') + ' ' + a['category'].get('id', '')),
        'desc': _norm(a['descriptions'].get('ko', '')),
        'id': _norm(a['id']),
        'uc': _norm(' '.join(a.get('usecases') or []) + ' ' + ' '.join(a.get('usecase_scores', {}).keys())),
    }


def _score_asset(a, tokens, usecases):
    h = _hay(a)
    s = 0.0
    hits = 0
    for t in tokens:
        base = t
        # try particle-stripped stems for Korean
        forms = {base}
        for suf in ('용', '의', '를', '을', '에', '에서', '으로', '로', '가', '이', '은', '는', '도', '와', '과'):
            if base.endswith(suf) and len(base) - len(suf) >= 2:
                forms.add(base[:-len(suf)])
        best = 0.0
        for f in forms:
            if not f:
                continue
            if f in h['title']:
                best = max(best, 10.0)
            if f in h['tags']:
                best = max(best, 6.0)
            if f in h['cat']:
                best = max(best, 4.5)
            if f in h['id']:
                best = max(best, 4.0)
            if f in h['uc']:
                best = max(best, 2.5)
            if f in h['desc']:
                best = max(best, 1.2)
        s += best
        if best > 0:
            hits += 1
    if tokens:
        s = s / len(tokens)  # 0..10 base normalization
    for uc in usecases:
        s += (a.get('usecase_scores', {}).get(uc, 0) / 100.0) * 3.0
    s += (a.get('quality', {}).get('score', 0) / 100.0) * 1.0
    return round(s, 4), hits


def _passes(a, max_triangles=None, license_=None, category=None, format_=None):
    tri = a['specs'].get('triangles') or 0
    if max_triangles is not None and tri > int(max_triangles):
        return False
    if license_:
        l = _norm(a['license'].get('id', '')).replace('-', ' ')
        q = _norm(license_).replace('-', ' ').strip()
        if q.startswith('cc by sa'):
            if not l.startswith('cc by sa'):
                return False
        elif q.startswith('cc by'):
            if not l.startswith('cc by'):
                return False
        elif q == 'cc0':
            if 'cc0' not in l:
                return False
        elif q not in l:
            return False
    if category:
        c = _norm(category)
        if not (c == _norm(a['category'].get('ko')) or c == _norm(a['category'].get('id')) or c == _norm(a['category'].get('en')) or c in _norm(a['category'].get('ko'))):
            return False
    if format_:
        f = format_.upper()
        fl = [x.upper() for x in a['formats'].get('list', [])]
        if f == 'TEXTURE_2K' and not a['formats'].get('has_full_release_7'):
            return False
        if f in ('GLTF', 'FBX', 'OBJ', 'MTL') and not a['formats'].get('has_full_release_7'):
            return False
        if f not in fl and not (f == 'TEXTURE_2K' and a['formats'].get('has_full_release_7')):
            return False
    return True


def _brief(a, relevance=None):
    out = {
        'id': a['id'], 'title_ko': a['titles']['ko'], 'title_en': a['titles']['en'],
        'category': a['category']['ko'], 'dimensions_m': a['specs']['dimensions_m'],
        'triangles': a['specs']['triangles'], 'quality_score': a['quality']['score'],
        'formats': a['formats']['list'], 'license': a['license']['id'],
        'usecases': a['usecases'],
        'download': {'page_url': a['download']['page_url'], 'web_glb_url': a['download']['web_glb_url'], 'github_release_url': a['download']['github_release_url']},
    }
    if relevance is not None:
        out['relevance'] = relevance
    return out


def tool_search(args):
    d = load_data()
    q = args.get('query', '')
    parsed = _parse_query(q)
    usecases = list(parsed['usecases'])
    if args.get('usecase'):
        usecases.append(args['usecase'])
    max_tri = args.get('max_triangles', parsed['max_triangles'])
    lic = args.get('license') or parsed['license']
    cat = args.get('category')
    fmt = args.get('format')
    limit = int(args.get('limit', 10) or 10)
    limit = max(1, min(50, limit))
    sort = args.get('sort', 'relevance')
    rows = []
    for a in d['assets']:
        if not _passes(a, max_tri, lic, cat, fmt):
            continue
        sc, hits = _score_asset(a, parsed['tokens'], usecases)
        if parsed['tokens'] and hits == 0:
            continue
        rows.append((sc, a))
    if sort == 'quality':
        rows.sort(key=lambda r: (-r[1]['quality']['score'], -r[0]))
    elif sort == 'triangles_asc':
        rows.sort(key=lambda r: (r[1]['specs']['triangles'] or 0, -r[0]))
    elif sort == 'newest':
        rows.sort(key=lambda r: (r[1].get('updated_at') or '', -r[1]['quality']['score']), reverse=True)
    else:
        rows.sort(key=lambda r: (-r[0], -r[1]['quality']['score']))
    return {'query': q, 'parsed': {'tokens': parsed['tokens'], 'usecases': usecases, 'max_triangles': max_tri, 'license': lic},
            'count': len(rows), 'results': [_brief(a, sc) for sc, a in rows[:limit]]}


def tool_spec(args):
    d = load_data()
    aid = (args.get('id') or '').strip().lower()
    a = _cache['by_id'].get(aid)
    if not a:
        return {'error': 'NOT_FOUND', 'message': 'asset id not found: %s' % aid, 'hint': 'use search_3d_assets first'}
    return a


def tool_recommend(args):
    d = load_data()
    uc = args.get('usecase')
    if uc not in d['counts']['by_usecase']:
        return {'error': 'INVALID_USECASE', 'allowed': list(d['counts']['by_usecase'].keys())}
    max_tri = args.get('max_triangles')
    lic = args.get('license')
    cat = args.get('category')
    limit = max(1, min(50, int(args.get('limit', 5) or 5)))
    rows = []
    for a in d['assets']:
        if not _passes(a, max_tri, lic, cat, None):
            continue
        fit = a.get('usecase_scores', {}).get(uc, 0)
        rows.append((fit, a))
    rows.sort(key=lambda r: (-r[0], -r[1]['quality']['score']))
    recs = []
    for fit, a in rows[:limit]:
        dm = a['specs']['dimensions_m']
        reason = '%s 용도 적합도 %d/100 · 품질 %d/100 · %s tris · %s' % (
            uc, fit, a['quality']['score'], format(a['specs']['triangles'] or 0, ','),
            ('%.2f×%.2f×%.2f m' % (dm['x'], dm['y'], dm['z']) if dm else 'dimensions n/a'))
        recs.append({'id': a['id'], 'title_ko': a['titles']['ko'], 'fit_score': fit, 'quality_score': a['quality']['score'],
                     'dimensions_m': dm, 'triangles': a['specs']['triangles'], 'license': a['license']['id'],
                     'reason': reason, 'download': {'page_url': a['download']['page_url'], 'web_glb_url': a['download']['web_glb_url'], 'github_release_url': a['download']['github_release_url']}})
    return {'usecase': uc, 'recommendations': recs}


def tool_download(args):
    d = load_data()
    aid = (args.get('id') or '').strip().lower()
    a = _cache['by_id'].get(aid)
    if not a:
        return {'error': 'NOT_FOUND', 'message': 'asset id not found: %s' % aid}
    fmt = args.get('format')
    files = a['download'].get('github_files') or []
    if fmt:
        fu = fmt.upper()
        if fu == 'TEXTURE_2K':
            files = [f for f in files if f.get('format') == 'TEXTURE_2K']
        else:
            files = [f for f in files if (f.get('format') or '').upper() == fu]
    dl = a['download']
    return {'id': a['id'], 'title_ko': a['titles']['ko'], 'title_en': a['titles']['en'],
            'page_url': dl['page_url'], 'web_glb_url': dl.get('web_glb_url'),
            'github_release_url': dl.get('github_release_url'), 'license': a['license']['id'],
            'attribution': '3DFreeland — 최건주 (3DFreeland), CC BY 4.0', 'files': files}


def call_tool(name, args):
    if name == 'search_3d_assets':
        return tool_search(args)
    if name == 'get_asset_spec':
        return tool_spec(args)
    if name == 'recommend_by_usecase':
        return tool_recommend(args)
    if name == 'get_download_links':
        return tool_download(args)
    raise KeyError(name)


def send(obj):
    sys.stdout.write(json.dumps(obj, ensure_ascii=False) + '\n')
    sys.stdout.flush()


def handle(req):
    mid = req.get('id')
    method = req.get('method')
    params = req.get('params') or {}
    if method == 'initialize':
        return {'jsonrpc': '2.0', 'id': mid, 'result': {'protocolVersion': params.get('protocolVersion') or PROTOCOL,
                'capabilities': {'tools': {'listChanged': False}, 'resources': {'subscribe': False, 'listChanged': False}},
                'serverInfo': {'name': SERVER_NAME, 'version': SERVER_VERSION},
                'instructions': 'Use search_3d_assets / recommend_by_usecase to find free 3D assets, get_asset_spec for details, get_download_links for direct URLs. Data CC BY 4.0 (3DFreeland).'}}
    if method in ('notifications/initialized', 'initialized'):
        return None
    if method == 'ping':
        return {'jsonrpc': '2.0', 'id': mid, 'result': {}}
    if method == 'tools/list':
        tools = [{'name': t['name'], 'description': t['description'], 'inputSchema': TOOL_SCHEMAS[t['name']]} for t in TOOLS]
        return {'jsonrpc': '2.0', 'id': mid, 'result': {'tools': tools}}
    if method == 'tools/call':
        name = params.get('name')
        args = params.get('arguments') or {}
        if name not in TOOL_SCHEMAS:
            return {'jsonrpc': '2.0', 'id': mid, 'error': {'code': -32602, 'message': 'unknown tool: %s' % name}}
        try:
            out = call_tool(name, args)
        except Exception as e:  # noqa
            return {'jsonrpc': '2.0', 'id': mid, 'result': {'isError': True, 'content': [{'type': 'text', 'text': 'error: %r' % (e,)}]}}
        return {'jsonrpc': '2.0', 'id': mid, 'result': {'content': [{'type': 'text', 'text': json.dumps(out, ensure_ascii=False)}], 'structuredContent': out, 'isError': bool(isinstance(out, dict) and out.get('error'))}}
    if method == 'resources/list':
        return {'jsonrpc': '2.0', 'id': mid, 'result': {'resources': [{'uri': '3dfreeland://api/v1/assets.json', 'name': '3DFreeland assets.json', 'mimeType': 'application/json'}, {'uri': '3dfreeland://llms.txt', 'name': '3DFreeland llms.txt', 'mimeType': 'text/plain'}]}}
    if method == 'resources/read':
        uri = params.get('uri', '')
        d = load_data()
        if uri.endswith('assets.json'):
            return {'jsonrpc': '2.0', 'id': mid, 'result': {'contents': [{'uri': uri, 'mimeType': 'application/json', 'text': json.dumps(d, ensure_ascii=False)}]}}
        return {'jsonrpc': '2.0', 'id': mid, 'error': {'code': -32602, 'message': 'unknown resource: %s' % uri}}
    if method and method.startswith('notifications/'):
        return None
    if mid is None:
        return None
    return {'jsonrpc': '2.0', 'id': mid, 'error': {'code': -32601, 'message': 'method not found: %s' % method}}


def main():
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except Exception:
            send({'jsonrpc': '2.0', 'id': None, 'error': {'code': -32700, 'message': 'parse error'}})
            continue
        if isinstance(req, list):
            for r in req:
                resp = handle(r)
                if resp is not None:
                    send(resp)
        else:
            resp = handle(req)
            if resp is not None:
                send(resp)


if __name__ == '__main__':
    main()
