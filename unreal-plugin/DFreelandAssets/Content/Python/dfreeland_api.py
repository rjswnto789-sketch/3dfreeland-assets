# -*- coding: utf-8 -*-
"""3DFreeland API client for the Unreal Engine 5.x editor plugin (MIT License).

https://github.com/rjswnto789-sketch/3dfreeland-assets

Standard-library only (Python 3.9+). `unreal` is NOT imported at module level, so the
catalog cache, Korean/English search, sorting, thumbnail, download and SHA-256
verification logic can be unit-tested outside the editor.

* catalog:  api/v1/assets.json (live) + offline cache `<cache>/assets.json`
* search:   Korean/English keywords (AND), category filter, sort modes
* thumbs:   catalog/thumbs-jpg/<id>.jpg mirrored from raw.githubusercontent.com
* download: GitHub Releases original GLB (byte size + SHA-256 from the catalog),
            site web GLB (size check + SHA-256 verify record), FBX/OBJ fallback
"""

import hashlib
import json
import os
import ssl
import sys
import tempfile
import time
import zipfile
import urllib.error
import urllib.request

# ---------------------------------------------------------------------------
#  Constants (kept in sync with api/v1/assets.json and the other add-ons)
# ---------------------------------------------------------------------------
ADDON_VERSION = "1.0.0"
REPO_SLUG = "rjswnto789-sketch/3dfreeland-assets"
REPO_URL = "https://github.com/" + REPO_SLUG
RAW_BASE = "https://raw.githubusercontent.com/" + REPO_SLUG + "/main"
API_URL = RAW_BASE + "/api/v1/assets.json"
SITE_URL = "https://hanpan-free-assets.qlxmwhhihpalvhih.chatgpt.site"
LICENSE_ID = "CC BY 4.0"
LICENSE_URL = "https://creativecommons.org/licenses/by/4.0/"
AUTHOR = "최건주 (3DFreeland)"
ATTRIBUTION = "3DFreeland"
USER_AGENT = "3DFreeland-Unreal-Plugin/" + ADDON_VERSION
THUMBS_REPO_PATH = "/catalog/thumbs-jpg/"

DEFAULT_TIMEOUT = 20.0
DOWNLOAD_TIMEOUT = 120.0


# ---------------------------------------------------------------------------
#  Errors
# ---------------------------------------------------------------------------
class DFreelandError(Exception):
    """Base error for the 3DFreeland API client."""


class CatalogError(DFreelandError):
    """The catalog could not be loaded (network + offline cache both unavailable)."""


class DownloadError(DFreelandError):
    """A file could not be downloaded."""


class ChecksumError(DownloadError):
    """Downloaded bytes did not match the expected size or SHA-256."""


# ---------------------------------------------------------------------------
#  Small helpers
# ---------------------------------------------------------------------------
def ensure_dir(path):
    if path and not os.path.isdir(path):
        os.makedirs(path, exist_ok=True)
    return path


def safe_component(text, fallback="asset"):
    """Filesystem-safe single path component."""
    text = "" if text is None else str(text)
    out = []
    for ch in text:
        if ch.isalnum() or ch in "._-":
            out.append(ch)
        else:
            out.append("_")
    result = "".join(out).strip("._") or fallback
    return result


def _to_int(value, default=0):
    try:
        if value is None or isinstance(value, bool):
            return default
        return int(value)
    except (TypeError, ValueError):
        return default


def _to_float(value, default=0.0):
    try:
        if value is None or isinstance(value, bool):
            return default
        return float(value)
    except (TypeError, ValueError):
        return default


def _to_str(value, default=""):
    if value is None:
        return default
    text = str(value)
    return text if text != "" else default


def now_iso():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def format_bytes(count):
    count = _to_float(count, 0.0)
    if count >= 1024 * 1024 * 1024:
        return "%.2f GB" % (count / (1024.0 * 1024.0 * 1024.0))
    if count >= 1024 * 1024:
        return "%.1f MB" % (count / (1024.0 * 1024.0))
    if count >= 1024:
        return "%.1f KB" % (count / 1024.0)
    return "%d B" % int(count)


# ---------------------------------------------------------------------------
#  Cache location (Saved/3DFreelandCache inside the Unreal project)
# ---------------------------------------------------------------------------
def default_cache_dir():
    """`<Project>/Saved/3DFreelandCache` inside the editor, ~/.3dfreeland_cache outside."""
    try:
        import unreal  # noqa: F401  (only present inside the editor)
        saved = str(unreal.Paths.project_saved_dir())
        if saved:
            return os.path.join(saved, "3DFreelandCache")
    except Exception:
        pass
    return os.path.join(os.path.expanduser("~"), ".3dfreeland_cache")


def catalog_cache_path(cache_dir):
    return os.path.join(cache_dir, "assets.json")


