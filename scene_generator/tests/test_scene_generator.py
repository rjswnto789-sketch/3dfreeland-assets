#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests for scene_generator/scene_generator.py  (standard library only).

Run:  python3 scene_generator/tests/test_scene_generator.py
Covers: preset parsing, keyword parsing, catalog selection, collision-free layout,
floor y=0 alignment, procedural geometry, real GLB output (glTF 2.0 binary),
pack integrity, and parity with the JS twin (scene_generator.mjs via Node).
"""
import os, sys, json, math, struct, subprocess, tempfile, shutil, unittest, importlib.util

HERE = os.path.dirname(os.path.abspath(__file__))
SG_DIR = os.path.dirname(HERE)
REPO = os.path.dirname(SG_DIR)
CATALOG = os.path.join(REPO, 'api', 'v1', 'assets.json')
PACK_DIR = os.path.join(SG_DIR, 'pack')
PACK_JSON = os.path.join(PACK_DIR, 'pack.json')
NODE = os.environ.get('DF_NODE') or shutil.which('node') or ('/workspace/.local/node/bin/node' if os.path.exists('/workspace/.local/node/bin/node') else None)

spec = importlib.util.spec_from_file_location('df_scene_generator', os.path.join(SG_DIR, 'scene_generator.py'))
sg = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sg)

PROMPTS = [
    ('중세 마을, 우물과 대장간, 밤, 나무 4그루', 42, 'medieval-village', ['well', 'tree']),
    ('미래 도시 사이버펑크, 가로등과 충전소, 노을', 7, 'future-city', ['streetlight']),
    ('좀비 생존게임 맵, 폐허가 된 창고와 망루', 1234, 'zombie-survival-map', ['warehouse', 'tower']),
    ('우주정거장, 동력 코어와 에어록', 99, 'space-station', ['power', 'airlock']),
    ('숲과 강이 있는 자연환경, 나무 6그루, 나무다리', 2026, 'forest-river', ['tree', 'bridge']),
    ('실사형 아파트 내부 거실과 침실, 소파와 침대, 식탁', 5, 'apartment-interior', ['sofa', 'bed', 'table']),
]


def parse_glb(data):
    assert data[:4] == b'glTF', 'bad magic'
    ver, length = struct.unpack('<II', data[4:12])
    assert ver == 2 and length == len(data), (ver, length, len(data))
    off = 12
    gltf = None
    binlen = 0
    while off + 8 <= len(data):
        clen, ctype = struct.unpack('<II', data[off:off + 8])
        off += 8
        chunk = data[off:off + clen]
        off += clen
        if ctype == 0x4E4F534A:
            gltf = json.loads(chunk.decode('utf-8'))
        elif ctype == 0x004E4942:
            binlen = clen
    assert gltf is not None
    return gltf, binlen


class TestSceneEngine(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = sg.load_catalog(CATALOG)
        cls.pack_index = sg.load_pack_index(PACK_DIR)

    def gen(self, prompt, seed, include_glb=False, **kw):
        opts = {'seed': seed, 'max_assets': 16, 'only_pack': True, 'allow_remote_assets': False}
        opts.update(kw)
        return sg.generate_scene(prompt, opts, catalog=self.catalog, pack_index=self.pack_index, include_glb=include_glb, pack_dir=PACK_DIR)

    # ---------- parsing ----------
    def test_parse_presets_keywords_modifiers(self):
        for prompt, seed, preset, kws in PROMPTS:
            plan = sg.parse_prompt(prompt, {'seed': seed})
            self.assertEqual(plan['preset'], preset, prompt)
            for k in kws:
                self.assertTrue(any(x['id'] == k for x in plan['keywords']), (prompt, k))
        self.assertEqual(sg.parse_prompt('중세 마을, 밤', {})['modifiers']['time'], 'night')
        self.assertEqual(sg.parse_prompt('미래 도시, 노을', {})['modifiers']['time'], 'dusk')
        tree_kw = [k for k in sg.parse_prompt('숲과 강, 나무 6그루', {})['keywords'] if k['id'] == 'tree'][0]
        self.assertEqual(tree_kw['count'], 6)
        self.assertEqual(sg.parse_prompt('해변에 있는 상자와 벤치', {})['modifiers']['biome'], 'sand')
        self.assertEqual(sg.parse_prompt('해변에 있는 상자와 벤치', {})['preset'], 'freeform')
        # explicit preset override
        self.assertEqual(sg.parse_prompt('아무 문장', {'preset': 'space-station'})['preset'], 'space-station')

    # ---------- selection + layout ----------
    def test_generate_scene_all_presets(self):
        for prompt, seed, preset, _ in PROMPTS:
            res = self.gen(prompt, seed)
            m = res['manifest']
            self.assertEqual(m['preset']['id'], preset)
            self.assertGreaterEqual(len(m['assets']), 8, prompt)
            self.assertLessEqual(len(m['assets']), 16, prompt)
            self.assertGreaterEqual(len(m['procedural']), 10, prompt)
            ids = [a['id'] for a in m['assets']]
            self.assertEqual(len(ids), len(set(ids)), 'no duplicate assets')
            for a in m['assets']:
                self.assertEqual(a['position'][1], 0.0, 'floor y=0')
                self.assertIsNotNone(a['pack'], a['id'])
                self.assertIn('rotation_y_deg', a)
            self.assertTrue(m['coordinate_system']['floor_plane'].startswith('y=0'))
            self.assertEqual(m['stats']['asset_count'], len(m['assets']))
            self.assertGreater(m['stats']['triangles_estimate'], 0)
            tallest = max(a['height_m'] * a.get('scale', 1.0) for a in m['assets'])
            self.assertGreaterEqual(m['stats']['bounds']['max'][1], tallest - 1e-3, 'bounds height covers assets')
            half = max(max(a['footprint_m'][0], a['footprint_m'][1]) / 2.0 for a in m['assets'])
            self.assertGreaterEqual(m['stats']['bounds']['max'][0] - m['stats']['bounds']['min'][0], half * 2 - 1e-3)
            self.assertIn('license', m)
            self.assertIn('CC BY 4.0', m['license'])

    def test_collision_free_and_inside_bounds(self):
        for prompt, seed, preset, _ in PROMPTS:
            m = self.gen(prompt, seed)['manifest']
            b = sg.PRESETS[m['preset']['id']]['bounds']
            boxes = []
            for a in m['assets']:
                hw, hd = sg._rot_half(a['footprint_m'][0], a['footprint_m'][1], a['rotation_y_deg'])
                boxes.append((a['id'], a['position'][0], a['position'][2], hw, hd))
            for i in range(len(boxes)):
                for j in range(i + 1, len(boxes)):
                    A, B = boxes[i], boxes[j]
                    overlap = abs(A[1] - B[1]) < (A[3] + B[3]) - 1e-6 and abs(A[2] - B[2]) < (A[4] + B[4]) - 1e-6
                    self.assertFalse(overlap, 'collision %s: %s x %s' % (preset, A[0], B[0]))
                if b['shape'] == 'rect':
                    self.assertLessEqual(abs(boxes[i][1]) + boxes[i][3], b['hx'] + 0.5, boxes[i][0])
                    self.assertLessEqual(abs(boxes[i][2]) + boxes[i][4], b['hz'] + 0.5, boxes[i][0])
                else:
                    self.assertLessEqual(math.hypot(boxes[i][1], boxes[i][2]) + max(boxes[i][3], boxes[i][4]), b['r'] + 0.5, boxes[i][0])

    def test_deterministic_and_seed_varies(self):
        a = json.dumps(self.gen(PROMPTS[0][0], 42)['manifest']['assets'], sort_keys=True)
        b = json.dumps(self.gen(PROMPTS[0][0], 42)['manifest']['assets'], sort_keys=True)
        c = json.dumps(self.gen(PROMPTS[0][0], 43)['manifest']['assets'], sort_keys=True)
        self.assertEqual(a, b)
        self.assertNotEqual(a, c)

    def test_freeform_keyword_combination(self):
        m = self.gen('해변에 있는 상자와 벤치', 77)['manifest']
        self.assertEqual(m['preset']['id'], 'freeform')
        self.assertEqual(m['parsed']['modifiers']['biome'], 'sand')
        self.assertTrue(any(a['role'].startswith('kw-') for a in m['assets']))
        self.assertGreaterEqual(len(m['assets']), 4)

    # ---------- real GLB ----------
    def test_glb_output_valid_and_assets_embedded(self):
        res = self.gen(PROMPTS[0][0], 42, include_glb=True, pack_dir=PACK_DIR)
        m, glb, info = res['manifest'], res['glb'], res['glb_info']
        self.assertEqual(glb[:4], b'glTF')
        self.assertEqual(info['magic'], 'glTF')
        self.assertEqual(info['assets_missing'], [])
        self.assertEqual(info['assets_embedded'], len(m['assets']))
        gltf, binlen = parse_glb(glb)
        self.assertEqual(gltf['asset']['version'], '2.0')
        self.assertEqual(len(gltf['scenes']), 1)
        self.assertEqual(gltf['buffers'][0]['byteLength'], binlen)
        names = [n.get('name', '') for n in gltf['nodes']]
        asset_groups = [n for n in names if n.startswith('Asset__')]
        self.assertEqual(len(asset_groups), len(m['assets']))
        proc_names = [p['name'] for p in m['procedural']]
        for pn in proc_names:
            self.assertIn(pn, names)
        # every asset group sits on y=0 and carries attribution extras
        for n in gltf['nodes']:
            if n.get('name', '').startswith('Asset__'):
                self.assertEqual(n['translation'][1], 0.0)
                self.assertIn('asset_id', n['extras'])
                self.assertEqual(n['extras']['attribution'], sg.ATTRIBUTION)
        # root scene carries the manifest summary
        ex = gltf['scenes'][0]['extras']
        self.assertEqual(ex['preset'], m['preset']['id'])
        self.assertEqual(ex['assets_embedded'], len(m['assets']))
        self.assertGreater(info['bytes'], 1_000_000)
        self.assertEqual(info['sha256'], __import__('hashlib').sha256(glb).hexdigest())

    def test_glb_rejects_tampered_magic(self):
        res = self.gen(PROMPTS[3][0], 99, include_glb=True, pack_dir=PACK_DIR)
        bad = b'XXXX' + res['glb'][4:]
        with self.assertRaises(Exception):
            sg.parse_glb_bytes(bad)

    # ---------- pack integrity ----------
    def test_pack_index_and_files(self):
        self.assertGreaterEqual(len(self.pack_index), 60)
        for aid, entry in list(self.pack_index.items()):
            p = os.path.join(PACK_DIR, aid + '.glb')
            self.assertTrue(os.path.exists(p), aid)
            with open(p, 'rb') as f:
                data = f.read()
            gltf, _ = parse_glb(data)
            self.assertEqual(len(gltf.get('scenes', [])), 1, aid)
            self.assertNotIn('KHR_draco_mesh_compression', gltf.get('extensionsUsed', []) or [], aid + ' must be plain (browser loads without Draco)')
            self.assertTrue(entry.get('triangles') and entry['triangles'] <= sg.load_pack_index(PACK_DIR)[aid].get('triangles', 10 ** 9))

    # ---------- JS twin parity ----------
    @unittest.skipUnless(NODE and os.path.exists(NODE), 'node not available')
    def test_parity_with_js_engine(self):
        out = subprocess.run([NODE, os.path.join(HERE, 'test_scene_generator.mjs'), '--dump'], capture_output=True, text=True, cwd=REPO, timeout=180)
        self.assertEqual(out.returncode, 0, out.stderr[-800:])
        js = json.loads(out.stdout)

        def digest(m):
            return {
                'preset': m['preset']['id'], 'seed': m['seed'],
                'keywords': [[k['id'], k['count']] for k in m['parsed']['keywords']],
                'modifiers': m['parsed']['modifiers'],
                'assets': [[a['id'], a['role'], a['position'][0], a['position'][2], a['rotation_y_deg']] for a in m['assets']],
                'procedural': [[p['name'], p['shape'], p['pos'][0], p['pos'][1], p['pos'][2], p['pos'][3 - 1] if False else p['rot_y']] for p in m['procedural']],
                'env': m['environment'],
            }

        for i, (prompt, seed, _, _) in enumerate(PROMPTS):
            py = digest(self.gen(prompt, seed)['manifest'])
            j = js[i]
            self.assertEqual(py['preset'], j['preset'], prompt)
            self.assertEqual(py['keywords'], j['keywords'], prompt)
            self.assertEqual(py['modifiers'], j['modifiers'], prompt)
            self.assertEqual(py['env'], j['env'], prompt)
            self.assertEqual([a[0] for a in py['assets']], [a[0] for a in j['assets']], prompt)
            for a, b in zip(py['assets'], j['assets']):
                self.assertEqual(a[1], b[1], prompt)
                self.assertAlmostEqual(a[2], b[2], places=2, msg=prompt)
                self.assertAlmostEqual(a[3], b[3], places=2, msg=prompt)
                self.assertAlmostEqual(a[4], b[4], places=1, msg=prompt)
            self.assertEqual([p[0] for p in py['procedural']], [p[0] for p in j['procedural']], prompt)
            for a, b in zip(py['procedural'], j['procedural']):
                self.assertEqual(a[0], b[0], prompt)
                for k in (2, 3, 4, 5):
                    self.assertAlmostEqual(a[k], b[k], places=3, msg=prompt)


if __name__ == '__main__':
    unittest.main(verbosity=2)
