# -*- coding: utf-8 -*-
"""Unreal Engine 5.x importer for 3DFreeland assets (MIT License).

* GLB download (byte size + SHA-256 verified) -> AssetImportTask / Interchange import
  into `/Game/3DFreeland/<id>/`
* FBX fallback (with TEXTURE_2K zip extracted beside the FBX), then OBJ + MTL fallback
* places the imported StaticMesh asset(s) in the current editor level, aligned so the
  combined bounding box bottom sits at z=0 (cm) and centred on the target XY
* records `df_asset_id`, `df_license`, `df_attribution`, ... on the actor tags, on the
  asset metadata (EditorAssetLibrary metadata tags) and in a JSON sidecar

`unreal` is imported lazily inside functions, so the pure geometry / metadata helpers
can be unit-tested outside the editor.
"""

import json
import os

import dfreeland_api as api

PLUGIN_VERSION = api.ADDON_VERSION
DEST_ROOT = "/Game/3DFreeland"
FORMAT_ORDER_AUTO = ("GLB", "FBX", "OBJ")
TEXTURE_EXTS = (".png", ".jpg", ".jpeg", ".tga", ".bmp", ".tif", ".tiff", ".exr", ".hdr")


class ImportFailure(api.DFreelandError):
    """No format produced an importable StaticMesh."""


# ---------------------------------------------------------------------------
#  Pure helpers (unit-tested without Unreal)
# ---------------------------------------------------------------------------
def safe_name(text, fallback="asset"):
    """UE-safe asset/folder name (ASCII letters, digits, underscore)."""
    text = "" if text is None else str(text)
    out = []
    for ch in text:
        if ch.isascii() and (ch.isalnum() or ch == "_"):
            out.append(ch)
        else:
            out.append("_")
    name = "".join(out)
    while "__" in name:
        name = name.replace("__", "_")
    name = name.strip("_")
    if not name:
        name = fallback
    if name[0].isdigit():
        name = "df_" + name
    return name[:96]


def compute_ground_translation(bounds_list, target_location, align_to_floor=True,
                               align_center_xy=True):
    """Translation (dx, dy, dz in cm) that moves combined bounds onto the target.

    bounds_list: [((minx, miny, minz), (maxx, maxy, maxz)), ...] in world space.
    align_to_floor: combined min z lands on target z (floor).
    align_center_xy: combined XY centre lands on target x, y.
    """
    tx, ty, tz = (float(target_location[0]), float(target_location[1]), float(target_location[2]))
    if not bounds_list:
        return {
            "dx": 0.0, "dy": 0.0, "dz": 0.0,
            "center": (tx, ty, tz), "min": (tx, ty, tz), "max": (tx, ty, tz),
            "size": (0.0, 0.0, 0.0), "align_to_floor": bool(align_to_floor),
        }
    minx = min(float(b[0][0]) for b in bounds_list)
    miny = min(float(b[0][1]) for b in bounds_list)
    minz = min(float(b[0][2]) for b in bounds_list)
    maxx = max(float(b[1][0]) for b in bounds_list)
    maxy = max(float(b[1][1]) for b in bounds_list)
    maxz = max(float(b[1][2]) for b in bounds_list)
    cx = (minx + maxx) * 0.5
    cy = (miny + maxy) * 0.5
    cz = (minz + maxz) * 0.5
    dx = (tx - cx) if align_center_xy else 0.0
    dy = (ty - cy) if align_center_xy else 0.0
    dz = (tz - minz) if align_to_floor else 0.0
    return {
        "dx": dx, "dy": dy, "dz": dz,
        "center": (cx, cy, cz),
        "min": (minx, miny, minz),
        "max": (maxx, maxy, maxz),
        "size": (maxx - minx, maxy - miny, maxz - minz),
        "align_to_floor": bool(align_to_floor),
    }


