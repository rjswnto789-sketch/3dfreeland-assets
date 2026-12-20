"""Modular 3DFreeland asset standard schema: generator + validator.

Fields cover: 규격(dimensions) · 연결 지점(attachment_points) · 원점(origin) ·
축 방향(axes) · 재질(materials) · 폴리곤 수(polygons) · 충돌 정보(collision) ·
라이선스(license).
"""
import math
import os
import re

from . import config
from .loader import write_json

SCHEMA_VERSION = "1.0.0"
ASSET_SCHEMA_ID = "3dfreeland.asset/1.0"
ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
PBR_MAPS = list(config.PBR_MAPS)


def _num(v, nd=4):
    if v is None:
        return None
    try:
        return round(float(v), nd)
    except (TypeError, ValueError):
        return None


def standard_attachment_points(dims_m):
    """Floor-centred modular snap points derived from the bounding box (metres)."""
    if not dims_m:
        return [{
            "name": "origin_floor_center", "role": "base", "position_m": [0.0, 0.0, 0.0],
            "position_mm": [0, 0, 0], "normal": [0.0, 0.0, -1.0], "snap": "floor",
            "compatible": ["floor"],
        }]
    w = float(dims_m.get("x") or 0.0)
    d = float(dims_m.get("y") or 0.0)
    h = float(dims_m.get("z") or 0.0)
    raw = [
        ("origin_floor_center", "base", [0.0, 0.0, 0.0], [0.0, 0.0, -1.0], "floor", ["floor"]),
        ("top_center", "ceiling", [0.0, 0.0, h], [0.0, 0.0, 1.0], "ceiling", ["ceiling", "stack_top"]),
        ("front_center", "front", [0.0, -d / 2.0, h / 2.0], [0.0, -1.0, 0.0], "face", ["face", "wall_front"]),
        ("back_center", "back", [0.0, d / 2.0, h / 2.0], [0.0, 1.0, 0.0], "face", ["face", "wall_back"]),
        ("left_center", "left", [-w / 2.0, 0.0, h / 2.0], [-1.0, 0.0, 0.0], "face", ["face", "module_left"]),
        ("right_center", "right", [w / 2.0, 0.0, h / 2.0], [1.0, 0.0, 0.0], "face", ["face", "module_right"]),
    ]
    return [_point(n, r, p, nm, s, c) for n, r, p, nm, s, c in raw]


def _point(name, role, pos_m, normal, snap, compatible):
    return {
        "name": name,
        "role": role,
        "position_m": [_num(pos_m[0], 4), _num(pos_m[1], 4), _num(pos_m[2], 4)],
        "position_mm": [int(round(pos_m[0] * 1000)), int(round(pos_m[1] * 1000)), int(round(pos_m[2] * 1000))],
        "normal": [_num(normal[0], 4), _num(normal[1], 4), _num(normal[2], 4)],
        "snap": snap,
        "compatible": compatible,
    }


def normalize_attachment(entry, index=0):
    """Accept a user-supplied attachment entry (metres) and normalise it."""
    pos = entry.get("position_m") or entry.get("position") or [0, 0, 0]
    pos = [float(x) for x in pos]
    normal = entry.get("normal") or [0, 0, 1]
    normal = [float(x) for x in normal]
    return _point(
        entry.get("name") or "attachment_%02d" % index,
        entry.get("role") or "custom",
        pos, normal,
        entry.get("snap", "custom") if isinstance(entry.get("snap", "custom"), str) else ("snap" if entry.get("snap") else "custom"),
        entry.get("compatible") or ["custom"],
    )


