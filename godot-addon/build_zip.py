#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build the installable Godot 4.x add-on package.

    python3 godot-addon/build_zip.py --out dist/3dfreeland_godot_addon.zip

The zip contains `addons/3dfreeland/...` at its root, so it can be extracted
directly into a Godot project folder (res://addons/3dfreeland/...) or selected
with the editor's AssetLib "Install..." button.

Outputs:
  <out>.zip                  addons/3dfreeland/{plugin.cfg,plugin.gd,dock.tscn,dock.gd,api_client.gd,importer.gd,README.md}
  <out dir>/SHA256SUMS_godot.txt
"""
import argparse
import hashlib
import os
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ADDON_SRC = os.path.join(HERE, "addons", "3dfreeland")
ADDON_NAME = "3dfreeland"
FILES = [
    "plugin.cfg",
    "plugin.gd",
    "dock.tscn",
    "dock.gd",
    "api_client.gd",
    "importer.gd",
    "README.md",
]


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def build(out_zip):
    out_dir = os.path.dirname(os.path.abspath(out_zip))
    os.makedirs(out_dir, exist_ok=True)
    missing = [f for f in FILES if not os.path.isfile(os.path.join(ADDON_SRC, f))]
    if missing:
        raise SystemExit("missing addon files: %s" % ", ".join(missing))
    tmp = out_zip + ".tmp"
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zf:
        for name in FILES:
            src = os.path.join(ADDON_SRC, name)
            arc = "addons/%s/%s" % (ADDON_NAME, name)
            info = zipfile.ZipInfo(arc, date_time=(2026, 12, 20, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            with open(src, "rb") as f:
                zf.writestr(info, f.read())
        # editor reads plugin.cfg; keep a top-level notice too
        notice = ("3DFreeland Free 3D Assets — Godot 4.x editor plugin v1.0.0\n"
                  "Extract this zip into your Godot project folder, then enable\n"
                  "Project > Project Settings > Plugins > 3DFreeland Free 3D Assets.\n"
                  "Data: https://raw.githubusercontent.com/rjswnto789-sketch/3dfreeland-assets/main/api/v1/assets.json\n"
                  "Plugin code: MIT. Imported 3D assets: CC BY 4.0 (credit 3DFreeland).\n")
        info = zipfile.ZipInfo("README_INSTALL.txt", date_time=(2026, 12, 20, 0, 0, 0))
        info.compress_type = zipfile.ZIP_DEFLATED
        info.external_attr = 0o644 << 16
        zf.writestr(info, notice)
    os.replace(tmp, out_zip)
    sums_path = os.path.join(out_dir, "SHA256SUMS_godot.txt")
    line = "%s  %s\n" % (sha256(out_zip), os.path.basename(out_zip))
    with open(sums_path, "w", encoding="utf-8") as f:
        f.write(line)
    return {
        "zip": out_zip,
        "zip_bytes": os.path.getsize(out_zip),
        "zip_sha256": sha256(out_zip),
        "sums": sums_path,
        "files": ["addons/%s/%s" % (ADDON_NAME, n) for n in FILES],
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(HERE, "dist", "3dfreeland_godot_addon.zip"))
    args = ap.parse_args()
    result = build(args.out)
    for k, v in result.items():
        print("%s: %s" % (k, v))
