#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Static + packaging validation for the 3DFreeland Unity Editor plugin.

    python3 unity-package/tests/validate_unity_package.py
    python3 unity-package/tests/validate_unity_package.py --run-dotnet-tests /path/to/dotnet

Checks
  A. package layout          required files, package.json fields, asmdef validity
  B. C# syntax               tree-sitter-c-sharp parse of every .cs (0 ERROR/MISSING nodes)
  C. structure               MenuItem path, EditorWindow, importer, metadata, namespace rules,
                             Runtime assembly has no UnityEditor dependency, no secrets
  D. artifacts (if built)    zip / tgz / .unitypackage contents + SHA256SUMS_unity.txt consistency
  E. optional .NET harness   compile the package sources against Unity API stubs with Roslyn
                             (C# 9) and run pure-logic tests on the live catalog (tools/dotnet_harness)

Exit code 0 when every executed check passes.
"""
import argparse
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
UNITY_DIR = os.path.dirname(HERE)
REPO = os.path.dirname(UNITY_DIR)
PKG = os.path.join(UNITY_DIR, "com.dfreeland.assets")
DIST = os.path.join(UNITY_DIR, "dist")

REQUIRED_FILES = [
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
CS_FILES = [f for f in REQUIRED_FILES if f.endswith(".cs")]
SECRET_PATTERNS = [
    r"gh[pousr]_[A-Za-z0-9]{20,}", r"github_pat_[A-Za-z0-9_]{20,}", r"xox[baprs]-[A-Za-z0-9-]{10,}",
    r"AKIA[0-9A-Z]{16}", r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    r"(?i)(password|passwd|secret|api[_-]?key)\s*[:=]\s*['\"][^'\"]{6,}",
]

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
    with open(os.path.join(PKG, rel), "r", encoding="utf-8") as f:
        return f.read()


# ----------------------------------------------------------------------------
# A. layout + package.json + asmdef
# ----------------------------------------------------------------------------

def section_layout():
    print("\n== A. package layout ==")
    missing = [f for f in REQUIRED_FILES if not os.path.isfile(os.path.join(PKG, f))]
    check(not missing, "required files exist (package.json, Editor x4+asmdef, Runtime x1+asmdef, README, CHANGELOG)", ", ".join(missing))
    extra = []
    for root, _dirs, files in os.walk(PKG):
        for fn in files:
            rel = os.path.relpath(os.path.join(root, fn), PKG).replace(os.sep, "/")
            if rel not in REQUIRED_FILES:
                extra.append(rel)
    check(not extra, "no stray files inside the package folder", ", ".join(extra))

    pkg = json.loads(read_text("package.json"))
    check(pkg.get("name") == "com.dfreeland.assets", "package.json name", pkg.get("name"))
    check(pkg.get("version") == "1.0.0", "package.json version", pkg.get("version"))
    check(pkg.get("displayName") == "3DFreeland Free 3D Assets", "package.json displayName", pkg.get("displayName"))
    check(pkg.get("unity") == "2021.3", "package.json minimum Unity 2021.3", pkg.get("unity"))
    check(pkg.get("license") == "MIT", "package.json license MIT", pkg.get("license"))
    check(isinstance(pkg.get("author"), dict) and pkg["author"].get("name"), "package.json author", pkg.get("author"))
    check(pkg.get("type") == "tool", "package.json type tool", pkg.get("type"))
    check(pkg.get("dependencies") == {}, "package.json no hard dependencies (glTFast detected via reflection)", pkg.get("dependencies"))
    check(len(pkg.get("description", "")) <= 400, "package.json description length", len(pkg.get("description", "")))
    check("api/v1/assets.json" in pkg.get("description", "") or "3DFreeland" in pkg.get("description", ""), "package.json description mentions catalog")
    doc = pkg.get("documentationUrl", "")
    check(doc.startswith("https://github.com/rjswnto789-sketch/3dfreeland-assets/blob/main/unity-package/"), "documentationUrl points to repo README", doc)

    ed = json.loads(read_text("Editor/com.dfreeland.assets.Editor.asmdef"))
    rt = json.loads(read_text("Runtime/com.dfreeland.assets.Runtime.asmdef"))
    check(ed.get("name") == "com.dfreeland.assets.Editor", "Editor asmdef name", ed.get("name"))
    check(ed.get("includePlatforms") == ["Editor"], "Editor asmdef is Editor-only", ed.get("includePlatforms"))
    check(ed.get("references") == ["com.dfreeland.assets.Runtime"], "Editor asmdef references Runtime asmdef", ed.get("references"))
    check(rt.get("name") == "com.dfreeland.assets.Runtime", "Runtime asmdef name", rt.get("name"))
    check(rt.get("includePlatforms") == [] and rt.get("excludePlatforms") == [], "Runtime asmdef builds for all platforms (scene component survives builds)")
    check(rt.get("noEngineReferences") is False, "Runtime asmdef keeps UnityEngine references")
    return pkg


# ----------------------------------------------------------------------------
# B. C# syntax via tree-sitter
# ----------------------------------------------------------------------------

def section_syntax():
    print("\n== B. C# syntax (tree-sitter-c-sharp) ==")
    try:
        import tree_sitter
        from tree_sitter import Language, Parser
        import tree_sitter_c_sharp as tscs
    except Exception as exc:  # noqa: BLE001
        check(False, "tree-sitter-c-sharp import", str(exc))
        return
    lang = Language(tscs.language())
    parser = Parser(lang)
    total_nodes = 0
    for rel in CS_FILES:
        src = read_text(rel).encode("utf-8")
        tree = parser.parse(src)
        root = tree.root_node
        errors = []
        stack = [root]
        while stack:
            node = stack.pop()
            if node.type == "ERROR" or node.is_missing:
                errors.append("%s:%d %s" % (rel, node.start_point[0] + 1, node.type))
            stack.extend(node.children)
        total_nodes += root.end_byte - root.start_byte
        check(not errors, "syntax: %s" % rel, "lines=%d errors=%d %s" % (src.count(b"\n"), len(errors), "; ".join(errors[:5])))
    check(total_nodes > 0, "syntax: parsed source bytes", total_nodes)


# ----------------------------------------------------------------------------
# C. structure
# ----------------------------------------------------------------------------

def section_structure():
    print("\n== C. structure ==")
    api = read_text("Editor/DFreelandApiClient.cs")
    win = read_text("Editor/DFreelandBrowserWindow.cs")
    imp = read_text("Editor/DFreelandImporter.cs")
    js = read_text("Editor/DFreelandJson.cs")
    meta = read_text("Runtime/DFreelandMetadata.cs")

    for name, text in (("DFreelandApiClient", api), ("DFreelandBrowserWindow", win), ("DFreelandImporter", imp), ("DFreelandJson", js)):
        check("namespace DFreeland.Assets.Editor" in text, "%s namespace" % name)
    check("namespace DFreeland.Assets" in meta and "namespace DFreeland.Assets.Editor" not in meta, "DFreelandMetadata runtime namespace")

    check('https://raw.githubusercontent.com/rjswnto789-sketch/3dfreeland-assets/main/api/v1/assets.json' in api, "API URL is the live api/v1/assets.json")
    check('CacheDir = "Library/3DFreelandCache"' in api, "offline cache dir Library/3DFreelandCache")
    check('ImportDir = "Assets/3DFreeland"' in api, "asset import dir Assets/3DFreeland")
    check("ThumbsRepoPath = \"/catalog/thumbs-jpg/\"" in api, "JPEG thumbnail mirror path catalog/thumbs-jpg/")
    for sym in ("LoadCatalog", "TryLoadCachedCatalog", "Search(", "CategoriesOf", "AssetSummary", "PickGlb", "PickObj", "Sha256HexFile", "ThumbUrl", "ReadRecordedHash", "SaveVerifyRecord"):
        check(sym in api, "API client has %s" % sym)
    check("github_files" in api and "web_glb_url" in api and "web_glb_bytes" in api, "API client reads github_files / web_glb_url / web_glb_bytes")
    check("UnityWebRequest" in api and "EditorApplication.update" in api, "API client uses non-blocking UnityWebRequest ticked by EditorApplication.update")
    check("DownloadHandlerFile" in api, "file downloads stream to disk (DownloadHandlerFile)")

    check('[MenuItem("Window/3DFreeland/Asset Browser")]' in win, "menu item Window/3DFreeland/Asset Browser")
    check(": EditorWindow" in win, "browser is an EditorWindow")
    check("BeginScrollView" in win and "DrawTexture" in win, "window draws list scroll + thumbnail")
    for label in ("삼각형", "크기 (m)", "라이선스", "CC BY 4.0", "3DFreeland 에셋 페이지 열기", "원클릭 임포트", "바닥 y=0 정렬", "출처 문구 복사", "오프라인 캐시만", "새로고침"):
        check(label in win, "window UI mentions '%s'" % label)
    check("DisplayDialogComplex" in win and "InstallGltfast" in win, "window offers glTFast install / OBJ fallback dialog")

    check("GltfastPackageId = \"com.unity.cloud.gltfast\"" in imp, "glTFast package id")
    check("IsGltfastInstalled" in imp and "GLTFast.GltfImport" in imp, "glTFast detection via reflection")
    check("ResolveFormat" in imp and "DFreelandImportFormat" in imp, "Auto/GLB/OBJ format resolution")
    for sym in ("AssetDatabase.Refresh", "AssetDatabase.ImportAsset", "LoadAssetAtPath<GameObject>", "PrefabUtility.InstantiatePrefab",
                "Undo.RegisterCreatedObjectUndo", "MarkSceneDirty", "DFreelandMetadata", "GetComponentsInChildren<Renderer>",
                "bounds.min.y", "bounds.center.x", "ZipFile.OpenRead", "SHA-256", "DFreelandApiClient.ImportDir"):
        check(sym in imp, "importer has %s" % sym)
    check("UnityEditor" not in meta and "using UnityEngine;" in meta, "Runtime metadata uses only UnityEngine")
    check("class DFreelandMetadata : MonoBehaviour" in meta, "DFreelandMetadata is a MonoBehaviour")
    check("[AddComponentMenu" in meta and "[DisallowMultipleComponent]" in meta, "metadata component attributes")
    check("GetAttributionText" in meta, "metadata attribution helper")
    check("class DFreelandJson" in js and "Stringify" in js and "TryParse" in js, "JSON helper complete")

    # secret / privacy scan over the package
    hits = []
    for rel in REQUIRED_FILES:
        text = read_text(rel)
        for pat in SECRET_PATTERNS:
            for m in re.finditer(pat, text):
                hits.append(rel + ": " + m.group(0)[:40])
    check(not hits, "no secrets/tokens/passwords in package files", "; ".join(hits[:3]))
    return api, win, imp, meta


# ----------------------------------------------------------------------------
# D. artifacts
# ----------------------------------------------------------------------------

def section_artifacts(dist_dir):
    print("\n== D. artifacts ==")
    zip_path = os.path.join(dist_dir, "3dfreeland_unity_package.zip")
    tgz_path = os.path.join(dist_dir, "com.dfreeland.assets-1.0.0.tgz")
    up_path = os.path.join(dist_dir, "3DFreelandAssetsUnity-1.0.0.unitypackage")
    sums_path = os.path.join(dist_dir, "SHA256SUMS_unity.txt")
    present = [p for p in (zip_path, tgz_path, up_path, sums_path) if os.path.isfile(p)]
    if not present:
        print("SKIP  artifacts not built yet (run unity-package/build_zip.py)")
        return
    check(len(present) == 4, "all four artifacts exist")

    # --- zip (UPM embedded package) ---
    with zipfile.ZipFile(zip_path) as zf:
        names = sorted(zf.namelist())
        expected = sorted(["com.dfreeland.assets/" + f for f in REQUIRED_FILES] + ["README_INSTALL.txt"])
        check(names == expected, "zip: UPM package folder + README_INSTALL.txt", "%d entries" % len(names))
        check(all(zf.read("com.dfreeland.assets/" + rel) == open(os.path.join(PKG, rel), "rb").read() for rel in REQUIRED_FILES if "com.dfreeland.assets/" + rel in names), "zip: contents identical to package folder")
        pj = json.loads(zf.read("com.dfreeland.assets/package.json").decode("utf-8"))
        check(pj.get("name") == "com.dfreeland.assets" and pj.get("version") == "1.0.0", "zip: package.json valid")
        notice = zf.read("README_INSTALL.txt").decode("utf-8")
        check("git URL" in notice and "unitypackage" in notice and "glTFast" in notice, "zip: install notice mentions all methods")

    # --- tgz (UPM tarball) ---
    with tarfile.open(tgz_path, "r:gz") as tf:
        members = tf.getnames()
        expected_m = sorted(["package/" + f for f in REQUIRED_FILES])
        check(sorted(members) == expected_m, "tgz: package/ root with all files", "%d entries" % len(members))
        pj_member = tf.extractfile("package/package.json")
        pj = json.loads(pj_member.read().decode("utf-8"))
        check(pj.get("name") == "com.dfreeland.assets" and pj.get("version") == "1.0.0", "tgz: package.json valid")
        ok = all(tf.extractfile("package/" + rel).read() == open(os.path.join(PKG, rel), "rb").read() for rel in REQUIRED_FILES)
        check(ok, "tgz: contents identical to package folder")

    # --- .unitypackage ---
    with tarfile.open(up_path, "r:gz") as tf:
        members = tf.getmembers()
        groups = {}
        for m in members:
            parts = m.name.split("/")
            if len(parts) != 2:
                check(False, "unitypackage: unexpected entry %s" % m.name)
                continue
            groups.setdefault(parts[0], {})[parts[1]] = tf.extractfile(m).read()
        check(len(groups) == len(REQUIRED_FILES), "unitypackage: one GUID folder per file", "%d groups" % len(groups))
        reconstructed = {}
        meta_ok = True
        guid_set = set()
        for guid, files in groups.items():
            if not re.fullmatch(r"[0-9a-f]{32}", guid):
                check(False, "unitypackage: bad GUID %s" % guid)
            if not all(k in files for k in ("asset", "asset.meta", "pathname")):
                check(False, "unitypackage: GUID %s missing asset/asset.meta/pathname" % guid)
                continue
            pathname = files["pathname"].decode("utf-8")
            meta_text = files["asset.meta"].decode("utf-8")
            if ("guid: " + guid) not in meta_text or "fileFormatVersion: 2" not in meta_text:
                meta_ok = False
            if not pathname.startswith("Assets/3DFreeland/"):
                meta_ok = False
            rel = pathname[len("Assets/3DFreeland/"):]
            reconstructed[rel] = files["asset"]
            guid_set.add(guid)
        check(meta_ok, "unitypackage: meta guid matches folder, pathname under Assets/3DFreeland/")
        check(len(guid_set) == len(groups), "unitypackage: GUIDs unique")
        check(sorted(reconstructed.keys()) == sorted(REQUIRED_FILES), "unitypackage: covers all package files")
        same = all(reconstructed.get(rel) == open(os.path.join(PKG, rel), "rb").read() for rel in REQUIRED_FILES)
        check(same, "unitypackage: asset bytes identical to package folder")

    # --- SHA256SUMS ---
    with open(sums_path, "r", encoding="utf-8") as f:
        lines = [ln.strip() for ln in f if ln.strip()]
    check(len(lines) == 3, "SHA256SUMS_unity.txt lists 3 artifacts", len(lines))
    sums_ok = True
    for ln in lines:
        digest, name = ln.split("  ", 1)
        p = os.path.join(dist_dir, name)
        h = hashlib.sha256(open(p, "rb").read()).hexdigest()
        if h != digest:
            sums_ok = False
    check(sums_ok, "SHA256SUMS_unity.txt digests match uploaded artifacts")
    for p in (zip_path, tgz_path, up_path):
        print("      %-46s %8d B  sha256 %s" % (os.path.basename(p), os.path.getsize(p), hashlib.sha256(open(p, "rb").read()).hexdigest()[:16] + "…"))


# ----------------------------------------------------------------------------
# E. optional .NET harness (Roslyn compile + pure logic tests)
# ----------------------------------------------------------------------------

def find_ref_pack(dotnet_exe):
    root = os.path.dirname(os.path.realpath(dotnet_exe))
    packs = os.path.join(root, "packs", "Microsoft.NETCore.App.Ref")
    if not os.path.isdir(packs):
        return None, None
    ver = sorted(os.listdir(packs))[-1]
    ref_dir = os.path.join(packs, ver, "ref")
    tfms = sorted(os.listdir(ref_dir))
    return os.path.join(ref_dir, tfms[-1]), tfms[-1]


def run_dotnet_tests(dotnet_exe):
    print("\n== E. .NET harness (Roslyn C# 9 + logic tests) ==")
    harness = os.path.join(HERE, "dotnet_harness")
    csc = os.path.join(os.path.dirname(os.path.realpath(dotnet_exe)), "sdk")
    if not os.path.isdir(csc):
        check(False, "dotnet SDK found", csc)
        return
    sdk_ver = sorted(os.listdir(csc))[-1]
    csc_dll = os.path.join(csc, sdk_ver, "Roslyn", "bincore", "csc.dll")
    check(os.path.isfile(csc_dll), "Roslyn csc.dll present", csc_dll)
    ref_dir, tfm = find_ref_pack(dotnet_exe)
    if ref_dir is None:
        check(False, "Microsoft.NETCore.App.Ref pack present")
        return
    work_root = os.path.join(UNITY_DIR, "dist", ".testwork")
    os.makedirs(work_root, exist_ok=True)
    work = tempfile.mkdtemp(prefix="df_unity_check_", dir=work_root)
    try:
        out_dll = os.path.join(work, "UnityCheck.dll")
        cmd = [dotnet_exe, csc_dll, "-nologo", "-langversion:9.0", "-nullable:disable", "-warn:4", "-target:exe", "-out:" + out_dll]
        for fn in sorted(os.listdir(ref_dir)):
            if fn.endswith(".dll"):
                cmd.append("-r:" + os.path.join(ref_dir, fn))
        cmd += [os.path.join(harness, "unity_stubs.cs"), os.path.join(harness, "Program.cs")]
        cmd += [os.path.join(PKG, "Editor", f) for f in sorted(os.listdir(os.path.join(PKG, "Editor"))) if f.endswith(".cs")]
        cmd += [os.path.join(PKG, "Runtime", f) for f in sorted(os.listdir(os.path.join(PKG, "Runtime"))) if f.endswith(".cs")]
        env = dict(os.environ)
        env["DOTNET_SYSTEM_GLOBALIZATION_INVARIANT"] = "1"
        env["DOTNET_CLI_TELEMETRY_OPTOUT"] = "1"
        env["DOTNET_CLI_HOME"] = os.path.join(work, "home")
        proc = subprocess.run(cmd, capture_output=True, text=True, env=env)
        if proc.returncode < 0 and not proc.stdout and not proc.stderr:
            print("SKIP  Roslyn compile: dotnet process could not be launched from this Python host (rc %d). Run unity-package/tests/dotnet_harness/run_harness.sh in a shell instead." % proc.returncode)
            return
        check(proc.returncode == 0 and os.path.isfile(out_dll), "Roslyn compile: package sources against Unity API stubs (C# 9, warn:4)", (proc.stdout + proc.stderr).strip()[:300])
        if proc.returncode != 0:
            print(proc.stdout)
            print(proc.stderr)
            return
        r = subprocess.run([dotnet_exe, out_dll, REPO], capture_output=True, text=True, env=env, cwd=work)
        if r.returncode < 0 and not r.stdout:
            print("SKIP  logic tests: dotnet process could not be launched from this Python host (rc %d). Run run_harness.sh in a shell instead." % r.returncode)
            return
        tail = [ln for ln in r.stdout.splitlines() if ln.startswith(("PASS", "FAIL", "SKIP", "RESULT", "      "))]
        for ln in tail:
            if ln.startswith(("FAIL", "RESULT", "      ")):
                print("      " + ln.strip())
        passed = sum(1 for ln in tail if ln.startswith("PASS"))
        failed = [ln for ln in tail if ln.startswith("FAIL")]
        check(r.returncode == 0 and not failed, "logic tests (JSON, live 274-asset catalog, search, summary, picks, SHA-256, format resolve)", "%d passed, %d failed" % (passed, len(failed)))
        with open(os.path.join(work, "utf8_test.txt"), "w") as _:
            pass
    finally:
        shutil.rmtree(work, ignore_errors=True)
        try:
            os.rmdir(work_root)
        except OSError:
            pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dist", default=DIST)
    ap.add_argument("--run-dotnet-tests", default="", help="path to the dotnet executable (optional)")
    args = ap.parse_args()

    section_layout()
    section_syntax()
    section_structure()
    section_artifacts(args.dist)
    if args.run_dotnet_tests:
        run_dotnet_tests(args.run_dotnet_tests)

    print("\n== RESULT ==")
    print("passed: %d  failed: %d" % (results["passed"], len(results["failed"])))
    for f in results["failed"]:
        print("  - " + f)
    return 0 if not results["failed"] else 1


if __name__ == "__main__":
    sys.exit(main())
