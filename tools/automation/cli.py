"""Command line interface for the 3DFreeland automation toolkit."""
import argparse
import copy
import datetime
import json
import os
import sys
import time

from . import __version__, config
from . import api_sync, blogger, media, meta, promo, schema, sitemap, thumbnails
from .loader import AssetStore, load_json, write_json


def _now(as_of=None):
    if as_of:
        return as_of
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _today(as_of=None):
    if as_of:
        return as_of[:10]
    return datetime.date.today().isoformat()


def _store_from_args(args):
    return AssetStore(catalog_path=args.catalog, api_path=args.api, site=args.site, blog=args.blog, repo=args.repo, raw=args.raw)


def _ids_from_args(store, args):
    return store.resolve_ids(spec=getattr(args, "ids", None), latest=getattr(args, "latest", None), all_assets=getattr(args, "all_assets", False))


def _batch_cfg(args):
    if getattr(args, "batch_config", None):
        return load_json(args.batch_config)
    return {}


def add_store_args(p, selection=True):
    p.add_argument("--catalog", default=config.CATALOG_DEFAULT, help="catalog/assets.json path")
    p.add_argument("--api", default=config.API_DEFAULT, help="api/v1/assets.json path")
    p.add_argument("--site", default=config.DEFAULT_SITE)
    p.add_argument("--blog", default=config.DEFAULT_BLOG)
    p.add_argument("--repo", default=config.DEFAULT_REPO)
    p.add_argument("--raw", default=config.DEFAULT_RAW)
    p.add_argument("--batch-config", default=None, help="batch override JSON (titles, captions, hashtags, FAQ...)")
    p.add_argument("--out", default="dist/automation", help="output directory")
    p.add_argument("--as-of", default=None, help="timestamp override (ISO 8601) for deterministic output")
    if selection:
        g = p.add_argument_group("asset selection")
        g.add_argument("--ids", default=None, help="comma separated asset ids (supports first:N / last:N)")
        g.add_argument("--latest", type=int, default=None, help="take the last N catalog assets")
        g.add_argument("--all", action="store_true", dest="all_assets", help="all catalog assets")


def _rel(path, base):
    try:
        rel = os.path.relpath(path, base)
    except Exception:
        rel = path
    return rel if not rel.startswith("..") else path


# ------------------------------------------------------------------- commands
def cmd_schema(args):
    store = _store_from_args(args)
    ids = _ids_from_args(store, args)
    attachments = load_json(args.attachments) if args.attachments else None
    out = args.out
    docs, results = schema.generate_schemas(store, ids, out_dir=out, attachments_by_id=attachments, now=_now(args.as_of))
    ok = all(r["ok"] for r in results)
    summary = {"ok": ok, "count": len(docs), "errors": sum(len(r["errors"]) for r in results),
               "warnings": sum(len(r["warnings"]) for r in results), "out": out,
               "assets": [{"id": r["id"], "ok": r["ok"], "errors": r["errors"], "warnings": r["warnings"]} for r in results]}
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    return 0 if ok else 1


def cmd_validate(args):
    report = schema.validate_schema_path(args.path)
    ok = all(r["ok"] for r in report) and bool(report)
    summary = {"ok": ok, "files": len(report), "errors": sum(len(r["errors"]) for r in report),
               "warnings": sum(len(r["warnings"]) for r in report), "report": report}
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    return 0 if ok else 1


def cmd_meta(args):
    store = _store_from_args(args)
    ids = _ids_from_args(store, args)
    cfg = _batch_cfg(args)
    now = _now(args.as_of)
    res = meta.generate_metadata(store, ids, cfg=cfg, out_dir=args.out, now=now)
    summary = {"ok": True, "count": len(ids), "batch_no": res["batch"]["batch_no"],
               "title_ko": res["batch"]["title_ko"], "title_len": len(res["batch"]["title_ko"]),
               "meta_ko": res["batch"]["meta_ko"], "meta_len": len(res["batch"]["meta_ko"]),
               "faq": len(res["faq"]), "item_list": res["batch_jsonld"]["@graph"][0]["numberOfItems"],
               "out": args.out}
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    return 0


def cmd_sitemap(args):
    store = _store_from_args(args)
    ids = _ids_from_args(store, args)
    if getattr(args, "sitemap_all_catalog", False):
        ids = list(dict.fromkeys(store.resolve_ids(all_assets=True) + ids))
    out = args.out if args.out.endswith(".xml") else os.path.join(args.out, "sitemap.xml")
    res = sitemap.generate_sitemap(store, ids, out_path=out, existing_path=args.sitemap_existing,
                                   post_url=args.post_url, site=args.site, lastmod=_today(args.as_of))
    print(json.dumps({"ok": True, "out": out, "stats": res["stats"], "xml_url_count": res["xml_url_count"], "post_url": res["post_url"]},
                     ensure_ascii=False, indent=1))
    return 0