def catalog_meta_path(cache_dir):
    return os.path.join(cache_dir, "catalog_meta.json")


def verify_record_path(cache_dir, asset_id):
    return os.path.join(cache_dir, "verify", safe_component(asset_id) + ".json")


def thumb_cache_path(cache_dir, asset_id):
    return os.path.join(cache_dir, "thumbs", safe_component(asset_id) + ".jpg")


def model_cache_dir(cache_dir, asset_id):
    return ensure_dir(os.path.join(cache_dir, "models", safe_component(asset_id)))


def _atomic_write_bytes(path, data):
    ensure_dir(os.path.dirname(path))
    fd, tmp = tempfile.mkstemp(prefix=".tmp-", dir=os.path.dirname(path) or ".")
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def sha256_file(path, chunk_size=1 << 20):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        while True:
            chunk = handle.read(chunk_size)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


# ---------------------------------------------------------------------------
#  HTTP (urllib with a TLS fallback for Unreal's bundled Python cert store)
# ---------------------------------------------------------------------------
def _ssl_contexts():
    contexts = []
    try:
        contexts.append(ssl.create_default_context())
    except Exception:
        pass
    try:
        import certifi  # optional
        contexts.append(ssl.create_default_context(cafile=certifi.where()))
    except Exception:
        pass
    try:
        contexts.append(ssl._create_unverified_context())
    except Exception:
        pass
    return contexts


def _is_cert_error(exc):
    reason = getattr(exc, "reason", exc)
    text = str(reason).lower()
    return "certificate" in text or isinstance(reason, ssl.SSLCertVerificationError)


def urlopen_with_fallback(url, timeout=DEFAULT_TIMEOUT, headers=None):
    """Open a URL; falls back to the bundled certifi / unverified context if the
    editor's Python has no CA bundle. Callers verify sizes + SHA-256 where available."""
    request = urllib.request.Request(url, headers=headers or {"User-Agent": USER_AGENT})
    contexts = _ssl_contexts()
    last_error = None
    for context in contexts:
        try:
            return urllib.request.urlopen(request, timeout=timeout, context=context)
        except urllib.error.HTTPError:
            raise
        except urllib.error.URLError as exc:
            last_error = exc
            if not _is_cert_error(exc):
                raise
        except ssl.SSLError as exc:
            last_error = exc
            continue
    raise last_error if last_error is not None else DownloadError("TLS 초기화 실패")


def http_get_bytes(url, timeout=DEFAULT_TIMEOUT, headers=None):
    with urlopen_with_fallback(url, timeout=timeout, headers=headers) as response:
        return response.read()


# ---------------------------------------------------------------------------
#  Catalog: live fetch + offline cache
# ---------------------------------------------------------------------------
def validate_catalog(data):
    if not isinstance(data, dict):
        raise CatalogError("카탈로그 JSON 최상위가 객체가 아닙니다.")
    assets = data.get("assets")
    if not isinstance(assets, list) or len(assets) == 0:
        raise CatalogError("카탈로그에 assets 목록이 없습니다.")
    for index, asset in enumerate(assets):
        if not isinstance(asset, dict) or not asset.get("id"):
            raise CatalogError("카탈로그 %d번째 에셋에 id가 없습니다." % index)
    return data


def save_catalog(cache_dir, data, source_url=API_URL):
    ensure_dir(cache_dir)
    payload = json.dumps(data, ensure_ascii=False).encode("utf-8")
    _atomic_write_bytes(catalog_cache_path(cache_dir), payload)
    meta = {
        "source_url": source_url,
        "fetched_at": now_iso(),
        "count": len(data.get("assets", [])),
        "generated_at": data.get("generated_at", ""),
        "bytes": len(payload),
    }
    _atomic_write_bytes(
        catalog_meta_path(cache_dir),
        json.dumps(meta, ensure_ascii=False, indent=1).encode("utf-8"),
    )
    return meta


def load_cached_catalog(cache_dir):
    path = catalog_cache_path(cache_dir)
    meta = {}
    try:
        with open(catalog_meta_path(cache_dir), "r", encoding="utf-8") as handle:
            meta = json.load(handle)
    except Exception:
        meta = {}
    if not os.path.isfile(path):
        return None, meta
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = validate_catalog(json.load(handle))
        return data, meta
    except Exception:
        return None, meta


