#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Static checks + VSIX verification for the 3DFreeland VS Code extension.

    python3 vscode-extension/tests/validate_vscode_extension.py

Checks layout, syntax (node --check when available), package.json contributions
vs extension.js, webview message contract, CSP / resource references, vendored
three.js patch + license, secret scan, and the built .vsix (manifest, file
bytes equal to the repo, SHA-256 checksum). Exits 1 on any failure.
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
EXT_DIR = os.path.dirname(HERE)
REPO_DIR = os.path.dirname(EXT_DIR)
VSIX = os.path.join(EXT_DIR, "dist", "3dfreeland_vscode_extension-1.0.0.vsix")
SUMS = os.path.join(EXT_DIR, "dist", "SHA256SUMS_vscode.txt")
NODE_CANDIDATES = [os.environ.get("NODE_BIN"), "/workspace/.local/node/bin/node", shutil.which("node")]

passed = 0
failed = []


def check(name, cond, detail=""):
    global passed
    if cond:
        passed += 1
        print("  ok   %s" % name)
    else:
        failed.append("%s%s" % (name, (" — " + detail) if detail else ""))
        print("  FAIL %s%s" % (name, (" — " + detail) if detail else ""))


def read(path):
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


def find_bin(candidates):
    for c in candidates:
        if c and os.path.isfile(c):
            return c
    return None


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    pkg_rel = [
        "package.json", "extension.js", "README.md", "CHANGELOG.md", "LICENSE",
        ".vscodeignore", "build_vsix.mjs",
        "lib/catalog.js", "lib/downloader.js", "lib/snippets.js",
        "media/browser.html", "media/browser.css", "media/browser.js", "media/preview3d.js",
        "media/icon.png", "media/icon.svg",
        "media/vendor/three/LICENSE",
        "media/vendor/three/three.module.min.js",
        "media/vendor/three/addons/loaders/GLTFLoader.js",
        "media/vendor/three/addons/controls/OrbitControls.js",
        "media/vendor/three/addons/utils/BufferGeometryUtils.js",
        "tests/test_core.mjs", "tests/test_extension.mjs", "tests/vscode_stub.cjs",
    ]
    print("== layout ==")
    for rel in pkg_rel:
        check("exists %s" % rel, os.path.isfile(os.path.join(EXT_DIR, rel)))

    raw = open(os.path.join(EXT_DIR, "media/icon.png"), "rb").read(32)
    w = int.from_bytes(raw[16:20], "big")
    h = int.from_bytes(raw[20:24], "big")
    check("media/icon.png is a 128x128 PNG", raw[:8] == b"\x89PNG\r\n\x1a\n" and w == 128 and h == 128, "%dx%d" % (w, h))

    print("== syntax ==")
    node = find_bin(NODE_CANDIDATES)
    if node:
        for rel in ("extension.js", "lib/catalog.js", "lib/downloader.js", "lib/snippets.js", "media/browser.js"):
            p = subprocess.run([node, "--check", os.path.join(EXT_DIR, rel)], capture_output=True, text=True)
            check("node --check %s" % rel, p.returncode == 0, (p.stderr or "").strip()[:160])
        # preview3d.js is an ES module inside a CJS package → check via stdin with --input-type=module
        src = open(os.path.join(EXT_DIR, "media/preview3d.js"), "rb").read()
        p = subprocess.run([node, "--input-type=module", "--check"], input=src, capture_output=True)
        check("node --check media/preview3d.js (ES module)", p.returncode == 0, p.stderr.decode()[:160])
        for rel in ("tests/test_core.mjs", "tests/test_extension.mjs"):
            p = subprocess.run([node, "--check", os.path.join(EXT_DIR, rel)], capture_output=True, text=True)
            check("node --check %s" % rel, p.returncode == 0, (p.stderr or "").strip()[:160])
        # vendored three.js modules: parse one by one as ESM (imports not resolved by --check)
        for rel in ("media/vendor/three/addons/loaders/GLTFLoader.js",
                    "media/vendor/three/addons/controls/OrbitControls.js",
                    "media/vendor/three/addons/utils/BufferGeometryUtils.js"):
            src = open(os.path.join(EXT_DIR, rel), "rb").read()
            p = subprocess.run([node, "--input-type=module", "--check"], input=src, capture_output=True)
            check("node --check %s" % rel, p.returncode == 0, p.stderr.decode()[:160])
    else:
        print("  skip node --check (no node binary)")

    pkg = json.loads(read(os.path.join(EXT_DIR, "package.json")))
    ext_js = read(os.path.join(EXT_DIR, "extension.js"))
    browser_js = read(os.path.join(EXT_DIR, "media/browser.js"))
    browser_html = read(os.path.join(EXT_DIR, "media/browser.html"))
    preview3d = read(os.path.join(EXT_DIR, "media/preview3d.js"))

    print("== manifest ==")
    check("name is 3dfreeland-assets", pkg.get("name") == "3dfreeland-assets")
    check("version is 1.0.0", pkg.get("version") == "1.0.0")
    check("license is MIT", pkg.get("license") == "MIT")
    check("main is ./extension.js", pkg.get("main") == "./extension.js")
    check("no runtime dependencies", not pkg.get("dependencies"))
    check("engines.vscode set", pkg.get("engines", {}).get("vscode") == "^1.85.0")
    check("icon file exists", os.path.isfile(os.path.join(EXT_DIR, pkg.get("icon", ""))))
    cmds = [c["command"] for c in pkg["contributes"]["commands"]]
    check("3 commands contributed", cmds == ["3dfreeland.openBrowser", "3dfreeland.searchAssets", "3dfreeland.refreshCatalog"], str(cmds))
    for c in cmds:
        check("command registered: %s" % c, ("registerCommand('%s'" % c) in ext_js)
    check("activity bar container 3dfreeland", pkg["contributes"]["viewsContainers"]["activitybar"][0]["id"] == "3dfreeland")
    check("activity bar icon svg is contributed & exists",
          os.path.isfile(os.path.join(EXT_DIR, pkg["contributes"]["viewsContainers"]["activitybar"][0]["icon"])))
    check("webview view 3dfreeland.browser", pkg["contributes"]["views"]["3dfreeland"][0] == {"type": "webview", "id": "3dfreeland.browser", "name": "3D Assets"})
    check("extension VIEW_ID matches contribution", "VIEW_ID = '3dfreeland.browser'" in ext_js)
    props = pkg["contributes"]["configuration"]["properties"]
    check("settings: downloadFolder + catalogUrl", set(props.keys()) == {"3dfreeland.downloadFolder", "3dfreeland.catalogUrl"})
    for key in ("downloadFolder", "catalogUrl"):
        check("extension reads setting %s" % key, ("config('%s'" % key) in ext_js or ("getConfiguration('3dfreeland').get('%s')" % key) in ext_js)
    check("default children: no activationEvents (auto from contributions)", "activationEvents" not in pkg)
    check("scripts present", all(k in pkg.get("scripts", {}) for k in ("test", "validate", "package")))

    print("== webview contract ==")
    for token in ("{{csp}}", "{{cssUri}}", "{{previewJsUri}}", "{{browserJsUri}}"):
        name = token[2:-2]
        check("browser.html has placeholder %s" % token, token in browser_html)
        needle = ".replace(/\\{\\{" + name + "\\}\\}/g"
        check("extension.js replaces %s" % token, needle in ext_js)
    check("no leftover template placeholder in extension.js output logic", ".replace(/\\{\\{csp\\}\\}/g" in ext_js)
    check("CSP includes default-src 'none'", "\"default-src 'none'\"" in ext_js)
    check("CSP allows webview scripts only", "'script-src ' + webview.cspSource" in ext_js and "unsafe-eval" not in ext_js)
    check("browser.html loads no inline script blocks or inline handlers",
          not re.search(r"<script(?![^>]*\bsrc=)[^>]*>", browser_html) and " onerror=" not in browser_html and " onclick=" not in browser_html)
    check("browser.js builds no inline event handlers in HTML strings", "onerror=" not in browser_js and "onclick=" not in browser_js)
    check("preview module uri placeholder precedes browser.js in html",
          browser_html.index("{{previewJsUri}}") < browser_html.index("{{browserJsUri}}"))

    # webview -> extension message types
    sent = set(re.findall(r"post\(\{\s*type:\s*'([A-Za-z]+)'", browser_js))
    handled = set(re.findall(r"case '([A-Za-z]+)':", ext_js))
    # messages the extension sends back to the webview
    ext_to_web = set(re.findall(r"type:\s*'([A-Za-z]+)'", ext_js))
    web_handled = set(re.findall(r"case '([A-Za-z]+)':", browser_js))
    check("webview postMessage → extension handles", sent.issubset(handled), "missing: %s" % sorted(sent - handled))
    check("webview sends ready/refresh/preview/download/insertSnippet/openPage/reveal",
          {"ready", "refresh", "preview", "download", "insertSnippet", "openPage", "reveal"}.issubset(sent), str(sorted(sent)))
    # only messages actually posted to the webview matter: catalog, busy, previewReady, previewError, downloadStart, downloadProgress, downloadDone, downloadError, snippetDone, snippetError, select, error
    outbound_expected = {"catalog", "busy", "previewReady", "previewError", "downloadStart", "downloadProgress",
                         "downloadDone", "downloadError", "snippetDone", "snippetError", "select", "error"}
    check("extension emits every documented webview message type", outbound_expected.issubset(ext_to_web),
          "missing: %s" % sorted(outbound_expected - ext_to_web))
    check("webview handles every extension message type", outbound_expected.issubset(web_handled),
          "missing: %s" % sorted(outbound_expected - web_handled))

    html_ids = set(re.findall(r'id="([A-Za-z0-9_-]+)"', browser_html))
    js_ids = set(re.findall(r"\$\('([A-Za-z0-9_-]+)'\)", browser_js))
    js_dynamic_ids = set(re.findall(r'id="([A-Za-z0-9_-]+)"', browser_js))
    missing_ids = {i for i in js_ids if i not in html_ids and i not in js_dynamic_ids}
    check("all $(id) references exist in HTML or dynamic markup", not missing_ids, "missing: %s" % sorted(missing_ids))

    print("== three.js vendor ==")
    for rel in ("media/vendor/three/addons/loaders/GLTFLoader.js",
                "media/vendor/three/addons/controls/OrbitControls.js",
                "media/vendor/three/addons/utils/BufferGeometryUtils.js"):
        s = read(os.path.join(EXT_DIR, rel))
        check("%s imports three via relative path" % os.path.basename(rel),
              "from '../../three.module.min.js'" in s and "from 'three'" not in s)
    check("three LICENSE exists and is MIT", "MIT" in read(os.path.join(EXT_DIR, "media/vendor/three/LICENSE")))
    check("three bundle is the real minified module", len(read(os.path.join(EXT_DIR, "media/vendor/three/three.module.min.js"))) > 500000)
    # preview3d.js relative imports resolve
    for imp in re.findall(r"from '([^']+)'", preview3d):
        target = os.path.normpath(os.path.join(EXT_DIR, "media", imp))
        check("preview3d import resolves: %s" % imp, os.path.isfile(target))
    check("preview3d exposes window.DFPreview.load", "window.DFPreview = { load, dispose" in preview3d)
    check("browser.js calls DFPreview.load", "global.DFPreview.load(m.uri" in browser_js)
    # GLTFLoader's own relative import resolves
    gltf_imports = re.findall(r"from '([^']+)'", read(os.path.join(EXT_DIR, "media/vendor/three/addons/loaders/GLTFLoader.js")))
    for imp in gltf_imports:
        if imp.startswith("."):
            target = os.path.normpath(os.path.join(EXT_DIR, "media/vendor/three/addons/loaders", imp))
            check("GLTFLoader import resolves: %s" % imp, os.path.isfile(target))

    print("== secret / privacy scan ==")
    patterns = {
        "GitHub token": re.compile(r"ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}"),
        "AWS key": re.compile(r"AKIA[0-9A-Z]{16}"),
        "private key": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
        "Slack token": re.compile(r"xox[baprs]-[A-Za-z0-9-]{10,}"),
        "OpenAI key": re.compile(r"sk-[A-Za-z0-9]{20,}"),
        "Korean phone": re.compile(r"010-\d{4}-\d{4}"),
        "email address": re.compile(r"[A-Za-z0-9._%+-]+@gmail\.com"),
    }
    scan_files = []
    for root, _dirs, files in os.walk(EXT_DIR):
        if os.sep + "dist" in root or "vendor" in root:
            continue
        for fn in files:
            if fn.endswith((".js", ".html", ".css", ".md", ".py", ".mjs", ".cjs", ".json")) and fn != "package-lock.json":
                scan_files.append(os.path.join(root, fn))
    for label, rx in patterns.items():
        hits = [os.path.relpath(p, EXT_DIR) for p in scan_files if rx.search(read(p))]
        check("no %s in extension sources" % label, not hits, ", ".join(hits))

    print("== vsix ==")
    check("vsix exists", os.path.isfile(VSIX))
    if os.path.isfile(VSIX):
        with zipfile.ZipFile(VSIX) as zf:
            names = set(zf.namelist())
            check("vsix has [Content_Types].xml", "[Content_Types].xml" in names)
            check("vsix has extension.vsixmanifest", "extension.vsixmanifest" in names)
            manifest = zf.read("extension.vsixmanifest").decode("utf-8")
            check("manifest Identity Id/Publisher/Version", 'Id="3dfreeland-assets"' in manifest and 'Publisher="3dfreeland"' in manifest and 'Version="1.0.0"' in manifest)
            check("manifest DisplayName", "<DisplayName>3DFreeland Free 3D Assets</DisplayName>" in manifest)
            check("manifest engine ^1.85.0", 'Id="Microsoft.VisualStudio.Code.Engine" Value="^1.85.0"' in manifest)
            vpkg = json.loads(zf.read("extension/package.json").decode("utf-8"))
            check("vsix package.json matches repo package.json", vpkg == pkg)
            expected = ["extension.js", "lib/catalog.js", "lib/downloader.js", "lib/snippets.js",
                        "media/browser.html", "media/browser.css", "media/browser.js", "media/preview3d.js",
                        "media/icon.png", "media/icon.svg", "media/vendor/three/LICENSE",
                        "media/vendor/three/three.module.min.js",
                        "media/vendor/three/addons/loaders/GLTFLoader.js",
                        "media/vendor/three/addons/controls/OrbitControls.js",
                        "media/vendor/three/addons/utils/BufferGeometryUtils.js",
                        "README.md", "CHANGELOG.md", "LICENSE"]
            vsce_rename = {"README.md": "readme.md", "CHANGELOG.md": "changelog.md", "LICENSE": "LICENSE.txt"}
            for rel in expected:
                arc = "extension/" + vsce_rename.get(rel, rel)
                check("vsix contains %s" % rel, arc in names)
                if arc in names:
                    same = zf.read(arc) == open(os.path.join(EXT_DIR, rel), "rb").read()
                    check("vsix bytes match repo: %s" % rel, same)
            check("vsix excludes tests/build script/dist", not any(n.startswith("extension/tests/") or "build_vsix" in n or n.endswith(".vsix") for n in names))
            check("vsix file count sane (20–30)", 20 <= len(names) <= 30, str(len(names)))
        sums = read(SUMS).strip()
        check("SHA256SUMS_vscode.txt matches vsix", sums == "%s  %s" % (sha256_file(VSIX), os.path.basename(VSIX)), sums)
        check("vsix size sane (100–600 KB)", 100_000 < os.path.getsize(VSIX) < 600_000, str(os.path.getsize(VSIX)))

    readme = read(os.path.join(EXT_DIR, "README.md"))
    check("README documents 'Install from VSIX'", "Install from VSIX" in readme)
    check("README lists all 5 snippet frameworks", all(x in readme for x in ("Three.js", "React Three Fiber", "Babylon.js", "A-Frame", "model-viewer")))
    check("README documents validation with CC BY 4.0 attribution", "CC BY 4.0" in readme and "출처" in readme)

    print("\n%d passed, %d failed" % (passed, len(failed)))
    if failed:
        for f in failed:
            print("  FAILED: %s" % f)
        sys.exit(1)


if __name__ == "__main__":
    main()
