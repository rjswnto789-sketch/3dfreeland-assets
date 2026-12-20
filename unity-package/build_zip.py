#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build the distributable 3DFreeland Unity Editor plugin artifacts.

    python3 unity-package/build_zip.py
    python3 unity-package/build_zip.py --out-dir unity-package/dist

Outputs (in --out-dir, default unity-package/dist/):

  3dfreeland_unity_package.zip              UPM package folder `com.dfreeland.assets/` (+ README_INSTALL.txt)
                                            → copy it into <Project>/Packages/com.dfreeland.assets/ (embedded package)
  com.dfreeland.assets-1.0.0.tgz            UPM tarball (`package/` root) → Package Manager > Add package from tarball...
  3DFreelandAssetsUnity-1.0.0.unitypackage  legacy .unitypackage archive → Assets > Import Package > Custom Package...
  SHA256SUMS_unity.txt                      SHA-256 of the three artifacts above

The UPM package itself can also be installed straight from git:
  https://github.com/rjswnto789-sketch/3dfreeland-assets.git?path=/unity-package/com.dfreeland.assets#main
"""
import argparse
import gzip
import hashlib
import io
import json
import os
import tarfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
PACKAGE_DIR = os.path.join(HERE, "com.dfreeland.assets")
PACKAGE_NAME = "com.dfreeland.assets"
VERSION = "1.0.0"
UNITYPACKAGE_ROOT = "Assets/3DFreeland"
FIXED_TS = 1797724800  # 2026-12-20T00:00:00Z — deterministic archives

FILES = [
    "package.json",
    "README.md",
    "CHANGELOG.md",
    "Editor/com.dfreeland.assets.Editor.asmdef",
    "Editor/DFreelandApiClient.cs",
    "Editor/DFreelandBrowserWindow.cs",
    "Editor/DFreelandImporter.cs",
    "Editor/DFreelandJson.cs",
    "Runtime/com.dfreeland.assets.Runtime.asmdef",
    "Runtime/DFreelandMetadata.cs",
]

INSTALL_NOTICE = """3DFreeland Free 3D Assets — Unity Editor plugin v{version}
================================================================

Three ways to install (pick one):

1) UPM embedded package (from this zip)
   Extract `com.dfreeland.assets/` into  <YourProject>/Packages/com.dfreeland.assets/
   Unity resolves the package on the next focus.

2) UPM tarball
   Package Manager (Window > Package Manager) > + > "Add package from tarball..."
   select `com.dfreeland.assets-{version}.tgz`.

3) UPM git URL (no download needed)
   Package Manager > + > "Add package from git URL..."
   https://github.com/rjswnto789-sketch/3dfreeland-assets.git?path=/unity-package/com.dfreeland.assets#main

4) Legacy .unitypackage
   Assets > Import Package > Custom Package... > `3DFreelandAssetsUnity-{version}.unitypackage`
   (imports into Assets/3DFreeland/ — use this OR the UPM install, not both)

Then open:  Window > 3DFreeland > Asset Browser

GLB import needs the glTFast package (com.unity.cloud.gltfast). The plugin detects it
and offers a one-click install; without it, OBJ + MTL + 2K textures are imported through
Unity's built-in ModelImporter as a fallback.

