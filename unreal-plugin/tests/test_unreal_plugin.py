#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Unit tests for the 3DFreeland Unreal Engine 5.x editor plugin.

    python3 unreal-plugin/tests/test_unreal_plugin.py -v
    python3 -m unittest discover -s unreal-plugin/tests -v

No Unreal Editor is required: `unreal` is replaced by tests/unreal_stub.py and all
downloads go to an in-process 127.0.0.1 HTTP server. The live catalog from the repo
(api/v1/assets.json, live catalog) is used for search / summary / candidate tests;
counts are derived from the catalog so new asset batches do not break the suite.
"""

import hashlib
import importlib
import io
import json
import os
import runpy
import shutil
import sys
import tempfile
import threading
import time
import unittest
import zipfile
from contextlib import redirect_stdout
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

HERE = os.path.dirname(os.path.abspath(__file__))
UNREAL_DIR = os.path.dirname(HERE)
PLUGIN_DIR = os.path.join(UNREAL_DIR, "DFreelandAssets")
PY_DIR = os.path.join(PLUGIN_DIR, "Content", "Python")
REPO = os.path.dirname(UNREAL_DIR)

for path in (HERE, PY_DIR):
    if path not in sys.path:
        sys.path.insert(0, path)

import unreal_stub  # noqa: E402
import qt_stub  # noqa: E402
import dfreeland_api as api  # noqa: E402
import dfreeland_importer as importer  # noqa: E402
import dfreeland_browser as browser  # noqa: E402

CATALOG_PATH = os.path.join(REPO, "api", "v1", "assets.json")
THUMBS_DIR = os.path.join(REPO, "catalog", "thumbs-jpg")


def load_catalog():
    with open(CATALOG_PATH, "r", encoding="utf-8") as handle:
        return json.load(handle)


class LocalHTTPServer(object):
    def __init__(self):
        self.routes = {}
        self.hits = {}
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):  # noqa: N802
                try:
                    path = urlsplit(self.path).path
                    outer.hits[path] = outer.hits.get(path, 0) + 1
                    entry = outer.routes.get(path)
                    if entry is None:
                        self.send_response(404)
                        self.send_header("Content-Length", "0")
                        self.end_headers()
                        return
                    status, body, ctype = entry
                    if callable(body):
                        status, body, ctype = body()
                    if isinstance(body, str):
                        body = body.encode("utf-8")
                    self.send_response(status)
                    self.send_header("Content-Type", ctype)
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                except (BrokenPipeError, ConnectionResetError):
                    pass

            def log_message(self, *args):
                return

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def url(self, path):
        return "http://127.0.0.1:%d%s" % (self.port, path)

    def add(self, path, body, status=200, ctype="application/octet-stream"):
        self.routes[path] = (status, body, ctype)

    def hits_for(self, path):
        return self.hits.get(path, 0)

    def stop(self):
        try:
            self.httpd.shutdown()
            self.httpd.server_close()
        except Exception:
            pass


def make_textures_zip(extra_evil=False):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("albedo.png", b"PNG-albedo" + os.urandom(64))
        archive.writestr("normal.png", b"PNG-normal" + os.urandom(64))
        if extra_evil:
            archive.writestr("../evil.txt", b"evil")
    return buffer.getvalue()


def make_fake_asset(server, asset_id="test-sofa", with_release=True, web_only=False,
                    with_fbx=True, with_obj=True, glb_bytes=None, tex_zip=None):
    glb = glb_bytes if glb_bytes is not None else (b"glTF\x02\x00\x00\x00" + os.urandom(2048))
    fbx = b"; FBX 7.4.0\n" + os.urandom(1024)
    obj = b"# OBJ\nv 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n"
    mtl = b"newmtl mat0\nKd 0.8 0.8 0.8\n"
    tex_zip = tex_zip if tex_zip is not None else make_textures_zip()
    if web_only:
        with_release = False
    files = []

    def add(fmt, filename, data):
        route = "/rel/%s/%s" % (asset_id, filename)
        server.add(route, data)
        files.append({
            "format": fmt, "filename": filename, "bytes": len(data),
            "sha256": hashlib.sha256(data).hexdigest(), "url": server.url(route),
            "description": fmt + " fixture",
        })

    if with_release:
        add("GLB", asset_id + ".glb", glb)
        if with_fbx:
            add("FBX", asset_id + ".fbx", fbx)
        if with_obj:
            add("OBJ", asset_id + ".obj", obj)
            add("MTL", asset_id + ".mtl", mtl)
        add("TEXTURE_2K", asset_id + "_textures_2k.zip", tex_zip)

    web_glb_url = ""
    if web_only or not with_release:
        route = "/web/%s.glb" % asset_id
        server.add(route, glb)
        web_glb_url = server.url(route)

    return {
        "id": asset_id,
        "titles": {"ko": "테스트 소파", "en": "Test Sofa"},
        "descriptions": {"ko": "테스트용 소파 설명입니다.", "en": "Test sofa description."},
        "category": {"id": "furniture", "ko": "가구", "en": "Furniture"},
        "tags": ["소파", "Sofa", "Test"],
        "license": {"id": "CC BY 4.0", "url": api.LICENSE_URL, "attribution": "3DFreeland",
                    "commercial": True, "redistribution": True},
        "author": "최건주 (3DFreeland)",
        "specs": {
            "dimensions_m": {"x": 2.0, "y": 0.9, "z": 0.8},
            "triangles": 1234, "meshes": 2, "materials": 1,
            "web_glb_bytes": len(glb), "texture_resolution": "2K", "texture_sets_count": 3,
            "rigged": False,
        },
        "formats": {"list": ["GLB", "FBX", "OBJ", "MTL", "TEXTURE_2K"]},
        "download": {
            "page_url": "https://example.invalid/model/%s" % asset_id,
            "web_glb_url": web_glb_url,
            "github_release_url": "https://example.invalid/releases/%s" % asset_id,
            "github_files": files,
        },
        "preview": {"image_url": "https://example.invalid/preview/%s.webp" % asset_id},
        "updated_at": "2026-12-20T01:02:03Z",
        "quality": {"score": 88},
    }


# ===========================================================================
class TestCatalogCache(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = load_catalog()

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="df_test_catalog_")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_repo_catalog_loads(self):
        self.assertGreaterEqual(len(self.catalog["assets"]), 274)
        self.assertEqual(len(api.list_categories(self.catalog)), 8)
        self.assertEqual(self.catalog["license"], "CC BY 4.0")

    def test_validate_catalog_rejects_bad_shapes(self):
        with self.assertRaises(api.CatalogError):
            api.validate_catalog([])
        with self.assertRaises(api.CatalogError):
            api.validate_catalog({"assets": []})
        with self.assertRaises(api.CatalogError):
            api.validate_catalog({"assets": [{"title": "no id"}]})
        self.assertEqual(api.validate_catalog({"assets": [{"id": "x"}]}), {"assets": [{"id": "x"}]})

    def test_save_and_load_cache_roundtrip(self):
        total = len(self.catalog["assets"])
        meta = api.save_catalog(self.tmp, self.catalog)
        self.assertEqual(meta["count"], total)
        cached, cached_meta = api.load_cached_catalog(self.tmp)
        self.assertEqual(len(cached["assets"]), total)
        self.assertEqual(cached_meta["fetched_at"], meta["fetched_at"])
        self.assertTrue(os.path.isfile(api.catalog_cache_path(self.tmp)))

    def test_load_cache_corrupt_returns_none(self):
        os.makedirs(self.tmp, exist_ok=True)
        with open(api.catalog_cache_path(self.tmp), "w") as handle:
            handle.write("{broken json")
        cached, _meta = api.load_cached_catalog(self.tmp)
        self.assertIsNone(cached)

    def test_fetch_catalog_network_then_cache(self):
        server = LocalHTTPServer()
        try:
            server.add("/api/v1/assets.json", json.dumps(self.catalog), ctype="application/json")
            url = server.url("/api/v1/assets.json")
            result = api.fetch_catalog(self.tmp, api_url=url)
            self.assertEqual(result["source"], "network")
            self.assertEqual(result["count"], len(self.catalog["assets"]))
            self.assertTrue(os.path.isfile(api.catalog_cache_path(self.tmp)))
            # max_age: fresh cache is reused without hitting the network
            hits_before = server.hits_for("/api/v1/assets.json")
            fresh = api.fetch_catalog(self.tmp, api_url=url, max_age_seconds=3600)
            self.assertEqual(fresh["source"], "cache-fresh")
            self.assertEqual(server.hits_for("/api/v1/assets.json"), hits_before)
            # offline_only uses the cache
            offline = api.fetch_catalog(self.tmp, api_url=url, offline_only=True)
            self.assertEqual(offline["source"], "cache")
        finally:
            server.stop()

    def test_fetch_catalog_network_failure_falls_back_to_cache(self):
        api.save_catalog(self.tmp, self.catalog)
        result = api.fetch_catalog(self.tmp, api_url="http://127.0.0.1:9/nope.json", timeout=1.0)
        self.assertEqual(result["source"], "cache")
        self.assertIn("URLError", result["error"])
        self.assertEqual(result["count"], len(self.catalog["assets"]))

    def test_fetch_catalog_failure_without_cache_raises(self):
        with self.assertRaises(api.CatalogError):
            api.fetch_catalog(self.tmp, api_url="http://127.0.0.1:9/nope.json", timeout=1.0)

    def test_offline_only_without_cache_raises(self):
        with self.assertRaises(api.CatalogError):
            api.fetch_catalog(self.tmp, offline_only=True)


class TestSearch(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = load_catalog()

    def test_korean_keyword(self):
        results = api.search_assets(self.catalog, "소파")
        self.assertGreater(len(results), 3)
        top = api.asset_summary(results[0])
        hay = (top["title_ko"] + " " + top["title_en"] + " " + " ".join(top["tags"])).lower()
        self.assertIn("소파", hay)

    def test_english_keyword(self):
        results = api.search_assets(self.catalog, "CNC")
        self.assertGreater(len(results), 0)
        ids = [a["id"] for a in results]
        self.assertTrue(any("cnc" in asset_id for asset_id in ids))

    def test_multiword_is_and(self):
        single = api.search_assets(self.catalog, "커피")
        multi = api.search_assets(self.catalog, "커피 머신")
        self.assertGreater(len(single), 0)
        self.assertLessEqual(len(multi), len(single))
        for asset in multi:
            text = json.dumps(asset, ensure_ascii=False).lower()
            self.assertIn("커피", text)
            self.assertIn("머신", text)

    def test_category_filter_by_id_and_korean(self):
        by_id = api.search_assets(self.catalog, "", "furniture")
        by_ko = api.search_assets(self.catalog, "", "가구")
        self.assertGreater(len(by_id), 20)
        self.assertEqual([a["id"] for a in by_id], [a["id"] for a in by_ko])
        for asset in by_id:
            self.assertEqual(asset["category"]["id"], "furniture")

    def test_sort_triangles(self):
        asc = api.search_assets(self.catalog, "", "", "triangles_asc")
        desc = api.search_assets(self.catalog, "", "", "triangles_desc")
        tris_asc = [a["specs"]["triangles"] for a in asc]
        tris_desc = [a["specs"]["triangles"] for a in desc]
        self.assertEqual(tris_asc, sorted(tris_asc))
        self.assertEqual(tris_desc, sorted(tris_desc, reverse=True))
        self.assertEqual(len(asc), len(self.catalog["assets"]))

    def test_sort_quality_and_name_and_newest(self):
        quality = api.search_assets(self.catalog, "", "", "quality")
        scores = [a["quality"]["score"] for a in quality]
        self.assertEqual(scores, sorted(scores, reverse=True))
        named = api.search_assets(self.catalog, "", "", "name", 10)
        self.assertEqual(len(named), 10)
        newest = api.search_assets(self.catalog, "", "", "newest", 5)
        updated = [a["updated_at"] for a in newest]
        self.assertEqual(updated, sorted(updated, reverse=True))

    def test_relevance_ranks_exact_title_first(self):
        results = api.search_assets(self.catalog, "wine-cellar-cabinet-oak")
        self.assertEqual(results[0]["id"], "wine-cellar-cabinet-oak")

    def test_limit(self):
        self.assertEqual(len(api.search_assets(self.catalog, "", "", "relevance", 7)), 7)
        self.assertEqual(len(api.search_assets(self.catalog, "zzzznomatch")), 0)

    def test_find_asset_and_index(self):
        self.assertIsNotNone(api.find_asset(self.catalog, "wine-cellar-cabinet-oak"))
        self.assertIsNone(api.find_asset(self.catalog, "does-not-exist"))
        path, _asset = next(iter([(p, a) for p, a in api.asset_index(self.catalog).items()]))
        self.assertIsNotNone(api.find_asset(self.catalog, path))


class TestSummaryAndThumbs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = load_catalog()

    def test_summary_fields(self):
        asset = api.find_asset(self.catalog, "wine-cellar-cabinet-oak")
        summary = api.asset_summary(asset)
        self.assertEqual(summary["id"], "wine-cellar-cabinet-oak")
        self.assertIn("와인", summary["title_ko"])
        self.assertEqual(summary["category_id"], "furniture")
        self.assertEqual(summary["triangles"], 116974)
        self.assertEqual(summary["dims_text"], "2.50 × 0.81 × 2.73 m")
        self.assertEqual(summary["license_id"], "CC BY 4.0")
        self.assertEqual(summary["license_url"], api.LICENSE_URL)
        self.assertIn("wine-cellar-cabinet-oak", summary["page_url"])
        self.assertIn("catalog/thumbs-jpg/wine-cellar-cabinet-oak.jpg", summary["thumb_jpg_url"])
        self.assertTrue(summary["has_release_glb"])

    def test_attribution_text(self):
        summary = api.asset_summary(api.find_asset(self.catalog, "wine-cellar-cabinet-oak"))
        line = api.attribution_text(summary)
        self.assertIn('"', line)
        self.assertIn("최건주 (3DFreeland)", line)
        self.assertIn("CC BY 4.0", line)
        self.assertIn(api.LICENSE_URL, line)
        self.assertIn(summary["page_url"], line)
        # accepts a raw asset too
        self.assertEqual(line, api.attribution_text(api.find_asset(self.catalog, "wine-cellar-cabinet-oak")))

    def test_every_asset_has_summary_and_thumbnail(self):
        manifest = json.load(open(os.path.join(THUMBS_DIR, "_manifest.json"), encoding="utf-8"))
        manifest_ids = set(manifest["ids"])
        missing = []
        for asset in self.catalog["assets"]:
            summary = api.asset_summary(asset)
            self.assertTrue(summary["id"])
            self.assertTrue(summary["title"])
            self.assertTrue(summary["license_id"])
            if not os.path.isfile(os.path.join(THUMBS_DIR, asset["id"] + ".jpg")):
                missing.append(asset["id"])
            self.assertIn(asset["id"], manifest_ids)
        self.assertEqual(missing, [])

    def test_fetch_thumbnail_from_local_server_and_cache(self):
        tmp = tempfile.mkdtemp(prefix="df_test_thumb_")
        server = LocalHTTPServer()
        try:
            asset_id = "wine-cellar-cabinet-oak"
            jpg = b"\xff\xd8\xff\xe0JPEGDATA"
            server.add("/catalog/thumbs-jpg/%s.jpg" % asset_id, jpg, ctype="image/jpeg")
            url = server.url("/catalog/thumbs-jpg/%s.jpg" % asset_id)
            first = api.fetch_thumbnail(tmp, asset_id, url=url)
            self.assertTrue(os.path.isfile(first))
            with open(first, "rb") as handle:
                self.assertEqual(handle.read(), jpg)
            hits = server.hits_for("/catalog/thumbs-jpg/%s.jpg" % asset_id)
            second = api.fetch_thumbnail(tmp, asset_id, url=url)
            self.assertEqual(first, second)
            self.assertEqual(server.hits_for("/catalog/thumbs-jpg/%s.jpg" % asset_id), hits)
        finally:
            server.stop()
            shutil.rmtree(tmp, ignore_errors=True)


class TestDownloads(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = load_catalog()

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="df_test_dl_")
        self.server = LocalHTTPServer()

    def tearDown(self):
        self.server.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_pick_glb_candidates_on_live_catalog(self):
        release = 0
        web = 0
        unavailable = []
        for asset in self.catalog["assets"]:
            candidate = api.pick_glb(asset)
            if candidate is None:
                unavailable.append(asset["id"])
                continue
            if candidate["source"] == "github_release":
                release += 1
                self.assertTrue(candidate["sha256"], asset["id"])
                self.assertEqual(len(candidate["sha256"]), 64)
                self.assertGreater(candidate["bytes"], 0)
            else:
                web += 1
                self.assertEqual(candidate["source"], "web_glb")
                self.assertTrue(candidate["url"].startswith("http"))
        total = len(self.catalog["assets"])
        self.assertGreaterEqual(release, 120)
        self.assertGreaterEqual(web, 100)
        self.assertEqual(release + web + len(unavailable), total)
        # assets without any GLB path are community (cm-*) entries that fall back to FBX/OBJ
        self.assertTrue(all(asset_id.startswith("cm-") for asset_id in unavailable), unavailable)

    def test_pick_fbx_and_obj_with_textures(self):
        asset = None
        for entry in self.catalog["assets"]:
            if api.pick_release_file(entry, "GLB") and api.pick_release_file(entry, "OBJ"):
                asset = entry
                break
        self.assertIsNotNone(asset)
        fbx = api.pick_fbx(asset)
        self.assertEqual(fbx["format"], "FBX")
        self.assertTrue(fbx["sha256"])
        obj = api.pick_obj(asset)
        self.assertEqual(obj["format"], "OBJ")
        self.assertIsNotNone(obj["mtl"])
        self.assertIsNotNone(obj["textures"])

    def test_download_file_verifies_size_and_sha(self):
        payload = os.urandom(5000)
        self.server.add("/file.bin", payload)
        progress = []
        result = api.download_file(self.server.url("/file.bin"), os.path.join(self.tmp, "a.bin"),
                                   expected_bytes=len(payload),
                                   expected_sha256=hashlib.sha256(payload).hexdigest(),
                                   progress=lambda r, t: progress.append((r, t)))
        self.assertEqual(result["bytes"], 5000)
        self.assertEqual(result["sha256"], hashlib.sha256(payload).hexdigest())
        self.assertTrue(os.path.isfile(result["path"]))
        self.assertFalse(os.path.exists(result["path"] + ".part"))
        self.assertEqual(progress[-1][0], 5000)

    def test_download_file_rejects_sha_mismatch(self):
        payload = os.urandom(2048)
        self.server.add("/bad.bin", payload)
        dest = os.path.join(self.tmp, "bad.bin")
        with self.assertRaises(api.ChecksumError):
            api.download_file(self.server.url("/bad.bin"), dest, expected_sha256="0" * 64)
        self.assertFalse(os.path.exists(dest))
        self.assertFalse(os.path.exists(dest + ".part"))

    def test_download_file_rejects_size_mismatch(self):
        payload = os.urandom(1000)
        self.server.add("/short.bin", payload)
        dest = os.path.join(self.tmp, "short.bin")
        with self.assertRaises(api.ChecksumError):
            api.download_file(self.server.url("/short.bin"), dest, expected_bytes=2000,
                              expected_sha256=hashlib.sha256(payload).hexdigest())
        self.assertFalse(os.path.exists(dest))

    def test_download_file_http_404_is_not_retried(self):
        dest = os.path.join(self.tmp, "missing.bin")
        with self.assertRaises(api.DownloadError):
            api.download_file(self.server.url("/nope"), dest, retries=2)
        self.assertEqual(self.server.hits_for("/nope"), 1)
        self.assertFalse(os.path.exists(dest))

    def test_download_file_retries_transient_failure(self):
        payload = b"retry-me" * 100
        state = {"count": 0}

        def flaky():
            state["count"] += 1
            if state["count"] == 1:
                return (503, b"unavailable", "text/plain")
            return (200, payload, "application/octet-stream")

        self.server.add("/flaky.bin", flaky)
        result = api.download_file(self.server.url("/flaky.bin"), os.path.join(self.tmp, "flaky.bin"),
                                   expected_sha256=hashlib.sha256(payload).hexdigest(), retries=2)
        self.assertEqual(result["bytes"], len(payload))
        self.assertEqual(state["count"], 2)

    def test_download_glb_release_flow_and_cache(self):
        asset = make_fake_asset(self.server, "wine-test")
        first = api.download_glb(self.tmp, asset)
        self.assertFalse(first["cached"])
        self.assertEqual(first["source"], "github_release")
        self.assertTrue(os.path.isfile(first["path"]))
        self.assertEqual(first["sha256"], hashlib.sha256(open(first["path"], "rb").read()).hexdigest())
        hits = self.server.hits_for("/rel/wine-test/wine-test.glb")
        second = api.download_glb(self.tmp, asset)
        self.assertTrue(second["cached"])
        self.assertEqual(hits, self.server.hits_for("/rel/wine-test/wine-test.glb"))
        # tampered cache is re-downloaded
        with open(first["path"], "ab") as handle:
            handle.write(b"tamper")
        third = api.download_glb(self.tmp, asset)
        self.assertFalse(third["cached"])
        self.assertEqual(third["bytes"], first["bytes"])

    def test_download_glb_web_flow_records_verify_hash(self):
        asset = make_fake_asset(self.server, "web-sofa", web_only=True)
        first = api.download_glb(self.tmp, asset)
        self.assertEqual(first["source"], "web_glb")
        record = api.load_verify_record(self.tmp, "web-sofa")
        self.assertIsNotNone(record)
        self.assertEqual(record["sha256"], first["sha256"])
        self.assertEqual(record["bytes"], first["bytes"])
        self.assertTrue(api.download_glb(self.tmp, asset)["cached"])
        # upstream content changes (refreshed catalog reports new size) -> re-download + warning
        new_payload = b"glTF" + os.urandom(4096)
        self.server.add("/web/web-sofa.glb", new_payload)
        asset["specs"]["web_glb_bytes"] = len(new_payload)
        changed = api.download_glb(self.tmp, asset)
        self.assertFalse(changed["cached"])
        self.assertEqual(changed["sha256"], hashlib.sha256(new_payload).hexdigest())
        self.assertTrue(changed["warning"])
        self.assertEqual(api.load_verify_record(self.tmp, "web-sofa")["sha256"], changed["sha256"])

    def test_download_release_file_and_texture_extract(self):
        tex_zip = make_textures_zip(extra_evil=True)
        asset = make_fake_asset(self.server, "obj-prop", tex_zip=tex_zip)
        fbx = api.download_release_file(self.tmp, asset, "FBX")
        self.assertTrue(os.path.isfile(fbx["path"]))
        extracted = api.download_texture_zip_extract(self.tmp, asset)
        names = sorted(os.path.basename(path) for path in extracted)
        self.assertEqual(names, ["albedo.png", "normal.png"])
        folder = os.path.dirname(fbx["path"])
        joined = "\n".join(extracted)
        self.assertNotIn("evil", joined)
        self.assertFalse(os.path.exists(os.path.join(os.path.dirname(folder), "evil.txt")))
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "evil.txt")))

    def test_extract_zip_safely_blocks_traversal(self):
        zip_path = os.path.join(self.tmp, "evil.zip")
        with zipfile.ZipFile(zip_path, "w") as archive:
            archive.writestr("../escape.txt", b"no")
            archive.writestr("/abs.txt", b"no")
            archive.writestr("ok/good.txt", b"yes")
            archive.writestr("C:/win.txt", b"no")
        dest = os.path.join(self.tmp, "out")
        extracted = api.extract_zip_safely(zip_path, dest)
        self.assertEqual(extracted, [os.path.join(os.path.normpath(dest), "ok", "good.txt")])
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "escape.txt")))
        self.assertTrue(os.path.isfile(extracted[0]))

    def test_safe_component_and_format_bytes(self):
        self.assertEqual(api.safe_component("wine cellar/../x"), "wine_cellar_.._x")
        self.assertEqual(api.safe_component(""), "asset")
        self.assertEqual(api.format_bytes(2048), "2.0 KB")
        self.assertEqual(api.format_bytes(3 * 1024 * 1024), "3.0 MB")


class TestImporterPure(unittest.TestCase):
    def test_safe_name(self):
        self.assertEqual(importer.safe_name("wine-cellar-cabinet-oak"), "wine_cellar_cabinet_oak")
        self.assertEqual(importer.safe_name("1st asset"), "df_1st_asset")
        self.assertEqual(importer.safe_name("소파"), "asset")
        self.assertEqual(importer.safe_name(""), "asset")
        self.assertEqual(importer.safe_name("a__b--c"), "a_b_c")
        self.assertEqual(len(importer.safe_name("x" * 200)), 96)

    def test_compute_ground_translation_single(self):
        bounds = [((-160.0, -75.0, 37.0), (40.0, 125.0, 237.0))]
        shift = importer.compute_ground_translation(bounds, (600.0, 0.0, 0.0))
        self.assertAlmostEqual(shift["dx"], 600.0 - (-60.0))
        self.assertAlmostEqual(shift["dy"], 0.0 - 25.0)
        self.assertAlmostEqual(shift["dz"], -37.0)
        self.assertAlmostEqual(shift["min"][0] + shift["dx"], 500.0)
        self.assertAlmostEqual(shift["min"][2] + shift["dz"], 0.0)

    def test_compute_ground_translation_multi(self):
        bounds = [((-100.0, -60.0, 25.0), (100.0, 40.0, 85.0)),
                  ((-100.0, -60.0, 85.0), (100.0, 40.0, 165.0))]
        shift = importer.compute_ground_translation(bounds, (0.0, 0.0, 0.0))
        self.assertAlmostEqual(shift["dx"], 0.0)
        self.assertAlmostEqual(shift["dy"], 10.0)
        self.assertAlmostEqual(shift["dz"], -25.0)
        self.assertAlmostEqual(shift["min"][2] + shift["dz"], 0.0)
        self.assertAlmostEqual((shift["min"][0] + shift["max"][0]) / 2 + shift["dx"], 0.0)

    def test_compute_ground_translation_without_floor_alignment(self):
        bounds = [((-100.0, -60.0, 25.0), (100.0, 40.0, 85.0))]
        shift = importer.compute_ground_translation(bounds, (50.0, 60.0, 10.0), align_to_floor=False)
        self.assertAlmostEqual(shift["dz"], 0.0)
        self.assertAlmostEqual(shift["dx"], 50.0)
        self.assertAlmostEqual(shift["dy"], 60.0 - (-10.0))

    def test_compute_ground_translation_empty(self):
        shift = importer.compute_ground_translation([], (1.0, 2.0, 3.0))
        self.assertEqual((shift["dx"], shift["dy"], shift["dz"]), (0.0, 0.0, 0.0))

    def test_build_metadata_and_tags(self):
        catalog = load_catalog()
        asset = api.find_asset(catalog, "wine-cellar-cabinet-oak")
        summary = api.asset_summary(asset)
        meta = importer.build_metadata(summary, {
            "import_format": "GLB", "download_source": "github_release",
            "file_sha256": "a" * 64, "file_bytes": 123, "mesh_assets": ["/Game/x.x"],
            "floor_aligned": True, "imported_at": api.now_iso(), "cache_file": "/tmp/x.glb",
        })
        self.assertEqual(meta["df_asset_id"], "wine-cellar-cabinet-oak")
        self.assertEqual(meta["df_license"], "CC BY 4.0")
        self.assertEqual(meta["df_license_url"], api.LICENSE_URL)
        self.assertIn("3DFreeland", meta["df_attribution"])
        self.assertEqual(meta["df_import_format"], "GLB")
        self.assertEqual(meta["df_floor_aligned"], "true")
        items = dict(importer.asset_metadata_items(meta))
        self.assertIn("df_asset_id", items)
        self.assertNotIn("df_mesh_assets", items)  # list excluded from asset tags
        tags = importer.build_actor_tags(meta)
        self.assertEqual(tags[0], "3DFreeland")
        self.assertTrue(any(t.startswith("df_asset_id=wine-cellar-cabinet-oak") for t in tags))
        self.assertTrue(any(t.startswith("df_license=CC BY 4.0") for t in tags))
        self.assertTrue(any(t.startswith("df_attribution=") for t in tags))
        line = importer.summarize_result(meta)
        self.assertIn("GLB", line)
        self.assertIn("CC BY 4.0", line)
        self.assertIn("123 B", line)

    def test_import_requires_unreal(self):
        unreal_stub.uninstall()
        with self.assertRaises(RuntimeError):
            importer.import_asset({"id": "x"})
        self.assertFalse(importer.unreal_available())


class _StubCase(unittest.TestCase):
    """Base: local HTTP server + temp cache dir + fake unreal module."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="df_test_import_")
        self.cache = os.path.join(self.tmp, "cache")
        self.server = LocalHTTPServer()
        self.unreal, self.engine = unreal_stub.install(unreal_stub.FakeEngine(
            temp_root=os.path.join(self.tmp, "uproject")))

    def tearDown(self):
        unreal_stub.uninstall()
        self.server.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_import(self, asset, **kwargs):
        kwargs.setdefault("cache_dir", self.cache)
        kwargs.setdefault("log", lambda _msg: None)
        return importer.import_asset(asset, **kwargs)