def build_metadata(summary, import_info):
    """Provenance dictionary recorded on actor tags, asset metadata and the sidecar JSON."""
    import_info = import_info or {}
    attribution_line = api.attribution_text(summary)
    source_url = summary.get("source_url") or ""
    meta = {
        "df_asset_id": summary.get("id", ""),
        "df_title": summary.get("title_ko") or summary.get("title_en") or summary.get("id", ""),
        "df_title_en": summary.get("title_en", ""),
        "df_category": summary.get("category_ko") or summary.get("category_id", ""),
        "df_triangles": str(summary.get("triangles", 0)),
        "df_dimensions_m": summary.get("dims_text", ""),
        "df_license": summary.get("license_id") or api.LICENSE_ID,
        "df_license_url": summary.get("license_url") or api.LICENSE_URL,
        "df_author": summary.get("author") or api.AUTHOR,
        "df_attribution": attribution_line,
        "df_source": "3DFreeland",
        "df_source_url": source_url,
        "df_page_url": summary.get("page_url") or source_url,
        "df_release_url": summary.get("release_url", ""),
        "df_import_format": import_info.get("import_format", ""),
        "df_download_source": import_info.get("download_source", ""),
        "df_file_sha256": import_info.get("file_sha256", ""),
        "df_file_bytes": str(import_info.get("file_bytes", 0)),
        "df_floor_aligned": "true" if import_info.get("floor_aligned") else "false",
        "df_imported_at": import_info.get("imported_at", ""),
        "df_plugin_version": PLUGIN_VERSION,
        "df_mesh_assets": list(import_info.get("mesh_assets", []) or []),
        "df_cache_file": import_info.get("cache_file", ""),
    }
    return meta


def asset_metadata_items(meta):
    """(key, string) pairs for EditorAssetLibrary.set_metadata_tag — scalars only."""
    items = []
    for key in sorted(meta):
        if not key.startswith("df_"):
            continue
        value = meta[key]
        if isinstance(value, (list, tuple, dict)):
            continue
        if isinstance(value, bool):
            value = "true" if value else "false"
        items.append((key, str(value)))
    return items


def build_actor_tags(meta):
    """Actor tags: 3DFreeland marker + df_asset_id / df_license / df_attribution ..."""
    tags = ["3DFreeland"]
    for key in ("df_asset_id", "df_title", "df_category", "df_license", "df_license_url",
                "df_author", "df_attribution", "df_source", "df_source_url",
                "df_import_format", "df_file_sha256", "df_imported_at", "df_plugin_version"):
        value = meta.get(key, "")
        if value:
            tags.append("%s=%s" % (key, str(value).replace("\n", " ").replace("\r", " ")))
    return tags


def summarize_result(meta):
    """One-line human summary for the UI status bar."""
    return "%s — %s · %s · %s" % (
        meta.get("df_title", ""), meta.get("df_import_format", ""),
        api.format_bytes(int(meta.get("df_file_bytes", 0) or 0)),
        meta.get("df_license", ""))


# ---------------------------------------------------------------------------
#  Unreal helpers (lazy import)
# ---------------------------------------------------------------------------
def _u():
    try:
        import unreal
        return unreal
    except Exception as exc:
        raise RuntimeError("Unreal Editor Python 환경에서만 임포트할 수 있습니다 (unreal 모듈 로드 실패: %s)" % exc)


def unreal_available():
    try:
        import unreal  # noqa: F401
        return hasattr(unreal, "AssetToolsHelpers")
    except Exception:
        return False


def _log_default(message):
    try:
        import unreal
        unreal.log(str(message))
    except Exception:
        pass


def build_import_task(u, file_path, destination_path, destination_name, save=True,
                      fmt="", combine_meshes=True):
    """Create an unreal.AssetImportTask (GLB -> Interchange, FBX -> FbxImportUI options)."""
    task = u.AssetImportTask()
    props = (
        ("filename", file_path),
        ("destination_path", destination_path),
        ("destination_name", destination_name),
        ("replace_existing", True),
        ("replace_existing_settings", True),
        ("automated", True),
        ("save", save),
    )
    for key, value in props:
        task.set_editor_property(key, value)
    try:
        task.set_editor_property("async", False)
    except Exception:
        pass
    if str(fmt).upper() == "FBX":
        try:
            options = make_fbx_import_ui(u, combine_meshes=combine_meshes)
            if options is not None:
                task.set_editor_property("options", options)
        except Exception:
            pass
    return task


