"""Sync catalog/assets.json into api/v1/assets.json (reused from build_api.py).

- Existing API entries keep their live-only fields (preview.image_url,
  web_glb_url, tags, Korean descriptions, vertices, quality).
- New catalog assets get a complete API entry built from catalog data.
- Non-catalog entries (community models) are preserved.
- Top-level counts / categories / generated_at are refreshed.
"""
import collections
import copy
import datetime
import json
import re

from . import config
from .loader import load_json, write_json

CATS_BY_KO = {}
for _c in config.CATEGORY_MAP.values():
    CATS_BY_KO.setdefault(_c["ko"], _c)

FORMATS7 = ["GLB", "GLTF", "BLEND", "FBX", "OBJ", "STL", "TEXTURE_2K"]
USECASES = [
    ("mobile-game", "모바일 게임", "Mobile game"),
    ("pc-game", "PC·콘솔 게임", "PC / console game"),
    ("web", "웹 · WebGL", "Web / WebGL"),
    ("vr-ar", "VR / AR", "VR / AR"),
    ("archviz", "건축 시각화", "Archviz"),
    ("render", "렌더링 · 시네마틱", "Rendering / cinematic"),
    ("3d-printing", "3D 프린팅", "3D printing"),
]
DEFAULT_NOTE = "GitHub Releases 파일과 web_glb_url은 로그인 없이 바로 내려받을 수 있습니다. 원본 7종 포맷이 필요하면 github_release_url에서 받으세요."


def api_category(cat_ko, cat_id=None):
    c = CATS_BY_KO.get(cat_ko)
    if c:
        return {"id": c["id"], "ko": c["ko"], "en": c["en"]}
    return config.category_info(cat_id or "props", cat_ko)


def quality(asset):
    """Same 0-100 quality score formula as build_api.py."""
    ts = asset["specs"]["texture_sets_count"]
    materials = asset["specs"]["materials"] or 0
    if ts is None:
        ts = min(materials, 12) if asset["specs"]["texture_resolution"] != "none" else 0
    if ts >= 12:
        qp = 30
    elif ts >= 8:
        qp = 27
    elif ts >= 5:
        qp = 23
    elif ts >= 3:
        qp = 19
    elif ts >= 1:
        qp = 14
    else:
        qp = 5
    tri = asset["specs"]["triangles"] or 0
    if tri >= 100000:
        qm = 25
    elif tri >= 50000:
        qm = 22
    elif tri >= 20000:
        qm = 18
    elif tri >= 8000:
        qm = 14
    elif tri >= 2000:
        qm = 10
    else:
        qm = 6
    qr = {"2K": 20, "1024": 16, "512": 9, "none": 4}.get(asset["specs"]["texture_resolution"], 4)
    qc = 0
    if asset["download"].get("has_full_release_7"):
        qc += 12
    elif asset["formats"].get("has_zip"):
        qc += 6
    elif "GLB" in asset["formats"]["list"]:
        qc += 3
    if asset.get("_verified"):
        qc += 5
    if asset.get("_has_preview"):
        qc += 3
    if len(asset.get("descriptions", {}).get("ko", "")) >= 250:
        qc += 3
    if asset["specs"].get("rigged") or (asset["specs"].get("animations") or []):
        qc += 2
    elif asset.get("_gallery_count", 0) >= 3:
        qc += 2
    qc = min(qc, 25)
    return {
        "score": int(max(0, min(100, qp + qm + qr + qc))),
        "breakdown": {"pbr_texture": qp, "mesh_density": qm, "texture_resolution": qr, "completeness": qc},
        "max": {"pbr_texture": 30, "mesh_density": 25, "texture_resolution": 20, "completeness": 25},
    }


