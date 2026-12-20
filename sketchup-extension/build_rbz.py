#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build the installable SketchUp extension package (.rbz).

    python3 sketchup-extension/build_rbz.py
    python3 sketchup-extension/build_rbz.py --out sketchup-extension/dist/3dfreeland_sketchup_extension.rbz

An .rbz file is a ZIP archive that SketchUp's Extension Manager extracts into
the user's Plugins folder. The archive root holds the loader `dfreeland_assets.rb`
and the `dfreeland_assets/` implementation folder.

Outputs (in --out dir, default sketchup-extension/dist/):
  3dfreeland_sketchup_extension.rbz
  SHA256SUMS_sketchup.txt
"""
import argparse
import hashlib
import os
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
DIST_DIR = os.path.join(HERE, "dist")
VERSION = "1.0.0"
FIXED_DT = (2026, 12, 20, 0, 0, 0)

# Archive path (forward slashes) ← source path relative to sketchup-extension/
FILES = [
    ("dfreeland_assets.rb", "dfreeland_assets.rb"),
    ("dfreeland_assets/main.rb", "dfreeland_assets/main.rb"),
    ("dfreeland_assets/api_client.rb", "dfreeland_assets/api_client.rb"),
    ("dfreeland_assets/importer.rb", "dfreeland_assets/importer.rb"),
    ("dfreeland_assets/html/browser.html", "dfreeland_assets/html/browser.html"),
    ("dfreeland_assets/html/browser.js", "dfreeland_assets/html/browser.js"),
    ("dfreeland_assets/html/browser.css", "dfreeland_assets/html/browser.css"),
    ("dfreeland_assets/icons/toolbar_icon.png", "dfreeland_assets/icons/toolbar_icon.png"),
    ("dfreeland_assets/icons/toolbar_icon_large.png", "dfreeland_assets/icons/toolbar_icon_large.png"),
    ("dfreeland_assets/README.md", "dfreeland_assets/README.md"),
    ("dfreeland_assets/CHANGELOG.md", "dfreeland_assets/CHANGELOG.md"),
]


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def build(out_rbz):
    out_dir = os.path.dirname(os.path.abspath(out_rbz))
    os.makedirs(out_dir, exist_ok=True)
    missing = [src for _, src in FILES if not os.path.isfile(os.path.join(HERE, src))]
    if missing:
        raise SystemExit("missing extension files: %s" % ", ".join(missing))

    tmp = out_rbz + ".tmp"
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for arc, src in FILES:
            full = os.path.join(HERE, src)
            info = zipfile.ZipInfo(arc, date_time=FIXED_DT)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            info.create_system = 3
            with open(full, "rb") as f:
                zf.writestr(info, f.read())
    os.replace(tmp, out_rbz)

    sums_path = os.path.join(out_dir, "SHA256SUMS_sketchup.txt")
    with open(sums_path, "w", encoding="utf-8") as f:
        f.write("%s  %s\n" % (sha256(out_rbz), os.path.basename(out_rbz)))

    return {
        "rbz": out_rbz,
        "rbz_bytes": os.path.getsize(out_rbz),
        "rbz_sha256": sha256(out_rbz),
        "sums": sums_path,
        "entries": [arc for arc, _ in FILES],
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", default=os.path.join(DIST_DIR, "3dfreeland_sketchup_extension.rbz"))
    args = ap.parse_args()
    result = build(args.out)
    for key, value in result.items():
        print("%s: %s" % (key, value))