def cmd_post(args):
    store = _store_from_args(args)
    ids = _ids_from_args(store, args)
    cfg = _batch_cfg(args)
    now = _now(args.as_of)
    m = meta.generate_metadata(store, ids, cfg=cfg, out_dir=None, now=now)
    pkg = blogger.build_blogger_package(m["records"], m["schemas"], m["batch"], m["batch_jsonld"], m["faq"], m["posters"],
                                        cfg=cfg, site=store.site, blog=store.blog, now=now)
    paths = blogger.write_blogger_package(pkg, args.out)
    summary = {"ok": True, "slug": pkg["slug"], "checks": pkg["meta"]["checks"], "meta": pkg["meta"],
               "files": {k: _rel(v, args.out) for k, v in paths.items()}}
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    return 0


def cmd_promo(args):
    store = _store_from_args(args)
    ids = _ids_from_args(store, args)
    cfg = _batch_cfg(args)
    now = _now(args.as_of)
    records = store.records(ids)
    out = args.out
    cache_dir = args.cache_dir or os.path.join(out, "cache")
    th = thumbnails.build_thumbnails(records, args.previews_dir, out, cache_dir=cache_dir, allow_download=not args.no_download)
    pin_imgs = {aid: v["pin_jpg"] for aid, v in th.items() if v.get("pin_jpg")}
    res = promo.build_promo_package(records, pin_imgs, cfg=cfg, site=store.site, out_dir=out, now=now)
    summary = {"ok": True, "count": len(ids), "thumbnails": sum(1 for v in th.values() if v.get("thumb")),
               "promo": res["summary"], "pins": res["plan"], "out": out}
    if args.publish_pinterest:
        token = os.environ.get("PINTEREST_ACCESS_TOKEN")
        board = os.environ.get("PINTEREST_BOARD_ID")
        if not token or not board:
            summary["pinterest_publish"] = {"ok": False, "error": "PINTEREST_ACCESS_TOKEN / PINTEREST_BOARD_ID not set"}
        else:
            summary["pinterest_publish"] = promo.publish_pinterest(res["plan"], token, board)
    if args.publish_x:
        creds = {"api_key": os.environ.get("X_API_KEY"), "api_secret": os.environ.get("X_API_SECRET"),
                 "access_token": os.environ.get("X_ACCESS_TOKEN"), "access_secret": os.environ.get("X_ACCESS_TOKEN_SECRET")}
        if not all(creds.values()):
            summary["x_publish"] = {"ok": False, "error": "X_API_KEY / X_API_SECRET / X_ACCESS_TOKEN / X_ACCESS_TOKEN_SECRET not set"}
        else:
            try:
                summary["x_publish"] = promo.publish_x(res["x"]["text"], os.path.join(out, "x_collage.jpg"), creds)
            except Exception as exc:
                summary["x_publish"] = {"ok": False, "error": str(exc)}
    print(json.dumps({k: v for k, v in summary.items() if k != "pins"}, ensure_ascii=False, indent=1))
    return 0


def cmd_api(args):
    new_doc, stats = api_sync.sync_api_files(args.catalog, args.api_in, api_out_path=args.api_out, site=args.site, now=_now(args.as_of))
    print(json.dumps({"ok": True, "stats": stats, "out": args.api_out, "generated_at": new_doc.get("generated_at"),
                      "counts": new_doc.get("counts", {}).get("total")}, ensure_ascii=False, indent=1))
    return 0


def cmd_tex2k(args):
    sets = [s.strip() for s in (args.sets or "").split(",") if s.strip()]
    results = []
    for s in sets:
        try:
            results.append({"ok": True, **media.tex2k_build(s, args.src, args.out, target=args.target)})
        except Exception as exc:
            results.append({"ok": False, "set": s, "error": str(exc)})
    ok = all(r["ok"] for r in results)
    print(json.dumps({"ok": ok, "results": results}, ensure_ascii=False, indent=1))
    return 0 if ok else 1


def cmd_webp(args):
    res = media.webp_previews(args.work, args.out, args.key, args.title, args.detail, slug=args.slug)
    ok = all(r["ok"] for r in res)
    print(json.dumps({"ok": ok, "results": res}, ensure_ascii=False, indent=1))
    return 0 if ok else 1


