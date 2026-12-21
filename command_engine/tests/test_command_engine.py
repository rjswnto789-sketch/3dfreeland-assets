#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Command Engine (Python) unit tests — python3 command_engine/tests/test_command_engine.py"""
import os
import sys
import json
import shutil
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, 'command_engine'))

import command_engine as ce  # noqa: E402

CATALOG_PATH = os.path.join(REPO, 'api', 'v1', 'assets.json')
PACK_DIR = os.path.join(REPO, 'scene_generator', 'pack')
with open(CATALOG_PATH, encoding='utf-8') as f:
    CATALOG = json.load(f)


class CommandEngineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix='df_cmd_py_')

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def engine(self, out_dir=None):
        return ce.CommandEngine(catalog=CATALOG, pack_dir=PACK_DIR, output_dir=out_dir or self.tmp)

    def test_search(self):
        r = ce.search_catalog(CATALOG, {'query': '우물', 'limit': 3})
        self.assertEqual(r['results'][0]['id'], 'fieldstone-well-pulley-roof')
        r2 = ce.search_catalog(CATALOG, {'query': 'sofa', 'category': 'furniture', 'limit': 5})
        self.assertTrue(r2['results'])
        self.assertTrue(all(x['category'] == 'furniture' for x in r2['results']))
        r3 = ce.search_catalog(CATALOG, {'query': '', 'max_triangles': 2000, 'limit': 50})
        self.assertTrue(all(x['triangles'] <= 2000 for x in r3['results']))
        self.assertEqual(ce.search_catalog(CATALOG, {'query': 'zzzzqqq'})['count'], 0)

    def test_primitives_modify_export(self):
        eng = self.engine()
        res = eng.run([
            {'op': 'create', 'shape': 'box', 'size': [2, 1, 2], 'color': '#ff8800', 'position': [0, 0, 0], 'name': 'crate'},
            {'op': 'create', 'shape': 'sphere', 'radius': 0.5, 'color': '#00aaff', 'position': [3, 0, 0], 'name': 'ball'},
            {'op': 'create', 'shape': 'cylinder', 'radius': 0.4, 'height': 1.2, 'color': '#888888', 'position': [-3, 0, 0], 'name': 'post'},
            {'op': 'create', 'shape': 'cone', 'radius': 0.5, 'height': 1.0, 'color': '#66aa44', 'position': [-3, 1.2, 0], 'name': 'tree'},
            {'op': 'create', 'shape': 'torus', 'radius': 0.8, 'tube_radius': 0.15, 'color': '#aaaaaa', 'position': [0, 0, 3], 'name': 'ring'},
            {'op': 'create', 'shape': 'plane', 'size': [20, 0, 20], 'color': '#557755', 'position': [0, 0, 0], 'name': 'ground'},
            {'op': 'modify', 'target': 'crate', 'position': [1, 0.5, 1], 'rotation_y': 45, 'scale': 1.5},
            {'op': 'modify', 'target': 'ball', 'material': {'color': '#ff0000', 'metalness': 0.8, 'roughness': 0.2, 'opacity': 0.5}},
            {'op': 'export', 'format': 'glb', 'path': os.path.join(self.tmp, 'prims.glb')},
            {'op': 'export', 'format': 'obj', 'path': os.path.join(self.tmp, 'prims.obj')},
            {'op': 'export', 'format': 'stl', 'path': os.path.join(self.tmp, 'prims.stl')},
            {'op': 'save', 'name': 'prim-test', 'path': os.path.join(self.tmp, 'prim-test.freeland')},
        ], {'return_entities': True})
        self.assertTrue(res['ok'], [r.get('error') for r in res['results'] if not r['ok']])
        self.assertEqual(res['executed'], 12)
        ents = {e['name']: e for e in res['state']['entities']}
        self.assertEqual(ents['crate']['position'], [1.0, 0.5, 1.0])
        self.assertEqual(ents['crate']['rotation_deg'], [0.0, 45.0, 0.0])
        self.assertEqual(ents['crate']['scale'], [1.5, 1.5, 1.5])
        self.assertEqual(ents['ball']['material']['color'], '#ff0000')
        self.assertEqual(ents['ball']['material']['opacity'], 0.5)

        M = ce.mcp_module()
        with open(os.path.join(self.tmp, 'prims.glb'), 'rb') as f:
            glb = f.read()
        self.assertEqual(glb[:4], b'glTF')
        gltf, binb = M.parse_glb(glb)
        parts, _meta = M.load_parts_bytes(glb, 'glb')
        a = M.analyze_parts(parts)
        self.assertGreater(a['triangles'], 100)
        red = [m for m in gltf['materials'] if 'FF0000' in m['name']]
        self.assertEqual(len(red), 1)
        self.assertEqual(red[0]['pbrMetallicRoughness']['metallicFactor'], 0.8)
        self.assertEqual(red[0]['alphaMode'], 'BLEND')
        crate_node = [n for n in gltf['nodes'] if n.get('name') == 'crate'][0]
        self.assertEqual(crate_node['scale'], [1.5, 1.5, 1.5])
        self.assertAlmostEqual(crate_node['rotation'][1], 0.3826834, places=4)

        with open(os.path.join(self.tmp, 'prims.obj'), encoding='utf-8') as f:
            obj = f.read()
        self.assertIn('\nv ', obj)
        self.assertIn('\nf ', obj)
        self.assertTrue(os.path.exists(os.path.join(self.tmp, 'prims.mtl')))
        with open(os.path.join(self.tmp, 'prims.stl'), 'rb') as f:
            stl = f.read()
        import struct
        self.assertEqual(struct.unpack('<I', stl[80:84])[0], a['triangles'])
        self.assertEqual(len(stl), 84 + a['triangles'] * 50)

        with open(os.path.join(self.tmp, 'prim-test.freeland'), encoding='utf-8') as f:
            fl = json.load(f)
        self.assertEqual(fl['schema'], ce.FREELAND_SCHEMA)
        self.assertEqual(len(fl['entities']), 6)
        self.assertEqual(fl['consent']['publication'], 'not_requested')

    def test_place_asset_merge(self):
        eng = self.engine()
        res = eng.run([
            {'op': 'place', 'query': '우물', 'name': 'well1'},
            {'op': 'place', 'query': '우물', 'name': 'well2'},
            {'op': 'place', 'asset_id': 'fieldstone-well-pulley-roof', 'position': [12, 0, 12], 'rotation_y': 90, 'scale': 1.2, 'name': 'well3'},
            {'op': 'export', 'format': 'glb', 'path': os.path.join(self.tmp, 'placed.glb')},
        ], {'return_entities': True})
        self.assertTrue(res['ok'], [r.get('error') for r in res['results'] if not r['ok']])
        ents = {e['name']: e for e in res['state']['entities']}
        self.assertEqual(ents['well1']['asset_id'], 'fieldstone-well-pulley-roof')
        dm = ents['well1']['dimensions_m']
        dist = ((ents['well1']['position'][0] - ents['well2']['position'][0]) ** 2 + (ents['well1']['position'][2] - ents['well2']['position'][2]) ** 2) ** 0.5
        self.assertGreater(dist, min(dm['x'], dm['y']) * 0.5)
        self.assertEqual(ents['well3']['rotation_deg'], [0.0, 90.0, 0.0])
        self.assertEqual(ents['well3']['scale'], [1.2, 1.2, 1.2])
        M = ce.mcp_module()
        with open(os.path.join(self.tmp, 'placed.glb'), 'rb') as f:
            glb = f.read()
        gltf, binb = M.parse_glb(glb)
        self.assertGreater(len(gltf.get('images', [])), 0)
        with open(os.path.join(PACK_DIR, 'fieldstone-well-pulley-roof.glb'), 'rb') as f:
            one_glb = f.read()
        one_parts, _ = M.load_parts_bytes(one_glb, 'glb')
        all_parts, _ = M.load_parts_bytes(glb, 'glb')
        self.assertGreaterEqual(M.analyze_parts(all_parts)['triangles'], M.analyze_parts(one_parts)['triangles'] * 3)

    def test_build_scene_optimize_save_consent(self):
        eng = self.engine()
        res = eng.run([
            {'op': 'build_scene', 'prompt': '해 질 녘 중세 마을, 우물과 대장간, 나무 4그루', 'seed': 42, 'max_assets': 10, 'only_pack': True},
            {'op': 'optimize', 'target': 'all', 'preset': 'mobile-game'},
            {'op': 'export', 'format': 'glb', 'path': os.path.join(self.tmp, 'scene.glb')},
            {'op': 'save', 'name': 'medieval-test', 'path': os.path.join(self.tmp, 'medieval-test.freeland'), 'git': {'path': 'examples/command_engine/projects/medieval-test'}},
            {'op': 'save', 'name': 'no-consent', 'publish': True},
            {'op': 'save', 'name': 'medieval-consent', 'consent': {'agreed': True, 'confirmed_by': 'user', 'statement': '사용자가 미리보기 후 동의'},
             'path': os.path.join(self.tmp, 'medieval-consent.freeland'), 'submission_path': os.path.join(self.tmp, 'medieval-consent.submission.json')},
        ], {'return_entities': True})
        b, opt, exp, sav, bad, good = res['results']
        self.assertTrue(b['ok'])
        self.assertEqual(b['preset']['id'], 'medieval-village')
        self.assertEqual(b['seed'], 42)
        self.assertEqual(b['entity_count'], 24)
        self.assertEqual(res['state']['assets'], 10)
        self.assertEqual(res['state']['primitives'], 14)
        self.assertTrue(opt['ok'])
        self.assertGreater(opt['reduction_pct'], 20)
        self.assertTrue(exp['ok'])
        self.assertGreater(exp['bytes'], 1000000)
        self.assertEqual(exp['missing_assets'], [])
        self.assertTrue(sav['ok'])
        self.assertFalse(sav['published'])
        self.assertEqual(sav['git_commit']['repo'], 'rjswnto789-sketch/3dfreeland-assets')
        self.assertEqual(len(sav['git_commit']['files']), 1)
        self.assertFalse(bad['ok'])
        self.assertIn('동의', bad['error'])
        self.assertTrue(good['ok'])
        self.assertTrue(good['published'])
        self.assertEqual(good['submission']['schema'], ce.SUBMISSION_SCHEMA)
        self.assertTrue(good['submission']['consent']['agreed'])
        self.assertIn('/community/upload/', good['submission']['publication']['community_upload_url'])
        self.assertEqual(len(good['submission']['source_assets']), 10)
        self.assertGreater(good['submission']['glb']['bytes'], 0)
        with open(os.path.join(self.tmp, 'medieval-consent.submission.json'), encoding='utf-8') as f:
            sub = json.load(f)
        self.assertEqual(sub['schema'], ce.SUBMISSION_SCHEMA)
        with open(os.path.join(self.tmp, 'medieval-test.freeland'), encoding='utf-8') as f:
            fl = json.load(f)
        self.assertEqual(fl['schema'], ce.FREELAND_SCHEMA)
        self.assertEqual(len(fl['entities']), 24)
        self.assertEqual(fl['scene']['preset']['id'], 'medieval-village')
        self.assertEqual(fl['consent']['publication'], 'not_requested')
        well = [e for e in fl['entities'] if e.get('asset_id') == 'fieldstone-well-pulley-roof']
        self.assertTrue(well and well[0]['license'])
        self.assertTrue(any(e.get('optimized') and e['optimized']['after_tris'] < e['optimized']['before_tris'] for e in fl['entities'] if e['kind'] == 'asset'))

    def test_natural_language_and_errors(self):
        eng = self.engine()
        res = eng.run('해 질 녘 중세 마을, 우물과 대장간, 나무 4그루, 최적화해서 GLB로 내보내고 저장해')
        self.assertEqual(res['input_kind'], 'natural')
        self.assertEqual([r['op'] for r in res['results']], ['build_scene', 'optimize', 'export', 'save'])
        self.assertTrue(res['ok'], [r.get('error') for r in res['results'] if not r['ok']])
        eng2 = self.engine()
        res2 = eng2.run(json.dumps([{'op': 'create', 'shape': 'box'}, {'op': 'export', 'format': 'stl'}]))
        self.assertEqual(res2['input_kind'], 'json')
        self.assertTrue(res2['ok'])
        eng3 = self.engine()
        res3 = eng3.run([{'op': 'fly'}])
        self.assertFalse(res3['ok'])
        self.assertIn('unknown command op', res3['results'][0]['error'])
        self.assertEqual(ce.OPS, ['search', 'create', 'place', 'modify', 'optimize', 'build_scene', 'save', 'export'])

    def test_primitives_and_rotation(self):
        q = ce.euler_deg_to_quat([0, 90, 0])
        self.assertAlmostEqual(q[1], 0.70710678, places=6)
        self.assertAlmostEqual(q[3], 0.70710678, places=6)
        self.assertEqual(ce.euler_deg_to_quat([0, 0, 0]), [0.0, 0.0, 0.0, 1.0])
        for shape in ce.PRIMITIVE_SHAPES:
            m = ce.primitive_mesh({'shape': shape, 'size': [1, 1, 1], 'radius': 0.5, 'height': 1, 'tube_radius': 0.1})
            self.assertTrue(m['positions'] and m['indices'], shape)
            self.assertEqual(len(m['normals']), len(m['positions']), shape)
            self.assertTrue(all(0 <= i < len(m['positions']) for i in m['indices']), shape)


if __name__ == '__main__':
    unittest.main(verbosity=2)
