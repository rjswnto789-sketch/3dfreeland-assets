#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Unit + integration tests for 3dfreeland_mcp_server.py (standard library only).

Run:  python3 mcp/python/test_mcp_server.py
Tests: protocol handshake, tools/list (9 tools), every tools/call, geometry
convert/optimize/repair roundtrips, stdio transport, Streamable HTTP /mcp,
legacy SSE, and REST convenience endpoints.
"""
import os, sys, json, math, time, socket, subprocess, tempfile, unittest, urllib.request, importlib.util

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
SERVER = os.path.join(HERE, '3dfreeland_mcp_server.py')
ASSETS = os.path.join(REPO, 'api', 'v1', 'assets.json')
os.environ.setdefault('DF_ASSETS_URL', ASSETS)

spec = importlib.util.spec_from_file_location('df_mcp', SERVER)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

TOOL_NAMES = ['search_3d_assets', 'get_3d_asset', 'get_ready_to_use_asset', 'batch_get_3d_assets',
              'convert_3d_model', 'optimize_3d_model', 'repair_3d_model', 'check_3d_license', 'generate_3d_scene', 'execute_3d_commands']


def make_sphere_glb(path):
    pos, idxs, uvs = [], [], []
    R, seg, rings = 1.0, 16, 10
    for r in range(rings + 1):
        th = math.pi * r / rings
        for s in range(seg + 1):
            ph = 2 * math.pi * s / seg
            pos.append((R * math.sin(th) * math.cos(ph), R * math.sin(th) * math.sin(ph), R * math.cos(th) + 2.0))
            uvs.append((s / seg, 1 - r / rings))
    for r in range(rings):
        for s in range(seg):
            a = r * (seg + 1) + s; b = a + 1; c = a + seg + 1; d = c + 1
            idxs += [a, b, c, b, d, c]
    idxs += [0, 0, 1]  # one deliberately degenerate triangle
    part = m.Part(pos, idxs, None, uvs, 'sphere_shifted', 'matA')
    data = m.write_glb_from_parts([part], 'test')
    with open(path, 'wb') as f:
        f.write(data)
    return data


def free_port():
    s = socket.socket(); s.bind(('127.0.0.1', 0)); p = s.getsockname()[1]; s.close(); return p


class TestData(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.idx = m.load_data(ASSETS)
        cls.tmp = tempfile.mkdtemp(prefix='df_mcp_test_')
        cls.glb = os.path.join(cls.tmp, 'sphere.glb')
        make_sphere_glb(cls.glb)
        cls.srv = m.DFServer(ASSETS)

    def call(self, name, args):
        resp = self.srv.rpc({'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call', 'params': {'name': name, 'arguments': args}})
        self.assertIn('result', resp)
        out = resp['result']['structuredContent']
        return resp, out

    # ---------- protocol ----------
    def test_initialize_and_tools_list(self):
        r = self.srv.rpc({'jsonrpc': '2.0', 'id': 1, 'method': 'initialize', 'params': {'protocolVersion': '2025-06-18', 'capabilities': {}, 'clientInfo': {'name': 'test', 'version': '1'}}})
        self.assertEqual(r['result']['protocolVersion'], '2025-06-18')
        self.assertEqual(r['result']['serverInfo']['name'], '3dfreeland-assets')
        self.assertIn('tools', r['result']['capabilities'])
        r = self.srv.rpc({'jsonrpc': '2.0', 'id': 2, 'method': 'tools/list'})
        names = [t['name'] for t in r['result']['tools']]
        self.assertEqual(names, TOOL_NAMES)
        self.assertEqual(len(names), 10)
        for t in r['result']['tools']:
            self.assertIn('inputSchema', t)
            self.assertIn('description', t)
        self.assertIsNone(self.srv.rpc({'jsonrpc': '2.0', 'method': 'notifications/initialized'}))
        r = self.srv.rpc({'jsonrpc': '2.0', 'id': 3, 'method': 'ping'})
        self.assertEqual(r['result'], {})
        r = self.srv.rpc({'jsonrpc': '2.0', 'id': 4, 'method': 'prompts/list'})
        self.assertTrue(any(p['name'] == 'pick_3d_asset' for p in r['result']['prompts']))
        r = self.srv.rpc({'jsonrpc': '2.0', 'id': 5, 'method': 'resources/list'})
        self.assertGreaterEqual(len(r['result']['resources']), 2)

    # ---------- 1 search ----------
    def test_search_korean_english_filters_and_fallback(self):
        _, out = self.call('search_3d_assets', {'query': '모바일 게임 주방 가전 5만 트라이 이하 CC BY', 'limit': 5})
        self.assertGreater(out['count'], 0)
        self.assertLessEqual(out['count'], 5)
        for r in out['results']:
            self.assertLessEqual(r['triangles'], 50000)
            self.assertTrue(r['license'].startswith('CC BY'))
            for k in ('id', 'name', 'triangles', 'dim_m', 'quality', 'formats', 'glb'):
                self.assertIn(k, r)

        _, out = self.call('search_3d_assets', {'query': 'outdoor bbq under 50k triangles CC BY', 'limit': 3})
        self.assertGreater(out['count'], 0)

        _, out = self.call('search_3d_assets', {'query': '등대', 'module_spec': '3d-printing'})
        # no lighthouse has STL → must fall back with suggestions, not lie
        self.assertEqual(out['count'], 0)
        self.assertTrue(out.get('fallback'))
        self.assertGreater(len(out['suggestions']), 0)
        self.assertIn('hint', out)

        _, out = self.call('search_3d_assets', {'query': '냉장괴'})
        self.assertEqual(out.get('did_you_mean'), {'냉장괴': '냉장고'})
        self.assertGreater(out['count'], 0)
        self.assertTrue(out.get('fallback'))

        _, out = self.call('search_3d_assets', {'query': 'zzzxxyyqq'})
        self.assertEqual(out['count'], 0)
        self.assertEqual(len(out['suggestions']), 5)

        _, out = self.call('search_3d_assets', {'query': '의자', 'category': '가구', 'format': 'STL', 'license': 'commercial', 'limit': 4, 'sort': 'triangles_asc'})
        self.assertGreater(out['count'], 0)
        tris = [r['triangles'] for r in out['results']]
        self.assertEqual(tris, sorted(tris))
        for r in out['results']:
            self.assertIn('STL', r['formats'])
            self.assertEqual(r['category'], '가구')

    # ---------- 2 get ----------
    def test_get_asset(self):
        _, g = self.call('get_3d_asset', {'id': 'wine-cellar-cabinet-oak'})
        self.assertEqual(g['id'], 'wine-cellar-cabinet-oak')
        self.assertIn('dimensions_m', g['specs'])
        self.assertIn('origin', g['specs'])
        self.assertGreaterEqual(len(g['download']['files']), 7)
        self.assertIn('github.com/rjswnto789-sketch/3dfreeland-assets/releases/download', g['download']['files'][0]['url'])
        self.assertIn('CC BY 4.0', g['attribution_text'])
        _, bad = self.call('get_3d_asset', {'id': 'no-such-asset'})
        self.assertIn('error', bad)
        self.assertIn('did_you_mean', bad)

    # ---------- 3 ready ----------
    def test_ready_to_use_asset(self):
        _, r = self.call('get_ready_to_use_asset', {'query': '웹 three.js에 넣을 소파', 'usecase': 'web'})
        self.assertTrue(r['ready'])
        self.assertEqual(r['chosen_format'], 'GLB')
        self.assertTrue(r['download_url'].startswith('https://'))
        self.assertIn('threejs', r['usage_snippets'])
        self.assertIn('attribution', r['usage_snippets'])
        self.assertIn('CC BY 4.0', r['license']['attribution_text'])
        _, r = self.call('get_ready_to_use_asset', {'query': 'blender용 와인장', 'usecase': 'blender'})
        self.assertEqual(r['chosen_format'], 'BLEND')
        self.assertIn('.blend', r['download_url'])
        _, r = self.call('get_ready_to_use_asset', {'asset_id': 'mediterranean-lighthouse-harbor-diorama', 'usecase': '3d-printing'})
        self.assertIn('warning', r)  # no STL on this asset — must warn
        _, r = self.call('get_ready_to_use_asset', {'query': '의자', 'usecase': '3d-printing'})
        self.assertEqual(r['chosen_format'], 'STL')
        self.assertIn('STL', r['asset']['formats'])

    # ---------- 4 batch ----------
    def test_batch(self):
        _, b = self.call('batch_get_3d_assets', {'ids': ['wine-cellar-cabinet-oak', 'modern-fabric-3seat-sofa', 'nope-nope'], 'formats': ['GLB', 'STL']})
        self.assertEqual(b['count'], 2)
        self.assertEqual(len(b['not_found']), 1)
        self.assertEqual(b['download_manifest']['file_count'], 4)
        self.assertGreater(b['download_manifest']['total_bytes'], 0)
        for f in b['download_manifest']['files']:
            self.assertIn('sha256', f)
            self.assertTrue(f['url'].startswith('https://'))
        _, b2 = self.call('batch_get_3d_assets', {'query': '의자', 'limit': 2, 'formats': ['STL']})
        self.assertEqual(b2['count'], 2)
        self.assertEqual(b2['download_manifest']['file_count'], 2)

    # ---------- 5 convert ----------
    def test_convert_3d_model(self):
        obj = os.path.join(self.tmp, 'sphere.obj')
        _, r = self.call('convert_3d_model', {'input_path': self.glb, 'output_format': 'obj', 'output_path': obj})
        self.assertTrue(r['ok']); self.assertTrue(r['executed'])
        self.assertTrue(os.path.exists(obj)); self.assertTrue(os.path.exists(os.path.splitext(obj)[0] + '.mtl'))
        self.assertEqual(r['triangles_out'], 321)
        self.assertAlmostEqual(r['dimensions_m']['z'], 2.0, places=2)
        self.assertAlmostEqual(r['z_min'], 1.0, places=2)
        stl = os.path.join(self.tmp, 'sphere.stl')
        _, r = self.call('convert_3d_model', {'input_path': obj, 'output_format': 'stl', 'output_path': stl})
        self.assertTrue(r['ok']); self.assertGreater(os.path.getsize(stl), 1000)
        self.assertEqual(r['triangles_out'], 321)
        # stl -> glb roundtrip keeps canonical Z-up dims
        back = os.path.join(self.tmp, 'back.glb')
        _, r = self.call('convert_3d_model', {'input_path': stl, 'output_format': 'glb', 'output_path': back})
        self.assertTrue(r['ok'])
        parts, _ = m.load_parts_bytes(open(back, 'rb').read(), 'glb')
        an = m.analyze_parts(parts)
        self.assertAlmostEqual(an['dimensions_m']['z'], 2.0, places=2)
        self.assertAlmostEqual(an['z_min'], 1.0, places=2)
        # command-only fallback
        _, r = self.call('convert_3d_model', {'asset_id': 'wine-cellar-cabinet-oak', 'output_format': 'stl', 'mode': 'command_only'})
        self.assertTrue(r['ok']); self.assertFalse(r['executed'])
        self.assertIn('convert', r['local_command'])
        _, bad = self.call('convert_3d_model', {'output_format': 'xyz'})
        self.assertIn('error', bad)

    # ---------- 6 optimize ----------
    def test_optimize_3d_model(self):
        out = os.path.join(self.tmp, 'sphere_opt.glb')
        _, r = self.call('optimize_3d_model', {'input_path': self.glb, 'ratio': 0.5, 'output_path': out})
        self.assertTrue(r['ok'])
        st = r['stats']
        self.assertTrue(st['applied'])
        self.assertLess(st['after_tris'], st['before_tris'] * 0.6)
        self.assertGreater(st['after_tris'], st['before_tris'] * 0.3)
        self.assertTrue(st['textures_preserved'])
        parts, _ = m.load_parts_bytes(open(out, 'rb').read(), 'glb')
        an = m.analyze_parts(parts)
        self.assertEqual(an['triangles'], st['after_tris'])
        self.assertEqual(an['normals_missing'], 0)
        # preset on tiny mesh → no-op (target above original)
        _, r = self.call('optimize_3d_model', {'input_path': self.glb, 'preset': 'web', 'output_path': os.path.join(self.tmp, 'w.glb'), 'mode': 'auto'})
        self.assertTrue(r['ok']); self.assertFalse(r['stats']['applied'])
        # stl target
        stl = os.path.join(self.tmp, 'sphere.stl')
        self.call('convert_3d_model', {'input_path': self.glb, 'output_format': 'stl', 'output_path': stl})
        _, r = self.call('optimize_3d_model', {'input_path': stl, 'target_triangles': 120, 'output_triangles': 120, 'output_path': os.path.join(self.tmp, 'sphere_opt.stl')})
        self.assertTrue(r['ok']); self.assertLessEqual(r['stats']['after_tris'], 130)
        self.assertGreater(r['stats']['after_tris'], 80)
        _, bad = self.call('optimize_3d_model', {'input_path': self.glb, 'preset': 'nonsense'})
        self.assertIn('error', bad)

    # ---------- 7 repair ----------
    def test_repair_3d_model(self):
        out = os.path.join(self.tmp, 'sphere_repaired.glb')
        _, r = self.call('repair_3d_model', {'input_path': self.glb, 'output_path': out})
        self.assertTrue(r['ok']); self.assertTrue(r['executed'])
        rep = r['diagnosis_and_repair']
        self.assertFalse(rep['before']['floor_at_zero'])
        self.assertTrue(rep['after']['floor_at_zero'])
        self.assertEqual(rep['after']['z_min'], 0.0)
        self.assertEqual(rep['after']['degenerate_triangles'], 0)
        self.assertTrue(any('moved floor to z=0' in o for o in rep['operations']))
        parts, _ = m.load_parts_bytes(open(out, 'rb').read(), 'glb')
        an = m.analyze_parts(parts)
        self.assertAlmostEqual(an['z_min'], 0.0, places=4)
        self.assertEqual(an['degenerate_triangles'], 0)
        self.assertTrue(an['watertight'])
        # OBJ repair + center_xy
        obj = os.path.join(self.tmp, 'sphere.obj')
        self.call('convert_3d_model', {'input_path': self.glb, 'output_format': 'obj', 'output_path': obj})
        _, r = self.call('repair_3d_model', {'input_path': obj, 'output_path': os.path.join(self.tmp, 'fixed.obj'), 'center_xy': True})
        self.assertTrue(r['ok'])
        self.assertAlmostEqual(r['diagnosis_and_repair']['after']['z_min'], 0.0, places=4)

    # ---------- 8 license ----------
    def test_check_3d_license(self):
        _, r = self.call('check_3d_license', {'asset_id': 'wine-cellar-cabinet-oak', 'use_case': 'game', 'modified': True})
        self.assertTrue(r['license']['commercial'])
        self.assertTrue(r['license']['attribution_required'])
        self.assertIn('CC BY 4.0', r['attribution']['plain_en'])
        self.assertIn('Changes were made', r['attribution']['plain_en'])
        self.assertIn('<a href=', r['attribution']['html'])
        self.assertIn('modified', r['attribution']['markdown'].lower())
        self.assertGreater(len(r['obligations']), 0)
        self.assertGreater(len(r['restrictions']), 0)
        # non-commercial asset warns
        _, r2 = self.call('check_3d_license', {'asset_id': 'hp-forest-ronin'})
        self.assertFalse(r2['license']['commercial'])
        self.assertFalse(r2['allowed']['commercial_use'])
        self.assertTrue(any('비상업' in x for x in r2['restrictions']))
        # share-alike
        _, r3 = self.call('check_3d_license', {'asset_id': 'hp-paris-eiffel-300m'})
        self.assertTrue(r3['license']['share_alike'])
        self.assertIn('share_alike_notice', r3['license'])
        # direct license without asset
        _, r4 = self.call('check_3d_license', {'title': 'My Chair', 'author': '홍길동', 'modified': False})
        self.assertIn('My Chair', r4['attribution']['plain_ko'])


    # ---------- 9 generate_3d_scene ----------
    def test_generate_3d_scene_glb_and_manifest(self):
        outp = os.path.join(self.tmp, 'scene_medieval.glb')
        resp, out = self.call('generate_3d_scene', {'prompt': '중세 마을, 우물과 대장간, 밤, 나무 4그루', 'seed': 42, 'max_assets': 12, 'output_path': outp, 'mode': 'auto'})
        self.assertTrue(out.get('ok'), out)
        self.assertEqual(out['preset']['id'], 'medieval-village')
        self.assertEqual(out['seed'], 42)
        self.assertTrue(os.path.exists(outp))
        with open(outp, 'rb') as f:
            self.assertEqual(f.read(4), b'glTF')
        self.assertEqual(out['glb']['assets_missing'], [])
        self.assertGreater(out['glb']['assets_embedded'], 5)
        self.assertEqual(out['glb']['output_path'], outp)
        self.assertTrue(os.path.exists(out['manifest_path']))
        with open(out['manifest_path'], encoding='utf-8') as f:
            man = json.load(f)
        self.assertEqual(man['preset']['id'], 'medieval-village')
        self.assertGreaterEqual(len(man['assets']), 6)
        for a in man['assets']:
            self.assertEqual(a['position'][1], 0.0)

        _, out2 = self.call('generate_3d_scene', {'prompt': '우주정거장, 동력 코어와 에어록', 'preset': 'space-station', 'mode': 'plan_only', 'include_manifest': True})
        self.assertEqual(out2['preset']['id'], 'space-station')
        self.assertIsNone(out2['glb'])
        self.assertIn('manifest', out2)
        self.assertGreater(out2['stats']['procedural_count'], 10)

        _, out3 = self.call('generate_3d_scene', {})
        self.assertFalse(out3['ok'])
        self.assertIn('presets', out3)

        _, out4 = self.call('generate_3d_scene', {'prompt': '숲과 강, 나무다리', 'preset': 'no-such-preset'})
        self.assertFalse(out4['ok'])


    def test_execute_3d_commands(self):
        out_dir = tempfile.mkdtemp(prefix='df_cmd_')
        cmds = [
            {'op': 'search', 'query': '우물', 'limit': 2},
            {'op': 'create', 'shape': 'cylinder', 'radius': 0.5, 'height': 1.0, 'color': '#8b5a2b', 'position': [2, 0, 2], 'name': 'stump'},
            {'op': 'modify', 'target': 'stump', 'material': {'color': '#ff8800'}},
            {'op': 'export', 'format': 'glb'},
            {'op': 'save', 'name': 'mcp-cmd-test', 'consent': {'agreed': True, 'confirmed_by': 'user', 'statement': 'test consent'}},
        ]
        out = self.call('execute_3d_commands', {'commands': cmds, 'output_dir': out_dir})[1]
        self.assertTrue(out['ok'])
        self.assertEqual(out['executed'], 5)
        self.assertEqual(out['results'][0]['results'][0]['id'], 'fieldstone-well-pulley-roof')
        self.assertGreater(out['last_export']['bytes'], 0)
        self.assertTrue(os.path.exists(out['last_export']['filename']))
        self.assertTrue(out['last_save']['published'])
        self.assertTrue(os.path.exists(os.path.join(out_dir, 'mcp-cmd-test.submission.json')))
        # consent gate: publishing without explicit consent must fail
        out2 = self.call('execute_3d_commands', {'commands': [{'op': 'create', 'shape': 'box', 'size': [1, 1, 1]}, {'op': 'save', 'name': 'x', 'publish': True}], 'output_dir': out_dir, 'emit_files': False})[1]
        self.assertFalse(out2['results'][1]['ok'])
        self.assertIn('동의', out2['results'][1]['error'])
        # natural language
        out3 = self.call('execute_3d_commands', {'instruction': '중세 마을, 우물, GLB로 내보내기', 'output_dir': out_dir, 'emit_files': False})[1]
        self.assertTrue(out3['ok'])
        self.assertEqual(out3['input_kind'], 'natural')
        self.assertEqual(out3['results'][0]['op'], 'build_scene')
        self.assertEqual(out3['results'][1]['op'], 'export')


class TestTransports(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix='df_mcp_tr_')

    def test_stdio_transport(self):
        env = dict(os.environ, DF_ASSETS_URL=ASSETS)
        p = subprocess.Popen([sys.executable, SERVER], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, text=True)
        try:
            msgs = [
                {'jsonrpc': '2.0', 'id': 1, 'method': 'initialize', 'params': {'protocolVersion': '2025-06-18', 'capabilities': {}, 'clientInfo': {'name': 't', 'version': '1'}}},
                {'jsonrpc': '2.0', 'method': 'notifications/initialized'},
                {'jsonrpc': '2.0', 'id': 2, 'method': 'tools/list'},
                {'jsonrpc': '2.0', 'id': 3, 'method': 'tools/call', 'params': {'name': 'search_3d_assets', 'arguments': {'query': '와인셀러', 'limit': 2}}},
            ]
            out, _ = p.communicate('\n'.join(json.dumps(x, ensure_ascii=False) for x in msgs) + '\n', timeout=60)
            lines = [json.loads(l) for l in out.splitlines() if l.strip()]
            self.assertEqual(len(lines), 3)
            self.assertEqual(lines[0]['result']['serverInfo']['name'], '3dfreeland-assets')
            self.assertEqual(len(lines[1]['result']['tools']), 10)
            sc = lines[2]['result']['structuredContent']
            self.assertGreater(sc['count'], 0)
        finally:
            if p.poll() is None:
                p.kill()

    def test_http_streamable_and_rest_and_sse(self):
        port = free_port()
        env = dict(os.environ, DF_ASSETS_URL=ASSETS)
        p = subprocess.Popen([sys.executable, SERVER, '--http', '--port', str(port)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
        base = 'http://127.0.0.1:%d' % port
        try:
            for _ in range(60):
                try:
                    with urllib.request.urlopen(base + '/health', timeout=2) as r:
                        health = json.load(r)
                    break
                except Exception:
                    time.sleep(0.2)
            else:
                self.fail('HTTP server did not start: ' + p.stderr.read().decode()[:500])
            self.assertEqual(health['status'], 'ok')
            self.assertEqual(health['assets'], len(json.load(open(ASSETS, encoding='utf-8'))['assets']))

            def post(path, payload):
                req = urllib.request.Request(base + path, data=json.dumps(payload, ensure_ascii=False).encode('utf-8'), headers={'Content-Type': 'application/json', 'Accept': 'application/json, text/event-stream'}, method='POST')
                with urllib.request.urlopen(req, timeout=30) as r:
                    return r.status, r.headers, json.loads(r.read().decode('utf-8'))

            st, hd, r = post('/mcp', {'jsonrpc': '2.0', 'id': 1, 'method': 'initialize', 'params': {'protocolVersion': '2025-06-18', 'capabilities': {}, 'clientInfo': {'name': 't', 'version': '1'}}})
            self.assertEqual(st, 200); self.assertEqual(hd.get('Access-Control-Allow-Origin'), '*')
            self.assertEqual(r['result']['protocolVersion'], '2025-06-18')
            st, hd, r = post('/mcp', {'jsonrpc': '2.0', 'id': 2, 'method': 'tools/call', 'params': {'name': 'get_ready_to_use_asset', 'arguments': {'query': '의자', 'usecase': 'web'}}})
            self.assertEqual(st, 200); self.assertIn('structuredContent', r['result']); self.assertTrue(r['result']['structuredContent']['ready'])
            # notification → 202 no body
            req = urllib.request.Request(base + '/mcp', data=json.dumps({'jsonrpc': '2.0', 'method': 'notifications/initialized'}).encode(), headers={'Content-Type': 'application/json'}, method='POST')
            with urllib.request.urlopen(req, timeout=10) as r:
                self.assertEqual(r.status, 202)
            # REST
            with urllib.request.urlopen(base + '/api/v1/search?q=' + urllib.parse.quote('등대') + '&limit=2', timeout=30) as r:
                d = json.load(r); self.assertGreater(d['count'], 0)
            with urllib.request.urlopen(base + '/api/v1/assets/wine-cellar-cabinet-oak', timeout=30) as r:
                d = json.load(r); self.assertEqual(d['id'], 'wine-cellar-cabinet-oak')
            with urllib.request.urlopen(base + '/api/v1/ready?q=' + urllib.parse.quote('소파') + '&usecase=web', timeout=30) as r:
                d = json.load(r); self.assertTrue(d['ready'])
            with urllib.request.urlopen(base + '/api/v1/tools', timeout=30) as r:
                d = json.load(r); self.assertEqual(len(d['tools']), 10)
            # SSE legacy: read endpoint event
            s = socket.create_connection(('127.0.0.1', port), timeout=10)
            s.sendall(b'GET /sse HTTP/1.1\r\nHost: 127.0.0.1\r\nAccept: text/event-stream\r\n\r\n')
            buf = b''
            t0 = time.time()
            while b'event: endpoint' not in buf and time.time() - t0 < 10:
                buf += s.recv(4096)
            self.assertIn(b'event: endpoint', buf)
            endpoint = [l.split(b'data: ')[1].decode() for l in buf.split(b'\n') if l.startswith(b'data: ')][0].strip()
            self.assertTrue(endpoint.startswith('/messages?sessionId='))
            req = urllib.request.Request(base + endpoint, data=json.dumps({'jsonrpc': '2.0', 'id': 9, 'method': 'ping'}).encode(), headers={'Content-Type': 'application/json'}, method='POST')
            with urllib.request.urlopen(req, timeout=10) as r:
                self.assertEqual(r.status, 202)
            t0 = time.time()
            while b'"id":9' not in buf.replace(b' ', b'') and time.time() - t0 < 10:
                buf += s.recv(4096)
            self.assertIn(b'"id":9', buf.replace(b' ', b''))
            s.close()
        finally:
            p.terminate()
            try:
                p.wait(timeout=5)
            except Exception:
                p.kill()


import urllib.parse  # noqa: E402

if __name__ == '__main__':
    unittest.main(verbosity=2)