def build_asset_schema(rec, site=None, repo=None, attachments=None, now=None):
    site = (site or config.DEFAULT_SITE).rstrip("/")
    repo = (repo or config.DEFAULT_REPO).rstrip("/")
    sp = rec.get("specs", {})
    dims_m = sp.get("dimensions_m") or {}
    dims_mm = sp.get("dimensions_mm") or []
    if not dims_mm and dims_m:
        dims_mm = [int(round((dims_m.get(k) or 0) * 1000)) for k in ("x", "y", "z")]
    if dims_m and not all(k in dims_m for k in ("x", "y", "z")):
        dims_m = None
    w = (dims_m or {}).get("x")
    d = (dims_m or {}).get("y")
    h = (dims_m or {}).get("z")

    lic = rec.get("license", {})
    api_lic = (rec.get("api_raw") or {}).get("license") or {}
    page_url = rec.get("page_url") or site + "/model/" + rec["id"]
    license_block = {
        "id": lic.get("id") or config.LICENSE_ID,
        "url": lic.get("url") or config.LICENSE_URL,
        "commercial_use": bool(api_lic.get("commercial", True)),
        "redistribution": bool(api_lic.get("redistribution", True)),
        "modification": True,
        "attribution_required": True,
        "attribution_text": '"%s (%s)" by %s — %s · %s' % (rec["name"]["ko"], rec["name"]["en"], lic.get("author") or config.AUTHOR, lic.get("id") or config.LICENSE_ID, page_url),
        "attribution": "3DFreeland — %s/" % config.DEFAULT_BLOG,
        "author": lic.get("author") or config.AUTHOR,
    }

    tex_sets = list(sp.get("texture_sets") or [])
    materials = {
        "count": sp.get("materials"),
        "pbr": True if tex_sets or sp.get("texture_resolution") else False,
        "texture_sets": tex_sets,
        "texture_sets_count": sp.get("texture_sets_count", len(tex_sets) or None),
        "texture_resolution": sp.get("texture_resolution") or "2K",
        "pbr_maps": PBR_MAPS if (tex_sets or sp.get("texture_resolution")) else [],
        "quality": sp.get("quality") or "",
    }

    att_points = standard_attachment_points(dims_m)
    custom = attachments or []
    for i, entry in enumerate(custom):
        att_points.append(normalize_attachment(entry, i + 1))

    files = []
    for f in rec.get("files", []):
        files.append({
            "filename": f.get("filename"),
            "format": f.get("format"),
            "bytes": f.get("size", f.get("bytes")),
            "sha256": f.get("sha256"),
            "url": f.get("url"),
            "description": f.get("description", ""),
        })
    glb = None
    for f in files:
        if str(f.get("format", "")).upper() == "GLB" and f.get("url"):
            glb = {"type": "glb", "filename": f["filename"], "url": f["url"], "bytes": f["bytes"], "sha256": f["sha256"]}
            break
    download = {"glb": glb, "web_glb_url": rec.get("web_glb_url") or None, "page_url": rec.get("page_url") or site + "/model/" + rec["id"]}

    rel = rec.get("release") or {}
    source = {
        "page_url": rec.get("page_url") or site + "/model/" + rec["id"],
        "repo": repo,
        "release_tag": rel.get("tag"),
        "release_url": rel.get("url"),
        "release_title": rel.get("title"),
        "published_at": rel.get("published_at"),
        "in_catalog": rec.get("in_catalog", False),
        "in_api": rec.get("in_api", False),
        "files": files,
    }

    collision = {
        "type": "none",
        "shipped": False,
        "recommended_shape": "box" if dims_m else "convex_hull",
        "box_dimensions_m": {"x": w, "y": d, "z": h} if dims_m else None,
        "box_center_m": [0.0, 0.0, _num((h or 0) / 2.0)],
        "recommended_for_engines": ["box", "convex_hull"],
        "note": "충돌 메시는 배포 파일에 포함되지 않는 정적 메시입니다. 엔진(Unity·Unreal·three.js)에서 박스 또는 컨벡스 헐로 자동 생성하세요.",
    }

    doc = {
        "schema_version": SCHEMA_VERSION,
        "asset_schema": ASSET_SCHEMA_ID,
        "id": rec["id"],
        "name": {"ko": rec["name"]["ko"], "en": rec["name"]["en"]},
        "category": dict(rec["category"]),
        "description": {"ko": rec["description"].get("ko", ""), "en": rec["description"].get("en", "")},
        "tags": list(rec.get("tags", [])),
        "license": license_block,
        "specs": {
            "units": "m",
            "dimensions_m": {"x": w, "y": d, "z": h} if dims_m else None,
            "dimensions_mm": dims_mm if len(dims_mm) == 3 else None,
            "polygons": {
                "triangles": sp.get("triangles"),
                "vertices": sp.get("vertices"),
                "meshes": sp.get("objects"),
                "materials": sp.get("materials"),
            },
            "materials": materials,
            "rigged": bool(sp.get("rigged")),
            "animations": list(sp.get("animations") or []),
        },
        "coordinate_system": {
            "units": "m",
            "up_axis": "Z",
            "forward_axis": "-Y",
            "right_axis": "+X",
            "handedness": "right",
            "gltf_up_axis": "Y",
            "origin": "floor_center",
            "origin_m": [0.0, 0.0, 0.0],
            "floor_z_m": 0.0,
            "note": "원점은 바닥(z=0) 중앙입니다. Blender Z-up · 정면 -Y · 미터 단위이며, GLB/glTF는 Y-up으로 변환되어 저장됩니다.",
        },
        "attachment_points": att_points,
        "modular": {
            "pivot": "origin_floor_center",
            "grid_m": 0.5,
            "footprint_m": [w, d] if dims_m else None,
            "height_m": h,
            "snap_point_names": [p["name"] for p in att_points if p.get("snap") != "custom"],
            "custom_point_names": [p["name"] for p in att_points if p.get("snap") == "custom"],
            "tileable": bool(dims_m and w and d and abs((w / 0.5) - round(w / 0.5)) < 0.05 and abs((d / 0.5) - round(d / 0.5)) < 0.05),
        },
        "collision": collision,
        "formats": list(rec.get("formats") or []),
        "download": download,
        "source": source,
        "quality_score": rec.get("quality_score"),
        "updated_at": rec.get("updated_at") or now or "",
    }
    return doc