def cmd_webglb(args):
    res = media.export_web_glb(args.blend, args.out, tex_px=args.tex_px, quality=args.quality, draco=args.draco, bpy_python=args.bpy_python)
    print(json.dumps({k: v for k, v in res.items() if k != "log"}, ensure_ascii=False, indent=1))
    if not res["ok"]:
        print(res["log"], file=sys.stderr)
        return 1
    return 0


def cmd_build_asset(args):
    passthrough = ["--quick"] if args.quick else []
    res = media.run_bpy_script(args.script, passthrough + list(args.script_args or []), bpy_python=args.bpy_python, timeout=args.timeout)
    print(json.dumps({"ok": res["ok"], "returncode": res["returncode"], "script": res["script"]}, ensure_ascii=False, indent=1))
    tail = [ln for ln in res["log"].splitlines() if any(k in ln for k in ("STATS", "BBOX", "LOWEST", "Traceback", "Error", "error", "quick ->"))]
    for ln in tail[-20:]:
        print(ln)
    if not res["ok"]:
        print(res["log"][-2000:], file=sys.stderr)
        return 1
    return 0


def cmd_pipeline(args):
    t0 = time.time()
    store = _store_from_args(args)
    ids = _ids_from_args(store, args)
    if not ids:
        print("no assets selected", file=sys.stderr)
        return 1
    cfg = _batch_cfg(args)
    now = _now(args.as_of)
    today = _today(args.as_of)
    out = args.out
    os.makedirs(out, exist_ok=True)
    report = {"ok": True, "dry_run": True, "toolkit_version": __version__, "generated_at": now,
              "batch": {"ids": ids, "count": len(ids)}, "stages": {}, "outputs": {}}

    # 1) standard schema + validation
    attachments = load_json(args.attachments) if args.attachments else None
    docs, results = schema.generate_schemas(store, ids, out_dir=os.path.join(out, "schema"), attachments_by_id=attachments, now=now)
    schema_ok = all(r["ok"] for r in results)
    report["stages"]["schema"] = {"ok": schema_ok, "count": len(docs),
                                  "errors": sum(len(r["errors"]) for r in results),
                                  "warnings": sum(len(r["warnings"]) for r in results),
                                  "attachment_points": len(docs[0]["attachment_points"]) if docs else 0,
                                  "details": results}
    report["outputs"]["schema"] = os.path.join(out, "schema")

    # 2) metadata + JSON-LD
    m = meta.generate_metadata(store, ids, cfg=cfg, out_dir=out, now=now)
    item_list = m["batch_jsonld"]["@graph"][0]
    faq_page = m["batch_jsonld"]["@graph"][1]
    jsonld_ok = (item_list.get("@type") == "ItemList" and item_list.get("numberOfItems") == len(ids)
                 and faq_page.get("@type") == "FAQPage" and len(faq_page.get("mainEntity", [])) >= 1
                 and all(x.get("item", {}).get("@type") == "3DModel" for x in item_list.get("itemListElement", [])))
    report["stages"]["meta"] = {"ok": True, "assets": len(m["assets"]), "batch_no": m["batch"]["batch_no"],
                                "title_len": len(m["batch"]["title_ko"]), "meta_len": len(m["batch"]["meta_ko"]),
                                "faq": len(m["faq"]), "jsonld_ok": jsonld_ok,
                                "item_list": item_list.get("numberOfItems"), "faq_items": len(faq_page.get("mainEntity", []))}
    report["outputs"]["meta"] = os.path.join(out, "meta")
    report["outputs"]["jsonld"] = os.path.join(out, "jsonld")

    # 3) sitemap (whole catalog + selected batch, merged with existing if given)
    sm_ids = list(dict.fromkeys(store.resolve_ids(all_assets=True) + ids))
    sitemap_path = os.path.join(out, "sitemap.xml")
    sm = sitemap.generate_sitemap(store, sm_ids, out_path=sitemap_path, existing_path=args.sitemap_existing,
                                  post_url=args.post_url, site=store.site, lastmod=today)
    report["stages"]["sitemap"] = {"ok": sm["xml_url_count"] == sm["stats"]["total"], "urls": sm["xml_url_count"], "stats": sm["stats"]}
    report["outputs"]["sitemap"] = sitemap_path

    # 4) Blogger HTML package
    bpkg = blogger.build_blogger_package(m["records"], m["schemas"], m["batch"], m["batch_jsonld"], m["faq"], m["posters"],
                                         cfg=cfg, site=store.site, blog=store.blog, now=now)
    bpaths = blogger.write_blogger_package(bpkg, os.path.join(out, "post"))
    checks = bpkg["meta"]["checks"]
    report["stages"]["blogger"] = {"ok": checks["cards"] == len(ids), "slug": bpkg["slug"], "checks": checks,
                                   "jsonld": bpkg["meta"]["jsonld"]}
    report["outputs"]["post"] = os.path.join(out, "post")

    # 5) promo package (thumbnails, Pinterest plan, X collage/text)
    promo_dir = os.path.join(out, "promo")
    cache_dir = args.cache_dir or os.path.join(out, "cache")
    th = thumbnails.build_thumbnails(m["records"], args.previews_dir, promo_dir, cache_dir=cache_dir, allow_download=not args.no_download)
    pin_imgs = {aid: v["pin_jpg"] for aid, v in th.items() if v.get("pin_jpg")}
    pres = promo.build_promo_package(m["records"], pin_imgs, cfg=cfg, site=store.site, out_dir=promo_dir, now=now)
    report["stages"]["promo"] = {"ok": pres["x"]["within_limit"] and len(pres["plan"]) == len(ids),
                                 "thumbnails": sum(1 for v in th.values() if v.get("thumb")),
                                 "summary": pres["summary"]}
    report["outputs"]["promo"] = promo_dir

    # 6) API sync (merge catalog into api/v1/assets.json)
    api_out = os.path.join(out, "api_v1_assets.json")
    api_in = store.api
    new_api, api_stats = api_sync.merge_catalog_into_api(store.api, store.catalog, site=store.site, now=now)
    write_json(api_out, new_api, indent=1)
    a_before = copy.deepcopy(store.api.get("assets", []))
    a_after = copy.deepcopy(new_api.get("assets", []))
    roundtrip_equal = a_before == a_after
    report["stages"]["api"] = {"ok": api_stats["added"] == 0 or api_stats["total"] == len(a_after),
                               "stats": api_stats, "roundtrip_identical": roundtrip_equal,
                               "total": len(a_after), "counts_total": new_api.get("counts", {}).get("total")}
    report["outputs"]["api"] = api_out

    # 7) summary checks
    checks_list = []
    def chk(name, cond, detail=""):
        checks_list.append({"check": name, "ok": bool(cond), "detail": detail})
    chk("schema_valid", schema_ok, "%d docs / %d errors" % (len(docs), report["stages"]["schema"]["errors"]))
    chk("jsonld_itemlist_3dmodel", jsonld_ok, "items=%s faq=%s" % (item_list.get("numberOfItems"), len(faq_page.get("mainEntity", []))))
    chk("blogger_cards", checks["cards"] == len(ids), str(checks["cards"]))
    chk("promo_x_weight", pres["x"]["within_limit"], "weighted=%d" % pres["x"]["weighted"])
    chk("promo_pins", all(p["title_ok"] and p["desc_ok"] for p in pres["plan"]), "max title=%d desc=%d" % (pres["summary"]["pins"]["max_title_len"], pres["summary"]["pins"]["max_desc_len"]))
    chk("sitemap_urls", sm["xml_url_count"] == sm["stats"]["total"], str(sm["xml_url_count"]))
    chk("api_roundtrip", roundtrip_equal, "unchanged=%d updated=%d added=%d" % (api_stats["unchanged"], api_stats["updated"], api_stats["added"]))
    report["checks"] = checks_list
    report["ok"] = all(c["ok"] for c in checks_list)
    report["elapsed_s"] = round(time.time() - t0, 2)
    report_path = os.path.join(out, "pipeline_report.json")
    write_json(report_path, report)
    print(json.dumps({"ok": report["ok"], "dry_run": True, "batch": report["batch"], "stages": {k: {kk: vv for kk, vv in v.items() if kk not in ("details", "summary")} for k, v in report["stages"].items()}, "checks": checks_list, "out": out, "elapsed_s": report["elapsed_s"]}, ensure_ascii=False, indent=1))
    return 0 if report["ok"] else 1


