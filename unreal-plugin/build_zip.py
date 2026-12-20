#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build the installable Unreal Engine 5.x editor plugin package.

    python3 unreal-plugin/build_zip.py
    python3 unreal-plugin/build_zip.py --out-dir unreal-plugin/dist

Outputs (in --out-dir, default unreal-plugin/dist/):

  3dfreeland_unreal_plugin.zip   DFreelandAssets/... (uplugin + Content/Python/*.py + README.md)
                                 + README_INSTALL.txt at the zip root
                                 -> extract into <YourProject>/Plugins/DFreelandAssets/
  SHA256SUMS_unreal.txt          SHA-256 of the zip (same format as the other add-on releases)

The archives are deterministic (fixed timestamps, sorted entries) so rebuilding from the
same sources produces the same bytes.
"""
import argparse
import hashlib
import os
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN_DIR = os.path.join(HERE, "DFreelandAssets")
PLUGIN_NAME = "DFreelandAssets"
VERSION = "1.0.0"
ZIP_NAME = "3dfreeland_unreal_plugin.zip"
FIXED_DATE = (2026, 12, 20, 0, 0, 0)

FILES = [
    "DFreelandAssets.uplugin",
    "README.md",
    "Content/Python/init_unreal.py",
    "Content/Python/dfreeland_api.py",
    "Content/Python/dfreeland_importer.py",
    "Content/Python/dfreeland_browser.py",
]

INSTALL_NOTICE = """3DFreeland Free 3D Assets — Unreal Engine 5.x editor plugin v{version}
============================================================================

1) Extract this zip into  <YourProject>/Plugins/  so that the folder is
       <YourProject>/Plugins/DFreelandAssets/DFreelandAssets.uplugin
2) Open the project in Unreal Editor 5.1 - 5.5.
   The plugin is enabled by default (EnabledByDefault: true) and enables the built-in
   "Python Editor Script Plugin" and "Editor Scripting Utilities" plugins automatically.
   If needed: Edit > Plugins > Editor > 3DFreeland Free 3D Assets  -> enable -> restart.
3) Menu:   Tools > 3DFreeland Asset Browser

UI back-ends (picked automatically): Qt (PySide6/PySide2/QtPy/PyQt) window ->
Tkinter window -> local Web UI at http://127.0.0.1:8765/<token>/ in your browser.
CLI (any Python):  py <YourProject>/Plugins/DFreelandAssets/Content/Python/dfreeland_browser.py --search "sofa"

Imports go to /Game/3DFreeland/<id>/ ; the asset is placed in the current level with its
bottom at z=0 and recorded with df_asset_id / df_license / df_attribution metadata.
3D assets: CC BY 4.0 (최건주 / 3DFreeland) · code: MIT.
https://github.com/rjswnto789-sketch/3dfreeland-assets/releases/tag/unreal-addon-v1.0.0
"""


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _zip_info(name):
    info = zipfile.ZipInfo(name, date_time=FIXED_DATE)
    info.compress_type = zipfile.ZIP_DEFLATED
    info.external_attr = 0o644 << 16
    return info


def build(out_dir=None):
    out_dir = os.path.abspath(out_dir or os.path.join(HERE, "dist"))
    os.makedirs(out_dir, exist_ok=True)
    missing = [rel for rel in FILES if not os.path.isfile(os.path.join(PLUGIN_DIR, rel))]
    if missing:
        raise SystemExit("missing plugin files: %s" % ", ".join(missing))
    out_zip = os.path.join(out_dir, ZIP_NAME)
    tmp = out_zip + ".tmp"
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as archive:
        notice = INSTALL_NOTICE.format(version=VERSION).encode("utf-8")
        archive.writestr(_zip_info("README_INSTALL.txt"), notice)
        for rel in FILES:
            src = os.path.join(PLUGIN_DIR, rel)
            with open(src, "rb") as handle:
                data = handle.read()
            archive.writestr(_zip_info("%s/%s" % (PLUGIN_NAME, rel)), data)
    os.replace(tmp, out_zip)
    digest = sha256_file(out_zip)
    sums_path = os.path.join(out_dir, "SHA256SUMS_unreal.txt")
    with open(sums_path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write("%s  %s\n" % (digest, ZIP_NAME))
    return {"zip": out_zip, "sha256": digest, "bytes": os.path.getsize(out_zip),
            "sums": sums_path}


def main(argv=None):
    parser = argparse.ArgumentParser(description="Build 3dfreeland_unreal_plugin.zip")
    parser.add_argument("--out-dir", default=None)
    args = parser.parse_args(argv)
    result = build(args.out_dir)
    print("zip:    %s (%d bytes)" % (result["zip"], result["bytes"]))
    print("sha256: %s" % result["sha256"])
    print("sums:   %s" % result["sums"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