def fetch_catalog(cache_dir=None, api_url=None, offline_only=False, timeout=DEFAULT_TIMEOUT,
                  max_age_seconds=0.0, log=None):
    """Return {catalog, source, fetched_at, count, error}.

    source: "network" (fresh download) | "cache" (offline / network failure fallback) |
            "cache-fresh" (cache younger than max_age_seconds)
    Raises CatalogError only when no usable catalog exists at all.
    """
    cache_dir = cache_dir or default_cache_dir()
    api_url = api_url or API_URL
    ensure_dir(cache_dir)
    cached, meta = load_cached_catalog(cache_dir)

    if cached and max_age_seconds and max_age_seconds > 0:
        fetched_ts = 0.0
        try:
            fetched_ts = time.mktime(time.strptime(meta.get("fetched_at", ""), "%Y-%m-%dT%H:%M:%SZ")) - time.timezone
        except Exception:
            fetched_ts = 0.0
        if fetched_ts and (time.time() - fetched_ts) <= max_age_seconds:
            return {
                "catalog": cached, "source": "cache-fresh",
                "fetched_at": meta.get("fetched_at", ""), "count": len(cached["assets"]),
                "error": "",
            }

    if offline_only:
        if cached:
            return {
                "catalog": cached, "source": "cache",
                "fetched_at": meta.get("fetched_at", ""), "count": len(cached["assets"]),
                "error": "",
            }
        raise CatalogError("오프라인 캐시가 없습니다: %s — 한 번 이상 온라인으로 카탈로그를 받아야 합니다." % catalog_cache_path(cache_dir))

    error_text = ""
    try:
        raw = http_get_bytes(api_url, timeout=timeout, headers={
            "User-Agent": USER_AGENT, "Accept": "application/json"})
        data = validate_catalog(json.loads(raw.decode("utf-8")))
        meta = save_catalog(cache_dir, data, api_url)
        return {
            "catalog": data, "source": "network",
            "fetched_at": meta["fetched_at"], "count": len(data["assets"]), "error": "",
        }
    except Exception as exc:
        error_text = "%s: %s" % (type(exc).__name__, exc)
        if log:
            log("catalog network fetch failed (%s) — trying offline cache" % error_text)

    if cached:
        return {
            "catalog": cached, "source": "cache",
            "fetched_at": meta.get("fetched_at", ""), "count": len(cached["assets"]),
            "error": error_text,
        }
    raise CatalogError("카탈로그를 불러오지 못했고 오프라인 캐시도 없습니다: %s" % error_text)


def asset_index(catalog):
    index = {}
    for asset in (catalog or {}).get("assets", []) or []:
        if isinstance(asset, dict) and asset.get("id"):
            index[str(asset["id"])] = asset
    return index


def find_asset(catalog, asset_id):
    if not catalog or not asset_id:
        return None
    for asset in catalog.get("assets", []) or []:
        if isinstance(asset, dict) and str(asset.get("id")) == str(asset_id):
            return asset
    return None


def list_categories(catalog):
    """[{id, ko, en, count}] — from catalog.categories, else counted from assets."""
    categories = (catalog or {}).get("categories")
    if isinstance(categories, list) and categories:
        out = []
        for entry in categories:
            if not isinstance(entry, dict):
                continue
            out.append({
                "id": _to_str(entry.get("id")),
                "ko": _to_str(entry.get("ko"), _to_str(entry.get("id"))),
                "en": _to_str(entry.get("en"), _to_str(entry.get("id"))),
                "count": _to_int(entry.get("count"), 0),
            })
        return out
    counts = {}
    names = {}
    for asset in (catalog or {}).get("assets", []) or []:
        category = asset.get("category") or {}
        cid = _to_str(category.get("id"))
        if not cid:
            continue
        counts[cid] = counts.get(cid, 0) + 1
        names[cid] = (category.get("ko") or cid, category.get("en") or cid)
    return [{"id": cid, "ko": names[cid][0], "en": names[cid][1], "count": counts[cid]}
            for cid in counts]


# ---------------------------------------------------------------------------
#  Search (mirrors unity-package/.../DFreelandApiClient.cs Search())
# ---------------------------------------------------------------------------
SORT_MODES = ("relevance", "triangles_asc", "triangles_desc", "name", "quality", "newest")
SORT_LABELS = {
    "relevance": "관련도순",
    "triangles_asc": "삼각형 적은 순",
    "triangles_desc": "삼각형 많은 순",
    "name": "이름순",
    "quality": "품질 점수순",
    "newest": "최신순",
}


def _asset_search_haystack(asset):
    titles = asset.get("titles") or {}
    desc = asset.get("descriptions") or {}
    cat = asset.get("category") or {}
    tags = asset.get("tags") or []
    title = ((_to_str(titles.get("ko")) + " " + _to_str(titles.get("en")) + " " + _to_str(asset.get("id")))).lower()
    tag_text = " ".join(_to_str(tag) for tag in tags).lower()
    cat_text = (_to_str(cat.get("id")) + " " + _to_str(cat.get("ko")) + " " + _to_str(cat.get("en"))).lower()
    desc_text = (_to_str(desc.get("ko")) + " " + _to_str(desc.get("en"))).lower()
    return title, tag_text, cat_text, desc_text, titles, cat, tags


