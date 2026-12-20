"""Load the 3DFreeland catalog + API and normalize records for the pipeline."""
import json
import os
import re
import urllib.request

from . import config


def load_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def write_json(path, data, indent=1):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=indent)
        f.write("\n")


def http_get(url, timeout=30, headers=None):
    hdrs = {"User-Agent": "3DFreeland-Automation-Toolkit/1.0 (+https://github.com/rjswnto789-sketch/3dfreeland-assets)"}
    if headers:
        hdrs.update(headers)
    req = urllib.request.Request(url, headers=hdrs)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read(), dict(r.headers)


def download_file(url, dest, timeout=30):
    """Download url to dest atomically; skip when dest already exists."""
    if os.path.isfile(dest) and os.path.getsize(dest) > 0:
        return dest
    os.makedirs(os.path.dirname(os.path.abspath(dest)), exist_ok=True)
    data, _headers = http_get(url, timeout=timeout)
    tmp = dest + ".part"
    with open(tmp, "wb") as f:
        f.write(data)
    os.replace(tmp, dest)
    return dest


def _first_sentence(text, max_len=120):
    if not text:
        return ""
    t = re.sub(r"\s+", " ", text).strip()
    m = re.search(r"[.!?]\s", t)
    if m and m.start() > 12:
        t = t[: m.start() + 1]
    return t[:max_len].strip()