def usecase_scores(asset):
    """Same use-case scoring formula as build_api.py."""
    s = asset["specs"]
    tri = s["triangles"] or 0
    res = s["texture_resolution"]
    cat = asset["category"]["id"]
    rigged = bool(s.get("rigged")) or bool(s.get("animations"))
    if tri <= 30000:
        v = 100
    elif tri <= 50000:
        v = 88
    elif tri <= 80000:
        v = 68
    elif tri <= 150000:
        v = 45
    elif tri <= 300000:
        v = 25
    else:
        v = 8
    if tri >= 100000:
        pg = 100
    elif tri >= 50000:
        pg = 95
    elif tri >= 20000:
        pg = 85
    elif tri >= 8000:
        pg = 72
    elif tri >= 2000:
        pg = 60
    else:
        pg = 50
    if tri <= 60000:
        w = 95
    elif tri <= 120000:
        w = 80
    elif tri <= 250000:
        w = 60
    elif tri <= 600000:
        w = 40
    else:
        w = 22
    size = asset.get("_web_bytes")
    if size:
        if size <= 3000000:
            w += 5
        elif size > 12000000:
            w -= 15
        elif size > 6000000:
            w -= 5
    w = max(0, min(100, w))
    if tri <= 100000:
        vr = 95
    elif tri <= 200000:
        vr = 82
    elif tri <= 400000:
        vr = 62
    else:
        vr = 38
    base = {"architecture": 92, "architecture-urban": 92, "furniture": 90, "props": 85, "nature": 70,
            "sci-fi": 62, "game-props": 62, "characters": 50}.get(cat, 70)
    av = min(100, base + (3 if tri >= 50000 else 0) + (5 if res == "2K" else 0))
    if tri >= 80000:
        r = 95
    elif tri >= 30000:
        r = 82
    elif tri >= 8000:
        r = 68
    else:
        r = 55
    if res == "2K":
        r += 5
    elif res in ("512", "none"):
        r -= 10
    if (s["texture_sets_count"] or 0) >= 8:
        r += 3
    r = max(0, min(100, r))
    if asset["formats"].get("has_stl"):
        pr = 95
    elif asset["formats"].get("has_zip") and not rigged:
        pr = 55
    else:
        pr = 40
    if rigged:
        pr = min(pr, 20)
    return {"mobile-game": int(v), "pc-game": int(pg), "web": int(w), "vr-ar": int(vr),
            "archviz": int(av), "render": int(r), "3d-printing": int(pr)}


def _res_label(tres):
    if isinstance(tres, dict) and tres:
        mx = max([v for v in tres.values() if isinstance(v, int)] or [0])
        return "2K" if mx >= 2048 else ("1024" if mx >= 1024 else "512")
    if isinstance(tres, str) and tres:
        return tres
    return "2K"


def _en_description(en_title, cat_en, dims, tri, meshes, materials, res, fmts, lic, page):
    dim_txt = ("%.3f × %.3f × %.3f m (X width × Y depth × Z height)" % (dims["x"], dims["y"], dims["z"])) if dims else "dimensions not published"
    return ("%s — free 3D model from 3DFreeland. Category: %s. Dimensions: %s. Triangles: %s%s. Materials: %s. "
            "Texture: %s. Formats: %s. License: %s. Author: 최건주 (3DFreeland). Source: %s"
            % (en_title, cat_en, dim_txt, ("{:,}".format(tri) if tri else "n/a"),
               (", {:,} meshes".format(meshes) if meshes else ""), (materials if materials else "n/a"),
               (res if res != "none" else "procedural / solid"), ", ".join(fmts), lic, page))


def build_entry_from_catalog(c, site, now):
    """Build a fresh api/v1/assets.json entry from one catalog/assets.json asset."""
    cs = c.get("specs", {})
    mm = cs.get("dimensions_mm") or []
    dims = {"x": round(mm[0] / 1000.0, 3), "y": round(mm[1] / 1000.0, 3), "z": round(mm[2] / 1000.0, 3)} if len(mm) == 3 else None
    cat_ko = c.get("category_ko") or config.category_info(c.get("category")).get("ko", "소품")
    cat = api_category(cat_ko, c.get("category"))
    tsets = cs.get("texture_sets") or []
    res = _res_label(cs.get("texture_resolution"))
    lic = c.get("license") or config.LICENSE_ID
    page = c.get("source_page") or (site + "/model/" + c["id"])
    fmts = list(FORMATS7)
    gh_files = [{"format": f.get("format"), "filename": f.get("filename"), "bytes": f.get("size"),
                 "sha256": f.get("sha256"), "url": f.get("url"), "description": f.get("description", "")}
                for f in c.get("files", [])]
    rel = c.get("release") or {}
    en_title = c["name"]["en"]
    entry = {
        "id": c["id"],
        "titles": {"ko": c["name"]["ko"], "en": en_title},
        "descriptions": {
            "ko": c.get("description", ""),
            "en": _en_description(en_title, cat["en"], dims, cs.get("triangles") or 0, cs.get("objects"), cs.get("materials"),
                                  res, fmts, lic, page),
            "en_generated": True,
        },
        "category": cat,
        "tags": c.get("tags") or [],
        "license": {"id": lic, "url": c.get("license_url") or config.LICENSE_URL, "attribution": "3DFreeland",
                    "commercial": True, "redistribution": True, "rightsVerified": True},
        "author": c.get("author") or config.AUTHOR,
        "specs": {
            "dimensions_m": dims, "dimensions_source": "catalog_release_spec", "units": "meter",
            "axes": "X = width, Y = depth, Z = height (Blender Z-up)",
            "triangles": cs.get("triangles"), "vertices": None, "meshes": cs.get("objects"), "objects": None,
            "materials": cs.get("materials"), "rigged": False, "animations": [],
            "texture_sets_count": len(tsets) if tsets else None, "texture_sets": tsets or None,
            "texture_resolution": res, "texture_note": (cs.get("quality") or "")[:400], "web_glb_bytes": None,
        },
        "formats": {"list": fmts, "has_stl": True, "has_zip": True, "has_full_release_7": True, "extras": ["MTL", "COMPLETE"]},
        "download": {
            "page_url": page, "web_glb_url": None,
            "github_release": {"tag": rel.get("tag"), "url": rel.get("url"), "title": rel.get("title"), "published_at": rel.get("published_at")} if rel else None,
            "github_release_url": rel.get("url"),
            "github_files": gh_files, "has_full_release_7": True, "direct_link_note": DEFAULT_NOTE,
        },
        "preview": {"image_url": "", "viewer_url": ""},
        "source": {"live_site": False, "github_catalog": True, "community": False},
        "updated_at": (c.get("updated_at") or now or "")[:10],
        "_verified": True, "_has_preview": False, "_gallery_count": len(c.get("previews") or []), "_web_bytes": None,
    }
    entry["quality"] = quality(entry)
    us = usecase_scores(entry)
    entry["usecase_scores"] = us
    entry["usecases"] = [k for k, v in us.items() if v >= 70] or [max(us, key=us.get)]
    for k in ("_verified", "_has_preview", "_gallery_count", "_web_bytes"):
        entry.pop(k, None)
    return entry