def search_assets(catalog, query="", category_id="", sort="relevance", limit=0):
    """Keyword (Korean/English, whitespace = AND) + category + sort search.

    Returns a list of asset dicts (catalog order preserved for ties).
    """
    assets = (catalog or {}).get("assets") or []
    q = (query or "").strip().lower()
    tokens = [tok.strip(", ") for tok in q.split()]
    tokens = [tok for tok in tokens if tok]
    cat_filter = (category_id or "").strip().lower()
    if cat_filter in ("all", "전체", "*"):
        cat_filter = ""

    ranked = []
    for asset in assets:
        if not isinstance(asset, dict):
            continue
        title_hay, tag_hay, cat_hay, desc_hay, titles, cat, tags = _asset_search_haystack(asset)
        if cat_filter:
            if cat_filter not in (
                _to_str(cat.get("id")).lower(),
                _to_str(cat.get("ko")).lower(),
                _to_str(cat.get("en")).lower(),
            ):
                continue

        ko = _to_str(titles.get("ko"))
        en = _to_str(titles.get("en"))
        score = 0
        if tokens:
            matched = True
            for tok in tokens:
                if tok in title_hay:
                    score += 10
                elif tok in tag_hay:
                    score += 6
                elif tok in cat_hay:
                    score += 5
                elif tok in desc_hay:
                    score += 2
                else:
                    matched = False
                    break
            if not matched:
                continue
            if q in title_hay:
                score += 8
            if q == ko.lower() or q == en.lower():
                score += 10
            for tag in tags:
                if _to_str(tag).lower() == q:
                    score += 4
                    break
        else:
            score = 1

        specs = asset.get("specs") or {}
        ranked.append({
            "asset": asset,
            "score": score,
            "tri": _to_int(specs.get("triangles"), 0),
            "quality": _to_int((asset.get("quality") or {}).get("score"), 0),
            "name": ko if ko else en,
            "updated": _to_str(asset.get("updated_at")),
            "id": _to_str(asset.get("id")),
            "order": len(ranked),
        })

    mode = (sort or "relevance").lower()
    if mode == "triangles_asc":
        ranked.sort(key=lambda r: (r["tri"], -r["score"], r["id"]))
    elif mode == "triangles_desc":
        ranked.sort(key=lambda r: (-r["tri"], -r["score"], r["id"]))
    elif mode == "name":
        ranked.sort(key=lambda r: (r["name"], r["id"]))
    elif mode == "quality":
        ranked.sort(key=lambda r: (-r["quality"], -r["tri"], r["id"]))
    elif mode == "newest":
        # updated desc, score desc, id asc (stable sorts applied in reverse priority)
        ranked.sort(key=lambda r: r["id"])
        ranked.sort(key=lambda r: r["score"], reverse=True)
        ranked.sort(key=lambda r: r["updated"], reverse=True)
    else:
        ranked.sort(key=lambda r: (-r["score"], -r["quality"], -r["tri"], r["id"]))

    if limit and limit > 0:
        ranked = ranked[:limit]
    return [r["asset"] for r in ranked]


# ---------------------------------------------------------------------------
#  Thumbnails
# ---------------------------------------------------------------------------
def thumb_repo_path(asset_id):
    return THUMBS_REPO_PATH + safe_component(asset_id) + ".jpg"


def thumb_url(asset_id):
    return RAW_BASE + thumb_repo_path(asset_id)


def pick_preview_url(asset):
    preview = (asset or {}).get("preview") or {}
    url = _to_str(preview.get("image_url"))
    if url:
        return url
    return thumb_url(_to_str((asset or {}).get("id")))


def fetch_thumbnail(cache_dir, asset_id, url=None, timeout=DEFAULT_TIMEOUT, force=False):
    """Download (or reuse cached) `<cache>/thumbs/<id>.jpg`. Returns path or None."""
    asset_id = _to_str(asset_id)
    if not asset_id:
        return None
    ensure_dir(os.path.join(cache_dir, "thumbs"))
    dest = thumb_cache_path(cache_dir, asset_id)
    if not force and os.path.isfile(dest) and os.path.getsize(dest) > 0:
        return dest
    candidates = [url] if url else [thumb_url(asset_id)]
    for candidate in candidates:
        if not candidate:
            continue
        try:
            data = http_get_bytes(candidate, timeout=timeout, headers={
                "User-Agent": USER_AGENT, "Accept": "image/jpeg,image/*"})
            if data:
                _atomic_write_bytes(dest, data)
                return dest
        except Exception:
            continue
    return None


# ---------------------------------------------------------------------------
#  Download candidates (GLB primary; FBX / OBJ fallbacks)
# ---------------------------------------------------------------------------
def _release_files(asset):
    files = ((asset or {}).get("download") or {}).get("github_files")
    return files if isinstance(files, list) else []