class AssetStore:
    """Merged view over catalog/assets.json and api/v1/assets.json."""

    def __init__(self, catalog_path=None, api_path=None, site=None, blog=None, repo=None, raw=None):
        self.site = (site or config.DEFAULT_SITE).rstrip("/")
        self.blog = (blog or config.DEFAULT_BLOG).rstrip("/")
        self.repo = (repo or config.DEFAULT_REPO).rstrip("/")
        self.raw = (raw or config.DEFAULT_RAW).rstrip("/")
        self.catalog_path = catalog_path or config.CATALOG_DEFAULT
        self.api_path = api_path or config.API_DEFAULT
        self.catalog = load_json(self.catalog_path)
        self.api = load_json(self.api_path) if self.api_path and os.path.isfile(self.api_path) else {"assets": []}
        self.catalog_assets = self.catalog.get("assets", [])
        self.api_assets = self.api.get("assets", [])
        self.catalog_by_id = {a["id"]: a for a in self.catalog_assets}
        self.api_by_id = {a["id"]: a for a in self.api_assets}
        self._records = {}

    # ------------------------------------------------------------------ ids
    def resolve_ids(self, spec=None, latest=None, all_assets=False):
        if all_assets:
            return [a["id"] for a in self.catalog_assets]
        if spec:
            if isinstance(spec, str):
                spec = [s.strip() for s in spec.split(",") if s.strip()]
            ids = []
            for token in spec:
                m = re.fullmatch(r"(first|last):(\d+)", token)
                if m:
                    n = int(m.group(2))
                    pool = [a["id"] for a in self.catalog_assets]
                    ids.extend(pool[:n] if m.group(1) == "first" else pool[-n:])
                else:
                    ids.append(token)
            return list(dict.fromkeys(ids))
        if latest:
            # latest by release timestamp (catalog array order can mix batches)
            def _key(a):
                rel = a.get("release") or {}
                return (str(rel.get("published_at") or a.get("updated_at") or ""), int(a.get("index") or 0))
            ordered = sorted(self.catalog_assets, key=_key)
            return [a["id"] for a in ordered[-int(latest):]]
        return [a["id"] for a in self.catalog_assets[-10:]]

    # -------------------------------------------------------------- records
    def record(self, aid):
        if aid in self._records:
            return self._records[aid]
        c = self.catalog_by_id.get(aid)
        a = self.api_by_id.get(aid)
        if c is None and a is None:
            raise KeyError("unknown asset id: %s" % aid)
        if c is not None:
            name = {"ko": c.get("name", {}).get("ko", aid), "en": c.get("name", {}).get("en", aid)}
            cat = config.category_info(c.get("category"), c.get("category_ko"))
            desc_ko = (a or {}).get("descriptions", {}).get("ko") or c.get("description") or ""
            desc_en = (a or {}).get("descriptions", {}).get("en") or ""
            tags = (a or {}).get("tags") or c.get("tags") or []
            cs = c.get("specs", {})
            dims_mm = list(cs.get("dimensions_mm") or [])
            dims_m = None
            if len(dims_mm) == 3:
                dims_m = {"x": round(dims_mm[0] / 1000.0, 3), "y": round(dims_mm[1] / 1000.0, 3), "z": round(dims_mm[2] / 1000.0, 3)}
            elif (a or {}).get("specs", {}).get("dimensions_m"):
                dm = a["specs"]["dimensions_m"]
                dims_m = {"x": dm.get("x"), "y": dm.get("y"), "z": dm.get("z")}
                dims_mm = [int(round((dm.get(k) or 0) * 1000)) for k in ("x", "y", "z")]
            tset = cs.get("texture_sets") or []
            tres = cs.get("texture_resolution")
            if isinstance(tres, dict) and tres:
                mx = max([v for v in tres.values() if isinstance(v, int)] or [0])
                res_label = "2K" if mx >= 2048 else ("1024" if mx >= 1024 else "512")
            else:
                res_label = (a or {}).get("specs", {}).get("texture_resolution") or "2K"
            files = c.get("files") or []
            spec = {
                "triangles": cs.get("triangles", (a or {}).get("specs", {}).get("triangles")),
                "objects": cs.get("objects", (a or {}).get("specs", {}).get("objects")),
                "materials": cs.get("materials", (a or {}).get("specs", {}).get("materials")),
                "dimensions_mm": dims_mm,
                "dimensions_m": dims_m,
                "units": cs.get("units", "meters"),
                "texture_sets": tset,
                "texture_sets_count": len(tset) if tset else (a or {}).get("specs", {}).get("texture_sets_count"),
                "texture_resolution": res_label,
                "quality": cs.get("quality", ""),
                "vertices": (a or {}).get("specs", {}).get("vertices"),
                "rigged": bool(cs.get("rigged", (a or {}).get("specs", {}).get("rigged", False))),
                "animations": (a or {}).get("specs", {}).get("animations", []),
            }
            formats = list(c.get("formats") or [])
            release = c.get("release") or {}
            page_url = c.get("source_page") or (self.site + "/model/" + aid)
            preview_url = (a or {}).get("preview", {}).get("image_url") or ""
            updated_at = (c.get("updated_at") or (a or {}).get("updated_at") or "")[:10]
            quality_score = (a or {}).get("quality", {}).get("score")
            license_id = c.get("license") or (a or {}).get("license", {}).get("id") or config.LICENSE_ID
            license_url = c.get("license_url") or (a or {}).get("license", {}).get("url") or config.LICENSE_URL
            author = c.get("author") or (a or {}).get("author") or config.AUTHOR
            web_glb_url = (a or {}).get("download", {}).get("web_glb_url") or ""
        else:
            name = {"ko": a.get("titles", {}).get("ko", aid), "en": a.get("titles", {}).get("en", aid)}
            cat = config.category_info(a.get("category") or {})
            desc_ko = a.get("descriptions", {}).get("ko", "")
            desc_en = a.get("descriptions", {}).get("en", "")
            tags = a.get("tags") or []
            sp = a.get("specs", {})
            dm = sp.get("dimensions_m") or {}
            dims_m = {"x": dm.get("x"), "y": dm.get("y"), "z": dm.get("z")} if dm else None
            dims_mm = [int(round((dm.get(k) or 0) * 1000)) for k in ("x", "y", "z")] if dm else []
            files = []
            for f in a.get("download", {}).get("github_files") or []:
                files.append({"filename": f.get("filename"), "format": f.get("format"), "size": f.get("bytes"),
                              "sha256": f.get("sha256"), "url": f.get("url"), "description": f.get("description", "")})
            spec = {
                "triangles": sp.get("triangles"), "objects": sp.get("objects"), "materials": sp.get("materials"),
                "dimensions_mm": dims_mm, "dimensions_m": dims_m, "units": "meters",
                "texture_sets": sp.get("texture_sets") or [], "texture_sets_count": sp.get("texture_sets_count"),
                "texture_resolution": sp.get("texture_resolution") or "2K", "quality": sp.get("texture_note", ""),
                "vertices": sp.get("vertices"), "rigged": bool(sp.get("rigged")), "animations": sp.get("animations") or [],
            }
            formats = list((a.get("formats") or {}).get("list") or []) + list((a.get("formats") or {}).get("extras") or [])
            release = a.get("download", {}).get("github_release") or {}
            page_url = a.get("download", {}).get("page_url") or (self.site + "/model/" + aid)
            preview_url = a.get("preview", {}).get("image_url") or ""
            updated_at = (a.get("updated_at") or "")[:10]
            quality_score = a.get("quality", {}).get("score")
            license_id = a.get("license", {}).get("id") or config.LICENSE_ID
            license_url = a.get("license", {}).get("url") or config.LICENSE_URL
            author = a.get("author") or config.AUTHOR
            web_glb_url = a.get("download", {}).get("web_glb_url") or ""
        rec = {
            "id": aid,
            "name": name,
            "category": cat,
            "description": {"ko": desc_ko, "en": desc_en},
            "first_sentence": _first_sentence(desc_ko),
            "tags": tags,
            "license": {"id": license_id, "url": license_url, "author": author},
            "specs": spec,
            "formats": list(dict.fromkeys(formats)),
            "files": files,
            "release": release,
            "page_url": page_url,
            "preview_image_url": preview_url,
            "web_glb_url": web_glb_url,
            "updated_at": updated_at,
            "quality_score": quality_score,
            "in_catalog": c is not None,
            "in_api": a is not None,
            "catalog_raw": c,
            "api_raw": a,
        }
        self._records[aid] = rec
        return rec

    def records(self, ids):
        return [self.record(i) for i in ids]