def make_fbx_import_ui(u, combine_meshes=True):
    """FbxImportUI configured for a static mesh (skips skeletal/animation)."""
    ui_cls = getattr(u, "FbxImportUI", None)
    if ui_cls is None:
        return None
    options = ui_cls()
    settings = (
        ("import_mesh", True),
        ("import_as_skeletal", False),
        ("import_materials", True),
        ("import_textures", True),
        ("import_animations", False),
        ("automated_import_should_detect_type", False),
    )
    for key, value in settings:
        try:
            options.set_editor_property(key, value)
        except Exception:
            pass
    try:
        options.set_editor_property("mesh_type_to_import", u.FBXImportType.FBXIT_STATIC_MESH)
    except Exception:
        pass
    try:
        data = options.get_editor_property("static_mesh_import_data")
    except Exception:
        data = None
    if data is not None:
        for key, value in (
            ("combine_meshes", bool(combine_meshes)),
            ("auto_generate_collision", False),
            ("generate_lightmap_u_vs", False),
            ("remove_degenerates", True),
            ("build_nanite", True),
        ):
            try:
                data.set_editor_property(key, value)
            except Exception:
                pass
    return options


def run_import_task(u, task):
    tools = u.AssetToolsHelpers.get_asset_tools()
    tools.import_asset_tasks([task])
    paths = []
    try:
        paths = list(task.get_editor_property("imported_object_paths") or [])
    except Exception:
        paths = []
    return [str(p) for p in paths]


def _is_static_mesh(u, obj):
    if obj is None:
        return False
    cls = getattr(u, "StaticMesh", None)
    if isinstance(cls, type):
        try:
            if isinstance(obj, cls):
                return True
        except Exception:
            pass
    try:
        if str(obj.get_class().get_name()) == "StaticMesh":
            return True
    except Exception:
        pass
    return False


def collect_static_meshes(u, destination_path):
    """[(asset_path, StaticMesh object)] that the import created under destination_path."""
    eal = u.EditorAssetLibrary
    try:
        registry = u.AssetRegistryHelpers.get_asset_registry()
        registry.scan_paths_synchronous([destination_path], True, False)
    except Exception:
        pass
    try:
        paths = list(eal.list_assets(destination_path, recursive=True, include_folder=False))
    except Exception:
        paths = []
    meshes = []
    for path in paths:
        try:
            obj = eal.load_asset(path)
        except Exception:
            obj = None
        if _is_static_mesh(u, obj):
            meshes.append((str(path), obj))
    return meshes


def spawn_actor_from_object(u, mesh, location):
    loc = u.Vector(float(location[0]), float(location[1]), float(location[2]))
    rotation = u.Rotator(0.0, 0.0, 0.0)
    try:
        subsystem = u.get_editor_subsystem(u.EditorActorSubsystem)
    except Exception:
        subsystem = None
    if subsystem is not None:
        try:
            return subsystem.spawn_actor_from_object(mesh, loc, rotation)
        except Exception:
            pass
    try:
        return u.EditorLevelLibrary.spawn_actor_from_object(mesh, loc, rotation)
    except Exception:
        return None


def get_editor_world(u):
    try:
        subsystem = u.get_editor_subsystem(u.UnrealEditorSubsystem)
        if subsystem is not None:
            world = subsystem.get_editor_world()
            if world is not None:
                return world
    except Exception:
        pass
    try:
        return u.EditorLevelLibrary.get_editor_world()
    except Exception:
        return None


def actor_bounds(actor, u=None):
    """World-space ((minx,miny,minz), (maxx,maxy,maxz)) of an actor."""
    result = actor.get_actor_bounds(False)
    origin, extent = result[0], result[1]
    ox, oy, oz = float(origin.x), float(origin.y), float(origin.z)
    ex, ey, ez = float(extent.x), float(extent.y), float(extent.z)
    return ((ox - ex, oy - ey, oz - ez), (ox + ex, oy + ey, oz + ez))