def validate_asset_schema(doc):
    """Return (errors, warnings) lists for one standard schema document."""
    errors, warnings = [], []
    if not isinstance(doc, dict):
        return ["schema document must be a JSON object"], []
    required = ["schema_version", "asset_schema", "id", "name", "category", "license", "specs",
                "coordinate_system", "attachment_points", "collision", "formats", "source", "modular"]
    for key in required:
        if key not in doc:
            errors.append("missing required field: %s" % key)
    if doc.get("schema_version") != SCHEMA_VERSION:
        warnings.append("schema_version %r != toolkit %r" % (doc.get("schema_version"), SCHEMA_VERSION))
    if doc.get("asset_schema") and doc.get("asset_schema") != ASSET_SCHEMA_ID:
        warnings.append("asset_schema %r != %r" % (doc.get("asset_schema"), ASSET_SCHEMA_ID))
    aid = doc.get("id")
    if not isinstance(aid, str) or not ID_RE.match(aid or ""):
        errors.append("id must match %s" % ID_RE.pattern)
    name = doc.get("name") or {}
    for lang in ("ko", "en"):
        if not isinstance(name.get(lang), str) or not name.get(lang, "").strip():
            errors.append("name.%s must be a non-empty string" % lang)
    category = doc.get("category") or {}
    for k in ("id", "ko", "en"):
        if not isinstance(category.get(k), str) or not category.get(k, "").strip():
            errors.append("category.%s must be a non-empty string" % k)

    lic = doc.get("license") or {}
    if not lic.get("id"):
        errors.append("license.id is required")
    if not isinstance(lic.get("url"), str) or not lic.get("url", "").startswith(("http://", "https://")):
        errors.append("license.url must be an http(s) URL")
    if lic.get("commercial_use") is not True:
        warnings.append("license.commercial_use is not true")

    specs = doc.get("specs") or {}
    dims_m = specs.get("dimensions_m")
    dims_mm = specs.get("dimensions_mm")
    if dims_m:
        for k in ("x", "y", "z"):
            v = dims_m.get(k)
            if not isinstance(v, (int, float)) or not math.isfinite(v) or v <= 0:
                errors.append("specs.dimensions_m.%s must be a positive number" % k)
    else:
        warnings.append("specs.dimensions_m is missing")
    if dims_m and dims_mm:
        if not (isinstance(dims_mm, list) and len(dims_mm) == 3):
            errors.append("specs.dimensions_mm must be [w, h, d]")
        else:
            for k, mm in zip(("x", "y", "z"), dims_mm):
                if abs((dims_m.get(k) or 0) * 1000 - mm) > 2:
                    errors.append("specs.dimensions_m.%s*m != dimensions_mm (%s vs %s)" % (k, dims_m.get(k), mm))
    polys = specs.get("polygons") or {}
    tri = polys.get("triangles")
    if tri is None:
        warnings.append("specs.polygons.triangles is missing")
    elif not isinstance(tri, int) or tri < 0:
        errors.append("specs.polygons.triangles must be a non-negative integer")
    elif tri == 0:
        warnings.append("specs.polygons.triangles is 0")
    mats = specs.get("materials") or {}
    cnt = mats.get("count")
    if cnt is not None and (not isinstance(cnt, int) or cnt < 0):
        errors.append("specs.materials.count must be a non-negative integer")
    if mats.get("pbr") and not mats.get("pbr_maps"):
        warnings.append("specs.materials.pbr is true but pbr_maps is empty")

    cs = doc.get("coordinate_system") or {}
    if cs.get("up_axis") not in ("Z", "Y"):
        errors.append("coordinate_system.up_axis must be Z or Y")
    if cs.get("forward_axis") not in ("-Y", "+Y", "-X", "+X", "-Z", "+Z"):
        errors.append("coordinate_system.forward_axis is invalid")
    if cs.get("units") != "m":
        errors.append("coordinate_system.units must be 'm'")
    if cs.get("origin") != "floor_center":
        warnings.append("coordinate_system.origin is %r (expected floor_center)" % cs.get("origin"))

    atts = doc.get("attachment_points")
    if not isinstance(atts, list) or not atts:
        errors.append("attachment_points must be a non-empty list")
    else:
        seen = set()
        for i, p in enumerate(atts):
            if not isinstance(p, dict):
                errors.append("attachment_points[%d] must be an object" % i)
                continue
            nm = p.get("name")
            if not nm:
                errors.append("attachment_points[%d].name is required" % i)
            elif nm in seen:
                errors.append("duplicate attachment point name: %s" % nm)
            seen.add(nm)
            pos = p.get("position_m")
            if not (isinstance(pos, list) and len(pos) == 3 and all(isinstance(v, (int, float)) and math.isfinite(v) for v in pos)):
                errors.append("attachment_points[%d].position_m must be 3 numbers" % i)
            nrm = p.get("normal")
            if not (isinstance(nrm, list) and len(nrm) == 3 and all(isinstance(v, (int, float)) and math.isfinite(v) for v in nrm)):
                errors.append("attachment_points[%d].normal must be 3 numbers" % i)
            elif abs(math.sqrt(sum(v * v for v in nrm)) - 1.0) > 1e-2:
                warnings.append("attachment_points[%d].normal is not unit length" % i)
        origin = next((p for p in atts if isinstance(p, dict) and p.get("name") == "origin_floor_center"), None)
        if origin is None:
            errors.append("attachment_points must include origin_floor_center")
        elif origin.get("position_m") != [0.0, 0.0, 0.0]:
            errors.append("origin_floor_center must sit at [0, 0, 0]")

    col = doc.get("collision") or {}
    if col.get("type") not in ("none", "box", "convex_hull", "mesh"):
        errors.append("collision.type must be none|box|convex_hull|mesh")
    if not col.get("note"):
        warnings.append("collision.note is empty")

    fmts = doc.get("formats")
    if not isinstance(fmts, list) or not fmts:
        errors.append("formats must be a non-empty list")
    src = doc.get("source") or {}
    if not isinstance(src.get("page_url"), str) or not src.get("page_url", "").startswith(("http://", "https://")):
        errors.append("source.page_url must be an http(s) URL")
    if not src.get("release_tag"):
        warnings.append("source.release_tag is missing")
    dl = doc.get("download") or {}
    glb = dl.get("glb")
    if glb:
        if not str(glb.get("url", "")).startswith(("http://", "https://")):
            errors.append("download.glb.url must be an http(s) URL")
        if glb.get("bytes") is not None and (not isinstance(glb.get("bytes"), int) or glb.get("bytes") <= 0):
            errors.append("download.glb.bytes must be a positive integer")
    else:
        warnings.append("download.glb is missing (no direct GLB in release)")
    return errors, warnings


