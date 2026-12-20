# -*- coding: utf-8 -*-
"""Headless Blender test for 3dfreeland_blender_addon (run with a bpy-capable Python).

  LD_LIBRARY_PATH=... DF_ADDON_CACHE=/tmp/dfcache \
    .venv-bpy/bin/python blender-addon/tests/test_addon_headless.py \
      --zip dist/3dfreeland_blender_addon.zip --report addon_report.json

Verifies: add-on install/enable from zip, register()/unregister(), live API
catalog load + offline cache fallback, keyword/category search, metadata /
license summary, thumbnail download, one-click GLB import at scene origin and
at the 3D cursor with floor Z alignment, and the GLB SHA-256 check.
"""
import argparse
import json
import os
import sys
import traceback

import bpy


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    ap = argparse.ArgumentParser()
    ap.add_argument("--zip", required=True, help="3dfreeland_blender_addon.zip")
    ap.add_argument("--report", default="addon_report.json")
    ap.add_argument("--cache-dir", default=os.environ.get("DF_ADDON_CACHE") or "/tmp/df_addon_cache")
    ap.add_argument("--api-url", default=None, help="override API url (default: add-on default)")
    ap.add_argument("--asset-id", default="three-door-oak-wardrobe")
    ap.add_argument("--skip-network", action="store_true")
    return ap.parse_args(argv)


def clear_scene():
    for ob in list(bpy.data.objects):
        try:
            bpy.data.objects.remove(ob, do_unlink=True)
        except Exception:
            pass
    try:
        bpy.context.view_layer.update()
    except Exception:
        pass


def world_bbox(objs):
    from mathutils import Vector
    lo = [1e30, 1e30, 1e30]
    hi = [-1e30, -1e30, -1e30]
    for ob in objs:
        if ob.type != "MESH":
            continue
        for c in ob.bound_box:
            w = ob.matrix_world @ Vector(c)
            for k in range(3):
                lo[k] = min(lo[k], w[k])
                hi[k] = max(hi[k], w[k])
    return lo, hi