def _normalize_file(entry, fmt=""):
    if not isinstance(entry, dict):
        return None
    url = _to_str(entry.get("url"))
    if not url:
        return None
    return {
        "url": url,
        "filename": _to_str(entry.get("filename")),
        "bytes": _to_int(entry.get("bytes"), 0),
        "sha256": _to_str(entry.get("sha256")).lower(),
        "format": _to_str(entry.get("format"), fmt),
        "description": _to_str(entry.get("description")),
    }


def pick_release_file(asset, fmt):
    for entry in _release_files(asset):
        if not isinstance(entry, dict):
            continue
        if _to_str(entry.get("format")).upper() != fmt.upper():
            continue
        normalized = _normalize_file(entry, fmt)
        if normalized:
            return normalized
    return None


def pick_glb(asset):
    """GitHub Release original GLB (bytes + sha256 known), else site web GLB."""
    if not isinstance(asset, dict):
        return None
    asset_id = _to_str(asset.get("id"), "model")
    release = pick_release_file(asset, "GLB")
    if release:
        if not release["filename"]:
            release["filename"] = asset_id + ".glb"
        release["source"] = "github_release"
        return release
    download = asset.get("download") or {}
    web = _to_str(download.get("web_glb_url")).strip()
    if web:
        specs = asset.get("specs") or {}
        return {
            "url": web,
            "filename": asset_id + ".glb",
            "bytes": _to_int(specs.get("web_glb_bytes"), 0),
            "sha256": "",
            "format": "GLB",
            "description": "web GLB",
            "source": "web_glb",
        }
    return None


def pick_fbx(asset):
    fbx = pick_release_file(asset, "FBX")
    if fbx:
        fbx["source"] = "github_release"
    return fbx


def pick_obj(asset):
    obj = pick_release_file(asset, "OBJ")
    if not obj:
        return None
    obj["source"] = "github_release"
    obj["mtl"] = pick_release_file(asset, "MTL")
    obj["textures"] = pick_release_file(asset, "TEXTURE_2K")
    return obj


# ---------------------------------------------------------------------------
#  Verify records (web GLB has no catalog hash — record the first verified hash)
# ---------------------------------------------------------------------------
def load_verify_record(cache_dir, asset_id):
    path = verify_record_path(cache_dir, asset_id)
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def save_verify_record(cache_dir, asset_id, source, url, byte_count, sha256):
    record = {
        "asset_id": asset_id,
        "source": source,
        "url": url,
        "bytes": byte_count,
        "sha256": sha256,
        "verified_at": now_iso(),
    }
    _atomic_write_bytes(
        verify_record_path(cache_dir, asset_id),
        json.dumps(record, ensure_ascii=False, indent=1).encode("utf-8"),
    )
    return record


# ---------------------------------------------------------------------------
#  Downloads with size + SHA-256 verification
# ---------------------------------------------------------------------------
def _safe_remove(path):
    try:
        if path and os.path.exists(path):
            os.remove(path)
    except OSError:
        pass


def download_file(url, dest_path, expected_bytes=0, expected_sha256="", progress=None,
                  timeout=DOWNLOAD_TIMEOUT, retries=2, log=None, chunk_size=262144):
    """Stream `url` to `dest_path` (.part + atomic rename) and verify size/SHA-256.

    Returns {path, bytes, sha256}. Raises ChecksumError (file removed) on mismatch,
    DownloadError after all retries fail.
    """
    ensure_dir(os.path.dirname(dest_path))
    expected_sha256 = (expected_sha256 or "").lower()
    last_error = None
    for attempt in range(max(0, retries) + 1):
        part = dest_path + ".part"
        _safe_remove(part)
        try:
            with urlopen_with_fallback(url, timeout=timeout, headers={
                    "User-Agent": USER_AGENT, "Accept": "*/*"}) as response:
                content_length = _to_int(response.headers.get("Content-Length"), 0)
                total = content_length or expected_bytes or 0
                digest = hashlib.sha256()
                received = 0
                with open(part, "wb") as handle:
                    while True:
                        chunk = response.read(chunk_size)
                        if not chunk:
                            break
                        handle.write(chunk)
                        digest.update(chunk)
                        received += len(chunk)
                        if progress:
                            try:
                                progress(received, total)
                            except Exception:
                                pass
            if expected_bytes and received != expected_bytes:
                raise ChecksumError("바이트 크기 불일치: 받은 %d B ≠ 기대 %d B (%s)" % (
                    received, expected_bytes, os.path.basename(dest_path)))
            actual_sha = digest.hexdigest()
            if expected_sha256 and actual_sha.lower() != expected_sha256:
                raise ChecksumError("SHA-256 불일치: %s ≠ %s (%s)" % (
                    actual_sha, expected_sha256, os.path.basename(dest_path)))
            os.replace(part, dest_path)
            return {"path": dest_path, "bytes": received, "sha256": actual_sha}
        except ChecksumError:
            _safe_remove(part)
            raise
        except urllib.error.HTTPError as exc:
            _safe_remove(part)
            last_error = exc
            if 400 <= exc.code < 500 and exc.code not in (408, 429):
                break  # not retryable
            if attempt < retries:
                time.sleep(0.5 * (attempt + 1))
        except Exception as exc:
            _safe_remove(part)
            last_error = exc
            if log:
                log("download attempt %d failed: %s: %s" % (attempt + 1, type(exc).__name__, exc))
            if attempt < retries:
                time.sleep(0.5 * (attempt + 1))
    raise DownloadError("다운로드 실패 (%s): %s: %s" % (
        url, type(last_error).__name__ if last_error else "Error", last_error))


