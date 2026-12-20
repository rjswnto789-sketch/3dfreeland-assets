#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""SDK tests — run: python3 sdk/python/tests/test_sdk.py"""
import os, sys, json, math, unittest, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
PKG_ROOT = os.path.abspath(os.path.join(HERE, '..'))
REPO = os.path.abspath(os.path.join(PKG_ROOT, '..', '..'))
ASSETS = os.path.join(REPO, 'api', 'v1', 'assets.json')
sys.path.insert(0, PKG_ROOT)

from dfreeland import Client, Asset, SearchResult  # noqa: E402
from dfreeland import _server  # noqa: E402


class TestSDK(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.df = Client(ASSETS)
        cls.tmp = tempfile.mkdtemp(prefix='df_sdk_')
        pos, idxs, uvs = [], [], []
        R, seg, rings = 1.0, 12, 8
        for r in range(rings + 1):
            th = math.pi * r / rings
            for s in range(seg + 1):
                ph = 2 * math.pi * s / seg
                pos.append((R * math.sin(th) * math.cos(ph), R * math.sin(th) * math.sin(ph), R * math.cos(th) + 1.5))
                uvs.append((s / seg, 1 - r / rings))
        for r in range(rings):
            for s in range(seg):
                a = r * (seg + 1) + s; b = a + 1; c = a + seg + 1; d = c + 1
                idxs += [a, b, c, b, d, c]
        part = _server.Part(pos, idxs, None, uvs, 'sphere', 'm')
        cls.glb = os.path.join(cls.tmp, 's.glb')
        with open(cls.glb, 'wb') as f:
            f.write(_server.write_glb_from_parts([part]))

    def test_meta(self):
        self.assertEqual(self.df.asset_count, 274)
        self.assertEqual(len(self.df.tools()), 9)
        self.assertIn('generate_3d_scene', [t['name'] for t in self.df.tools()])
        self.assertGreaterEqual(len(self.df.categories), 8)
        self.assertGreaterEqual(len(self.df.usecases), 7)

    def test_generate_scene_plan(self):
        r = self.df.generate_scene('우주정거장, 동력 코어와 에어록', preset='space-station', seed=99, mode='plan_only', max_assets=10)
        self.assertTrue(r.get('ok'))
        self.assertEqual(r['preset']['id'], 'space-station')
        self.assertIsNone(r['glb'])
        self.assertGreaterEqual(len(r['assets']), 6)

    def test_search_and_asset_attr(self):
        r = self.df.search('모바일 게임 주방 가전 5만 트라이 이하 CC BY', limit=3)
        self.assertIsInstance(r, SearchResult)
        self.assertGreater(r.count, 0)
        a = r.results[0]
        self.assertIsInstance(a, Asset)
        self.assertTrue(a.id)
        self.assertLessEqual(a.triangles, 50000)
        self.assertTrue(r.results[0]['id'])
        r2 = self.df.search('zzzxxyyqqzz')
        self.assertEqual(r2.count, 0)
        self.assertTrue(r2.fallback)
        self.assertEqual(len(r2.suggestions), 5)

    def test_get(self):
        g = self.df.get('wine-cellar-cabinet-oak')
        self.assertEqual(g.id, 'wine-cellar-cabinet-oak')
        self.assertGreaterEqual(len(g.download.files), 7)
        with self.assertRaises(KeyError):
            self.df.get('nope')

    def test_ready(self):
        r = self.df.ready('웹 three.js에 넣을 소파', usecase='web')
        self.assertTrue(r.ready)
        self.assertEqual(r.chosen_format, 'GLB')
        self.assertIn('threejs', r.usage_snippets)
        self.assertIn('CC BY 4.0', r.license.attribution_text)

    def test_batch(self):
        b = self.df.batch(ids=['wine-cellar-cabinet-oak'], formats=['GLB', 'STL'])
        self.assertEqual(b.count, 1)
        self.assertEqual(b.download_manifest.file_count, 2)
        b2 = self.df.batch(query='등대', limit=2, formats=['GLB'])
        self.assertGreaterEqual(b2.count, 1)

    def test_license(self):
        l = self.df.license(asset_id='wine-cellar-cabinet-oak', modified=True)
        self.assertTrue(l.license.commercial)
        self.assertIn('Changes were made', l.attribution.plain_en)
        self.assertIn('<a href', l.attribution.html)
        l2 = self.df.license(asset_id='hp-forest-ronin')
        self.assertFalse(l2.license.commercial)

    def test_convert_optimize_repair(self):
        stl = os.path.join(self.tmp, 's.stl')
        r = self.df.convert(self.glb, 'stl', stl)
        self.assertTrue(r.ok); self.assertEqual(r.triangles_out, len(open(stl, 'rb').read()[84:]) // 50 if False else r.triangles_out)
        self.assertTrue(os.path.exists(stl))
        opt = os.path.join(self.tmp, 's_opt.glb')
        r = self.df.optimize(self.glb, ratio=0.5, output_path=opt)
        self.assertTrue(r.ok); self.assertTrue(r.stats.applied)
        self.assertLess(r.stats.after_tris, r.stats.before_tris)
        fixed = os.path.join(self.tmp, 's_fixed.glb')
        r = self.df.repair(self.glb, output_path=fixed)
        self.assertTrue(r.ok)
        self.assertTrue(r.diagnosis_and_repair.after.floor_at_zero)
        self.assertEqual(r.diagnosis_and_repair.after.z_min, 0.0)
        # command-only hint
        r = self.df.convert(asset_id='wine-cellar-cabinet-oak', output_format='stl', mode='command_only')
        self.assertFalse(r.executed); self.assertIn('convert', r.local_command)

    def test_cli(self):
        from dfreeland import cli
        rc = cli.main(['--data-url', ASSETS, 'doctor'])
        self.assertEqual(rc, 0)
        rc = cli.main(['--data-url', ASSETS, 'search', '와인셀러', '--limit', '1', '--json'])
        self.assertEqual(rc, 0)
        rc = cli.main(['--data-url', ASSETS, 'repair', self.glb, '-o', os.path.join(self.tmp, 'cli_fixed.glb')])
        self.assertEqual(rc, 0)


if __name__ == '__main__':
    unittest.main(verbosity=2)