Catalog: https://raw.githubusercontent.com/rjswnto789-sketch/3dfreeland-assets/main/api/v1/assets.json
Offline cache: Library/3DFreelandCache/
License: plugin code MIT, imported 3D assets CC BY 4.0 (credit 3DFreeland).
""".format(version=VERSION)


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def read_bytes(rel):
    with open(os.path.join(PACKAGE_DIR, rel), "rb") as f:
        return f.read()


def check_package():
    missing = [f for f in FILES if not os.path.isfile(os.path.join(PACKAGE_DIR, f))]
    if missing:
        raise SystemExit("missing package files: " + ", ".join(missing))
    pkg = json.loads(read_bytes("package.json").decode("utf-8"))
    if pkg.get("name") != PACKAGE_NAME or pkg.get("version") != VERSION:
        raise SystemExit("package.json name/version mismatch: %r %r" % (pkg.get("name"), pkg.get("version")))
    for key in ("displayName", "description", "unity", "author", "license"):
        if not pkg.get(key):
            raise SystemExit("package.json missing required field: " + key)
    return pkg


def build_zip(out_path):
    tmp = out_path + ".tmp"
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zf:
        for rel in FILES:
            info = zipfile.ZipInfo("%s/%s" % (PACKAGE_NAME, rel), date_time=(2026, 12, 20, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            zf.writestr(info, read_bytes(rel))
        info = zipfile.ZipInfo("README_INSTALL.txt", date_time=(2026, 12, 20, 0, 0, 0))
        info.compress_type = zipfile.ZIP_DEFLATED
        info.external_attr = 0o644 << 16
        zf.writestr(info, INSTALL_NOTICE)
    os.replace(tmp, out_path)


def build_tarball(out_path):
    tmp = out_path + ".tmp"
    with open(tmp, "wb") as raw:
        with gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=FIXED_TS) as gz:
            with tarfile.open(fileobj=gz, mode="w", format=tarfile.USTAR_FORMAT) as tf:
                for rel in FILES:
                    data = read_bytes(rel)
                    info = tarfile.TarInfo("package/" + rel)
                    info.size = len(data)
                    info.mtime = FIXED_TS
                    info.mode = 0o644
                    info.uid = 0
                    info.gid = 0
                    info.uname = ""
                    info.gname = ""
                    tf.addfile(info, io.BytesIO(data))
    os.replace(tmp, out_path)


def unity_meta(guid, rel):
    if rel.endswith(".cs"):
        body = (
            "MonoImporter:\n"
            "  externalObjects: {}\n"
            "  serializedVersion: 2\n"
            "  defaultReferences: []\n"
            "  executionOrder: 0\n"
            "  icon: {instanceID: 0}\n"
            "  userData: \n"
            "  assetBundleName: \n"
            "  assetBundleVariant: \n"
        )
    elif rel.endswith(".asmdef"):
        body = (
            "AssemblyDefinitionImporter:\n"
            "  externalObjects: {}\n"
            "  userData: \n"
            "  assetBundleName: \n"
            "  assetBundleVariant: \n"
        )
    else:
        body = (
            "TextScriptImporter:\n"
            "  externalObjects: {}\n"
            "  userData: \n"
            "  assetBundleName: \n"
            "  assetBundleVariant: \n"
        )
    return ("fileFormatVersion: 2\nguid: %s\n" % guid) + body


def build_unitypackage(out_path):
    tmp = out_path + ".tmp"
    with open(tmp, "wb") as raw:
        with gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=FIXED_TS) as gz:
            with tarfile.open(fileobj=gz, mode="w", format=tarfile.USTAR_FORMAT) as tf:
                for rel in FILES:
                    guid = hashlib.md5(("%s/%s" % (PACKAGE_NAME, rel)).encode("utf-8")).hexdigest()
                    entries = [
                        ("asset", read_bytes(rel)),
                        ("asset.meta", unity_meta(guid, rel).encode("utf-8")),
                        ("pathname", ("%s/%s" % (UNITYPACKAGE_ROOT, rel)).encode("utf-8")),
                    ]
                    for name, data in entries:
                        info = tarfile.TarInfo("%s/%s" % (guid, name))
                        info.size = len(data)
                        info.mtime = FIXED_TS
                        info.mode = 0o644
                        info.uid = 0
                        info.gid = 0
                        info.uname = ""
                        info.gname = ""
                        tf.addfile(info, io.BytesIO(data))
    os.replace(tmp, out_path)


def build(out_dir):
    pkg = check_package()
    os.makedirs(out_dir, exist_ok=True)
    zip_path = os.path.join(out_dir, "3dfreeland_unity_package.zip")
    tgz_path = os.path.join(out_dir, "%s-%s.tgz" % (PACKAGE_NAME, VERSION))
    up_path = os.path.join(out_dir, "3DFreelandAssetsUnity-%s.unitypackage" % VERSION)
    sums_path = os.path.join(out_dir, "SHA256SUMS_unity.txt")

    build_zip(zip_path)
    build_tarball(tgz_path)
    build_unitypackage(up_path)

    lines = []
    for p in (zip_path, tgz_path, up_path):
        lines.append("%s  %s\n" % (sha256(p), os.path.basename(p)))
    with open(sums_path, "w", encoding="utf-8") as f:
        f.writelines(lines)

    return {
        "package": "%s@%s" % (PACKAGE_NAME, VERSION),
        "files": FILES,
        "zip": {"path": zip_path, "bytes": os.path.getsize(zip_path), "sha256": sha256(zip_path)},
        "tarball": {"path": tgz_path, "bytes": os.path.getsize(tgz_path), "sha256": sha256(tgz_path)},
        "unitypackage": {"path": up_path, "bytes": os.path.getsize(up_path), "sha256": sha256(up_path)},
        "sums": sums_path,
        "unity": pkg.get("unity"),
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", default=os.path.join(HERE, "dist"))
    args = ap.parse_args()
    result = build(args.out_dir)
    print(json.dumps(result, ensure_ascii=False, indent=2))
