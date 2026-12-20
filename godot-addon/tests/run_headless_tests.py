#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Run the 3DFreeland Godot add-on headless tests.

    python3 godot-addon/tests/run_headless_tests.py \
        --godot /path/to/Godot_v4.x_linux.x86_64 \
        --zip dist/3dfreeland_godot_addon.zip \
        --workdir /tmp/df_godot_test

Steps
  1. builds a throwaway Godot project, extracts the add-on zip into addons/3dfreeland
  2. functional test (--script res://tests/test_addon_headless.gd):
     JSON parsing, live api/v1/assets.json, user:// cache fallback, search, summary,
     thumbnails, GLB download + byte/SHA-256 verification, res:// saving, GLB scene
     placement (floor y=0, centre x/z=0) and metadata
  3. editor integration test (--headless --editor, plugin enabled in project.godot):
     the add-on loads, builds its dock UI and loads the live catalog; a test-only
     probe plugin then runs the one-click import pipeline inside the real editor:
     new GLB in res:// -> EditorFileSystem auto-import -> PackedScene ->
     Importer.build_holder -> added to an opened 3D scene -> scene saved & reloaded
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
TEST_SCRIPT = os.path.join(HERE, "test_addon_headless.gd")
PROBE_DIR = os.path.join(HERE, "editor_probe")
CATALOG_URL = "https://raw.githubusercontent.com/rjswnto789-sketch/3dfreeland-assets/main/api/v1/assets.json"

PROJECT_TEMPLATE = """config_version=5

[application]
config/name="{name}"
config/features=PackedStringArray("4.3")
"""

EDITOR_TEMPLATE = """config_version=5

[application]
config/name="{name}"
config/features=PackedStringArray("4.3")

[editor_plugins]
enabled=PackedStringArray("res://addons/3dfreeland/plugin.cfg", "res://addons/df_editor_probe/plugin.cfg")
"""


def make_project(project_dir, zip_path, name, enable_plugin, with_test):
    if os.path.isdir(project_dir):
        shutil.rmtree(project_dir)
    os.makedirs(project_dir)
    with open(os.path.join(project_dir, "project.godot"), "w", encoding="utf-8") as f:
        f.write((EDITOR_TEMPLATE if enable_plugin else PROJECT_TEMPLATE).format(name=name))
    with zipfile.ZipFile(zip_path) as zf:
        names = zf.namelist()
        zf.extractall(project_dir)
    if with_test:
        os.makedirs(os.path.join(project_dir, "tests"), exist_ok=True)
        shutil.copyfile(TEST_SCRIPT, os.path.join(project_dir, "tests", "test_addon_headless.gd"))
    return names


def run_func_test(godot, project_dir, report_path, timeout_s=420):
    cmd = [godot, "--headless", "--path", project_dir, "--script",
           "res://tests/test_addon_headless.gd", "--", "--report=" + report_path]
    print("$", " ".join(cmd))
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=timeout_s)
    out = p.stdout
    lines = [ln for ln in out.splitlines() if "Fontconfig" not in ln]
    print("\n".join(lines))
    passed = len(re.findall(r"^\[PASS\]", out, re.M))
    failed = len(re.findall(r"^\[FAIL\]", out, re.M))
    return p.returncode, passed, failed, lines


def prepare_probe(editor_dir):
    """Download one small GitHub Release GLB + its catalog entry for the editor probe."""
    req = urllib.request.Request(CATALOG_URL, headers={"User-Agent": "3DFreeland-Godot-Addon-Tests/1.0"})
    with urllib.request.urlopen(req, timeout=40) as resp:
        catalog = json.loads(resp.read().decode("utf-8"))
    candidates = []
    for a in catalog.get("assets", []):
        for f in (a.get("download") or {}).get("github_files") or []:
            if str(f.get("format", "")).upper() == "GLB" and f.get("sha256") and f.get("bytes"):
                candidates.append((int(f["bytes"]), a, f))
                break
    if not candidates:
        raise RuntimeError("no GitHub Release GLB found in catalog")
    candidates.sort(key=lambda c: c[0])
    chosen = None
    for c in candidates:
        if c[1].get("id") == "three-door-oak-wardrobe":
            chosen = c
            break
    if chosen is None:
        chosen = candidates[0]
    size, asset, glb = chosen
    req2 = urllib.request.Request(glb["url"], headers={"User-Agent": "3DFreeland-Godot-Addon-Tests/1.0"})
    with urllib.request.urlopen(req2, timeout=120) as resp2:
        data = resp2.read()
    import hashlib
    sha = hashlib.sha256(data).hexdigest()
    if sha.lower() != str(glb["sha256"]).lower() or len(data) != size:
        raise RuntimeError("probe GLB verification failed: %s" % asset.get("id"))
    probe_data = os.path.join(editor_dir, "probe_data")
    os.makedirs(probe_data, exist_ok=True)
    with open(os.path.join(probe_data, "sample.glb.bin"), "wb") as f:
        f.write(data)
    with open(os.path.join(probe_data, "asset.json"), "w", encoding="utf-8") as f:
        json.dump(asset, f, ensure_ascii=False)
    probe_addon = os.path.join(editor_dir, "addons", "df_editor_probe")
    os.makedirs(probe_addon, exist_ok=True)
    for fn in ("plugin.cfg", "probe.gd"):
        shutil.copyfile(os.path.join(PROBE_DIR, fn), os.path.join(probe_addon, fn))
    return asset.get("id"), size, sha