def resolve_target_location(u, explicit=None):
    """Explicit tuple/Vector -> selected actor -> viewport camera (z=0) -> world origin."""
    if explicit is not None:
        if hasattr(explicit, "x"):
            return (float(explicit.x), float(explicit.y), float(explicit.z))
        return (float(explicit[0]), float(explicit[1]), float(explicit[2]))
    try:
        selected = list(u.EditorLevelLibrary.get_selected_level_actors() or [])
        if selected:
            loc = selected[0].get_actor_location()
            return (float(loc.x), float(loc.y), float(loc.z))
    except Exception:
        pass
    try:
        subsystem = u.get_editor_subsystem(u.UnrealEditorSubsystem)
        if subsystem is not None:
            camera = subsystem.get_level_viewport_camera_info()
            loc = camera[0]
            return (float(loc.x), float(loc.y), 0.0)
    except Exception:
        pass
    return (0.0, 0.0, 0.0)


def apply_asset_metadata(u, mesh_paths, meta):
    """Write df_* metadata tags onto every imported StaticMesh asset and save it."""
    eal = u.EditorAssetLibrary
    items = asset_metadata_items(meta)
    written = 0
    for path in mesh_paths:
        for key, value in items:
            try:
                eal.set_metadata_tag(path, key, value)
                written += 1
            except Exception:
                pass
        try:
            eal.save_asset(path, only_if_is_dirty=False)
        except Exception:
            pass
    return written