def _catalog_fingerprint(c):
    files = [[f.get("filename"), f.get("sha256")] for f in c.get("files", [])]
    cs = c.get("specs", {})
    rel = c.get("release") or {}
    # Dimensions and material count are intentionally excluded: live entries use
    # glb_bounds dimensions and live material counts, which can differ from the
    # nominal catalog values by a few mm / materials.
    return json.dumps({"name": c.get("name"), "tri": cs.get("triangles"),
                       "ts": cs.get("texture_sets"), "files": files,
                       "tag": rel.get("tag"), "rel_url": rel.get("url")}, sort_keys=True, ensure_ascii=False)


def _entry_fingerprint(e):
    nd_release = e.get("download", {}).get("github_release") or {}
    files = [[f.get("filename"), f.get("sha256")] for f in e.get("download", {}).get("github_files", [])]
    return json.dumps({"name": e.get("titles"), "tri": e["specs"].get("triangles"),
                       "ts": e["specs"].get("texture_sets"), "files": files,
                       "tag": nd_release.get("tag"), "rel_url": nd_release.get("url")},
                      sort_keys=True, ensure_ascii=False)


def _refresh_counts(api_doc):
    assets = api_doc["assets"]
    by_cat = collections.Counter(a["category"]["ko"] for a in assets)
    by_lic = collections.Counter(a["license"]["id"] for a in assets)
    by_uc = {k: sum(1 for a in assets if k in (a.get("usecases") or [])) for k, _, _ in USECASES}
    api_doc["counts"] = {
        "total": len(assets),
        "by_category": dict(by_cat),
        "by_license": dict(by_lic),
        "by_usecase": by_uc,
        "with_github_release_7formats": sum(1 for a in assets if (a.get("download") or {}).get("github_release")),
        "with_dimensions": sum(1 for a in assets if (a.get("specs") or {}).get("dimensions_m")),
    }
    cats = api_doc.get("categories") or []
    seen = set()
    for cat in cats:
        cat["count"] = by_cat.get(cat["ko"], 0)
        seen.add(cat["ko"])
    for ko, cnt in by_cat.items():
        if ko not in seen:
            ci = api_category(ko)
            cats.append({"id": ci["id"], "ko": ko, "en": ci["en"], "count": cnt})
    api_doc["categories"] = cats
    return api_doc


