# -*- coding: utf-8 -*-
"""3DFreeland Free 3D Assets — Blender add-on (4.x / 5.0).

N-panel (3D View > Sidebar > 3DFreeland):
  * keyword + category search over 3DFreeland's live public API
    (api/v1/assets.json) with offline cache fallback
  * thumbnail, bilingual metadata, polygons / specs, CC BY 4.0 license
  * one-click GLB import at the scene origin or the 3D cursor, aligned so the
    asset's floor sits at Z=0 (or the cursor Z) and its footprint centre is
    placed on the anchor's X/Y

Install: Edit > Preferences > Add-ons > Install from Disk... > choose
3dfreeland_blender_addon.zip (or 3dfreeland_blender_addon.py), then enable
"3DFreeland Free 3D Assets".
"""
import bpy

bl_info = {
    "name": "3DFreeland Free 3D Assets",
    "author": "3DFreeland (최건주)",
    "version": (1, 0, 0),
    "blender": (4, 0, 0),
    "location": "View3D > Sidebar (N) > 3DFreeland",
    "description": "Search 3DFreeland free CC BY 4.0 3D assets and import GLB in one click",
    "category": "3D View",
    "doc_url": "https://github.com/rjswnto789-sketch/3dfreeland-assets/tree/main/blender-addon",
    "tracker_url": "https://github.com/rjswnto789-sketch/3dfreeland-assets/issues",
}

import hashlib
import json
import os
import re
import tempfile
import time
import urllib.request
import webbrowser

from bpy.props import (BoolProperty, CollectionProperty, EnumProperty, IntProperty,
                       StringProperty)
from bpy.types import AddonPreferences, Operator, Panel, PropertyGroup, UIList
from mathutils import Matrix, Vector

ADDON_VERSION = "1.0.0"
DEFAULT_API_URL = "https://raw.githubusercontent.com/rjswnto789-sketch/3dfreeland-assets/main/api/v1/assets.json"
DEFAULT_SITE = "https://hanpan-free-assets.qlxmwhhihpalvhih.chatgpt.site"
REPO_URL = "https://github.com/rjswnto789-sketch/3dfreeland-assets"
LICENSE_URL = "https://creativecommons.org/licenses/by/4.0/"

# ------------------------------------------------------------------ state
_STATE = {
    "key": None,      # api_url the cached data belongs to
    "data": None,     # parsed assets.json dict
    "by_id": None,    # {id: asset}
    "source": "",     # network | cache | local_file | none
    "fetched_at": "",
    "error": "",
}
_THUMB_IMAGES = {}


def _log(msg):
    print("[3DFreeland] %s" % msg)


# --------------------------------------------------------------- settings
def _prefs(context=None):
    try:
        ctx = context or bpy.context
        return ctx.preferences.addons[__name__].preferences
    except Exception:
        return None


def _cache_dir(prefs=None):
    env = os.environ.get("DF_ADDON_CACHE")
    if env:
        os.makedirs(env, exist_ok=True)
        return env
    if prefs is not None:
        custom = getattr(prefs, "cache_dir", "")
        if custom:
            os.makedirs(custom, exist_ok=True)
            return custom
    try:
        path = bpy.utils.user_resource("CONFIG", path="3dfreeland_cache", create=True)
    except Exception:
        path = os.path.join(tempfile.gettempdir(), "3dfreeland_cache")
        os.makedirs(path, exist_ok=True)
    return path


def _user_agent():
    try:
        return "3DFreeland-Blender-Addon/%s (Blender %s)" % (ADDON_VERSION, bpy.app.version_string)
    except Exception:
        return "3DFreeland-Blender-Addon/%s" % ADDON_VERSION