# ---------------------------------------------------------------- previews
def find_local_preview(previews_dir, aid):
    """Find the best local preview image for an asset id inside previews_dir."""
    if not previews_dir or not os.path.isdir(previews_dir):
        return None
    found = []
    d = os.path.join(previews_dir, aid)
    if os.path.isdir(d):
        for fn in os.listdir(d):
            low = fn.lower()
            if low.endswith((".webp", ".jpg", ".jpeg", ".png")):
                score = 1
                if "미리보기" in fn:
                    score += 10
                if "hero" in low or "poster" in low:
                    score += 6
                if "detail" in low or "side" in low or "top" in low:
                    score -= 2
                found.append((score, os.path.join(d, fn)))
    for name in (aid + "_hero.webp", aid + "_hero.jpg", aid + ".webp", aid + ".jpg", aid + ".png"):
        p = os.path.join(previews_dir, name)
        if os.path.isfile(p):
            found.append((5, p))
    if not found:
        # direct child folders whose preview title starts with asset name are not guessed
        return None
    found.sort(key=lambda t: (-t[0], t[1]))
    return found[0][1]


def resolve_preview_path(rec, previews_dir=None, cache_dir=None, allow_download=True, timeout=30):
    """Return a local preview image path for a record (local renders -> API preview -> repo previews)."""
    aid = rec["id"]
    p = find_local_preview(previews_dir, aid)
    if p:
        return p
    if cache_dir and allow_download and rec.get("preview_image_url"):
        dest = os.path.join(cache_dir, "previews", aid + ".webp")
        try:
            return download_file(rec["preview_image_url"], dest, timeout=timeout)
        except Exception:
            pass
    return None