def write_sidecar_json(u, meta):
    """<Project>/Content/3DFreeland/<id>/dfreeland_metadata.json (provenance record)."""
    try:
        content_dir = str(u.Paths.project_content_dir())
    except Exception:
        content_dir = ""
    if not content_dir:
        return ""
    folder = os.path.join(content_dir, "3DFreeland", safe_name(meta.get("df_asset_id", "")))
    path = os.path.join(folder, "dfreeland_metadata.json")
    try:
        os.makedirs(folder, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(meta, handle, ensure_ascii=False, indent=1)
        return path
    except Exception:
        return ""


# ---------------------------------------------------------------------------
#  Download preparation per format
# ---------------------------------------------------------------------------
def _prepare_files(cache_dir, asset, fmt, progress=None, log=None, timeout=None, force=False):
    timeout = timeout or api.DOWNLOAD_TIMEOUT
    if fmt == "GLB":
        info = api.download_glb(cache_dir, asset, progress=progress, timeout=timeout, log=log, force=force)
        return {"format": "GLB", "import_file": info["path"], "download": info, "textures": []}
    if fmt == "FBX":
        info = api.download_release_file(cache_dir, asset, "FBX", progress=progress, timeout=timeout,
                                         log=log, force=force)
        textures = []
        try:
            textures = api.download_texture_zip_extract(cache_dir, asset, timeout=timeout, log=log, force=force)
        except Exception as exc:
            if log:
                log("3DFreeland: TEXTURE_2K 준비 실패 (FBX는 계속): %s" % exc)
        return {"format": "FBX", "import_file": info["path"], "download": info, "textures": textures}
    if fmt == "OBJ":
        entry = api.pick_obj(asset)
        if not entry:
            raise api.DownloadError("OBJ 파일이 카탈로그에 없습니다.")
        obj = api.download_release_file(cache_dir, asset, "OBJ", progress=progress, timeout=timeout,
                                        log=log, force=force)
        extras = []
        mtl = entry.get("mtl")
        if mtl:
            try:
                extras.append(api.download_release_file(cache_dir, asset, "MTL", timeout=timeout,
                                                         log=log, force=force)["path"])
            except Exception as exc:
                if log:
                    log("3DFreeland: MTL 준비 실패 (OBJ는 계속): %s" % exc)
        textures = []
        try:
            textures = api.download_texture_zip_extract(cache_dir, asset, timeout=timeout, log=log, force=force)
        except Exception as exc:
            if log:
                log("3DFreeland: TEXTURE_2K 준비 실패 (OBJ는 계속): %s" % exc)
        return {"format": "OBJ", "import_file": obj["path"], "download": obj,
                "extras": extras, "textures": textures}
    raise ImportFailure("지원하지 않는 형식: %s" % fmt)


# ---------------------------------------------------------------------------
#  One-click import (download -> import -> metadata -> place in the level)
# ---------------------------------------------------------------------------
def import_asset(asset, cache_dir=None, target_location=None, align_to_floor=True,
                 prefer_format="auto", place_in_level=True, progress=None, log=None,
                 timeout=None, force=False):
    """Download, import into /Game/3DFreeland/<id>/ and place in the current level.

    Returns a result dict. Raises ImportFailure when GLB/FBX/OBJ all fail.
    """
    u = _u()
    if log is None:
        log = _log_default
    summary = api.asset_summary(asset)
    if not summary:
        raise ImportFailure("에셋 레코드가 비어 있습니다.")
    asset_id = summary["id"]
    name = safe_name(asset_id)
    cache_dir = cache_dir or api.default_cache_dir()
    destination_path = DEST_ROOT + "/" + name
    destination_name = name

    preferred = (prefer_format or "auto").lower()
    order = list(FORMAT_ORDER_AUTO)
    if preferred in ("glb", "fbx", "obj"):
        chosen_fmt = preferred.upper()
        order = [chosen_fmt] + [f for f in FORMAT_ORDER_AUTO if f != chosen_fmt]
    elif preferred != "auto":
        raise ImportFailure("알 수 없는 임포트 형식: %s (auto/glb/fbx/obj)" % prefer_format)

    failures = []
    chosen = None
    for fmt in order:
        if fmt == "GLB" and not api.pick_glb(asset):
            failures.append("GLB: 다운로드 경로 없음")
            continue
        if fmt == "FBX" and not api.pick_fbx(asset):
            failures.append("FBX: Releases 파일 없음")
            continue
        if fmt == "OBJ" and not api.pick_obj(asset):
            failures.append("OBJ: Releases 파일 없음")
            continue
        try:
            log("3DFreeland: %s 준비 중 — %s" % (fmt, summary["title"]))
            prepared = _prepare_files(cache_dir, asset, fmt, progress=progress, log=log,
                                      timeout=timeout, force=force)
            log("3DFreeland: %s → %s 임포트 중" % (fmt, destination_path))
            task = build_import_task(u, prepared["import_file"], destination_path,
                                     destination_name, save=True, fmt=fmt)
            run_import_task(u, task)
            meshes = collect_static_meshes(u, destination_path)
            if not meshes:
                failures.append("%s: StaticMesh가 생성되지 않음" % fmt)
                log("3DFreeland: %s 임포트가 StaticMesh를 만들지 못했습니다 — 다음 형식으로 폴백" % fmt)
                continue
            chosen = (fmt, prepared, meshes)
            break
        except Exception as exc:
            failures.append("%s: %s: %s" % (fmt, type(exc).__name__, exc))
            log("3DFreeland: %s 임포트 실패 — %s: %s" % (fmt, type(exc).__name__, exc))
            continue

    if chosen is None:
        raise ImportFailure("%s 임포트 실패 — %s" % (asset_id, " / ".join(failures)))

    fmt, prepared, meshes = chosen
    download = prepared["download"]
    mesh_paths = [path for path, _ in meshes]
    import_info = {
        "import_format": fmt,
        "download_source": download.get("source", ""),
        "download_url": download.get("url", ""),
        "file_sha256": download.get("sha256", ""),
        "file_bytes": download.get("bytes", 0),
        "cache_file": download.get("path", ""),
        "mesh_assets": mesh_paths,
        "floor_aligned": bool(align_to_floor),
        "imported_at": api.now_iso(),
    }
    meta = build_metadata(summary, import_info)
    apply_asset_metadata(u, mesh_paths, meta)
    sidecar = write_sidecar_json(u, meta)

    result = {
        "asset_id": asset_id,
        "title": summary["title"],
        "destination_path": destination_path,
        "import_format": fmt,
        "mesh_assets": mesh_paths,
        "file_sha256": download.get("sha256", ""),
        "file_bytes": download.get("bytes", 0),
        "download_source": download.get("source", ""),
        "cached": bool(download.get("cached", False)),
        "warning": download.get("warning", ""),
        "sidecar": sidecar,
        "metadata": meta,
        "actors": [],
        "actor_labels": [],
        "floor_aligned": False,
        "failed_attempts": failures,
    }

    if not place_in_level:
        return result

    target = resolve_target_location(u, target_location)
    actors = []
    labels = []
    for index, (path, mesh) in enumerate(meshes):
        actor = spawn_actor_from_object(u, mesh, target)
        if actor is None:
            continue
        label = "3DFreeland_" + name + ("" if len(meshes) == 1 else "_%02d" % (index + 1))
        try:
            actor.set_actor_label(label)
        except Exception:
            pass
        try:
            actor.set_folder_path("3DFreeland/" + name)
        except Exception:
            pass
        actors.append(actor)
        labels.append(label)

    if actors:
        bounds = [actor_bounds(actor) for actor in actors]
        shift = compute_ground_translation(bounds, target, align_to_floor=align_to_floor,
                                           align_center_xy=True)
        if any(abs(shift[axis]) > 1e-6 for axis in ("dx", "dy", "dz")):
            for actor in actors:
                loc = actor.get_actor_location()
                new_location = u.Vector(float(loc.x) + shift["dx"], float(loc.y) + shift["dy"],
                                        float(loc.z) + shift["dz"])
                try:
                    actor.set_actor_location(new_location, False, False)
                except Exception:
                    try:
                        actor.set_actor_location(new_location)
                    except Exception:
                        pass
        tags = build_actor_tags(meta)
        for actor in actors:
            try:
                actor.set_editor_property("tags", tags)
            except Exception:
                pass
        result["actors"] = labels
        result["actor_labels"] = labels
        result["floor_aligned"] = bool(align_to_floor)
        result["placement"] = {
            "target": list(target),
            "translation": [shift["dx"], shift["dy"], shift["dz"]],
            "combined_min": list(shift["min"]),
            "combined_max": list(shift["max"]),
        }
    return result


def import_asset_by_id(asset_id, cache_dir=None, catalog=None, **kwargs):
    """Look the asset up in the catalog (cache fallback) and import it."""
    cache_dir = cache_dir or api.default_cache_dir()
    if catalog is None:
        catalog = api.fetch_catalog(cache_dir)["catalog"]
    asset = api.find_asset(catalog, asset_id)
    if asset is None:
        raise ImportFailure("카탈로그에서 에셋을 찾을 수 없습니다: %s" % asset_id)
    return import_asset(asset, cache_dir=cache_dir, **kwargs)


def describe_result(result):
    """Multi-line summary for a completion message box."""
    lines = []
    if not result:
        return ""
    lines.append(result.get("title", result.get("asset_id", "")))
    lines.append("임포트 형식: %s (%s)" % (result.get("import_format", ""),
                                       "캐시 재사용" if result.get("cached") else "새로 다운로드"))
    lines.append("에셋 경로: %s" % result.get("destination_path", ""))
    lines.append("파일: %s · SHA-256 %s" % (
        api.format_bytes(result.get("file_bytes", 0)),
        (result.get("file_sha256", "") or "")[:16]))
    if result.get("actor_labels"):
        lines.append("레벨 배치: %s개 액터 · %s" % (
            len(result["actor_labels"]),
            "바닥 z=0 정렬" if result.get("floor_aligned") else "정렬 안 함"))
        placement = result.get("placement") or {}
        if placement.get("translation"):
            lines.append("이동량(dx,dy,dz): %.1f, %.1f, %.1f cm" % tuple(placement["translation"]))
    meta = result.get("metadata") or {}
    lines.append("라이선스: %s — %s" % (meta.get("df_license", ""), meta.get("df_license_url", "")))
    lines.append("출처: %s" % meta.get("df_attribution", ""))
    if result.get("warning"):
        lines.append("참고: %s" % result["warning"])
    return "\n".join(lines)