def merge_catalog_into_api(api_doc, catalog_doc, site=None, now=None):
    site = (site or config.DEFAULT_SITE).rstrip("/")
    now = now or datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    new_doc = copy.deepcopy(api_doc)
    assets = new_doc.setdefault("assets", [])
    by_id = {a["id"]: a for a in assets}
    stats = {"added": 0, "updated": 0, "unchanged": 0, "external_preserved": 0, "total": 0}
    catalog_ids = set()
    for c in catalog_doc.get("assets", []):
        aid = c["id"]
        catalog_ids.add(aid)
        ex = by_id.get(aid)
        if ex is None:
            entry = build_entry_from_catalog(c, site, now)
            assets.append(entry)
            by_id[aid] = entry
            stats["added"] += 1
            continue
        same = _entry_fingerprint(ex) == _catalog_fingerprint(c)
        if same:
            # fill only a missing dimensions block from catalog (never override glb_bounds)
            if not (ex.get("specs") or {}).get("dimensions_m"):
                mm0 = (c.get("specs") or {}).get("dimensions_mm") or []
                if len(mm0) == 3:
                    ex["specs"]["dimensions_m"] = {"x": round(mm0[0] / 1000.0, 3), "y": round(mm0[1] / 1000.0, 3), "z": round(mm0[2] / 1000.0, 3)}
                    ex["specs"]["dimensions_source"] = "catalog_release_spec"
                    stats["updated"] += 1
                    continue
            stats["unchanged"] += 1
            continue
        # update source-of-truth fields from catalog, keep live-only fields
        cs = c.get("specs", {})
        mm = cs.get("dimensions_mm") or []
        dims = {"x": round(mm[0] / 1000.0, 3), "y": round(mm[1] / 1000.0, 3), "z": round(mm[2] / 1000.0, 3)} if len(mm) == 3 else ex["specs"].get("dimensions_m")
        cat_ko = c.get("category_ko") or config.category_info(c.get("category")).get("ko", "소품")
        ex["titles"] = {"ko": c["name"]["ko"], "en": c["name"]["en"]}
        ex["category"] = api_category(cat_ko, c.get("category"))
        ex["license"].update({"id": c.get("license") or config.LICENSE_ID, "url": c.get("license_url") or config.LICENSE_URL})
        ex["author"] = c.get("author") or ex.get("author")
        tsets = cs.get("texture_sets") or []
        ex["specs"].update({
            "dimensions_m": dims,
            "dimensions_source": ex["specs"].get("dimensions_source") if ex["specs"].get("dimensions_source") == "glb_bounds" else "catalog_release_spec",
            "triangles": cs.get("triangles"), "meshes": cs.get("objects"), "materials": cs.get("materials"),
            "texture_sets_count": len(tsets) if tsets else ex["specs"].get("texture_sets_count"),
            "texture_sets": tsets or ex["specs"].get("texture_sets"),
            "texture_resolution": _res_label(cs.get("texture_resolution")),
            "texture_note": (cs.get("quality") or ex["specs"].get("texture_note") or "")[:400],
        })
        ex["formats"] = {"list": list(FORMATS7), "has_stl": True, "has_zip": True, "has_full_release_7": True, "extras": ["MTL", "COMPLETE"]}
        rel = c.get("release") or {}
        dl = ex["download"]
        dl["github_release"] = {"tag": rel.get("tag"), "url": rel.get("url"), "title": rel.get("title"), "published_at": rel.get("published_at")} if rel else None
        dl["github_release_url"] = rel.get("url")
        dl["github_files"] = [{"format": f.get("format"), "filename": f.get("filename"), "bytes": f.get("size"),
                               "sha256": f.get("sha256"), "url": f.get("url"), "description": f.get("description", "")}
                              for f in c.get("files", [])]
        dl["has_full_release_7"] = True
        ex["source"]["github_catalog"] = True
        ex["updated_at"] = (c.get("updated_at") or ex.get("updated_at") or "")[:10]
        # recompute scoring with live-only helpers taken from existing entry
        tmp = copy.deepcopy(ex)
        tmp["_verified"] = True
        tmp["_has_preview"] = bool((ex.get("preview") or {}).get("image_url"))
        tmp["_gallery_count"] = 4 if ex["download"].get("has_full_release_7") else 0
        tmp["_web_bytes"] = ex["specs"].get("web_glb_bytes")
        ex["quality"] = quality(tmp)
        us = usecase_scores(tmp)
        ex["usecase_scores"] = us
        ex["usecases"] = [k for k, v in us.items() if v >= 70] or [max(us, key=us.get)]
        stats["updated"] += 1
    stats["external_preserved"] = sum(1 for a in assets if a["id"] not in catalog_ids)
    assets.sort(key=lambda x: (-((x.get("quality") or {}).get("score") or 0), -((x.get("specs") or {}).get("triangles") or 0), x["id"]))
    new_doc["generated_at"] = now
    _refresh_counts(new_doc)
    stats["total"] = len(assets)
    return new_doc, stats


def sync_api_files(catalog_path, api_in_path, api_out_path=None, site=None, now=None):
    api_doc = load_json(api_in_path)
    catalog_doc = load_json(catalog_path)
    new_doc, stats = merge_catalog_into_api(api_doc, catalog_doc, site=site, now=now)
    if api_out_path:
        write_json(api_out_path, new_doc, indent=1)
    return new_doc, stats