def run_editor_test(godot, project_dir, timeout_s=90):
    cmd = [godot, "--headless", "--editor", "--path", project_dir]
    print("$", " ".join(cmd))
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
    lines = []
    done = threading.Event()
    started = time.time()

    def reader():
        for line in proc.stdout:
            lines.append(line.rstrip("\n"))
        done.set()

    t = threading.Thread(target=reader, daemon=True)
    t.start()
    while time.time() - started < timeout_s:
        if done.is_set():
            break
        if any("[EDPROBE-RESULT]" in ln for ln in lines):
            time.sleep(1.5)
            break
        time.sleep(0.2)
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
    t.join(timeout=5)
    joined = "\n".join(lines)
    plugin_loaded = "[3DFreeland] plugin enabled" in joined
    catalog_line = [ln for ln in lines if "catalog loaded:" in ln]
    catalog_loaded = len(catalog_line) > 0
    probe_pass = "[EDPROBE-RESULT] PASS" in joined
    probe_lines = [ln for ln in lines if ln.startswith("[EDPROBE-")]
    script_errors = [ln for ln in lines if "SCRIPT ERROR" in ln or "Parse Error" in ln or "Invalid call" in ln]
    print("\n".join(ln for ln in lines if "Fontconfig" not in ln))
    return {
        "plugin_loaded": plugin_loaded,
        "catalog_loaded": catalog_loaded,
        "catalog_line": catalog_line[0] if catalog_line else "",
        "probe_pass": probe_pass,
        "probe_lines": probe_lines,
        "script_errors": script_errors,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--godot", default=os.environ.get("GODOT_BIN", "godot"))
    ap.add_argument("--zip", required=True)
    ap.add_argument("--workdir", default=os.path.join(os.path.dirname(HERE), "..", "godot_test_work"))
    ap.add_argument("--report", default="")
    args = ap.parse_args()

    godot = args.godot
    zip_path = os.path.abspath(args.zip)
    workdir = os.path.abspath(args.workdir)
    report_path = os.path.abspath(args.report) if args.report else os.path.join(workdir, "godot_addon_test_report.txt")
    os.makedirs(workdir, exist_ok=True)

    func_dir = os.path.join(workdir, "project_func")
    editor_dir = os.path.join(workdir, "project_editor")

    print("== 1/3 extracting add-on zip ==")
    names = make_project(func_dir, zip_path, "df_godot_func_test", False, True)
    required = ["addons/3dfreeland/plugin.cfg", "addons/3dfreeland/plugin.gd", "addons/3dfreeland/dock.tscn",
                "addons/3dfreeland/dock.gd", "addons/3dfreeland/api_client.gd", "addons/3dfreeland/importer.gd",
                "addons/3dfreeland/README.md"]
    missing = [r for r in required if r not in names]
    print("zip entries:", names)
    print("missing required entries:", missing)
    ok_zip = not missing

    print("\n== 2/3 functional test (headless script) ==")
    rc, passed, failed, _ = run_func_test(godot, func_dir, report_path)
    print("functional: rc=%d passed=%d failed=%d" % (rc, passed, failed))

    print("\n== 3/3 editor integration test (headless --editor, plugin enabled) ==")
    make_project(editor_dir, zip_path, "df_godot_editor_test", True, False)
    probe_info = None
    try:
        probe_info = prepare_probe(editor_dir)
        print("probe asset: id=%s bytes=%d sha256=%s" % probe_info)
    except Exception as exc:  # noqa
        print("probe preparation failed:", exc)
    result = run_editor_test(godot, editor_dir)
    ed_ok = (result["plugin_loaded"] and result["catalog_loaded"] and result["probe_pass"]
             and not result["script_errors"])
    print("editor: plugin_loaded=%s catalog_loaded=%s probe_pass=%s script_errors=%d" % (
        result["plugin_loaded"], result["catalog_loaded"], result["probe_pass"], len(result["script_errors"])))
    for e in result["script_errors"]:
        print("  ", e)

    overall = ok_zip and rc == 0 and failed == 0 and passed > 0 and ed_ok
    print("\n==== OVERALL: %s (zip=%s func=%d/%d editor=%s) ====" % (
        "PASS" if overall else "FAIL", ok_zip, passed, passed + failed, "ok" if ed_ok else "fail"))
    sys.exit(0 if overall else 1)


if __name__ == "__main__":
    main()
