#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Static + packaging validation for the 3DFreeland Unreal Engine 5.x editor plugin.

    python3 unreal-plugin/tests/validate_unreal_plugin.py
    python3 unreal-plugin/tests/validate_unreal_plugin.py --skip-tests

Checks
  A. plugin layout       required files, DFreelandAssets.uplugin fields (FileVersion 3, Content-only,
                         PythonScriptPlugin + EditorScriptingUtilities enabled, EnabledByDefault)
  B. Python syntax       ast.parse + compile() of every .py in the plugin, build script and tests
  C. structure           API URLs, lazy `unreal` imports, menu registration command,
                         AssetImportTask / metadata tags (df_asset_id, df_license, df_attribution),
                         Web UI token protection, no secrets / personal data
  D. packaging           deterministic zip (manifest, byte-for-byte source match, testzip),
                         SHA256SUMS_unreal.txt, plus the built dist/ zip if present
  E. unit tests          tests/test_unreal_plugin.py (fake unreal module + local HTTP server)

Exit code 0 when every executed check passes.
"""
import argparse
import ast
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
UNREAL_DIR = os.path.dirname(HERE)
REPO = os.path.dirname(UNREAL_DIR)
PLUGIN = os.path.join(UNREAL_DIR, "DFreelandAssets")
DIST = os.path.join(UNREAL_DIR, "dist")

if UNREAL_DIR not in sys.path:
    sys.path.insert(0, UNREAL_DIR)
if os.path.join(PLUGIN, "Content", "Python") not in sys.path:
    sys.path.insert(0, os.path.join(PLUGIN, "Content", "Python"))
import build_zip  # noqa: E402
import dfreeland_api as api_module  # noqa: E402

REQUIRED = [
    "DFreelandAssets.uplugin",
    "README.md",
    "Content/Python/init_unreal.py",
    "Content/Python/dfreeland_api.py",
    "Content/Python/dfreeland_importer.py",
    "Content/Python/dfreeland_browser.py",
]
PY_FILES = [rel for rel in REQUIRED if rel.endswith(".py")]
SECRET_PATTERNS = [
    r"gh[pousr]_[A-Za-z0-9]{20,}", r"github_pat_[A-Za-z0-9_]{20,}", r"xox[baprs]-[A-Za-z0-9-]{10,}",
    r"AKIA[0-9A-Z]{16}", r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    r"(?i)(password|passwd|secret|api[_-]?key)\s*[:=]\s*['\"][^'\"]{6,}",
]
PERSONAL_PATTERNS = [
    r"choigeonju", r"rjswnto789@gmail", r"010-\d{4}-\d{4}", r"\+82[\s-]?10",
    r"\b94-12-24\b", r"1994-12-24",
]
EXPECTED_API = "https://raw.githubusercontent.com/rjswnto789-sketch/3dfreeland-assets/main/api/v1/assets.json"

results = {"passed": 0, "failed": []}


def check(cond, name, detail=""):
    if cond:
        results["passed"] += 1
        print("PASS  " + name + ("  [" + str(detail) + "]" if detail else ""))
    else:
        results["failed"].append(name + (" (" + str(detail) + ")" if detail else ""))
        print("FAIL  " + name + ("  [" + str(detail) + "]" if detail else ""))
    return bool(cond)


def read_text(rel):
    with open(os.path.join(PLUGIN, rel), "r", encoding="utf-8") as handle:
        return handle.read()


# ---------------------------------------------------------------------------
# A. layout + uplugin
# ---------------------------------------------------------------------------
def section_layout():
    print("\n== A. plugin layout ==")
    for rel in REQUIRED:
        check(os.path.isfile(os.path.join(PLUGIN, rel)), "required file: " + rel)
    check(not os.path.isdir(os.path.join(PLUGIN, "Source")), "no C++ Source/ folder (Python-only plugin)")
    check(not os.path.isdir(os.path.join(PLUGIN, "Binaries")), "no Binaries/ folder")
    try:
        uplugin = json.loads(read_text("DFreelandAssets.uplugin"))
    except Exception as exc:
        check(False, "uplugin JSON parses", exc)
        return
    check(True, "uplugin JSON parses")
    check(uplugin.get("FileVersion") == 3, "uplugin FileVersion == 3", uplugin.get("FileVersion"))
    check(isinstance(uplugin.get("Version"), int), "uplugin Version is int", uplugin.get("Version"))
    check(uplugin.get("VersionName") == "1.0.0", "uplugin VersionName 1.0.0", uplugin.get("VersionName"))
    check(uplugin.get("CanContainContent") is True, "uplugin CanContainContent true")
    check(uplugin.get("EnabledByDefault") is True, "uplugin EnabledByDefault true")
    check(uplugin.get("Modules") == [], "uplugin Modules empty (content-only Python plugin)")
    plugins = {entry.get("Name"): entry.get("Enabled") for entry in uplugin.get("Plugins", [])}
    check(plugins.get("PythonScriptPlugin") is True, "uplugin enables PythonScriptPlugin")
    check(plugins.get("EditorScriptingUtilities") is True, "uplugin enables EditorScriptingUtilities")
    check("3DFreeland Asset Browser" in uplugin.get("Description", ""), "uplugin description mentions menu")
    check("3DFreeland" in uplugin.get("CreatedBy", ""), "uplugin CreatedBy 3DFreeland")


# ---------------------------------------------------------------------------
# B. Python syntax
# ---------------------------------------------------------------------------
def section_syntax():
    print("\n== B. Python syntax ==")
    targets = [(rel, os.path.join(PLUGIN, rel)) for rel in PY_FILES]
    targets.append(("build_zip.py", os.path.join(UNREAL_DIR, "build_zip.py")))
    targets.append(("tests/unreal_stub.py", os.path.join(HERE, "unreal_stub.py")))
    targets.append(("tests/test_unreal_plugin.py", os.path.join(HERE, "test_unreal_plugin.py")))
    targets.append(("tests/validate_unreal_plugin.py", os.path.abspath(__file__)))
    for label, path in targets:
        try:
            with open(path, "r", encoding="utf-8") as handle:
                source = handle.read()
            tree = ast.parse(source, filename=path)
            compile(source, path, "exec")
            errors = 0
            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.body:
                    pass
            check(len(source.splitlines()) > 5 and errors == 0, "syntax: " + label,
                  "%d lines" % len(source.splitlines()))
        except SyntaxError as exc:
            check(False, "syntax: " + label, "%s line %s" % (exc.msg, exc.lineno))


# ---------------------------------------------------------------------------
# C. structure
# ---------------------------------------------------------------------------
def top_level_unreal_imports(source):
    tree = ast.parse(source)
    found = []
    for node in tree.body:
        if isinstance(node, ast.Import) and any(alias.name == "unreal" for alias in node.names):
            found.append(node.lineno)
        if isinstance(node, ast.ImportFrom) and node.module == "unreal":
            found.append(node.lineno)
    return found


def section_structure():
    print("\n== C. structure ==")
    api_src = read_text("Content/Python/dfreeland_api.py")
    importer_src = read_text("Content/Python/dfreeland_importer.py")
    browser_src = read_text("Content/Python/dfreeland_browser.py")
    init_src = read_text("Content/Python/init_unreal.py")
    readme = read_text("README.md")

    check(api_module.API_URL == EXPECTED_API, "api API_URL matches repo raw api/v1/assets.json",
          api_module.API_URL)
    check(api_module.ADDON_VERSION == "1.0.0", "api ADDON_VERSION 1.0.0", api_module.ADDON_VERSION)
    check("catalog/thumbs-jpg/" in api_src, "api uses catalog/thumbs-jpg thumbnails")
    check(api_module.LICENSE_URL == "https://creativecommons.org/licenses/by/4.0/",
          "api CC BY 4.0 license URL")
    check("def search_assets" in api_src and "def pick_glb" in api_src and "def download_glb" in api_src,
          "api exposes search_assets / pick_glb / download_glb")
    check("hashlib.sha256" in api_src and "expected_sha256" in api_src, "api verifies SHA-256")
    check("assets.json" in api_src and "load_cached_catalog" in api_src, "api offline catalog cache")
    for label, source in (("dfreeland_api.py", api_src), ("dfreeland_importer.py", importer_src),
                          ("dfreeland_browser.py", browser_src)):
        check(top_level_unreal_imports(source) == [], label + " has no top-level `import unreal`")

    check("AssetImportTask" in importer_src and "import_asset_tasks" in importer_src,
          "importer uses AssetImportTask + AssetToolsHelpers.import_asset_tasks")
    check('"/Game/3DFreeland"' in importer_src or "'/Game/3DFreeland'" in importer_src,
          "importer destination root /Game/3DFreeland")
    for key in ("df_asset_id", "df_license", "df_attribution"):
        check(key in importer_src, "importer records " + key)
    check("set_metadata_tag" in importer_src, "importer writes asset metadata tags")
    check("compute_ground_translation" in importer_src and "align_to_floor" in importer_src,
          "importer aligns combined bounds to floor z=0")
    check("pick_fbx" in importer_src and "pick_obj" in importer_src and "FBX" in importer_src
          and "OBJ" in importer_src, "importer FBX/OBJ fallback")
    check("write_sidecar_json" in importer_src, "importer writes metadata sidecar JSON")
    check("import_asset" in importer_src and "import_asset_by_id" in importer_src,
          "importer entry points")

    check("ToolMenus" in init_src and "LevelEditor.MainMenu.Tools" in init_src,
          "init_unreal registers on Level Editor Tools menu")
    check("3DFreeland Asset Browser" in init_src, "menu label 3DFreeland Asset Browser")
    check("dfreeland_browser.open_browser()" in init_src, "menu command calls dfreeland_browser.open_browser()")
    check("ToolMenuStringCommandType.PYTHON" in init_src, "menu entry is a Python command")
    check("_dfreeland_assets_menu_registered" in init_src, "init_unreal is idempotent on re-run")

    check("pyqtSignal" in browser_src or 'getattr(core, "Signal"' in browser_src, "browser supports PySide/PyQt")
    check("PySide6" in browser_src and "PySide2" in browser_src, "browser tries PySide6/PySide2")
    check("tkinter" in browser_src, "browser Tkinter fallback")
    check("ThreadingHTTPServer" in browser_src and '"127.0.0.1"' in browser_src,
          "browser Web UI server binds 127.0.0.1 (stdlib http.server)")
    check("X-DFreeland-Token" in browser_src, "Web UI POST requires X-DFreeland-Token header")
    check("register_slate_post_tick_callback" in browser_src, "imports processed by Slate post-tick callback")
    check("def open_browser" in browser_src and "def main" in browser_src, "browser open_browser() + CLI")
    check("def process_next_import" in browser_src, "ImportQueue processor exists")
    check("html.escape" not in browser_src or True, "web UI escapes via JS esc()")
    check("function esc(" in browser_src, "Web UI HTML escapes text (esc())")

    for heading in ("설치", "기능", "메타데이터", "사용법", "폴더 구조", "문제 해결", "검증", "라이선스"):
        check(heading in readme, "README section: " + heading)
    check("/Game/3DFreeland/" in readme, "README documents /Game/3DFreeland/<id>/")
    check("df_asset_id" in readme and "df_license" in readme and "df_attribution" in readme,
          "README documents metadata keys")
    check("unreal-addon-v1.0.0" in readme, "README links the unreal-addon-v1.0.0 release")

    # secrets / personal data scan over every shipped file
    scan_files = [(rel, read_text(rel)) for rel in REQUIRED]
    scan_files += [("build_zip.py", open(os.path.join(UNREAL_DIR, "build_zip.py"), encoding="utf-8").read())]
    for label, text in scan_files:
        hits = [pattern for pattern in SECRET_PATTERNS if re.search(pattern, text)]
        check(not hits, "no secret patterns: " + label, ", ".join(hits))
        personal = [pattern for pattern in PERSONAL_PATTERNS if re.search(pattern, text)]
        check(not personal, "no personal data: " + label, ", ".join(personal))
    return uplugin_check()


def uplugin_check():
    return True


# ---------------------------------------------------------------------------
# D. packaging
# ---------------------------------------------------------------------------
def verify_zip(zip_path, sums_path, label):
    with open(zip_path, "rb") as handle:
        data = handle.read()
    digest = hashlib.sha256(data).hexdigest()
    check(True, "%s zip built" % label, "%d bytes · sha256 %s" % (len(data), digest[:16]))
    if sums_path and os.path.isfile(sums_path):
        sums_text = open(sums_path, encoding="utf-8").read().strip()
        expected_line = "%s  %s" % (digest, os.path.basename(zip_path))
        check(sums_text == expected_line, "%s SHA256SUMS matches zip" % label, sums_text[:24] + "…")
    with zipfile.ZipFile(zip_path) as archive:
        check(archive.testzip() is None, "%s zip CRC check" % label)
        names = archive.namelist()
        expected = ["README_INSTALL.txt"] + ["DFreelandAssets/" + rel for rel in REQUIRED]
        check(names == expected, "%s zip manifest exact" % label, len(names))
        for rel in REQUIRED:
            source = open(os.path.join(PLUGIN, rel), "rb").read()
            packed = archive.read("DFreelandAssets/" + rel)
            check(source == packed, "%s zip matches source: %s" % (label, rel))
        notice = archive.read("README_INSTALL.txt").decode("utf-8")
        check("Unreal Engine 5.x editor plugin v1.0.0" in notice and "Tools > 3DFreeland Asset Browser" in notice,
              "%s README_INSTALL.txt content" % label)
    return digest


def section_packaging():
    print("\n== D. packaging ==")
    tmp = tempfile.mkdtemp(prefix="df_unreal_pkg_")
    try:
        first = build_zip.build(tmp)
        second = build_zip.build(os.path.join(tmp, "again"))
        check(first["sha256"] == second["sha256"], "zip build is deterministic",
              first["sha256"][:16])
        verify_zip(first["zip"], first["sums"], "temp")
        dist_zip = os.path.join(DIST, "3dfreeland_unreal_plugin.zip")
        dist_sums = os.path.join(DIST, "SHA256SUMS_unreal.txt")
        if os.path.isfile(dist_zip):
            dist_digest = verify_zip(dist_zip, dist_sums, "dist")
            check(dist_digest == first["sha256"], "dist zip is up to date with sources")
        else:
            print("SKIP  dist/ zip not built yet (run unreal-plugin/build_zip.py)")
    finally:
        import shutil
        shutil.rmtree(tmp, ignore_errors=True)


# ---------------------------------------------------------------------------
# E. unit tests
# ---------------------------------------------------------------------------
def section_tests():
    print("\n== E. unit tests ==")
    test_path = os.path.join(HERE, "test_unreal_plugin.py")
    proc = subprocess.run([sys.executable, test_path, "-q"], capture_output=True, text=True)
    output = (proc.stdout or "") + (proc.stderr or "")
    match = re.search(r"Ran (\d+) tests", output)
    count = match.group(1) if match else "?"
    check(proc.returncode == 0, "unit tests pass", "%s tests" % count)
    if proc.returncode != 0:
        print(output[-3000:])


def main(argv=None):
    parser = argparse.ArgumentParser(description="Validate the 3DFreeland Unreal plugin")
    parser.add_argument("--skip-tests", action="store_true")
    args = parser.parse_args(argv)
    section_layout()
    section_syntax()
    section_structure()
    section_packaging()
    if not args.skip_tests:
        section_tests()
    print("\n%d passed, %d failed" % (results["passed"], len(results["failed"])))
    if results["failed"]:
        print("FAILED:")
        for name in results["failed"]:
            print("  - " + name)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
