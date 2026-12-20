#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Static checks + deterministic .rbz verification for the SketchUp extension.

    python3 sketchup-extension/tests/validate_sketchup_extension.py

Runs 60+ checks: layout, ruby -c / node --check (when runtimes are available),
JS↔Ruby callback/bridge consistency, HTML id references, secret/privacy scan,
and .rbz packaging (entries, byte equality, deterministic SHA-256, SHA256SUMS).
Exits 1 when any check fails.
"""
import hashlib
import importlib.util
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
ADDON = os.path.join(EXT_DIR, "dfreeland_assets")

RUBY_CANDIDATES = [os.environ.get("RUBY"), "/workspace/tools/ruby/ruby.sh", shutil.which("ruby")]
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
        if c and (os.path.isfile(c) or shutil.which(c)):
            return c if os.path.isfile(c) else shutil.which(c)
    return None


def main():
    print("== layout ==")
    required = [
        "dfreeland_assets.rb",
        "dfreeland_assets/main.rb",
        "dfreeland_assets/api_client.rb",
        "dfreeland_assets/importer.rb",
        "dfreeland_assets/html/browser.html",
        "dfreeland_assets/html/browser.js",
        "dfreeland_assets/html/browser.css",
        "dfreeland_assets/icons/toolbar_icon.png",
        "dfreeland_assets/icons/toolbar_icon_large.png",
        "dfreeland_assets/README.md",
        "dfreeland_assets/CHANGELOG.md",
        "build_rbz.py",
        "tests/test_sketchup_extension.rb",
        "tests/test_browser_ui.mjs",
    ]
    for rel in required:
        check("exists %s" % rel, os.path.isfile(os.path.join(EXT_DIR, rel)))

    # PNG icon dimensions
    for name, size in (("toolbar_icon.png", 24), ("toolbar_icon_large.png", 48)):
        raw = open(os.path.join(ADDON, "icons", name), "rb").read(32)
        w = int.from_bytes(raw[16:20], "big")
        h = int.from_bytes(raw[20:24], "big")
        check("icon %s is %dx%d PNG" % (name, size, size), raw[:8] == b"\x89PNG\r\n\x1a\n" and w == size and h == size,
              "got %dx%d" % (w, h))

    print("== syntax ==")
    ruby = find_bin(RUBY_CANDIDATES)
    if ruby:
        for rel in ("dfreeland_assets.rb", "dfreeland_assets/main.rb",
                    "dfreeland_assets/api_client.rb", "dfreeland_assets/importer.rb",
                    "tests/test_sketchup_extension.rb"):
            p = subprocess.run([ruby, "-c", os.path.join(EXT_DIR, rel)], capture_output=True, text=True)
            check("ruby -c %s" % rel, p.returncode == 0, (p.stderr or p.stdout).strip()[:120])
    else:
        print("  skip ruby -c (no ruby binary)")

    node = find_bin(NODE_CANDIDATES)
    if node:
        p = subprocess.run([node, "--check", os.path.join(ADDON, "html", "browser.js")], capture_output=True, text=True)
        check("node --check browser.js", p.returncode == 0, (p.stderr or "").strip()[:120])
        p2 = subprocess.run([node, "--check", os.path.join(HERE, "test_browser_ui.mjs")], capture_output=True, text=True)
        check("node --check test_browser_ui.mjs", p2.returncode == 0, (p2.stderr or "").strip()[:120])
    else:
        print("  skip node --check (no node binary)")

    print("== structure ==")
    loader = read(os.path.join(EXT_DIR, "dfreeland_assets.rb"))
    main_rb = read(os.path.join(ADDON, "main.rb"))
    api_rb = read(os.path.join(ADDON, "api_client.rb"))
    imp_rb = read(os.path.join(ADDON, "importer.rb"))
    html = read(os.path.join(ADDON, "html", "browser.html"))
    js = read(os.path.join(ADDON, "html", "browser.js"))
    css = read(os.path.join(ADDON, "html", "browser.css"))

    check("loader registers SketchupExtension", "SketchupExtension.new" in loader and "Sketchup.register_extension" in loader)
    check("loader points at dfreeland_assets/main.rb", "dfreeland_assets" in loader and "main.rb" in loader)
    check("loader sets version 1.0.0", "PLUGIN_VERSION = '1.0.0'" in loader)
    check("main uses UI::HtmlDialog", "UI::HtmlDialog.new" in main_rb)
    check("main uses Sketchup::Http::Request", "Sketchup::Http::Request.new" in main_rb)
    check("main reads active model", "Sketchup.active_model" in main_rb)
    check("main registers Extensions menu", "UI.menu('Extensions')" in main_rb)
    check("main adds toolbar", "UI::Toolbar.new" in main_rb)
    check("importer calls model.import", ".import(path" in imp_rb)
    check("importer records 3DFreeland attribute dict", "ATTRIBUTE_DICT = '3DFreeland'" in imp_rb)
    for key in ("df_asset_id", "df_license", "df_attribution"):
        check("importer writes %s" % key, ("'%s'" % key) in imp_rb)
    check("importer aligns bottom z=0 & origin", "placement_translation" in imp_rb and "min_xyz[2]" in imp_rb)
    check("importer swaps Y/Z for Blender OBJ", ":swap_yz => true" in imp_rb)
    check("importer supports OBJ/DAE/STL/GLB/ZIP plans", all(x in api_rb for x in ("'obj'", "'dae'", "'stl'", "'glb'", "'zip'")))
    check("api uses size+SHA-256 verification", "SHA-256 불일치" in api_rb and "크기 불일치" in api_rb)
    check("api has Korean/English category filter", "'ko', 'en'" in api_rb or "ko] ).downcase" in api_rb or "cat[k]" in api_rb)
    check("api defines real catalog URL", "raw.githubusercontent.com/rjswnto789-sketch/3dfreeland-assets/main/api/v1/assets.json" in api_rb)
    check("api defines thumbs-jpg URL", "catalog/thumbs-jpg/" in api_rb)
    check("api defines CC BY 4.0 URL", "creativecommons.org/licenses/by/4.0/" in api_rb)
    api_code = "\n".join(l for l in api_rb.splitlines() if not l.lstrip().startswith("#"))
    check("no SketchUp API calls in api_client.rb", "Sketchup." not in api_code and "UI." not in api_code)
    check("offline cache path uses ~/3DFreeland", "CACHE_DIR_NAME = '3DFreeland'" in api_rb)

    print("== JS <-> Ruby contract ==")
    ruby_callbacks = set(re.findall(r"add_action_callback\('([a-z_]+)'\)", main_rb))
    js_ruby_calls = set(re.findall(r"callRuby\('([a-z_]+)'", js))
    check("JS callRuby targets are registered in Ruby",
          js_ruby_calls.issubset(ruby_callbacks),
          "missing: %s" % sorted(js_ruby_calls - ruby_callbacks))
    check("JS calls df_ready / df_import / df_refresh / df_open_url",
          {"df_ready", "df_import", "df_refresh", "df_open_url"}.issubset(js_ruby_calls))
    bridge_sent = set(re.findall(r"send_to_dialog\(dialog, '([A-Za-z0-9_]+)'", main_rb))
    bridge_sent |= {"onCatalog"}  # push_catalog → send_to_dialog(dialog, 'onCatalog', ...)
    bridge_defined = {fn for fn in re.findall(r"\b(on[A-Z][A-Za-z0-9_]*)\s*:", js)}
    check("Ruby bridge functions exist in browser.js",
          bridge_sent.issubset(bridge_defined),
          "missing: %s" % sorted(bridge_sent - bridge_defined))
    check("browser.js exposes window.DFreelandBridge",
          "global.DFreelandBridge" in js and "window.DFreelandBridge" in main_rb and "execute_script" in main_rb)
    check("import sends full asset JSON", "JSON.stringify(asset)" in js)

    html_ids = set(re.findall(r'id="([A-Za-z0-9_-]+)"', html))
    js_ids = set(re.findall(r"\$\('([A-Za-z0-9_-]+)'\)", js))
    js_dynamic_ids = set(re.findall(r'id="([A-Za-z0-9_-]+)"', js))
    missing_ids = {i for i in js_ids if i not in html_ids and i not in js_dynamic_ids}
    check("all $(id) references exist in HTML or dynamic markup", not missing_ids, "missing: %s" % sorted(missing_ids))
    check("browser.html loads browser.css and browser.js",
          'href="browser.css"' in html and 'src="browser.js"' in html)
    check("no CDN / external scripts in browser.html",
          not re.search(r'<(script|link)[^>]+(src|href)="https?://', html))
    check("no optional-chaining syntax in browser.js (old CEF safe)", "?." not in js and "??" not in js)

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
        if os.sep + "dist" in root or "__pycache__" in root:
            continue
        for fn in files:
            if fn.endswith((".rb", ".js", ".html", ".css", ".md", ".py", ".mjs", ".txt")):
                scan_files.append(os.path.join(root, fn))
    for label, rx in patterns.items():
        hits = []
        for path in scan_files:
            if rx.search(read(path)):
                hits.append(os.path.relpath(path, EXT_DIR))
        check("no %s in extension sources" % label, not hits, ", ".join(hits))

    print("== rbz packaging ==")
    spec = importlib.util.spec_from_file_location("build_rbz", os.path.join(EXT_DIR, "build_rbz.py"))
    build_rbz = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(build_rbz)
    out_dir = os.path.join("/tmp", "dfsu-rbz-validate")
    os.makedirs(out_dir, exist_ok=True)
    out1 = os.path.join(out_dir, "a", "3dfreeland_sketchup_extension.rbz")
    out2 = os.path.join(out_dir, "b", "3dfreeland_sketchup_extension.rbz")
    r1 = build_rbz.build(out1)
    r2 = build_rbz.build(out2)
    check("rbz build is deterministic", r1["rbz_sha256"] == r2["rbz_sha256"], "%s vs %s" % (r1["rbz_sha256"], r2["rbz_sha256"]))
    check("rbz size sane (10–500 KB)", 10_000 < r1["rbz_bytes"] < 500_000, str(r1["rbz_bytes"]))
    checksum_txt = open(r1["sums"], encoding="utf-8").read().strip()
    check("SHA256SUMS_sketchup.txt matches rbz", checksum_txt == "%s  %s" % (r1["rbz_sha256"], os.path.basename(out1)))
    with zipfile.ZipFile(out1) as zf:
        names = zf.namelist()
        check("rbz entries == build manifest", names == r1["entries"], str(names))
        check("rbz root entry is loader dfreeland_assets.rb", names[0] == "dfreeland_assets.rb")
        check("rbz has no absolute/traversal paths", all(not n.startswith("/") and ".." not in n.split("/") for n in names))
        for arc, src in build_rbz.FILES:
            same = zf.read(arc) == open(os.path.join(EXT_DIR, src), "rb").read()
            check("rbz bytes match source: %s" % arc, same)

    # README claims
    readme = read(os.path.join(ADDON, "README.md"))
    check("README documents install via Extension Manager", "Extension Manager" in readme)
    check("README documents cache path", "3DFreeland/cache" in readme)
    check("README lists monitored attribute keys", all(k in readme for k in ("df_asset_id", "df_license", "df_attribution")))

    print("\n%d passed, %d failed" % (passed, len(failed)))
    if failed:
        for f in failed:
            print("  FAILED: %s" % f)
        sys.exit(1)


if __name__ == "__main__":
    main()