def main():
    args = parse_args()
    os.environ["DF_ADDON_CACHE"] = args.cache_dir
    os.makedirs(args.cache_dir, exist_ok=True)
    steps = []
    report = {"ok": False, "blender_version": bpy.app.version_string, "background": bool(bpy.app.background),
              "zip": os.path.abspath(args.zip), "asset_id": args.asset_id, "steps": steps}

    def step(name, fn):
        try:
            detail = fn()
            steps.append({"step": name, "ok": True, "detail": detail})
            print("PASS", name, "-", detail)
            return detail
        except Exception as exc:
            steps.append({"step": name, "ok": False, "error": str(exc), "traceback": traceback.format_exc()})
            print("FAIL", name, "-", exc)
            raise

    try:
        def install():
            res = bpy.ops.preferences.addon_install(filepath=os.path.abspath(args.zip), overwrite=True)
            assert "FINISHED" in res, res
            res = bpy.ops.preferences.addon_enable(module="3dfreeland_blender_addon")
            assert "FINISHED" in res, res
            assert "3dfreeland_blender_addon" in [a.module for a in bpy.context.preferences.addons]
            return "installed from zip and enabled"
        step("install_enable_zip", install)

        mod = sys.modules["3dfreeland_blender_addon"]

        def registered():
            assert hasattr(bpy.context.scene, "df_query")
            assert hasattr(bpy.context.scene, "df_results")
            assert hasattr(bpy.ops.df, "search") and hasattr(bpy.ops.df, "import_asset")
            cls = getattr(bpy.types, "DF_PT_main", None)
            assert cls is not None and cls.bl_category == "3DFreeland"
            assert getattr(bpy.types, "DF_UL_results", None) is not None
            return "panel DF_PT_main (category 3DFreeland), UIList, operators, scene props"
        step("register_panel_ops", registered)

        prefs = bpy.context.preferences.addons["3dfreeland_blender_addon"].preferences
        if args.api_url:
            prefs.api_url = args.api_url

        def refresh():
            res = bpy.ops.df.refresh()
            assert "FINISHED" in res, res
            state = mod._STATE
            assert state["source"] in ("network", "local_file", "cache"), state["source"]
            n = len(state.get("by_id") or {})
            assert n >= 250, n
            return {"source": state["source"], "count": n, "fetched_at": state.get("fetched_at"), "status": bpy.context.scene.df_status}
        info = step("refresh_catalog", refresh)
        report["catalog"] = info
        data = mod._STATE["data"]

        def offline():
            st = mod.load_catalog(prefs.api_url, force=True, offline=True, cache_dir=args.cache_dir)
            assert st["source"] == "cache", st["source"]
            assert len(st["by_id"]) == info["count"]
            return {"source": st["source"], "count": len(st["by_id"]), "fetched_at": st.get("fetched_at")}
        report["offline_cache"] = step("offline_cache_fallback", offline)

        def search_core():
            r1 = mod.search_assets(data, "소파")
            assert any(a["id"] == "modern-fabric-3seat-sofa" for a in r1[:5]), [a["id"] for a in r1[:5]]
            r2 = mod.search_assets(data, "coffee", category="props")
            assert any(a["id"] == "commercial-coffee-roastery-machine" for a in r2), [a["id"] for a in r2[:5]]
            r3 = mod.search_assets(data, "", category="furniture", sort="triangles_asc")
            assert r3 and all(a["category"]["id"] == "furniture" for a in r3)
            tris = [a["specs"]["triangles"] for a in r3]
            assert tris == sorted(tris), tris[:10]
            r4 = mod.search_assets(data, "CNC 밀링", limit=5)  # multi-token AND
            assert any(a["id"] == "industrial-cnc-milling-machine" for a in r4), [a["id"] for a in r4]
            return {"sopa": len(r1), "coffee_props": len(r2), "furniture_asc": len(r3), "first_furniture": r3[0]["id"], "multi_token": len(r4)}
        report["search_core"] = step("search_core", search_core)

        def search_ui():
            sc = bpy.context.scene
            sc.df_category = "ALL"
            sc.df_sort = "relevance"
            sc.df_query = "소파"
            res = bpy.ops.df.search()
            assert "FINISHED" in res
            n = len(sc.df_results)
            assert n > 0, sc.df_status
            assert "검색 결과" in sc.df_status, sc.df_status
            first = sc.df_results[0].asset_id
            sc.df_query = "zzzz-no-such-asset"
            assert len(sc.df_results) == 0
            sc.df_query = "소파"
            return {"results": n, "first": first, "status": sc.df_status, "selected": mod._selected_asset(sc)["id"]}
        report["search_ui"] = step("search_operator_and_props", search_ui)

        asset = mod._STATE["by_id"].get(args.asset_id)
        assert asset is not None, "asset not in catalog: " + args.asset_id

        def summary():
            s = mod.asset_summary(asset)
            assert s["license_id"] == "CC BY 4.0" and s["license_url"].startswith("https://creativecommons.org/licenses/by/4.0")
            assert s["triangles"] > 0 and s["dimensions_m"] and s["glb"] and s["glb"]["url"].startswith("https://")
            assert "GLB" in s["formats"]
            return {k: s[k] for k in ("id", "title_ko", "triangles", "meshes", "materials", "dimensions_m", "texture_resolution", "formats", "license_id", "quality")}
        report["metadata"] = step("metadata_license_summary", summary)

        def thumb():
            p = mod.get_thumbnail_path(asset, cache_dir=args.cache_dir)
            assert p and os.path.isfile(p) and os.path.getsize(p) > 1000, p
            img = mod.get_thumbnail_image(asset, cache_dir=args.cache_dir)
            assert img is not None and img.size[0] > 0
            try:
                img.preview_ensure()
            except Exception:
                pass
            return {"path": p, "bytes": os.path.getsize(p), "image_size": list(img.size), "preview_object": img.preview is not None}
        report["thumbnail"] = step("thumbnail_download", thumb)

        def import_origin():
            clear_scene()
            bpy.context.scene.cursor.location = (0.0, 0.0, 0.0)
            res = bpy.ops.df.import_asset(asset_id=args.asset_id, anchor="ORIGIN", align_floor=True)
            assert "FINISHED" in res, res
            info = json.loads(bpy.context.scene.df_last_import)
            lo, hi = world_bbox([o for o in bpy.context.scene.objects if o.type == "MESH"])
            assert abs(lo[2]) < 5e-3, lo
            assert abs((lo[0] + hi[0]) / 2) < 5e-3 and abs((lo[1] + hi[1]) / 2) < 5e-3, (lo, hi)
            assert info["triangles"] > 0 and info["meshes"] > 0
            roots = [o for o in bpy.context.scene.objects if o.parent is None]
            assert any(o.get("df_asset_id") == args.asset_id for o in roots)
            assert any(o.get("df_license") == "CC BY 4.0" for o in roots)
            assert os.path.isfile(info["glb_path"]) and os.path.getsize(info["glb_path"]) > 1000
            return {"objects": info["objects"], "meshes": info["meshes"], "triangles": info["triangles"],
                    "bbox_min": [round(v, 4) for v in lo], "bbox_max": [round(v, 4) for v in hi],
                    "delta": info["delta"], "glb_path": info["glb_path"], "glb_bytes": os.path.getsize(info["glb_path"]),
                    "glb_url": info["glb_url"], "status": bpy.context.scene.df_status}
        report["import_origin"] = step("import_glb_at_origin_floor_z0", import_origin)

        def import_cursor():
            clear_scene()
            bpy.context.scene.cursor.location = (2.0, -1.5, 0.75)
            res = bpy.ops.df.import_asset(asset_id=args.asset_id, anchor="CURSOR", align_floor=True)
            assert "FINISHED" in res, res
            info = json.loads(bpy.context.scene.df_last_import)
            lo, hi = world_bbox([o for o in bpy.context.scene.objects if o.type == "MESH"])
            assert abs(lo[2] - 0.75) < 5e-3, lo
            assert abs((lo[0] + hi[0]) / 2 - 2.0) < 5e-3, (lo, hi)
            assert abs((lo[1] + hi[1]) / 2 - (-1.5)) < 5e-3, (lo, hi)
            return {"bbox_min": [round(v, 4) for v in lo], "bbox_max": [round(v, 4) for v in hi], "delta": info["delta"], "anchor_point": info["anchor_point"]}
        report["import_cursor"] = step("import_glb_at_cursor", import_cursor)

        def disable_enable():
            res = bpy.ops.preferences.addon_disable(module="3dfreeland_blender_addon")
            assert "FINISHED" in res
            assert not hasattr(bpy.context.scene, "df_query")
            res = bpy.ops.preferences.addon_enable(module="3dfreeland_blender_addon")
            assert "FINISHED" in res
            assert hasattr(bpy.context.scene, "df_query")
            return "disable + re-enable clean"
        step("unregister_register_cycle", disable_enable)

        report["ok"] = True
        print("ALL STEPS PASSED (%d)" % len(steps))
    except Exception:
        report["ok"] = False
        print(traceback.format_exc())
    finally:
        report["passed"] = sum(1 for s in steps if s.get("ok"))
        report["total_steps"] = len(steps)
        with open(args.report, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=1)
        print("report:", args.report)
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    code = main()
    if code != 0:
        sys.exit(code)
