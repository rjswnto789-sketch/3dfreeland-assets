#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Dry-run test suite for tools/automation (stdlib unittest).

Run from the repository root:
    python3 -m unittest tools.automation.tests.test_dryrun -v
or:
    python3 tools/automation/tests/test_dryrun.py
"""
import copy
import json
import os
import shutil
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
if REPO not in sys.path:
    sys.path.insert(0, REPO)

from tools.automation import api_sync, cli, config, media, meta, schema, sitemap, thumbnails  # noqa: E402
from tools.automation.loader import AssetStore, load_json  # noqa: E402

EXAMPLES = os.path.join(REPO, "tools", "automation", "examples", "round14_hq11.json")
WORKSPACE = os.environ.get("DF_WORKSPACE", "/workspace")
SAMPLE_PREVIEWS = os.path.join(WORKSPACE, "downloads", "3dfreeland_hq11_10")
SAMPLE_TEX = os.path.join(WORKSPACE, "handoffs", "📦-고품질-3d-에셋-12차-10종-제작-배포", "tex")
SAMPLE_RENDERS = os.path.join(WORKSPACE, ".bpywork")
SAMPLE_BLEND = os.path.join(WORKSPACE, "downloads", "3dfreeland_queue", "build", "three-door-oak-wardrobe", "package", "furniture-10-three-door-oak-wardrobe.blend")


class ToolkitDryRunTests(unittest.TestCase):
    tmp = None

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="dfauto_test_")

    @classmethod
    def tearDownClass(cls):
        if cls.tmp and os.path.isdir(cls.tmp) and not os.environ.get("DF_KEEP_TEST"):
            shutil.rmtree(cls.tmp, ignore_errors=True)

    # ------------------------------------------------------------ pipeline
    def test_01_pipeline_hq11(self):
        out = os.path.join(self.tmp, "hq11")
        argv = ["pipeline", "--latest", "10", "--batch-config", EXAMPLES, "--out", out,
                "--as-of", "2026-12-20T10:30:00Z", "--dry-run"]
        if os.path.isdir(SAMPLE_PREVIEWS):
            argv += ["--previews-dir", SAMPLE_PREVIEWS]
        rc = cli.main(argv)
        self.assertEqual(rc, 0)
        rep = load_json(os.path.join(out, "pipeline_report.json"))
        self.assertTrue(rep["ok"])
        self.assertEqual(rep["batch"]["count"], 10)
        self.assertEqual(rep["stages"]["schema"]["errors"], 0)
        self.assertEqual(rep["stages"]["meta"]["item_list"], 10)
        self.assertEqual(rep["stages"]["meta"]["faq_items"], 8)
        self.assertTrue(rep["stages"]["meta"]["jsonld_ok"])
        self.assertEqual(rep["stages"]["blogger"]["checks"]["cards"], 10)
        self.assertEqual(rep["stages"]["blogger"]["jsonld"]["numberOfItems"], 10)
        self.assertEqual(rep["stages"]["blogger"]["jsonld"]["faq"], 8)
        self.assertEqual(rep["stages"]["promo"]["thumbnails"], 10)
        self.assertTrue(rep["stages"]["promo"]["summary"]["x"]["within_limit"])
        self.assertEqual(rep["stages"]["promo"]["summary"]["x"]["weighted"], 260)
        self.assertTrue(rep["stages"]["promo"]["summary"]["pins"]["titles_ok"])
        self.assertTrue(rep["stages"]["promo"]["summary"]["pins"]["descs_ok"])
        self.assertEqual(rep["stages"]["sitemap"]["urls"], 240)
        self.assertTrue(rep["stages"]["api"]["roundtrip_identical"])
        self.assertEqual(rep["stages"]["api"]["stats"]["unchanged"], 120)
        self.assertEqual(rep["stages"]["api"]["stats"]["added"], 0)
        self.assertEqual(rep["stages"]["api"]["total"], 274)
        self.assertTrue(all(c["ok"] for c in rep["checks"]))

        # artifact sanity
        jl = load_json(os.path.join(out, "jsonld", "batch.jsonld.json"))
        self.assertEqual([g["@type"] for g in jl["@graph"]], ["ItemList", "FAQPage"])
        self.assertEqual(jl["@graph"][0]["numberOfItems"], 10)
        self.assertEqual(jl["@graph"][0]["itemListElement"][0]["item"]["@type"], "3DModel")
        self.assertEqual(len(jl["@graph"][1]["mainEntity"]), 8)
        sch = load_json(os.path.join(out, "schema", "industrial-injection-molding-machine.json"))
        for key in ("license", "specs", "coordinate_system", "attachment_points", "collision", "modular", "formats", "source", "download"):
            self.assertIn(key, sch)
        self.assertEqual(sch["coordinate_system"]["origin"], "floor_center")
        self.assertEqual(sch["attachment_points"][0]["name"], "origin_floor_center")
        et = ET.parse(os.path.join(out, "sitemap.xml"))
        self.assertEqual(len(et.getroot()), 240)
        plan = load_json(os.path.join(out, "promo", "pins_plan.json"))
        self.assertEqual(len(plan), 10)
        self.assertTrue(all(p["title_len"] <= 100 and p["desc_len"] <= 500 for p in plan))
        self.assertTrue(os.path.isfile(os.path.join(out, "promo", "x_collage.jpg")))
        self.assertTrue(os.path.isfile(os.path.join(out, "post", "post-11th-10-models.html")))
        self.assertTrue(os.path.isfile(os.path.join(out, "post", "post-11th-10-models.publish_payload.json")))

    def test_02_pipeline_auto_single_asset(self):
        out = os.path.join(self.tmp, "auto_single")
        rc = cli.main(["pipeline", "--ids", "wood-fired-pizza-oven-station", "--out", out, "--as-of", "2026-12-20T10:30:00Z", "--dry-run"])
        self.assertEqual(rc, 0)
        rep = load_json(os.path.join(out, "pipeline_report.json"))
        self.assertTrue(rep["ok"])
        self.assertEqual(rep["stages"]["meta"]["item_list"], 1)
        self.assertEqual(rep["stages"]["meta"]["faq_items"], 8)
        m = load_json(os.path.join(out, "meta", "wood-fired-pizza-oven-station.json"))
        self.assertTrue(m["title_ko"] and m["description_ko"] and m["title_en"] and m["description_en"])
        self.assertLessEqual(len(m["description_ko"]), 160)
        self.assertLessEqual(len(m["description_en"]), 160)
        self.assertIn("/model/wood-fired-pizza-oven-station", m["canonical"])

    # ----------------------------------------------------------- validation
    def test_03_schema_validation_and_custom_attachment(self):
        store = AssetStore()
        rec = store.record("wood-fired-pizza-oven-station")
        doc = schema.build_asset_schema(rec, attachments=[{"name": "service_door", "role": "door", "position_m": [0.0, -1.6, 0.5], "normal": [0, -1, 0], "compatible": ["interaction"]}])
        errs, warns = schema.validate_asset_schema(doc)
        self.assertEqual(errs, [])
        self.assertTrue(any(p["name"] == "service_door" for p in doc["attachment_points"]))
        bad = copy.deepcopy(doc)
        bad["license"]["url"] = "not-a-url"
        del bad["attachment_points"]
        bad["specs"]["dimensions_m"]["x"] = -1
        errs2, _ = schema.validate_asset_schema(bad)
        self.assertTrue(any("license.url" in e for e in errs2))
        self.assertTrue(any("attachment_points" in e for e in errs2))
        self.assertTrue(any("dimensions_m.x" in e for e in errs2))
        # CLI validate on generated directory
        out = os.path.join(self.tmp, "hq11", "schema")
        if os.path.isdir(out):
            self.assertEqual(cli.main(["validate", out]), 0)

    def test_04_sitemap_merge_existing(self):
        store = AssetStore()
        existing = os.path.join(self.tmp, "sitemap_existing.xml")
        first = sitemap.generate_sitemap(store, ["modern-fabric-3seat-sofa"], out_path=existing, lastmod="2026-12-01")
        self.assertIn("modern-fabric-3seat-sofa", first["xml"])
        second = sitemap.generate_sitemap(store, ["three-door-oak-wardrobe"], out_path=existing, existing_path=existing,
                                          post_url="https://hanpan-rest-arcade.blogspot.com/2026/12/test.html", lastmod="2026-12-20")
        self.assertEqual(second["stats"]["added"], 3)  # ko+en wardrobe + post
        self.assertEqual(second["stats"]["unchanged"] + second["stats"]["updated"], 2)  # sofa ko+en
        self.assertEqual(second["xml_url_count"], 5)
        root = ET.fromstring(second["xml"].encode("utf-8"))
        self.assertEqual(len(root), 5)

    def test_05_api_sync_adds_new_asset(self):
        api = load_json(config.API_DEFAULT)
        cat = load_json(config.CATALOG_DEFAULT)
        new_cat = copy.deepcopy(cat)
        new_asset = copy.deepcopy(new_cat["assets"][-1])
        new_asset["id"] = "test-demo-hq13-preview"
        new_asset["name"] = {"ko": "테스트 신규 에셋", "en": "Test New Asset"}
        new_asset["release"] = dict(new_asset["release"])
        new_asset["release"]["tag"] = "props-99-test-demo-hq13-preview"
        new_asset["release"]["url"] = "https://github.com/rjswnto789-sketch/3dfreeland-assets/releases/tag/props-99-test-demo-hq13-preview"
        new_asset["source_page"] = "https://hanpan-free-assets.qlxmwhhihpalvhih.chatgpt.site/model/test-demo-hq13-preview"
        for f in new_asset["files"]:
            f["url"] = f["url"].replace(new_cat["assets"][-1]["release"]["tag"], "props-99-test-demo-hq13-preview")
        new_cat["assets"].append(new_asset)
        merged, stats = api_sync.merge_catalog_into_api(api, new_cat, now="2026-12-20T10:30:00Z")
        self.assertEqual(stats["added"], 1)
        self.assertEqual(stats["updated"], 0)
        self.assertEqual(stats["unchanged"], 120)
        self.assertEqual(stats["total"], 275)
        entry = next(a for a in merged["assets"] if a["id"] == "test-demo-hq13-preview")
        for key in ("id", "titles", "descriptions", "category", "license", "specs", "formats", "download", "preview", "source", "quality", "usecase_scores", "usecases"):
            self.assertIn(key, entry)
        self.assertTrue(0 <= entry["quality"]["score"] <= 100)
        self.assertEqual(entry["specs"]["triangles"], new_asset["specs"]["triangles"])
        self.assertIn("GLB", [f["format"] for f in entry["download"]["github_files"]])
        self.assertEqual(merged["counts"]["total"], 275)

    def test_06_meta_helpers(self):
        self.assertEqual(meta.ascii_punct("가·나 — 다 × 라"), "가 - 나 - 다 x 라")
        self.assertLessEqual(len(meta.clamp_text("가나다 " * 60, 50)), 50)
        body = meta.clean_body("제목(English) — Free 3D Model · Free 3D Asset. 본문입니다. 크기 1.000 x 2.000 x 3.000 m · 삼각형 10개")
        self.assertEqual(body, "본문입니다.")

    # --------------------------------------------------------------- media
    @unittest.skipUnless(os.path.isfile(os.path.join(SAMPLE_TEX, "brass_alb.jpg")), "sample textures not available")
    def test_07_tex2k_helper(self):
        out = os.path.join(self.tmp, "tex2k")
        r = media.tex2k_build("brass", SAMPLE_TEX, out, target=2048)
        for suffix in ("alb", "nrm", "rgh", "met", "ao"):
            self.assertTrue(os.path.isfile(os.path.join(out, "brass_%s.jpg" % suffix)))
        from PIL import Image
        with Image.open(os.path.join(out, "brass_alb.jpg")) as im:
            self.assertEqual(im.size, (2048, 2048))

    @unittest.skipUnless(os.path.isfile(os.path.join(SAMPLE_RENDERS, "an1_q_Cam_Hero.png")), "sample renders not available")
    def test_08_webp_helper(self):
        out = os.path.join(self.tmp, "webp")
        res = media.webp_previews(SAMPLE_RENDERS, out, "an1", "테스트 모델", "디테일", slug="demo")
        self.assertTrue(all(r["ok"] for r in res))
        self.assertEqual(len(res), 4)
        self.assertTrue(os.path.isfile(os.path.join(out, "demo", "테스트 모델 미리보기.webp")))

    @unittest.skipUnless(os.path.isfile(SAMPLE_BLEND), "sample blend not available")
    def test_09_webglb_helper(self):
        out = os.path.join(self.tmp, "webglb", "demo.web.glb")
        res = media.export_web_glb(SAMPLE_BLEND, out, tex_px=640, quality=62, draco=True)
        self.assertTrue(res["ok"], res.get("log", "")[-500:])
        self.assertGreater(res["bytes"], 1000)

    # ---------------------------------------------------------- attachments
    def test_10_schema_cli_attachments(self):
        att = os.path.join(self.tmp, "att.json")
        with open(att, "w", encoding="utf-8") as f:
            json.dump({"wood-fired-pizza-oven-station": [{"name": "chimney_flue", "role": "vent", "position_m": [0.5, 0.4, 2.73], "normal": [0, 0, 1], "snap": False}]}, f)
        out = os.path.join(self.tmp, "schema_att")
        rc = cli.main(["schema", "--ids", "wood-fired-pizza-oven-station", "--attachments", att, "--out", out])
        self.assertEqual(rc, 0)
        doc = load_json(os.path.join(out, "wood-fired-pizza-oven-station.json"))
        self.assertTrue(any(p["name"] == "chimney_flue" for p in doc["attachment_points"]))
        self.assertEqual(doc["modular"]["custom_point_names"], ["chimney_flue"])

    # ------------------------------------------------------------- assetlib
    def test_11_build_asset_p3lib_import(self):
        script = os.path.join(self.tmp, "smoke_p3lib.py")
        with open(script, "w", encoding="utf-8") as f:
            f.write("import p3lib as H\nprint('STATS p3lib_ok', hasattr(H, 'run'), hasattr(H, 'box'), hasattr(H, 'scene_bbox'))\n")
        res = media.run_bpy_script(script)
        self.assertTrue(res["ok"], res.get("log", "")[-500:])
        self.assertIn("STATS p3lib_ok True True True", res["log"])


if __name__ == "__main__":
    unittest.main(verbosity=2)