def download_glb(cache_dir, asset, progress=None, timeout=DOWNLOAD_TIMEOUT, log=None, force=False):
    """Download (or reuse a verified cached) GLB for `asset`.

    Returns {path, bytes, sha256, source, url, filename, cached, warning}.
    """
    candidate = pick_glb(asset)
    if not candidate:
        raise DownloadError("이 에셋에는 GLB 다운로드 경로가 없습니다: %s" % _to_str((asset or {}).get("id"), "?"))
    asset_id = _to_str(asset.get("id"), "model")
    folder = model_cache_dir(cache_dir, asset_id)
    filename = safe_component(candidate.get("filename") or (asset_id + ".glb"), asset_id + ".glb")
    if not filename.lower().endswith(".glb"):
        filename += ".glb"
    dest = os.path.join(folder, filename)
    source = candidate["source"]
    record = load_verify_record(cache_dir, asset_id)
    warning = ""

    if not force and os.path.isfile(dest) and os.path.getsize(dest) > 0:
        if source == "github_release":
            size_ok = not candidate["bytes"] or os.path.getsize(dest) == candidate["bytes"]
            sha_ok = not candidate["sha256"] or sha256_file(dest) == candidate["sha256"]
            if size_ok and sha_ok:
                digest = candidate["sha256"] or sha256_file(dest)
                return {"path": dest, "bytes": os.path.getsize(dest), "sha256": digest,
                        "source": source, "url": candidate["url"], "filename": filename,
                        "cached": True, "warning": warning}
        else:
            size_ok = not candidate["bytes"] or os.path.getsize(dest) == candidate["bytes"]
            digest = sha256_file(dest)
            if size_ok and (not record or not record.get("sha256") or record.get("sha256") == digest):
                return {"path": dest, "bytes": os.path.getsize(dest), "sha256": digest,
                        "source": source, "url": candidate["url"], "filename": filename,
                        "cached": True, "warning": warning}
            if size_ok and record and record.get("sha256") and record.get("sha256") != digest:
                warning = "웹 GLB가 이전 검증 해시와 달라 다시 내려받습니다."

    result = download_file(candidate["url"], dest, expected_bytes=candidate["bytes"],
                           expected_sha256=candidate["sha256"], progress=progress,
                           timeout=timeout, log=log)
    if source == "web_glb":
        if record and record.get("sha256") and record.get("sha256") != result["sha256"]:
            warning = "웹 GLB 내용이 바뀌어 검증 해시를 새 값으로 갱신했습니다."
        save_verify_record(cache_dir, asset_id, source, candidate["url"],
                           result["bytes"], result["sha256"])
    return {"path": dest, "bytes": result["bytes"], "sha256": result["sha256"],
            "source": source, "url": candidate["url"], "filename": filename,
            "cached": False, "warning": warning}


def download_release_file(cache_dir, asset, fmt, progress=None, timeout=DOWNLOAD_TIMEOUT,
                          log=None, force=False):
    """Download a GitHub Release asset of format `fmt` into <cache>/models/<id>/."""
    entry = pick_release_file(asset, fmt)
    if not entry:
        raise DownloadError("이 에셋에는 %s 파일이 없습니다: %s" % (fmt, _to_str((asset or {}).get("id"), "?")))
    asset_id = _to_str(asset.get("id"), "model")
    folder = model_cache_dir(cache_dir, asset_id)
    filename = safe_component(entry.get("filename") or (asset_id + "." + fmt.lower()))
    dest = os.path.join(folder, filename)
    if not force and os.path.isfile(dest) and os.path.getsize(dest) > 0:
        size_ok = not entry["bytes"] or os.path.getsize(dest) == entry["bytes"]
        sha_ok = not entry["sha256"] or sha256_file(dest) == entry["sha256"]
        if size_ok and sha_ok:
            return {"path": dest, "bytes": os.path.getsize(dest),
                    "sha256": entry["sha256"] or sha256_file(dest),
                    "source": "github_release", "url": entry["url"],
                    "filename": filename, "cached": True}
    result = download_file(entry["url"], dest, expected_bytes=entry["bytes"],
                           expected_sha256=entry["sha256"], progress=progress,
                           timeout=timeout, log=log)
    result.update({"source": "github_release", "url": entry["url"], "filename": filename,
                   "cached": False})
    return result