# ---------------------------------------------------------------------- parser
def build_parser():
    p = argparse.ArgumentParser(prog="dfauto", description="3DFreeland automation toolkit v%s — schema, SEO/JSON-LD, sitemap, Blogger, Pinterest/X promo, API sync, media helpers" % __version__)
    p.add_argument("--version", action="version", version="3dfreeland-automation " + __version__)
    sub = p.add_subparsers(dest="command", required=True)

    sp = sub.add_parser("schema", help="generate standard asset schema JSON + validate")
    add_store_args(sp)
    sp.add_argument("--attachments", default=None, help="JSON file: {asset_id: [attachment points]}")
    sp.set_defaults(func=cmd_schema)

    sp = sub.add_parser("validate", help="validate schema JSON file or directory")
    sp.add_argument("path")
    sp.set_defaults(func=cmd_validate)

    sp = sub.add_parser("meta", help="build bilingual SEO metadata + JSON-LD (3DModel, ItemList, FAQPage)")
    add_store_args(sp)
    sp.set_defaults(func=cmd_meta)

    sp = sub.add_parser("sitemap", help="generate/update sitemap.xml")
    add_store_args(sp)
    sp.add_argument("--sitemap-existing", default=None)
    sp.add_argument("--post-url", default=None)
    sp.add_argument("--sitemap-all-catalog", action="store_true")
    sp.set_defaults(func=cmd_sitemap)

    sp = sub.add_parser("post", help="build Blogger post HTML package")
    add_store_args(sp)
    sp.set_defaults(func=cmd_post)

    sp = sub.add_parser("promo", help="build thumbnails, Pinterest pins/plan and X collage/post files")
    add_store_args(sp)
    sp.add_argument("--previews-dir", default=None)
    sp.add_argument("--cache-dir", default=None)
    sp.add_argument("--no-download", action="store_true")
    sp.add_argument("--publish-pinterest", action="store_true", help="use Pinterest API v5 (needs PINTEREST_ACCESS_TOKEN, PINTEREST_BOARD_ID)")
    sp.add_argument("--publish-x", action="store_true", help="post to X (needs X_API_KEY/X_API_SECRET/X_ACCESS_TOKEN/X_ACCESS_TOKEN_SECRET)")
    sp.set_defaults(func=cmd_promo)

    sp = sub.add_parser("api", help="merge catalog into api/v1/assets.json")
    sp.add_argument("--catalog", default=config.CATALOG_DEFAULT)
    sp.add_argument("--api-in", default=config.API_DEFAULT)
    sp.add_argument("--api-out", default="api_v1_assets.json")
    sp.add_argument("--site", default=config.DEFAULT_SITE)
    sp.add_argument("--as-of", default=None)
    sp.set_defaults(func=cmd_api)

    sp = sub.add_parser("tex2k", help="upscale 1024 PBR sets to 2K (+met/ao)")
    sp.add_argument("--src", required=True)
    sp.add_argument("--out", required=True)
    sp.add_argument("--sets", required=True, help="comma separated set names")
    sp.add_argument("--target", type=int, default=2048)
    sp.set_defaults(func=cmd_tex2k)

    sp = sub.add_parser("webp", help="convert rendered PNG views to WebP previews")
    sp.add_argument("--work", required=True)
    sp.add_argument("--out", required=True)
    sp.add_argument("--key", required=True)
    sp.add_argument("--title", required=True)
    sp.add_argument("--detail", required=True)
    sp.add_argument("--slug", default=None)
    sp.set_defaults(func=cmd_webp)

    sp = sub.add_parser("webglb", help="export web preview GLB from a .blend (bpy subprocess)")
    sp.add_argument("--blend", required=True)
    sp.add_argument("--out", required=True)
    sp.add_argument("--tex-px", type=int, default=640)
    sp.add_argument("--quality", type=int, default=62)
    sp.add_argument("--draco", action="store_true")
    sp.add_argument("--bpy-python", default=None)
    sp.set_defaults(func=cmd_webglb)

    sp = sub.add_parser("build-asset", help="run a p3lib-based model script in bpy (assetlib on PYTHONPATH)")
    sp.add_argument("--script", required=True, help="model script that calls p3lib.run(...)")
    sp.add_argument("--quick", action="store_true", help="pass --quick (preview renders only)")
    sp.add_argument("--script-args", nargs=argparse.REMAINDER, default=[], help="extra args passed to the script")
    sp.add_argument("--bpy-python", default=None)
    sp.add_argument("--timeout", type=int, default=900)
    sp.set_defaults(func=cmd_build_asset)

    sp = sub.add_parser("pipeline", help="run the whole pipeline (schema, meta/jsonld, sitemap, post, promo, api)")
    add_store_args(sp)
    sp.add_argument("--previews-dir", default=None)
    sp.add_argument("--cache-dir", default=None)
    sp.add_argument("--no-download", action="store_true")
    sp.add_argument("--attachments", default=None)
    sp.add_argument("--sitemap-existing", default=None)
    sp.add_argument("--post-url", default=None)
    sp.add_argument("--dry-run", action="store_true", help="generate every artifact locally; never publish externally")
    sp.set_defaults(func=cmd_pipeline)
    return p


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