def generate_schemas(store, ids, out_dir=None, attachments_by_id=None, now=None):
    """Build schema docs for ids; optionally write schema/<id>.json + schema/index.json."""
    docs = []
    results = []
    for aid in ids:
        rec = store.record(aid)
        att = (attachments_by_id or {}).get(aid)
        doc = build_asset_schema(rec, site=store.site, repo=store.repo, attachments=att, now=now)
        errors, warnings = validate_asset_schema(doc)
        docs.append(doc)
        results.append({"id": aid, "ok": not errors, "errors": errors, "warnings": warnings})
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
        for doc, res in zip(docs, results):
            write_json(os.path.join(out_dir, doc["id"] + ".json"), doc)
        write_json(os.path.join(out_dir, "index.json"), {
            "schema_version": SCHEMA_VERSION,
            "asset_schema": ASSET_SCHEMA_ID,
            "generated_at": now or "",
            "count": len(docs),
            "ok": all(r["ok"] for r in results),
            "assets": results,
        })
    return docs, results


def validate_schema_path(path):
    """Validate a schema JSON file or every *.json (except index.json) in a folder."""
    import json
    report = []
    files = []
    if os.path.isdir(path):
        for fn in sorted(os.listdir(path)):
            if fn.endswith(".json") and fn != "index.json":
                files.append(os.path.join(path, fn))
    else:
        files = [path]
    for fp in files:
        try:
            with open(fp, "r", encoding="utf-8") as f:
                doc = json.load(f)
        except Exception as exc:
            report.append({"file": os.path.basename(fp), "ok": False, "errors": ["invalid JSON: %s" % exc], "warnings": []})
            continue
        errors, warnings = validate_asset_schema(doc)
        report.append({"file": os.path.basename(fp), "id": doc.get("id") if isinstance(doc, dict) else None,
                       "ok": not errors, "errors": errors, "warnings": warnings})
    return report