def extract_zip_safely(zip_path, dest_dir, max_files=200, max_total_bytes=512 * 1024 * 1024):
    """Extract a TEXTURE_2K zip beside an FBX/OBJ, rejecting path traversal."""
    ensure_dir(dest_dir)
    extracted = []
    total = 0
    root = os.path.normpath(dest_dir)
    with zipfile.ZipFile(zip_path) as archive:
        for info in archive.infolist():
            if info.is_dir():
                continue
            name = info.filename.replace("\\", "/")
            parts = [p for p in name.split("/") if p not in ("", ".")]
            if not parts or name.startswith("/") or ".." in parts or ":" in name:
                continue
            target = os.path.normpath(os.path.join(root, *parts))
            if not (target == root or target.startswith(root + os.sep)):
                continue
            if len(extracted) >= max_files:
                break
            size = _to_int(info.file_size, 0)
            if total + size > max_total_bytes:
                continue
            ensure_dir(os.path.dirname(target))
            with archive.open(info, "r") as src, open(target, "wb") as dst:
                while True:
                    chunk = src.read(1 << 16)
                    if not chunk:
                        break
                    dst.write(chunk)
            total += size
            extracted.append(target)
    return extracted


def download_texture_zip_extract(cache_dir, asset, progress=None, timeout=DOWNLOAD_TIMEOUT,
                                 log=None, force=False):
    """Download TEXTURE_2K zip and extract next to the model files (FBX/OBJ textures)."""
    entry = pick_release_file(asset, "TEXTURE_2K")
    if not entry:
        return []
    asset_id = _to_str(asset.get("id"), "model")
    folder = model_cache_dir(cache_dir, asset_id)
    zip_name = safe_component(entry.get("filename") or (asset_id + "_textures_2k.zip"))
    dest_zip = os.path.join(folder, zip_name)
    if force or not (os.path.isfile(dest_zip) and
                     (not entry["bytes"] or os.path.getsize(dest_zip) == entry["bytes"]) and
                     (not entry["sha256"] or sha256_file(dest_zip) == entry["sha256"])):
        download_file(entry["url"], dest_zip, expected_bytes=entry["bytes"],
                      expected_sha256=entry["sha256"], progress=progress, timeout=timeout, log=log)
    return extract_zip_safely(dest_zip, folder)


# ---------------------------------------------------------------------------
#  Summaries & attribution
# ---------------------------------------------------------------------------
def format_dims(dims):
    x = _to_float(dims.get("x"), 0.0)
    y = _to_float(dims.get("y"), 0.0)
    z = _to_float(dims.get("z"), 0.0)
    return "%.2f × %.2f × %.2f m" % (x, y, z)