def _http_get(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": _user_agent(), "Accept": "*/*"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read(), dict(resp.headers)


def _atomic_write(path, data):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = path + ".part"
    mode = "wb" if isinstance(data, (bytes, bytearray)) else "w"
    if mode == "wb":
        with open(tmp, "wb") as f:
            f.write(data)
    else:
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(data)
    os.replace(tmp, path)


def _now_iso():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


# --------------------------------------------------------- catalog loading
def load_catalog(api_url=DEFAULT_API_URL, force=False, offline=False, timeout=20, cache_dir=None):
    """Load api/v1/assets.json with on-disk cache and offline fallback.

    Returns the module-level state dict copy:
      data (dict), by_id, source (network|cache|local_file|none), fetched_at, error, count
    """
    cache_dir = cache_dir or _cache_dir()
    cache_file = os.path.join(cache_dir, "assets.json")
    meta_file = os.path.join(cache_dir, "assets.meta.json")
    if not force and _STATE["data"] is not None and _STATE["key"] == api_url:
        return dict(_STATE)
    error = ""
    raw = None
    source = "none"
    fetched_at = ""
    if not offline and api_url:
        if os.path.isfile(api_url):
            try:
                with open(api_url, "rb") as f:
                    raw = f.read()
                source = "local_file"
                fetched_at = _now_iso()
            except Exception as exc:
                error = str(exc)
        else:
            try:
                raw, _headers = _http_get(api_url, timeout=timeout)
                source = "network"
                fetched_at = _now_iso()
            except Exception as exc:
                error = str(exc)
                raw = None
    if raw is not None:
        try:
            data = json.loads(raw.decode("utf-8"))
            if not isinstance(data, dict) or not isinstance(data.get("assets"), list):
                raise ValueError("unexpected catalog format")
        except Exception as exc:
            error = "%s; %s" % (error, exc) if error else str(exc)
            raw = None
            source = "none"
    if raw is None:
        # offline cache fallback
        if os.path.isfile(cache_file):
            try:
                with open(cache_file, "rb") as f:
                    raw = f.read()
                data = json.loads(raw.decode("utf-8"))
                source = "cache"
                try:
                    with open(meta_file, "r", encoding="utf-8") as f:
                        meta = json.load(f)
                    fetched_at = meta.get("fetched_at", "")
                except Exception:
                    fetched_at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(os.path.getmtime(cache_file)))
            except Exception as exc:
                error = "%s; %s" % (error, exc) if error else str(exc)
                raw = None
        if raw is None:
            _STATE.update({"key": api_url, "data": {"assets": [], "categories": []}, "by_id": {},
                           "source": "none", "fetched_at": "", "error": error})
            return dict(_STATE)
    if source in ("network", "local_file") and os.path.isfile(api_url) is False:
        try:
            _atomic_write(cache_file, raw)
            _atomic_write(meta_file, json.dumps({"api_url": api_url, "fetched_at": fetched_at,
                                                  "count": len(data.get("assets", [])),
                                                  "addon_version": ADDON_VERSION}, ensure_ascii=False))
        except Exception as exc:
            _log("cache write warning: %s" % exc)
    elif source == "local_file":
        try:
            _atomic_write(cache_file, raw)
            _atomic_write(meta_file, json.dumps({"api_url": api_url, "fetched_at": fetched_at,
                                                  "count": len(data.get("assets", [])),
                                                  "addon_version": ADDON_VERSION}, ensure_ascii=False))
        except Exception as exc:
            _log("cache write warning: %s" % exc)
    by_id = {a.get("id"): a for a in data.get("assets", []) if isinstance(a, dict) and a.get("id")}
    _STATE.update({"key": api_url, "data": data, "by_id": by_id, "source": source,
                   "fetched_at": fetched_at, "error": error})
    return dict(_STATE)


def get_catalog_state(context=None, force=False, allow_network=False):
    prefs = _prefs(context)
    api_url = getattr(prefs, "api_url", DEFAULT_API_URL) if prefs else DEFAULT_API_URL
    timeout = getattr(prefs, "timeout", 20) if prefs else 20
    offline = getattr(prefs, "offline_only", False) if prefs else False
    cache_dir = _cache_dir(prefs)
    if _STATE["data"] is not None and _STATE["key"] == api_url and not force:
        return dict(_STATE)
    is_local = bool(api_url) and os.path.isfile(api_url)
    if not force and not allow_network and not is_local:
        # only read cache without touching the network (safe from draw calls)
        return load_catalog(api_url, force=False, offline=True, timeout=timeout, cache_dir=cache_dir)
    return load_catalog(api_url, force=force, offline=offline and not is_local, timeout=timeout, cache_dir=cache_dir)


# ------------------------------------------------------------------ search
def search_assets(data, query="", category="", limit=100, sort="relevance", max_triangles=None):
    assets = (data or {}).get("assets", []) if isinstance(data, dict) else []
    tokens = [t for t in re.split(r"[\s,]+", (query or "").strip().lower()) if t]
    cat_filter = (category or "").strip().lower()
    ranked = []
    for a in assets:
        cat = a.get("category") or {}
        if cat_filter and cat_filter not in ("all", "전체"):
            keys = {str(cat.get(k, "")).lower() for k in ("id", "ko", "en")}
            if cat_filter not in keys:
                continue
        specs = a.get("specs") or {}
        tri = specs.get("triangles") or 0
        if max_triangles is not None and tri > max_triangles:
            continue
        titles = a.get("titles") or {}
        ko = str(titles.get("ko", ""))
        en = str(titles.get("en", ""))
        desc = a.get("descriptions") or {}
        dko = str(desc.get("ko", ""))
        den = str(desc.get("en", ""))
        tags = [str(t) for t in (a.get("tags") or [])]
        hay_title = ("%s %s %s" % (ko, en, a.get("id", ""))).lower()
        hay_tags = " ".join(tags).lower()
        hay_cat = " ".join(str(cat.get(k, "")) for k in ("id", "ko", "en")).lower()
        hay_desc = ("%s %s" % (dko, den)).lower()
        score = 0
        if tokens:
            ok = True
            for t in tokens:
                if t in hay_title:
                    score += 10
                elif t in hay_tags:
                    score += 6
                elif t in hay_cat:
                    score += 5
                elif t in hay_desc:
                    score += 2
                else:
                    ok = False
                    break
            if not ok:
                continue
            whole = " ".join(tokens)
            if whole in hay_title:
                score += 8
            if whole == ko.lower() or whole == en.lower():
                score += 10
            if any(whole == t.lower() for t in tags):
                score += 4
        else:
            score = 1
        ranked.append((score, tri, a))
    if sort == "triangles_asc":
        ranked.sort(key=lambda r: (r[1], -r[0], r[2].get("id", "")))
    elif sort == "triangles_desc":
        ranked.sort(key=lambda r: (-r[1], -r[0], r[2].get("id", "")))
    elif sort == "name":
        ranked.sort(key=lambda r: (str((r[2].get("titles") or {}).get("ko", "")), r[2].get("id", "")))
    else:
        ranked.sort(key=lambda r: (-r[0], -int(((r[2].get("quality") or {}).get("score")) or 0), -r[1], r[2].get("id", "")))
    return [r[2] for r in ranked[:max(1, int(limit))]]


def get_asset(data, asset_id):
    for a in (data or {}).get("assets", []):
        if a.get("id") == asset_id:
            return a
    return None


def pick_glb(asset):
    dl = (asset or {}).get("download") or {}
    for f in dl.get("github_files") or []:
        if str(f.get("format", "")).upper() == "GLB" and f.get("url"):
            return {"url": f["url"], "filename": f.get("filename") or (asset.get("id", "model") + ".glb"),
                    "bytes": f.get("bytes"), "sha256": f.get("sha256")}
    web = dl.get("web_glb_url")
    if web:
        return {"url": web, "filename": asset.get("id", "model") + ".glb", "bytes": None, "sha256": None}
    return None


def pick_preview_url(asset):
    return ((asset or {}).get("preview") or {}).get("image_url") or ""


def format_bytes(n):
    try:
        n = float(n)
    except (TypeError, ValueError):
        return "-"
    if n >= 1048576:
        return "%.1f MiB" % (n / 1048576.0)
    if n >= 1024:
        return "%.0f KiB" % (n / 1024.0)
    return "%d B" % int(n)


def asset_summary(asset):
    """Small dict of display strings used by the panel and by tests."""
    t = asset.get("titles") or {}
    cat = asset.get("category") or {}
    sp = asset.get("specs") or {}
    lic = asset.get("license") or {}
    dm = sp.get("dimensions_m") or {}
    fmts = list(((asset.get("formats") or {}).get("list") or [])) + list(((asset.get("formats") or {}).get("extras") or []))
    glb = pick_glb(asset)
    return {
        "id": asset.get("id", ""),
        "title_ko": t.get("ko", ""),
        "title_en": t.get("en", ""),
        "category_ko": cat.get("ko", ""),
        "category_en": cat.get("en", ""),
        "triangles": int(sp.get("triangles") or 0),
        "meshes": sp.get("meshes") or sp.get("objects"),
        "materials": sp.get("materials"),
        "dimensions_m": dm or None,
        "texture_resolution": sp.get("texture_resolution") or "-",
        "texture_sets_count": sp.get("texture_sets_count"),
        "formats": fmts,
        "license_id": lic.get("id") or "CC BY 4.0",
        "license_url": lic.get("url") or LICENSE_URL,
        "author": asset.get("author") or "최건주 (3DFreeland)",
        "page_url": ((asset.get("download") or {}).get("page_url")
                     or (DEFAULT_SITE + "/model/" + asset.get("id", ""))),
        "preview_url": pick_preview_url(asset),
        "glb": glb,
        "quality": (asset.get("quality") or {}).get("score"),
        "updated_at": asset.get("updated_at") or "",
    }


# --------------------------------------------------------------- download
def _sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def download_file(url, dest, timeout=180, expected_bytes=None, sha256=None, progress=None):
    """Download url to dest (atomic .part rename) with optional size/SHA-256 check."""
    if os.path.isfile(dest) and os.path.getsize(dest) > 0:
        size_ok = expected_bytes is None or int(expected_bytes) <= 0 or os.path.getsize(dest) == int(expected_bytes)
        hash_ok = (not sha256) or (_sha256_file(dest).lower() == str(sha256).lower())
        if size_ok and hash_ok:
            return dest
    os.makedirs(os.path.dirname(os.path.abspath(dest)), exist_ok=True)
    tmp = dest + ".part"
    req = urllib.request.Request(url, headers={"User-Agent": _user_agent()})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp, open(tmp, "wb") as f:
            total = int(resp.headers.get("Content-Length") or 0)
            got = 0
            while True:
                chunk = resp.read(256 * 1024)
                if not chunk:
                    break
                f.write(chunk)
                got += len(chunk)
                if progress:
                    try:
                        progress(got, total)
                    except Exception:
                        pass
    except Exception:
        if os.path.isfile(tmp):
            try:
                os.remove(tmp)
            except Exception:
                pass
        raise
    size = os.path.getsize(tmp)
    if expected_bytes and int(expected_bytes) > 0 and size != int(expected_bytes):
        os.remove(tmp)
        raise RuntimeError("file size mismatch: got %d, expected %d" % (size, int(expected_bytes)))
    if sha256 and _sha256_file(tmp).lower() != str(sha256).lower():
        os.remove(tmp)
        raise RuntimeError("SHA-256 mismatch for %s" % os.path.basename(dest))
    os.replace(tmp, dest)
    return dest


def ensure_glb(asset, cache_dir=None, timeout=180, progress=None):
    glb = pick_glb(asset)
    if not glb:
        raise RuntimeError("이 에셋은 다운로드 가능한 GLB 파일이 없습니다.")
    cache_dir = cache_dir or _cache_dir()
    safe_name = re.sub(r"[^A-Za-z0-9._-]", "_", glb.get("filename") or (asset.get("id") + ".glb"))
    dest = os.path.join(cache_dir, "glb", safe_name)
    download_file(glb["url"], dest, timeout=timeout, expected_bytes=glb.get("bytes"),
                  sha256=glb.get("sha256"), progress=progress)
    return dest, glb


def get_thumbnail_path(asset, cache_dir=None, timeout=20, allow_download=True):
    url = pick_preview_url(asset)
    aid = asset.get("id") or ""
    if not aid or not url:
        return None
    d = os.path.join(cache_dir or _cache_dir(), "thumbs")
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, re.sub(r"[^A-Za-z0-9._-]", "_", aid) + ".webp")
    if os.path.isfile(path) and os.path.getsize(path) > 0:
        return path
    if not allow_download:
        return None
    try:
        download_file(url, path, timeout=timeout)
        return path
    except Exception as exc:
        _log("thumbnail download failed: %s" % exc)
        return None


def get_thumbnail_image(asset, cache_dir=None):
    aid = asset.get("id") or ""
    if aid in _THUMB_IMAGES:
        try:
            return _THUMB_IMAGES[aid]
        except Exception:
            pass
    path = get_thumbnail_path(asset, cache_dir=cache_dir)
    if not path:
        return None
    try:
        img = bpy.data.images.load(path, check_existing=True)
        try:
            img.preview_ensure()
        except Exception:
            pass
        _THUMB_IMAGES[aid] = img
        return img
    except Exception as exc:
        _log("thumbnail load failed: %s" % exc)
        return None


# ------------------------------------------------------------ GLB import
def _world_bbox(objs):
    lo = Vector((1e30, 1e30, 1e30))
    hi = Vector((-1e30, -1e30, -1e30))
    found = False
    for ob in objs:
        if getattr(ob, "type", None) != "MESH":
            continue
        try:
            mw = ob.matrix_world
            for corner in ob.bound_box:
                w = mw @ Vector(corner)
                lo.x = min(lo.x, w.x)
                lo.y = min(lo.y, w.y)
                lo.z = min(lo.z, w.z)
                hi.x = max(hi.x, w.x)
                hi.y = max(hi.y, w.y)
                hi.z = max(hi.z, w.z)
                found = True
        except Exception:
            continue
    return (lo, hi) if found else (None, None)


def _tri_count(objs):
    tris = 0
    for ob in objs:
        if getattr(ob, "type", None) != "MESH":
            continue
        try:
            tris += sum(max(0, len(p.vertices) - 2) for p in ob.data.polygons)
        except Exception:
            pass
    return tris


def import_asset(asset, anchor="ORIGIN", align_floor=True, center_xy=True, cache_dir=None, timeout=180, progress=None):
    """Download the release GLB and import it anchored at origin / 3D cursor.

    anchor: "ORIGIN" (0,0,0) or "CURSOR" (scene 3D cursor location)
    The footprint centre (bbox XY centre) is placed on the anchor XY and the
    lowest point (floor) is aligned to the anchor Z (0 for ORIGIN).
    """
    if not hasattr(bpy.ops.import_scene, "gltf"):
        raise RuntimeError("glTF 임포터(io_scene_gltf2)를 사용할 수 없습니다.")
    glb_path, glb = ensure_glb(asset, cache_dir=cache_dir, timeout=timeout, progress=progress)
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=glb_path)
    new_objs = [ob for ob in bpy.data.objects if ob not in before]
    try:
        scene_names = set(o.name for o in bpy.context.scene.objects)
        new_objs = [ob for ob in new_objs if ob.name in scene_names]
    except Exception:
        pass
    if not new_objs:
        raise RuntimeError("GLB 임포트 결과 오브젝트가 없습니다: %s" % glb_path)
    new_set = set(new_objs)
    roots = [ob for ob in new_objs if ob.parent is None or ob.parent not in new_set]
    lo, hi = _world_bbox(new_objs)
    if lo is None:
        raise RuntimeError("임포트된 GLB에 메시 오브젝트가 없습니다.")
    if anchor == "CURSOR":
        cur = bpy.context.scene.cursor.location
        anchor_pt = Vector((cur.x, cur.y, cur.z))
    else:
        anchor_pt = Vector((0.0, 0.0, 0.0))
    delta = Vector((0.0, 0.0, 0.0))
    if center_xy:
        delta.x = anchor_pt.x - (lo.x + hi.x) * 0.5
        delta.y = anchor_pt.y - (lo.y + hi.y) * 0.5
    if align_floor:
        delta.z = anchor_pt.z - lo.z
    if delta.length > 1e-9:
        mat = Matrix.Translation(delta)
        for root in roots:
            root.matrix_world = mat @ root.matrix_world
    try:
        bpy.context.view_layer.update()
    except Exception:
        pass
    lo2, hi2 = _world_bbox(new_objs)
    # selection / active object
    try:
        for ob in bpy.context.view_layer.objects:
            ob.select_set(False)
        for ob in new_objs:
            ob.select_set(True)
        bpy.context.view_layer.objects.active = roots[0] if roots else new_objs[0]
    except Exception:
        pass
    # attribution metadata stored on the root objects
    page_url = ((asset.get("download") or {}).get("page_url") or (DEFAULT_SITE + "/model/" + asset.get("id", "")))
    lic = asset.get("license") or {}
    for root in roots:
        try:
            root["df_asset_id"] = asset.get("id", "")
            root["df_asset_name"] = (asset.get("titles") or {}).get("ko", "")
            root["df_license"] = lic.get("id") or "CC BY 4.0"
            root["df_attribution"] = "3DFreeland — %s" % page_url
            root["df_source_url"] = page_url
        except Exception:
            pass
    size = hi2 - lo2
    info = {
        "ok": True,
        "asset_id": asset.get("id", ""),
        "name": (asset.get("titles") or {}).get("ko", ""),
        "glb_path": glb_path,
        "glb_url": glb.get("url"),
        "objects": len(new_objs),
        "meshes": len([o for o in new_objs if getattr(o, "type", None) == "MESH"]),
        "triangles": _tri_count(new_objs),
        "anchor": anchor,
        "anchor_point": [round(anchor_pt.x, 4), round(anchor_pt.y, 4), round(anchor_pt.z, 4)],
        "delta": [round(delta.x, 4), round(delta.y, 4), round(delta.z, 4)],
        "bbox_min_before": [round(lo.x, 4), round(lo.y, 4), round(lo.z, 4)],
        "bbox_max_before": [round(hi.x, 4), round(hi.y, 4), round(hi.z, 4)],
        "bbox_min_after": [round(lo2.x, 4), round(lo2.y, 4), round(lo2.z, 4)],
        "bbox_max_after": [round(hi2.x, 4), round(hi2.y, 4), round(hi2.z, 4)],
        "size_m": [round(size.x, 4), round(size.y, 4), round(size.z, 4)],
        "license": lic.get("id") or "CC BY 4.0",
        "license_url": lic.get("url") or LICENSE_URL,
        "attribution": "3DFreeland — %s" % page_url,
    }
    return info


# ----------------------------------------------------------- properties
class DF_ResultItem(PropertyGroup):
    asset_id: StringProperty(default="")
    title: StringProperty(default="")
    subtitle: StringProperty(default="")
    triangles: IntProperty(default=0)
    category: StringProperty(default="")


def _category_items(self, context):
    state = get_catalog_state(context, force=False, allow_network=False)
    items = [("ALL", "전체 카테고리", "모든 분류")]
    cats = (state.get("data") or {}).get("categories") or []
    seen = set()
    for c in cats:
        cid = str(c.get("id") or "")
        if not cid or cid in seen:
            continue
        seen.add(cid)
        cnt = c.get("count")
        label = "%s (%s)%s" % (c.get("ko", cid), c.get("en", cid), (" · %s" % cnt) if cnt else "")
        items.append((cid, label, c.get("en", "")))
    if len(items) == 1:
        # derive from loaded assets if top-level categories are absent
        counts = {}
        for a in (state.get("data") or {}).get("assets", []):
            c = a.get("category") or {}
            if c.get("id"):
                counts[c["id"]] = (c, counts.get(c["id"], (None, 0))[1] + 1)
        for cid, (c, cnt) in counts.items():
            items.append((cid, "%s (%s) · %s" % (c.get("ko", cid), c.get("en", cid), cnt), ""))
    return items


def _selected_asset(scene):
    try:
        idx = scene.df_result_index
        if 0 <= idx < len(scene.df_results):
            aid = scene.df_results[idx].asset_id
            if _STATE.get("by_id"):
                return _STATE["by_id"].get(aid)
            if _STATE.get("data"):
                return get_asset(_STATE["data"], aid)
    except Exception:
        pass
    return None


def _fill_results(scene, assets):
    scene.df_results.clear()
    for a in assets:
        it = scene.df_results.add()
        t = a.get("titles") or {}
        sp = a.get("specs") or {}
        it.asset_id = a.get("id", "")
        it.title = t.get("ko", "") or a.get("id", "")
        it.subtitle = t.get("en", "")
        it.triangles = int(sp.get("triangles") or 0)
        it.category = (a.get("category") or {}).get("ko", "")
    scene.df_result_index = 0 if len(scene.df_results) else -1


def run_search(scene, context=None, allow_network=True):
    state = get_catalog_state(context, force=False, allow_network=allow_network)
    data = state.get("data") or {}
    if not data.get("assets"):
        scene.df_results.clear()
        scene.df_result_index = -1
        scene.df_source = state.get("source", "none")
        scene.df_status = "카탈로그 없음 — 새로고침을 눌러주세요"
        return 0
    assets = search_assets(data, query=scene.df_query, category=scene.df_category,
                           limit=200, sort=scene.df_sort)
    _fill_results(scene, assets)
    scene.df_source = state.get("source", "")
    stamp = (state.get("fetched_at") or "")[:16].replace("T", " ")
    if state.get("source") == "cache":
        scene.df_status = "검색 결과 %d종 · 오프라인 캐시 (%s)" % (len(assets), stamp)
    elif state.get("source") == "network":
        scene.df_status = "검색 결과 %d종 · 실시간 API (%s)" % (len(assets), stamp)
    else:
        scene.df_status = "검색 결과 %d종 · %s" % (len(assets), state.get("source", ""))
    return len(assets)


def _on_filter_update(self, context):
    try:
        run_search(self, context, allow_network=False)
    except Exception as exc:
        self.df_status = "검색 오류: %s" % exc


def _on_index_update(self, context):
    pass


# ------------------------------------------------------------ operators
class DF_OT_search(Operator):
    bl_idname = "df.search"
    bl_label = "검색"
    bl_description = "3DFreeland 에셋을 검색합니다"
    bl_options = {"REGISTER"}

    def execute(self, context):
        n = run_search(context.scene, context)
        if n == 0 and get_catalog_state(context, allow_network=False).get("source") == "none":
            state = get_catalog_state(context, force=True, allow_network=True)
            if state.get("data", {}).get("assets"):
                n = run_search(context.scene, context)
        self.report({"INFO"}, "3DFreeland 검색 결과 %d종" % n)
        return {"FINISHED"}


class DF_OT_refresh(Operator):
    bl_idname = "df.refresh"
    bl_label = "카탈로그 새로고침"
    bl_description = "3DFreeland API(api/v1/assets.json)에서 최신 카탈로그를 내려받습니다"
    bl_options = {"REGISTER"}

    def execute(self, context):
        prefs = _prefs(context)
        api_url = getattr(prefs, "api_url", DEFAULT_API_URL) if prefs else DEFAULT_API_URL
        timeout = getattr(prefs, "timeout", 20) if prefs else 20
        offline = getattr(prefs, "offline_only", False) if prefs else False
        is_local = bool(api_url) and os.path.isfile(api_url)
        state = load_catalog(api_url, force=True, offline=offline and not is_local,
                             timeout=timeout, cache_dir=_cache_dir(prefs))
        if state.get("source") == "none":
            msg = "카탈로그를 불러오지 못했습니다: %s" % (state.get("error") or "unknown")
            context.scene.df_status = msg
            self.report({"ERROR"}, msg)
            return {"CANCELLED"}
        n = run_search(context.scene, context)
        self.report({"INFO"}, "3DFreeland 카탈로그 %d종 (%s)" % (state.get("count", len(state.get("by_id") or {})), state.get("source")))
        return {"FINISHED"}


class DF_OT_import(Operator):
    bl_idname = "df.import_asset"
    bl_label = "원클릭 임포트 (GLB)"
    bl_description = "GLB를 내려받아 씬 원점 또는 3D 커서에 바닥 Z 정렬로 임포트합니다"
    bl_options = {"REGISTER", "UNDO"}

    asset_id: StringProperty(name="에셋 ID", default="")
    anchor: EnumProperty(
        name="위치",
        items=[
            ("ORIGIN", "씬 원점 (0, 0, 0)", "월드 원점에 배치하고 바닥을 z=0에 맞춥니다"),
            ("CURSOR", "3D 커서 위치", "3D 커서의 X/Y에 중심을 맞추고 바닥을 커서 Z에 맞춥니다"),
        ],
        default="ORIGIN",
    )
    align_floor: BoolProperty(name="바닥 Z 정렬", default=True)

    def execute(self, context):
        scene = context.scene
        state = _STATE if _STATE.get("by_id") is not None else {}
        if not state.get("by_id"):
            state = load_catalog(getattr(_prefs(context), "api_url", DEFAULT_API_URL), force=False,
                                 offline=True, cache_dir=_cache_dir(_prefs(context)))
        asset = None
        aid = self.asset_id
        if not aid:
            sel = _selected_asset(scene)
            asset = sel
            aid = sel.get("id") if sel else ""
        else:
            asset = (state.get("by_id") or {}).get(aid) or get_asset(state.get("data") or {}, aid)
        if not asset:
            msg = "에셋을 찾을 수 없습니다: %s" % (aid or "(선택 없음)")
            scene.df_status = "임포트 실패: " + msg
            self.report({"ERROR"}, msg)
            return {"CANCELLED"}
        try:
            info = import_asset(asset, anchor=self.anchor, align_floor=self.align_floor,
                                cache_dir=_cache_dir(_prefs(context)))
        except Exception as exc:
            msg = "임포트 실패: %s" % exc
            scene.df_status = msg
            self.report({"ERROR"}, msg)
            return {"CANCELLED"}
        scene.df_status = "임포트 완료: %s · 오브젝트 %d · 삼각형 %s · 바닥 Z %.3f" % (
            info.get("name") or aid, info["objects"], format(info["triangles"], ","), info["bbox_min_after"][2])
        scene.df_last_import = json.dumps(info, ensure_ascii=False)
        self.report({"INFO"}, "3DFreeland 임포트 완료: %s (CC BY 4.0, 3DFreeland)" % (info.get("name") or aid))
        return {"FINISHED"}


class DF_OT_open_page(Operator):
    bl_idname = "df.open_page"
    bl_label = "에셋 페이지 열기"
    bl_description = "브라우저에서 3DFreeland 에셋 페이지를 엽니다"
    bl_options = {"REGISTER"}

    asset_id: StringProperty(default="")

    def execute(self, context):
        aid = self.asset_id
        if not aid:
            sel = _selected_asset(context.scene)
            aid = sel.get("id") if sel else ""
        asset = (_STATE.get("by_id") or {}).get(aid) if aid else None
        if not asset:
            self.report({"ERROR"}, "에셋을 찾을 수 없습니다")
            return {"CANCELLED"}
        url = asset_summary(asset)["page_url"]
        try:
            webbrowser.open(url)
        except Exception as exc:
            self.report({"WARNING"}, "브라우저를 열 수 없습니다: %s (%s)" % (url, exc))
        return {"FINISHED"}


# ------------------------------------------------------------------- UI
class DF_UL_results(UIList):
    bl_idname = "DF_UL_results"

    def draw_item(self, context, layout, data, item, icon, active_data, active_propname, index):
        if self.layout_type in {"DEFAULT", "COMPACT"}:
            row = layout.row(align=True)
            col = row.column(align=True)
            col.label(text=item.title or item.asset_id)
            sub = item.category + (" · %s tris" % format(item.triangles, ",") if item.triangles else "")
            col.label(text=sub)
        elif self.layout_type in {"GRID"}:
            layout.alignment = "CENTER"
            layout.label(text=item.title or item.asset_id)


class DF_PT_main(Panel):
    bl_label = "3DFreeland 무료 3D 에셋"
    bl_idname = "DF_PT_main"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "3DFreeland"

    def draw(self, context):
        layout = self.layout
        scene = context.scene
        state = get_catalog_state(context, force=False, allow_network=False)
        count = len((state.get("data") or {}).get("assets") or [])
        src = state.get("source") or "none"

        # -- search controls
        box = layout.box()
        row = box.row(align=True)
        row.prop(scene, "df_query", text="", icon="VIEWZOOM")
        row.operator("df.search", text="", icon="SEARCH")
        box.operator("df.refresh", text="카탈로그 새로고침", icon="FILE_REFRESH")
        col = box.column(align=True)
        col.prop(scene, "df_category", text="분류")
        col.prop(scene, "df_sort", text="정렬")
        if count:
            stamp = (state.get("fetched_at") or "")[:16].replace("T", " ")
            box.label(text="에셋 %d종 · 소스: %s %s" % (count, src, stamp), icon="INFO")
        else:
            box.label(text="카탈로그 없음 — '카탈로그 새로고침'을 누르세요", icon="ERROR")
            box.label(text="오프라인 캐시: %s" % _cache_dir(_prefs(context)), icon="FILE_FOLDER")

        # -- results list
        if len(scene.df_results):
            row = layout.row()
            row.template_list("DF_UL_results", "", scene, "df_results", scene, "df_result_index", rows=6)
        elif count:
            layout.label(text="검색 결과가 없습니다.", icon="INFO")

        asset = _selected_asset(scene)
        if asset:
            s = asset_summary(asset)
            # -- thumbnail
            img = get_thumbnail_image(asset, _cache_dir(_prefs(context)))
            if img is not None:
                try:
                    layout.template_icon(icon_value=img.preview.icon_id, scale=10.0)
                except Exception:
                    pass
            # -- metadata
            dbox = layout.box()
            dbox.label(text=s["title_ko"] or s["id"], icon="OBJECT_DATA")
            if s["title_en"]:
                dbox.label(text=s["title_en"])
            col = dbox.column(align=True)
            col.label(text="분류: %s (%s)" % (s["category_ko"], s["category_en"]))
            tri_txt = format(s["triangles"], ",") if s["triangles"] else "-"
            col.label(text="삼각형: %s · 메시: %s · 재질: %s" % (tri_txt, s["meshes"] if s["meshes"] is not None else "-",
                                                           s["materials"] if s["materials"] is not None else "-"))
            dm = s["dimensions_m"]
            if dm:
                col.label(text="크기: %.3f × %.3f × %.3f m" % (float(dm.get("x") or 0), float(dm.get("y") or 0), float(dm.get("z") or 0)))
            sets = s["texture_sets_count"]
            col.label(text="텍스처: %s PBR%s" % (s["texture_resolution"], (" · %d세트" % sets) if sets else ""))
            if s["formats"]:
                col.label(text="포맷: " + ", ".join(s["formats"]))
            if s["quality"] is not None:
                col.label(text="품질 점수: %s/100 · 수정 %s" % (s["quality"], s["updated_at"]))
            lic_box = dbox.box()
            lic_box.label(text="라이선스: %s (상업 이용 가능, 출처 표시)" % s["license_id"], icon="CHECKMARK")
            lic_box.label(text="제작: %s" % s["author"])
            lic_box.label(text="출처: 3DFreeland — hanpan-rest-arcade.blogspot.com")

            # -- import options
            ibox = layout.box()
            ibox.label(text="임포트 설정", icon="SETTINGS")
            ibox.prop(scene, "df_anchor", text="위치")
            ibox.prop(scene, "df_align_floor", text="바닥 Z 정렬")
            glb = s["glb"]
            if glb:
                op = ibox.operator("df.import_asset", text="원클릭 임포트 (GLB)", icon="IMPORT")
                op.asset_id = s["id"]
                op.anchor = scene.df_anchor
                op.align_floor = scene.df_align_floor
                if glb.get("bytes"):
                    ibox.label(text="GLB %s · 캐시 후 자동 정렬" % format_bytes(glb.get("bytes")))
                else:
                    ibox.label(text="GLB 다운로드 가능")
            else:
                ibox.label(text="이 에셋은 직접 GLB가 없습니다 (페이지 확인)", icon="ERROR")
            op = ibox.operator("df.open_page", text="에셋 페이지 열기", icon="URL")
            op.asset_id = s["id"]

        if scene.df_status:
            layout.label(text=scene.df_status, icon="CHECKMARK")
        layout.label(text="3DFreeland add-on v%s · CC BY 4.0" % ADDON_VERSION)


class DF_AddonPreferences(AddonPreferences):
    bl_idname = __name__

    api_url: StringProperty(
        name="API URL",
        description="3DFreeland asset API JSON (api/v1/assets.json)",
        default=DEFAULT_API_URL,
    )
    offline_only: BoolProperty(
        name="오프라인 캐시만 사용",
        description="네트워크 대신 로컬 캐시만 읽습니다",
        default=False,
    )
    timeout: IntProperty(name="네트워크 타임아웃(초)", default=20, min=3, max=120)
    cache_dir: StringProperty(
        name="캐시 폴더 (비워두면 기본값)",
        description="카탈로그·썸네일·GLB 캐시를 저장할 폴더",
        default="",
        subtype="DIR_PATH",
    )

    def draw(self, context):
        layout = self.layout
        layout.prop(self, "api_url")
        row = layout.row()
        row.prop(self, "offline_only")
        row.prop(self, "timeout")
        layout.prop(self, "cache_dir")
        st = _STATE
        layout.label(text="현재 캐시: %s · %s 종" % (_cache_dir(self), len(st.get("by_id") or {})))
        layout.label(text="기본 캐시 폴더: %s" % _cache_dir(self))
        if st.get("error"):
            layout.label(text="마지막 오류: %s" % st.get("error"), icon="ERROR")


# --------------------------------------------------------------- register
classes = (
    DF_ResultItem,
    DF_AddonPreferences,
    DF_OT_search,
    DF_OT_refresh,
    DF_OT_import,
    DF_OT_open_page,
    DF_UL_results,
    DF_PT_main,
)

_SCENE_PROPS = (
    "df_query", "df_category", "df_sort", "df_results", "df_result_index",
    "df_status", "df_source", "df_anchor", "df_align_floor", "df_last_import",
)


def register():
    for cls in classes:
        try:
            bpy.utils.register_class(cls)
        except ValueError:
            # already registered (e.g. add-on re-enabled in the same session)
            bpy.utils.unregister_class(cls)
            bpy.utils.register_class(cls)
    bpy.types.Scene.df_query = StringProperty(
        name="검색어", description="키워드 (한글/영어, 예: 소파, coffee, CNC)", default="",
        update=_on_filter_update,
    )
    bpy.types.Scene.df_category = EnumProperty(
        name="분류", description="카테고리 필터", items=_category_items, update=_on_filter_update,
    )
    bpy.types.Scene.df_sort = EnumProperty(
        name="정렬",
        items=[
            ("relevance", "관련도 순", "검색어 관련도와 품질 점수 순"),
            ("triangles_asc", "삼각형 적은 순", "가벼운 모델부터"),
            ("triangles_desc", "삼각형 많은 순", "고밀도 모델부터"),
            ("name", "이름 순", "한글 이름 가나다 순"),
        ],
        default="relevance",
        update=_on_filter_update,
    )
    bpy.types.Scene.df_results = CollectionProperty(type=DF_ResultItem)
    bpy.types.Scene.df_result_index = IntProperty(default=-1, update=_on_index_update)
    bpy.types.Scene.df_status = StringProperty(default="", options={"SKIP_SAVE"})
    bpy.types.Scene.df_source = StringProperty(default="", options={"SKIP_SAVE"})
    bpy.types.Scene.df_anchor = EnumProperty(
        name="위치",
        items=[
            ("ORIGIN", "씬 원점 (0, 0, 0)", "씬 원점에 배치"),
            ("CURSOR", "3D 커서 위치", "3D 커서 위치에 배치"),
        ],
        default="ORIGIN",
    )
    bpy.types.Scene.df_align_floor = BoolProperty(name="바닥 Z 정렬", default=True)
    bpy.types.Scene.df_last_import = StringProperty(default="", options={"SKIP_SAVE"})
    _log("registered v%s" % ADDON_VERSION)


def unregister():
    for attr in _SCENE_PROPS:
        if hasattr(bpy.types.Scene, attr):
            try:
                delattr(bpy.types.Scene, attr)
            except Exception:
                pass
    for cls in reversed(classes):
        try:
            bpy.utils.unregister_class(cls)
        except Exception:
            pass
    _THUMB_IMAGES.clear()
    _log("unregistered")


if __name__ == "__main__":
    register()
