#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build the installable Blender add-on package.

    python3 blender-addon/build_zip.py --out dist/3dfreeland_blender_addon.zip

Outputs:
  <out>.zip                     3dfreeland_blender_addon/__init__.py (Install from Disk)
  <out dir>/3dfreeland_blender_addon.py   single-file copy (also installable from disk)
  <out dir>/SHA256SUMS.txt
"""
import argparse
import hashlib
import os
import shutil
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
SOURCE = os.path.join(HERE, "3dfreeland_blender_addon.py")
MODULE = "3dfreeland_blender_addon"


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def build(out_zip):
    out_dir = os.path.dirname(os.path.abspath(out_zip))
    os.makedirs(out_dir, exist_ok=True)
    tmp = out_zip + ".tmp"
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.write(SOURCE, "%s/__init__.py" % MODULE)
        info = zipfile.ZipInfo("%s/README.txt" % MODULE)
        info.compress_type = zipfile.ZIP_DEFLATED
        zf.writestr(info, "3DFreeland Free 3D Assets — Blender add-on v1.0.0\n"
                          "Install via Edit > Preferences > Add-ons > Install from Disk...\n"
                          "\n"
                          "N-panel: 3D View > Sidebar (N) > 3DFreeland\n"
                          "Data: https://raw.githubusercontent.com/rjswnto789-sketch/3dfreeland-assets/main/api/v1/assets.json\n"
                          "License of the add-on code: MIT. Imported 3D assets: CC BY 4.0 (credit 3DFreeland).\n")
    os.replace(tmp, out_zip)
    single = os.path.join(out_dir, MODULE + ".py")
    shutil.copyfile(SOURCE, single)
    sums = []
    for p in (out_zip, single):
        sums.append("%s  %s" % (sha256(p), os.path.basename(p)))
    with open(os.path.join(out_dir, "SHA256SUMS.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(sums) + "\n")
    return {"zip": out_zip, "single_py": single, "zip_bytes": os.path.getsize(out_zip),
            "zip_sha256": sha256(out_zip), "single_sha256": sha256(single)}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(HERE, "dist", MODULE + ".zip"))
    args = ap.parse_args()
    print(build(args.out))