class TestImporterWithStub(_StubCase):
    def test_glb_import_places_aligned_actor_with_metadata(self):
        asset = make_fake_asset(self.server, "test-sofa")
        self.engine.ext_behavior[".glb"] = "ok"
        result = self.run_import(asset)
        self.assertEqual(result["import_format"], "GLB")
        self.assertEqual(result["destination_path"], "/Game/3DFreeland/test_sofa")
        self.assertEqual(result["mesh_assets"], ["/Game/3DFreeland/test_sofa/test_sofa.test_sofa"])
        self.assertEqual(len(self.engine.import_tasks), 1)
        task = self.engine.import_tasks[0]
        self.assertTrue(task.get_editor_property("filename").endswith("test-sofa.glb"))
        self.assertEqual(task.get_editor_property("destination_path"), "/Game/3DFreeland/test_sofa")
        self.assertTrue(task.get_editor_property("save"))
        self.assertTrue(task.get_editor_property("automated"))

        # default target = viewport camera XY with z=0
        self.assertEqual(result["placement"]["target"], [500.0, 100.0, 0.0])
        self.assertEqual(len(self.engine.spawned), 1)
        actor = self.engine.spawned[0]
        self.assertEqual(actor.label, "3DFreeland_test_sofa")
        self.assertEqual(actor.folder, "3DFreeland/test_sofa")
        origin, extent = actor.get_actor_bounds(False)
        min_z = origin.z - extent.z
        center_x, center_y = origin.x, origin.y
        self.assertAlmostEqual(min_z, 0.0, places=4)
        self.assertAlmostEqual(center_x, 500.0, places=4)
        self.assertAlmostEqual(center_y, 100.0, places=4)
        self.assertEqual(actor.location_set_calls, 1)
        self.assertAlmostEqual(result["placement"]["translation"][2], -37.0)
        self.assertTrue(result["floor_aligned"])

        # actor tags
        self.assertIn("3DFreeland", actor.tags)
        self.assertTrue(any(t == "df_asset_id=test-sofa" for t in actor.tags))
        self.assertTrue(any(t.startswith("df_license=CC BY 4.0") for t in actor.tags))
        self.assertTrue(any(t.startswith("df_attribution=") for t in actor.tags))

        # asset metadata tags + saved
        path = result["mesh_assets"][0]
        tags = self.engine.metadata[path]
        self.assertEqual(tags["df_asset_id"], "test-sofa")
        self.assertEqual(tags["df_license"], "CC BY 4.0")
        self.assertIn("3DFreeland", tags["df_attribution"])
        self.assertEqual(tags["df_import_format"], "GLB")
        self.assertEqual(tags["df_file_sha256"], result["file_sha256"])
        self.assertIn(path, self.engine.saved_assets)

        # sidecar JSON under Content/3DFreeland/<id>/
        self.assertTrue(os.path.isfile(result["sidecar"]))
        sidecar = json.load(open(result["sidecar"], encoding="utf-8"))
        self.assertEqual(sidecar["df_asset_id"], "test-sofa")
        self.assertEqual(sidecar["df_license"], "CC BY 4.0")
        self.assertEqual(sidecar["df_mesh_assets"], result["mesh_assets"])

        text = importer.describe_result(result)
        self.assertIn("테스트 소파", text)
        self.assertIn("GLB", text)
        self.assertIn("CC BY 4.0", text)

    def test_explicit_target_location_and_multi_mesh(self):
        asset = make_fake_asset(self.server, "multi-mesh")
        self.engine.ext_behavior[".glb"] = ["multi_mesh_01", "multi_mesh_02"]
        self.engine.bounds_by_name = {
            "multi_mesh_01": ((-100.0, -60.0, 25.0), (100.0, 40.0, 85.0)),
            "multi_mesh_02": ((-100.0, -60.0, 85.0), (100.0, 40.0, 165.0)),
        }
        result = self.run_import(asset, target_location=(0.0, 0.0, 0.0))
        self.assertEqual(len(self.engine.spawned), 2)
        labels = [actor.label for actor in self.engine.spawned]
        self.assertEqual(labels, ["3DFreeland_multi_mesh_01", "3DFreeland_multi_mesh_02"])
        combined_min_z = min(a.get_actor_bounds(False)[0].z - a.get_actor_bounds(False)[1].z
                             for a in self.engine.spawned)
        combined_min_x = min(a.get_actor_bounds(False)[0].x - a.get_actor_bounds(False)[1].x
                             for a in self.engine.spawned)
        combined_max_x = max(a.get_actor_bounds(False)[0].x + a.get_actor_bounds(False)[1].x
                             for a in self.engine.spawned)
        combined_min_y = min(a.get_actor_bounds(False)[0].y - a.get_actor_bounds(False)[1].y
                             for a in self.engine.spawned)
        combined_max_y = max(a.get_actor_bounds(False)[0].y + a.get_actor_bounds(False)[1].y
                             for a in self.engine.spawned)
        self.assertAlmostEqual(combined_min_z, 0.0, places=4)
        self.assertAlmostEqual((combined_min_x + combined_max_x) / 2, 0.0, places=4)
        self.assertAlmostEqual((combined_min_y + combined_max_y) / 2, 0.0, places=4)
        self.assertAlmostEqual(result["placement"]["translation"][2], -25.0)

    def test_no_floor_alignment_keeps_z(self):
        asset = make_fake_asset(self.server, "no-align")
        self.engine.ext_behavior[".glb"] = "ok"
        result = self.run_import(asset, align_to_floor=False, target_location=(10.0, 20.0, 30.0))
        self.assertFalse(result["floor_aligned"])
        shift = result["placement"]["translation"]
        self.assertAlmostEqual(shift[2], 0.0)
        actor = self.engine.spawned[0]
        origin, extent = actor.get_actor_bounds(False)
        self.assertAlmostEqual(origin.x, 10.0, places=4)
        self.assertAlmostEqual(origin.y, 20.0, places=4)

    def test_place_in_level_false_skips_actors(self):
        asset = make_fake_asset(self.server, "no-place")
        self.engine.ext_behavior[".glb"] = "ok"
        result = self.run_import(asset, place_in_level=False)
        self.assertEqual(result["mesh_assets"], ["/Game/3DFreeland/no_place/no_place.no_place"])
        self.assertEqual(self.engine.spawned, [])
        self.assertEqual(result["actors"], [])

    def test_selected_actor_location_is_default_target(self):
        asset = make_fake_asset(self.server, "sel-target")
        self.engine.ext_behavior[".glb"] = "ok"
        self.engine.selected_actors = [unreal_stub.FakeActor(
            unreal_stub.StaticMesh("x", self.engine.default_bounds), unreal_stub.Vector(1, 2, 3),
            unreal_stub.Rotator())]
        result = self.run_import(asset)
        self.assertEqual(result["placement"]["target"], [1.0, 2.0, 3.0])

    def test_glb_no_mesh_falls_back_to_fbx_with_textures(self):
        asset = make_fake_asset(self.server, "fbx-fallback")
        self.engine.ext_behavior[".glb"] = "no_mesh"
        self.engine.ext_behavior[".fbx"] = "ok"
        result = self.run_import(asset)
        self.assertEqual(result["import_format"], "FBX")
        self.assertEqual(len(self.engine.import_tasks), 2)
        fbx_task = self.engine.import_tasks[1]
        self.assertTrue(fbx_task.get_editor_property("filename").endswith("fbx-fallback.fbx"))
        options = fbx_task.get_editor_property("options")
        self.assertIsInstance(options, unreal_stub.FbxImportUI)
        self.assertTrue(options.get_editor_property("import_mesh"))
        self.assertFalse(options.get_editor_property("import_as_skeletal"))
        self.assertEqual(options.get_editor_property("mesh_type_to_import"),
                         unreal_stub.FBXImportType.FBXIT_STATIC_MESH)
        data = options.get_editor_property("static_mesh_import_data")
        self.assertTrue(data.get_editor_property("combine_meshes"))
        self.assertEqual(len(result["failed_attempts"]), 1)
        self.assertIn("GLB", result["failed_attempts"][0])
        self.assertIn("StaticMesh", result["failed_attempts"][0])
        model_dir = os.path.join(self.cache, "models", "fbx-fallback")
        self.assertTrue(os.path.isfile(os.path.join(model_dir, "albedo.png")))
        self.assertTrue(os.path.isfile(os.path.join(model_dir, "normal.png")))
        # the fallback mesh is still aligned + tagged
        actor = self.engine.spawned[0]
        origin, extent = actor.get_actor_bounds(False)
        self.assertAlmostEqual(origin.z - extent.z, 0.0, places=4)
        path = result["mesh_assets"][0]
        self.assertEqual(self.engine.metadata[path]["df_import_format"], "FBX")

    def test_glb_and_fbx_fail_falls_back_to_obj(self):
        asset = make_fake_asset(self.server, "obj-fallback")
        self.engine.ext_behavior[".glb"] = "raise"
        self.engine.ext_behavior[".fbx"] = "raise"
        self.engine.ext_behavior[".obj"] = "ok"
        result = self.run_import(asset)
        self.assertEqual(result["import_format"], "OBJ")
        self.assertEqual(len(self.engine.import_tasks), 3)
        self.assertTrue(self.engine.import_tasks[2].get_editor_property("filename").endswith(".obj"))
        self.assertEqual(len(result["failed_attempts"]), 2)
        model_dir = os.path.join(self.cache, "models", "obj-fallback")
        self.assertTrue(os.path.isfile(os.path.join(model_dir, "obj-fallback.obj")))
        self.assertTrue(os.path.isfile(os.path.join(model_dir, "obj-fallback.mtl")))
        self.assertTrue(os.path.isfile(os.path.join(model_dir, "albedo.png")))

    def test_all_formats_fail_raises_import_failure(self):
        asset = make_fake_asset(self.server, "all-fail")
        self.engine.ext_behavior.update({".glb": "raise", ".fbx": "raise", ".obj": "raise"})
        with self.assertRaises(importer.ImportFailure) as ctx:
            self.run_import(asset)
        message = str(ctx.exception)
        self.assertIn("all-fail", message)
        self.assertIn("GLB", message)
        self.assertIn("FBX", message)
        self.assertIn("OBJ", message)
        self.assertEqual(self.engine.spawned, [])

    def test_prefer_format_fbx_imports_fbx_first(self):
        asset = make_fake_asset(self.server, "prefer-fbx")
        self.engine.ext_behavior.update({".glb": "ok", ".fbx": "ok"})
        result = self.run_import(asset, prefer_format="fbx")
        self.assertEqual(result["import_format"], "FBX")
        self.assertEqual(len(self.engine.import_tasks), 1)
        self.assertTrue(self.engine.import_tasks[0].get_editor_property("filename").endswith(".fbx"))

    def test_unknown_prefer_format_raises(self):
        asset = make_fake_asset(self.server, "bad-format")
        with self.assertRaises(importer.ImportFailure):
            self.run_import(asset, prefer_format="usd")

    def test_web_glb_only_asset_imports_and_records_hash(self):
        asset = make_fake_asset(self.server, "web-only", web_only=True)
        self.engine.ext_behavior[".glb"] = "ok"
        result = self.run_import(asset)
        self.assertEqual(result["import_format"], "GLB")
        self.assertEqual(result["download_source"], "web_glb")
        record = api.load_verify_record(self.cache, "web-only")
        self.assertEqual(record["sha256"], result["file_sha256"])

    def test_missing_release_formats_are_skipped(self):
        asset = make_fake_asset(self.server, "glb-only", with_fbx=False, with_obj=False)
        self.engine.ext_behavior[".glb"] = "raise"
        with self.assertRaises(importer.ImportFailure) as ctx:
            self.run_import(asset)
        self.assertIn("GLB", str(ctx.exception))
        self.assertIn("FBX: Releases 파일 없음", str(ctx.exception))
        self.assertIn("OBJ: Releases 파일 없음", str(ctx.exception))

    def test_import_asset_by_id(self):
        # serve a catalog-shaped asset from the local server
        fake = make_fake_asset(self.server, "wine-cellar-cabinet-oak")
        self.engine.ext_behavior[".glb"] = "ok"
        catalog = {"assets": [fake]}
        result = importer.import_asset_by_id("wine-cellar-cabinet-oak", cache_dir=self.cache,
                                             catalog=catalog, log=lambda _m: None)
        self.assertEqual(result["asset_id"], "wine-cellar-cabinet-oak")
        self.assertEqual(result["import_format"], "GLB")
        with self.assertRaises(importer.ImportFailure):
            importer.import_asset_by_id("missing-id", cache_dir=self.cache, catalog=catalog,
                                        log=lambda _m: None)

    def test_collect_static_meshes_filters_non_mesh_assets(self):
        self.engine.register_asset("/Game/T/x.x", unreal_stub.StaticMesh("x", self.engine.default_bounds))
        self.engine.register_asset("/Game/T/bp.bp", unreal_stub.OtherAsset("bp"))
        meshes = importer.collect_static_meshes(self.unreal, "/Game/T")
        self.assertEqual([p for p, _ in meshes], ["/Game/T/x.x"])

    def test_apply_asset_metadata_and_sidecar(self):
        meta = importer.build_metadata(api.asset_summary(make_fake_asset(self.server, "sidecar")), {
            "import_format": "GLB", "file_sha256": "b" * 64, "file_bytes": 10,
            "mesh_assets": ["/Game/3DFreeland/sidecar/sidecar.sidecar"], "floor_aligned": True,
            "imported_at": api.now_iso(),
        })
        written = importer.apply_asset_metadata(self.unreal, meta["df_mesh_assets"], meta)
        self.assertGreater(written, 10)
        tags = self.engine.metadata["/Game/3DFreeland/sidecar/sidecar.sidecar"]
        self.assertEqual(tags["df_asset_id"], "sidecar")
        self.assertEqual(tags["df_license"], "CC BY 4.0")
        sidecar = importer.write_sidecar_json(self.unreal, meta)
        self.assertTrue(os.path.isfile(sidecar))
        self.assertEqual(json.load(open(sidecar, encoding="utf-8"))["df_asset_id"], "sidecar")


