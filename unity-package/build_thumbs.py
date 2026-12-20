#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build Unity-friendly JPEG thumbnails for the 3DFreeland catalog.

Unity's Texture2D.LoadImage / ImageConversion only decode PNG, JPG and EXR — the
3DFreeland site serves WebP previews, so the Unity editor plugin cannot show
``preview.image_url`` directly.  This script converts every asset's preview image
into a small progressive JPEG under ``catalog/thumbs-jpg/<id>.jpg`` which the
plugin downloads from raw.githubusercontent.com (cached in
``Library/3DFreelandCache/thumbs/``).

    python3 unity-package/build_thumbs.py                 # only missing ids
    python3 unity-package/build_thumbs.py --force         # rebuild everything
    python3 unity-package/build_thumbs.py --only wine-cellar-cabinet-oak,props-01-...

Source of truth: ``api/v1/assets.json`` (``assets[].preview.image_url``).
"""
import argparse
import concurrent.futures
import io
import json
import os
import sys
import time
import urllib.request

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
DEFAULT_MANIFEST = os.path.join(REPO, "api", "v1", "assets.json")
DEFAULT_OUT = os.path.join(REPO, "catalog", "thumbs-jpg")
USER_AGENT = "3DFreeland-UnityThumbs/1.0 (+https://github.com/rjswnto789-sketch/3dfreeland-assets)"
BG = (27, 29, 36)  # opaque backdrop for alpha previews (matches the editor window panel)


def fetch(url, timeout=40, retries=3):
    last = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={
                "User-Agent": USER_AGENT,
                "Accept": "image/webp,image/jpeg,image/png,*/*;q=0.8",
            })
            with urllib.request.urlopen(req, timeout=timeout) as res:
                return res.read()
        except Exception as exc:  # noqa: BLE001 - retried and reported per asset
            last = exc
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError("download failed: %s" % last)


def convert(raw, max_width, quality):
    img = Image.open(io.BytesIO(raw))
    img.load()
    if img.mode in ("RGBA", "LA", "P"):
        img = img.convert("RGBA")
        canvas = Image.new("RGB", img.size, BG)
        canvas.paste(img, mask=img.split()[-1])
        img = canvas
    elif img.mode != "RGB":
        img = img.convert("RGB")
    if img.width > max_width:
        height = max(1, round(img.height * max_width / img.width))
        img = img.resize((max_width, height), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=quality, optimize=True, progressive=True)
    return buf.getvalue(), img.width, img.height


def process_asset(asset, out_dir, max_width, quality, force):
    asset_id = str(asset.get("id", "")).strip()
    url = str((asset.get("preview") or {}).get("image_url", "")).strip()
    dest = os.path.join(out_dir, asset_id + ".jpg")
    if not asset_id or "/" in asset_id or "\\" in asset_id or ".." in asset_id:
        return asset_id, "skipped", "invalid id", 0
    if os.path.isfile(dest) and not force and os.path.getsize(dest) > 0:
        return asset_id, "exists", "", os.path.getsize(dest)
    if not url:
        return asset_id, "failed", "no preview.image_url", 0
    try:
        raw = fetch(url)
        jpg, w, h = convert(raw, max_width, quality)
        tmp = dest + ".tmp"
        with open(tmp, "wb") as f:
            f.write(jpg)
        os.replace(tmp, dest)
        return asset_id, "built", "%dx%d" % (w, h), len(jpg)
    except Exception as exc:  # noqa: BLE001
        return asset_id, "failed", str(exc), 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", default=DEFAULT_MANIFEST)
    ap.add_argument("--out", default=DEFAULT_OUT)
    ap.add_argument("--width", type=int, default=560)
    ap.add_argument("--quality", type=int, default=80)
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--only", default="", help="comma-separated asset ids")
    args = ap.parse_args()

    with open(args.manifest, "r", encoding="utf-8") as f:
        catalog = json.load(f)
    assets = catalog.get("assets", [])
    only = {s.strip() for s in args.only.split(",") if s.strip()}
    if only:
        assets = [a for a in assets if a.get("id") in only]
    os.makedirs(args.out, exist_ok=True)

    counts = {"built": 0, "exists": 0, "skipped": 0, "failed": 0}
    total_bytes = 0
    failures = []
    started = time.time()
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = [pool.submit(process_asset, a, args.out, args.width, args.quality, args.force) for a in assets]
        for fut in concurrent.futures.as_completed(futures):
            asset_id, status, detail, size = fut.result()
            counts[status] = counts.get(status, 0) + 1
            total_bytes += size
            if status == "failed":
                failures.append((asset_id, detail))
                print("FAIL %-44s %s" % (asset_id, detail), flush=True)
            elif status == "built":
                print("ok   %-44s %7d B  %s" % (asset_id, size, detail), flush=True)

    ok_ids = []
    for a in assets:
        p = os.path.join(args.out, str(a.get("id", "")) + ".jpg")
        if os.path.isfile(p) and os.path.getsize(p) > 0:
            ok_ids.append(str(a.get("id")))
    manifest_path = os.path.join(args.out, "_manifest.json")
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump({
            "schema": 1,
            "description": "3DFreeland catalog previews converted to JPEG for clients that cannot decode WebP (Unity Texture2D.LoadImage).",
            "source": "api/v1/assets.json preview.image_url",
            "format": "JPEG",
            "max_width": args.width,
            "jpeg_quality": args.quality,
            "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "count": len(ok_ids),
            "ids": sorted(ok_ids),
        }, f, ensure_ascii=False, indent=1)
        f.write("\n")

    elapsed = time.time() - started
    print("done in %.1fs: %s · %d files · %.2f MB available (built this run: %.2f MB)"
          % (elapsed, counts, len(ok_ids), sum(os.path.getsize(os.path.join(args.out, i + ".jpg")) for i in ok_ids) / 1e6,
             total_bytes / 1e6))
    if failures:
        print("failures: %d" % len(failures))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