def asset_summary(asset):
    """Flat, UI/importer-ready dictionary for one catalog asset."""
    if not isinstance(asset, dict):
        return {}
    titles = asset.get("titles") or {}
    cat = asset.get("category") or {}
    specs = asset.get("specs") or {}
    license_obj = asset.get("license") or {}
    dims = specs.get("dimensions_m") or {}
    download = asset.get("download") or {}
    desc = asset.get("descriptions") or {}
    formats_obj = asset.get("formats") or {}
    quality_obj = asset.get("quality") or {}
    asset_id = _to_str(asset.get("id"))
    title_ko = _to_str(titles.get("ko"))
    title_en = _to_str(titles.get("en"))
    category_id = _to_str(cat.get("id"))
    category_ko = _to_str(cat.get("ko"), category_id)
    category_en = _to_str(cat.get("en"), category_id)
    formats = formats_obj.get("list")
    formats = [str(f) for f in formats] if isinstance(formats, list) else []
    tags = asset.get("tags")
    tags = [str(t) for t in tags] if isinstance(tags, list) else []
    page_url = _to_str(download.get("page_url")) or (
        SITE_URL + "/model/" + asset_id if asset_id else "")
    release_url = _to_str(download.get("github_release_url"))
    if not release_url:
        release_url = _to_str((download.get("github_release") or {}).get("url"))
    return {
        "id": asset_id,
        "title_ko": title_ko,
        "title_en": title_en,
        "title": title_ko or title_en or asset_id,
        "category_id": category_id,
        "category_ko": category_ko,
        "category_en": category_en,
        "triangles": _to_int(specs.get("triangles"), 0),
        "meshes": _to_int(specs.get("meshes"), 0),
        "materials": _to_int(specs.get("materials"), 0),
        "dims_x": _to_float(dims.get("x"), 0.0),
        "dims_y": _to_float(dims.get("y"), 0.0),
        "dims_z": _to_float(dims.get("z"), 0.0),
        "dims_text": format_dims(dims),
        "texture_resolution": _to_str(specs.get("texture_resolution")),
        "texture_sets_count": _to_int(specs.get("texture_sets_count"), 0),
        "formats": formats,
        "quality_score": _to_int(quality_obj.get("score"), 0),
        "updated_at": _to_str(asset.get("updated_at")),
        "license_id": _to_str(license_obj.get("id"), LICENSE_ID),
        "license_url": _to_str(license_obj.get("url"), LICENSE_URL),
        "author": _to_str(asset.get("author"), AUTHOR),
        "attribution": _to_str(license_obj.get("attribution"), ATTRIBUTION),
        "source_url": page_url,
        "page_url": page_url,
        "release_url": release_url,
        "description_ko": _to_str(desc.get("ko")),
        "description_en": _to_str(desc.get("en")),
        "thumb_url": pick_preview_url(asset),
        "thumb_jpg_url": thumb_url(asset_id),
        "tags": tags,
        "rigged": bool(specs.get("rigged", False)),
        "web_glb_bytes": _to_int(specs.get("web_glb_bytes"), 0),
        "has_release_glb": pick_release_file(asset, "GLB") is not None,
        "has_release_fbx": pick_release_file(asset, "FBX") is not None,
        "has_release_obj": pick_release_file(asset, "OBJ") is not None,
        "commercial": bool(license_obj.get("commercial", True)),
        "redistribution": bool(license_obj.get("redistribution", True)),
    }


def attribution_text(asset_or_summary):
    """Ready-to-paste CC BY 4.0 credit line."""
    if not isinstance(asset_or_summary, dict):
        return ""
    if "title_ko" in asset_or_summary:
        summary = asset_or_summary
    else:
        summary = asset_summary(asset_or_summary)
    title = summary.get("title_ko") or summary.get("title_en") or summary.get("id", "")
    title_en = summary.get("title_en") or ""
    if title and title_en and title_en != title:
        title = "%s (%s)" % (title, title_en)
    who = summary.get("author") or AUTHOR
    lic = summary.get("license_id") or LICENSE_ID
    url = summary.get("license_url") or LICENSE_URL
    source = "3DFreeland"
    source_url = summary.get("source_url") or ""
    if source_url:
        source += " " + source_url
    return '"%s" by %s — %s (%s), source: %s' % (title, who, lic, url, source)


# ---------------------------------------------------------------------------
#  CLI convenience (python3 dfreeland_api.py --search sofa)
# ---------------------------------------------------------------------------
def _cli(argv=None):
    import argparse
    parser = argparse.ArgumentParser(description="3DFreeland API client (Unreal plugin) — cache/search/download")
    parser.add_argument("--search", default="")
    parser.add_argument("--category", default="")
    parser.add_argument("--sort", default="relevance", choices=list(SORT_MODES))
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument("--cache-dir", default=None)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--refresh", action="store_true")
    parser.add_argument("--id", default="")
    parser.add_argument("--download-glb", default="", help="asset id to download + verify")
    parser.add_argument("--version", action="store_true")
    args = parser.parse_args(argv)
    if args.version:
        print("3DFreeland Unreal plugin api %s" % ADDON_VERSION)
        return 0
    cache_dir = args.cache_dir or default_cache_dir()
    result = fetch_catalog(cache_dir, offline_only=args.offline, max_age_seconds=0 if args.refresh else 300)
    catalog = result["catalog"]
    print("catalog: %d assets (%s, %s)" % (result["count"], result["source"], result["fetched_at"]))
    if args.download_glb:
        asset = find_asset(catalog, args.download_glb)
        if not asset:
            print("asset not found: %s" % args.download_glb)
            return 2
        info = download_glb(cache_dir, asset, progress=lambda r, t: None)
        print("GLB: %s (%s, sha256 %s%s)" % (
            info["path"], format_bytes(info["bytes"]), info["sha256"][:16],
            ", cached" if info["cached"] else ""))
        return 0
    query_id = args.id or args.search
    if args.id:
        asset = find_asset(catalog, args.id)
        assets = [asset] if asset else []
    else:
        assets = search_assets(catalog, args.search, args.category, args.sort, args.limit)
    for asset in assets:
        s = asset_summary(asset)
        print("- %s | %s | %s | %d tris | %s | %s" % (
            s["id"], s["title_ko"], s["category_ko"], s["triangles"], s["dims_text"], s["license_id"]))
    return 0


if __name__ == "__main__":
    sys.exit(_cli())