class TestBrowserModel(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = load_catalog()

    def test_model_state_and_results(self):
        model = browser.BrowserModel(catalog=self.catalog, cache_dir=tempfile.gettempdir())
        self.assertEqual(model.count, len(self.catalog["assets"]))
        results = model.set_query("소파")
        self.assertGreater(len(results), 0)
        filtered = model.set_category("furniture")
        self.assertTrue(all(a["category"]["id"] == "furniture" for a in filtered))
        model.set_category("")
        model.set_sort("triangles_asc")
        tris = [a["specs"]["triangles"] for a in model.results()]
        self.assertEqual(tris, sorted(tris))
        summaries = model.result_summaries(3)
        self.assertEqual(len(summaries), 3)
        self.assertEqual(len(model.categories()), 8)

    def test_select_and_detail_text(self):
        model = browser.BrowserModel(catalog=self.catalog, cache_dir=tempfile.gettempdir())
        summary = model.select("wine-cellar-cabinet-oak")
        self.assertEqual(summary["id"], "wine-cellar-cabinet-oak")
        self.assertEqual(model.selected_id, "wine-cellar-cabinet-oak")
        self.assertEqual(model.selected_summary()["id"], "wine-cellar-cabinet-oak")
        text = model.detail_text("wine-cellar-cabinet-oak")
        self.assertIn("라이선스: CC BY 4.0", text)
        self.assertIn("출처 문구:", text)
        self.assertEqual(model.select("nope"), {})
        self.assertEqual(model.selected_id, "")


class TestWebServer(_StubCase):
    def setUp(self):
        _StubCase.setUp(self)
        self.asset = make_fake_asset(self.server, "web-test-sofa")
        self.model = browser.BrowserModel(catalog={"assets": [self.asset]}, cache_dir=self.cache)
        self.model.count = 1
        self.model.source = "network"
        self.model.fetched_at = "2026-12-20T00:00:00Z"
        self.queue = browser.ImportQueue()
        self.web = browser.LocalAssetServer(self.model, queue=self.queue, port=0, token="tok123")
        self.url = self.web.start()
        self.base = "http://127.0.0.1:%d/tok123" % self.web.port

    def tearDown(self):
        self.web.stop()
        _StubCase.tearDown(self)

    def get(self, path, headers=None):
        request = Request(self.base + path, headers=headers or {})
        with urlopen(request, timeout=10) as response:
            return response.status, response.read(), dict(response.headers)

    def test_index_serves_html_with_token_and_ui(self):
        status, body, headers = self.get("/")
        self.assertEqual(status, 200)
        self.assertIn("text/html", headers.get("Content-Type", ""))
        text = body.decode("utf-8")
        self.assertIn('const TOKEN = "tok123"', text)
        self.assertIn("3DFreeland Asset Browser", text)
        self.assertIn("/api/search", text)
        self.assertIn("원클릭 임포트", text)
        self.assertIn(browser.PLUGIN_VERSION, text)

    def test_wrong_token_is_forbidden(self):
        request = Request("http://127.0.0.1:%d/bad-token/api/search" % self.web.port)
        with self.assertRaises(Exception) as ctx:
            urlopen(request, timeout=10)
        self.assertIn("403", str(ctx.exception))

    def test_categories_and_search_endpoints(self):
        status, body, _ = self.get("/api/categories")
        self.assertEqual(status, 200)
        data = json.loads(body)
        self.assertEqual(data["total"], 1)
        self.assertEqual(data["categories"][0]["id"], "furniture")

        status, body, _ = self.get("/api/search?q=%EC%86%8C%ED%8C%8C&sort=relevance&limit=10")
        data = json.loads(body)
        self.assertEqual(data["count"], 1)
        item = data["items"][0]
        self.assertEqual(item["id"], "web-test-sofa")
        self.assertIn("CC BY 4.0", item["attribution_text"])
        self.assertIn("dims_text", item)
        self.assertEqual(data["catalog"]["count"], 1)

        status, body, _ = self.get("/api/search?q=zzzznomatch")
        self.assertEqual(json.loads(body)["count"], 0)

    def test_asset_endpoint(self):
        status, body, _ = self.get("/api/asset?id=web-test-sofa")
        summary = json.loads(body)
        self.assertEqual(summary["id"], "web-test-sofa")
        self.assertIn("page_url", summary)
        with self.assertRaises(Exception):
            self.get("/api/asset?id=missing")

    def test_thumbnail_endpoint_serves_cached_file(self):
        os.makedirs(os.path.join(self.cache, "thumbs"), exist_ok=True)
        with open(api.thumb_cache_path(self.cache, "web-test-sofa"), "wb") as handle:
            handle.write(b"\xff\xd8\xff\xe0JPEG")
        status, body, headers = self.get("/api/thumb?id=web-test-sofa")
        self.assertEqual(status, 200)
        self.assertEqual(body, b"\xff\xd8\xff\xe0JPEG")
        self.assertEqual(headers.get("Content-Type"), "image/jpeg")

    def test_thumbnail_endpoint_404_when_missing(self):
        original = api.fetch_thumbnail
        api.fetch_thumbnail = lambda *a, **k: None
        try:
            request = Request(self.base + "/api/thumb?id=none")
            with self.assertRaises(Exception) as ctx:
                urlopen(request, timeout=10)
            self.assertIn("404", str(ctx.exception))
        finally:
            api.fetch_thumbnail = original

    def test_import_post_requires_token_header(self):
        data = json.dumps({"id": "web-test-sofa"}).encode("utf-8")
        request = Request(self.base + "/api/import", data=data, method="POST",
                          headers={"Content-Type": "application/json"})
        with self.assertRaises(Exception) as ctx:
            urlopen(request, timeout=10)
        self.assertIn("403", str(ctx.exception))
        self.assertEqual(self.queue.pending_count(), 0)

    def test_import_post_queues_request_and_status(self):
        data = json.dumps({"id": "web-test-sofa", "format": "glb", "align": False,
                           "place": True}).encode("utf-8")
        request = Request(self.base + "/api/import", data=data, method="POST",
                          headers={"Content-Type": "application/json", "X-DFreeland-Token": "tok123"})
        with urlopen(request, timeout=10) as response:
            self.assertEqual(response.status, 202)
            payload = json.loads(response.read())
        self.assertTrue(payload["queued"])
        self.assertEqual(payload["pending"], 1)
        self.assertEqual(self.queue.pending_count(), 1)

        status, body, _ = self.get("/api/status")
        data = json.loads(body)
        self.assertFalse(data["busy"])
        self.assertEqual(data["pending"], 1)

        # unknown asset is rejected
        data = json.dumps({"id": "nope"}).encode("utf-8")
        request = Request(self.base + "/api/import", data=data, method="POST",
                          headers={"Content-Type": "application/json", "X-DFreeland-Token": "tok123"})
        with self.assertRaises(Exception) as ctx:
            urlopen(request, timeout=10)
        self.assertIn("404", str(ctx.exception))

    def test_refresh_endpoint(self):
        # model.load hits API_URL -> patch it to the local catalog server route
        catalog = {"assets": [self.asset], "categories": [{"id": "furniture", "ko": "가구", "en": "Furniture", "count": 1}]}
        self.server.add("/api/v1/assets.json", json.dumps(catalog), ctype="application/json")
        original = api.API_URL
        api.API_URL = self.server.url("/api/v1/assets.json")
        try:
            request = Request(self.base + "/api/refresh", data=b"{}", method="POST",
                              headers={"Content-Type": "application/json", "X-DFreeland-Token": "tok123"})
            with urlopen(request, timeout=10) as response:
                data = json.loads(response.read())
            self.assertTrue(data["ok"])
            self.assertEqual(data["count"], 1)
            self.assertEqual(data["source"], "network")
        finally:
            api.API_URL = original

    def test_render_web_ui_escapes_placeholders(self):
        html_text = browser.render_web_ui("abc123")
        self.assertIn('const TOKEN = "abc123"', html_text)
        self.assertNotIn("__TOKEN__", html_text)
        self.assertNotIn("__VERSION__", html_text)


class TestTickAndQueue(_StubCase):
    def setUp(self):
        _StubCase.setUp(self)
        self.asset = make_fake_asset(self.server, "tick-sofa")
        self.model = browser.BrowserModel(catalog={"assets": [self.asset]}, cache_dir=self.cache)
        browser._ACTIVE_MODEL = self.model
        browser._IMPORT_QUEUE = None
        browser._TICK_HANDLE = None
        browser._UI_PUMPS[:] = []

    def tearDown(self):
        browser._ACTIVE_MODEL = None
        browser._IMPORT_QUEUE = None
        browser._TICK_HANDLE = None
        browser._UI_PUMPS[:] = []
        _StubCase.tearDown(self)

    def test_queue_submit_pop_finish(self):
        queue = browser.ImportQueue()
        queue.submit("a", {"align_to_floor": True})
        queue.submit("b")
        self.assertEqual(queue.pending_count(), 2)
        item = queue.pop()
        self.assertEqual(item["asset_id"], "a")
        self.assertIsNone(queue.pop())  # busy
        done = queue.finish(item, True, "ok", {"x": 1})
        self.assertTrue(done["ok"])
        self.assertEqual(queue.pending_count(), 1)
        status = queue.status()
        self.assertFalse(status["busy"])
        self.assertEqual(status["pending"], 1)
        self.assertEqual(status["last"]["asset_id"], "a")

    def test_process_next_import_success(self):
        self.engine.ext_behavior[".glb"] = "ok"
        queue = browser.ImportQueue()
        queue.submit("tick-sofa", {"prefer_format": "auto", "align_to_floor": True,
                                   "place_in_level": True})
        status = browser.process_next_import(self.model, queue)
        self.assertIsNotNone(status)
        self.assertTrue(status["ok"], status.get("text"))
        self.assertIn("테스트 소파", status["text"])
        self.assertEqual(status["result"]["import_format"], "GLB")
        self.assertEqual(len(self.engine.spawned), 1)
        self.assertIsNone(browser.process_next_import(self.model, queue))

    def test_process_next_import_failure_is_reported(self):
        queue = browser.ImportQueue()
        queue.submit("does-not-exist")
        status = browser.process_next_import(self.model, queue)
        self.assertFalse(status["ok"])
        self.assertIn("찾을 수 없습니다", status["text"])

    def test_editor_tick_drains_queue_and_pumps_ui(self):
        self.engine.ext_behavior[".glb"] = "ok"
        queue = browser._get_import_queue()
        queue.submit("tick-sofa", {})
        pump_calls = []

        def pump_once():
            pump_calls.append(1)
            return False  # unregister after one tick

        browser._UI_PUMPS.append(pump_once)
        browser._editor_tick(0.016)
        self.assertEqual(pump_calls, [1])
        self.assertNotIn(pump_once, browser._UI_PUMPS)
        status = queue.status()
        self.assertTrue(status["last"]["ok"], status["last"])
        self.assertEqual(len(self.engine.spawned), 1)

    def test_ensure_editor_tick_registers_once(self):
        handle = browser.ensure_editor_tick()
        self.assertIsNotNone(handle)
        self.assertEqual(len(self.engine.tick_callbacks), 1)
        self.assertEqual(browser.ensure_editor_tick(), handle)
        self.assertEqual(len(self.engine.tick_callbacks), 1)
        browser.remove_editor_tick()
        self.assertEqual(len(self.engine.tick_callbacks), 0)

    def test_editor_tick_without_unreal_is_safe(self):
        unreal_stub.uninstall()
        browser._editor_tick(0.016)  # no exception
        self.assertIsNone(browser.ensure_editor_tick())


class TestCli(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = load_catalog()

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="df_test_cli_")
        self.cache = os.path.join(self.tmp, "cache")
        api.save_catalog(self.cache, self.catalog)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_cli(self, argv):
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            code = browser.main(argv)
        return code, buffer.getvalue()

    def test_cli_version(self):
        code, out = self.run_cli(["--version"])
        self.assertEqual(code, 0)
        self.assertIn("1.0.0", out)

    def test_cli_search_offline(self):
        code, out = self.run_cli(["--search", "소파", "--limit", "3", "--offline",
                                  "--cache-dir", self.cache])
        total = len(self.catalog["assets"])
        self.assertEqual(code, 0)
        self.assertIn("catalog: %d assets (cache" % total, out)
        self.assertIn("CC BY 4.0", out)
        self.assertIn("3 / %d" % total, out)

    def test_cli_json(self):
        code, out = self.run_cli(["--search", "CNC", "--limit", "2", "--json", "--offline",
                                  "--cache-dir", self.cache])
        self.assertEqual(code, 0)
        payload = json.loads(out)
        self.assertEqual(len(payload), 2)
        self.assertIn("attribution_text", payload[0])
        self.assertIn("CC BY 4.0", payload[0]["attribution_text"])

    def test_cli_categories_and_id(self):
        code, out = self.run_cli(["--categories", "--offline", "--cache-dir", self.cache])
        self.assertEqual(code, 0)
        self.assertIn("furniture", out)
        code, out = self.run_cli(["--id", "wine-cellar-cabinet-oak", "--offline",
                                  "--cache-dir", self.cache])
        self.assertEqual(code, 0)
        self.assertIn("wine-cellar-cabinet-oak", out)

    def test_api_cli_search(self):
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            code = api._cli(["--search", "sofa", "--limit", "2", "--offline",
                             "--cache-dir", self.cache])
        self.assertEqual(code, 0)
        self.assertIn("catalog: %d assets" % len(self.catalog["assets"]), buffer.getvalue())

    def test_cli_import_without_unreal_fails_cleanly(self):
        unreal_stub.uninstall()
        buffer = io.StringIO()
        err = io.StringIO()
        from contextlib import redirect_stderr
        with redirect_stdout(buffer), redirect_stderr(err):
            code = browser.main(["--import", "wine-cellar-cabinet-oak", "--offline",
                                 "--cache-dir", self.cache])
        self.assertEqual(code, 1)
        self.assertIn("import failed", err.getvalue())

    def test_open_browser_web_backend_with_stub_unreal(self):
        self.unreal, self.engine = unreal_stub.install(
            unreal_stub.FakeEngine(temp_root=os.path.join(self.tmp, "up")))
        original_open = browser._open_external_url
        browser._open_external_url = lambda url: True
        try:
            backend = browser.open_browser(cache_dir=self.cache, offline_only=True,
                                           prefer="web", web_port=0, log=lambda _m: None)
            self.assertEqual(backend, "web")
            self.assertIsNotNone(browser._WEB_SERVER)
            self.assertTrue(browser._WEB_SERVER.running)
            self.assertTrue(browser._WEB_SERVER.url.startswith("http://127.0.0.1:"))
            self.assertEqual(len(self.engine.tick_callbacks), 1)
            # reopening reuses the same server URL
            first_url = browser._WEB_SERVER.url
            backend2 = browser.open_browser(cache_dir=self.cache, offline_only=True,
                                            prefer="web", web_port=0, log=lambda _m: None)
            self.assertEqual(backend2, "web")
            self.assertEqual(browser._WEB_SERVER.url, first_url)
            self.assertEqual(len(self.engine.tick_callbacks), 1)
        finally:
            browser.stop_web_browser()
            browser.remove_editor_tick()
            browser._open_external_url = original_open
            browser._ACTIVE_MODEL = None
            browser._TICK_HANDLE = None
            browser._UI_PUMPS[:] = []
            unreal_stub.uninstall()

    def test_open_browser_prefers_qt_returns_none_without_bindings(self):
        if browser.qt_bindings() is not None:
            self.skipTest("Qt bindings installed in this environment")
        self.assertIsNone(browser.open_qt_browser(browser.BrowserModel(catalog=self.catalog)))


class TestQtBackendWithStub(_StubCase):
    """Exercises open_qt_browser() code paths through a fake PySide6 module."""

    def setUp(self):
        _StubCase.setUp(self)
        self.qt = qt_stub.install()
        browser._QT_STATE = None
        browser._UI_PUMPS[:] = []
        self.asset = make_fake_asset(self.server, "qt-test-sofa")
        self.catalog = {
            "assets": [self.asset],
            "categories": [{"id": "furniture", "ko": "가구", "en": "Furniture", "count": 1}],
        }
        api.save_catalog(self.cache, self.catalog)
        self.model = browser.BrowserModel(catalog=self.catalog, cache_dir=self.cache)
        self.model.source = "network"
        self.model.fetched_at = "2026-12-20T00:00:00Z"
        self.model.count = 1

    def tearDown(self):
        try:
            state = browser._QT_STATE or {}
            window = state.get("window")
            if window is not None:
                window.close()
        except Exception:
            pass
        browser._QT_STATE = None
        browser._UI_PUMPS[:] = []
        qt_stub.uninstall()
        _StubCase.tearDown(self)

    def pump(self, seconds=0.0):
        end = time.time() + seconds
        while True:
            for pump in list(browser._UI_PUMPS):
                pump()
            if time.time() >= end:
                break
            time.sleep(0.02)

    def test_window_builds_searches_selects(self):
        widgets = self.qt[2]
        win = browser.open_qt_browser(self.model)
        self.assertIsNotNone(win)
        self.assertEqual(win._title, "3DFreeland Asset Browser — Unreal Engine")
        self.pump(0.05)
        result_list = win.findChild(widgets.QListWidget)
        edit = win.findChild(widgets.QLineEdit)
        self.assertEqual(result_list.count(), 1)
        self.assertEqual(result_list.item(0).text().splitlines()[0], "테스트 소파")
        self.assertEqual(self.model.selected_id, "qt-test-sofa")

        edit.setText("zzzznomatch")
        self.pump(0.35)
        self.assertEqual(result_list.count(), 0)

        edit.setText("소파")
        self.pump(0.35)
        self.assertEqual(result_list.count(), 1)
        self.assertEqual(self.model.selected_id, "qt-test-sofa")

        buttons = win.findChildren(widgets.QPushButton)
        import_button = [b for b in buttons if "임포트" in b.text()][0]
        self.assertTrue(import_button.isEnabled())
        labels = "\n".join(label.text() for label in win.findChildren(widgets.QLabel))
        self.assertIn("CC BY 4.0", labels)
        self.assertIn("1,234", labels)  # triangles formatted
        detail_text = win.findChild(widgets.QTextEdit).toPlainText()
        self.assertIn("테스트용 소파", detail_text)

        copy_button = [b for b in buttons if "복사" in b.text()][0]
        copy_button.click()
        self.assertIn("CC BY 4.0", qt_stub._CLIPBOARD["text"])
        page_button = [b for b in buttons if "페이지" in b.text()][0]
        page_button.click()
        self.assertTrue(any("example.invalid/model/qt-test-sofa" in url for url in qt_stub._OPENED_URLS))

        # category filter combo: index 1 = 가구 (keeps the single asset)
        category_combo = [c for c in win.findChildren(widgets.QComboBox) if c.count() == 2][0]
        category_combo.setCurrentIndex(1)
        self.pump(0.02)
        self.assertEqual(result_list.count(), 1)

    def test_import_button_imports_and_reports(self):
        widgets = self.qt[2]
        self.engine.ext_behavior[".glb"] = "ok"
        win = browser.open_qt_browser(self.model)
        self.pump(0.05)
        buttons = win.findChildren(widgets.QPushButton)
        import_button = [b for b in buttons if "임포트" in b.text()][0]
        self.assertTrue(import_button.isEnabled())
        import_button.click()
        state = browser._QT_STATE["state"]
        deadline = time.time() + 15
        while time.time() < deadline:
            self.pump(0.05)
            thread = state.get("import_thread")
            if thread is not None and not thread.is_alive() and qt_stub.QMessageBox.information_calls:
                break
        self.assertTrue(import_button.isEnabled())
        self.assertEqual(len(self.engine.spawned), 1)
        self.assertEqual(len(qt_stub.QMessageBox.information_calls), 1)
        title, text = qt_stub.QMessageBox.information_calls[0]
        self.assertEqual(title, "3DFreeland 임포트 완료")
        self.assertIn("GLB", text)
        self.assertIn("CC BY 4.0", text)
        actor = self.engine.spawned[0]
        origin, extent = actor.get_actor_bounds(False)
        self.assertAlmostEqual(origin.z - extent.z, 0.0, places=4)
        self.assertTrue(any(t.startswith("df_asset_id=qt-test-sofa") for t in actor.tags))

    def test_import_failure_shows_warning(self):
        widgets = self.qt[2]
        self.engine.ext_behavior[".glb"] = "raise"
        self.engine.ext_behavior[".fbx"] = "raise"
        self.engine.ext_behavior[".obj"] = "raise"
        win = browser.open_qt_browser(self.model)
        self.pump(0.05)
        import_button = [b for b in win.findChildren(widgets.QPushButton) if "임포트" in b.text()][0]
        import_button.click()
        state = browser._QT_STATE["state"]
        deadline = time.time() + 15
        while time.time() < deadline:
            self.pump(0.05)
            thread = state.get("import_thread")
            if thread is not None and not thread.is_alive() and qt_stub.QMessageBox.warning_calls:
                break
        self.assertEqual(len(qt_stub.QMessageBox.warning_calls), 1)
        title, text = qt_stub.QMessageBox.warning_calls[0]
        self.assertEqual(title, "3DFreeland 임포트 실패")
        self.assertIn("ImportFailure", text)
        self.assertTrue(import_button.isEnabled())

    def test_refresh_and_close(self):
        widgets = self.qt[2]
        self.server.add("/api/v1/assets.json", json.dumps(self.catalog), ctype="application/json")
        original = api.API_URL
        api.API_URL = self.server.url("/api/v1/assets.json")
        try:
            win = browser.open_qt_browser(self.model)
            self.pump(0.05)
            refresh_button = [b for b in win.findChildren(widgets.QPushButton) if "새로고침" in b.text()][0]
            refresh_button.click()
            deadline = time.time() + 10
            while time.time() < deadline:
                self.pump(0.05)
                if any("갱신" in message for message in win._status_messages):
                    break
            self.assertTrue(any("갱신" in message for message in win._status_messages))
        finally:
            api.API_URL = original
        win.close()
        self.assertEqual(len(browser._UI_PUMPS), 1)
        self.assertFalse(browser._UI_PUMPS[0]())  # closed window unregisters its pump
        browser._UI_PUMPS.clear()


class TestInitUnreal(unittest.TestCase):
    def setUp(self):
        self.unreal, self.engine = unreal_stub.install()

    def tearDown(self):
        unreal_stub.uninstall()

    def test_init_registers_tools_menu_once(self):
        init_path = os.path.join(PY_DIR, "init_unreal.py")
        runpy.run_path(init_path, run_name="init_unreal")
        tools_menu = self.engine.tool_menus.menus["LevelEditor.MainMenu.Tools"]
        self.assertEqual(len(tools_menu.entries), 1)
        section, entry = tools_menu.entries[0]
        self.assertEqual(section, "3DFreeland")
        self.assertEqual(entry.label, "3DFreeland Asset Browser")
        self.assertIn("3DFreeland", entry.tool_tip)
        self.assertEqual(entry.command["type"], unreal_stub.ToolMenuStringCommandType.PYTHON)
        self.assertIn("dfreeland_browser.open_browser()", entry.command["string"])
        self.assertGreaterEqual(self.engine.tool_menus.refresh_count, 1)
        self.assertTrue(any("Asset Browser menu registered" in line for line in self.engine.logs))

        # second execution (script re-run) must not duplicate the entry
        runpy.run_path(init_path, run_name="init_unreal")
        self.assertEqual(len(tools_menu.entries), 1)

    def test_init_handles_missing_menu_gracefully(self):
        self.engine.tool_menus.menus.clear()
        init_path = os.path.join(PY_DIR, "init_unreal.py")
        runpy.run_path(init_path, run_name="init_unreal")
        self.assertTrue(any("Tools menu not found" in line for line in self.engine.warnings))
        self.assertFalse(getattr(self.unreal, "_dfreeland_assets_menu_registered", False))


class TestSources(unittest.TestCase):
    def test_plugin_layout(self):
        required = [
            "DFreelandAssets.uplugin", "README.md",
            "Content/Python/init_unreal.py", "Content/Python/dfreeland_api.py",
            "Content/Python/dfreeland_importer.py", "Content/Python/dfreeland_browser.py",
        ]
        for rel in required:
            self.assertTrue(os.path.isfile(os.path.join(PLUGIN_DIR, rel)), rel)

    def test_uplugin_json(self):
        with open(os.path.join(PLUGIN_DIR, "DFreelandAssets.uplugin"), encoding="utf-8") as handle:
            uplugin = json.load(handle)
        self.assertEqual(uplugin["FileVersion"], 3)
        self.assertEqual(uplugin["VersionName"], api.ADDON_VERSION)
        self.assertTrue(uplugin["CanContainContent"])
        self.assertTrue(uplugin["EnabledByDefault"])
        self.assertEqual(uplugin["Modules"], [])
        names = {p["Name"] for p in uplugin["Plugins"]}
        self.assertIn("PythonScriptPlugin", names)
        self.assertIn("EditorScriptingUtilities", names)

    def test_modules_import_without_unreal(self):
        unreal_stub.uninstall()
        for name in ("dfreeland_api", "dfreeland_importer", "dfreeland_browser"):
            module = importlib.import_module(name)
            self.assertNotIn("unreal", getattr(module, "__dict__", {}))
        self.assertNotIn("unreal", sys.modules)


if __name__ == "__main__":
    unittest.main(verbosity=2)
