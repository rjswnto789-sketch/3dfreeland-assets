"""Media helpers reused from tex2k.py, webp_only.py and export_web_glb.py.

  tex2k  : 1024 procedural maps -> 2048 BaseColor/Normal/Roughness + 1024 Metallic/AO
  webp   : rendered PNG views -> WebP previews (<=190 KB) + renders/ copies
  webglb : export the web preview GLB from a .blend (runs in the bpy Python)
"""
import os
import shutil
import subprocess
import sys

import numpy as np
from PIL import Image, ImageFilter

from . import config


def _sz(im, target):
    w, h = im.size
    if w == h:
        return (target, target)
    k = float(target) / max(w, h)
    return (max(1, int(round(w * k))), max(1, int(round(h * k))))


def tex2k_build(name, src_dir, out_dir, metals=None, target=2048):
    """Build the 2K PBR set for one texture set (same logic as tex2k.py)."""
    metals = set(metals) if metals is not None else config.METALS
    os.makedirs(out_dir, exist_ok=True)
    kb = {}
    alb_path = os.path.join(src_dir, name + "_alb.jpg")
    if not os.path.isfile(alb_path):
        raise FileNotFoundError(alb_path)
    alb = Image.open(alb_path).convert("RGB")
    a2 = alb.resize(_sz(alb, target), Image.LANCZOS)
    p = os.path.join(out_dir, name + "_alb.jpg")
    a2.save(p, "JPEG", quality=88, optimize=True, progressive=True)
    kb["alb"] = os.path.getsize(p) // 1024

    nrm = Image.open(os.path.join(src_dir, name + "_nrm.jpg")).convert("RGB")
    n2 = nrm.resize(_sz(nrm, target), Image.LANCZOS)
    arr = np.asarray(n2).astype(np.float32) / 127.5 - 1.0
    ln = np.sqrt((arr ** 2).sum(axis=2, keepdims=True)) + 1e-6
    arr = arr / ln
    n2 = Image.fromarray(np.clip((arr * 0.5 + 0.5) * 255.0, 0, 255).astype(np.uint8))
    p = os.path.join(out_dir, name + "_nrm.jpg")
    n2.save(p, "JPEG", quality=88, optimize=True, progressive=True)
    kb["nrm"] = os.path.getsize(p) // 1024

    rgh = Image.open(os.path.join(src_dir, name + "_rgh.jpg")).convert("L")
    r2 = rgh.resize(_sz(rgh, target), Image.LANCZOS)
    p = os.path.join(out_dir, name + "_rgh.jpg")
    r2.save(p, "JPEG", quality=85, optimize=True, progressive=True)
    kb["rgh"] = os.path.getsize(p) // 1024

    msz = _sz(alb, 1024)
    if name in metals:
        lum = np.asarray(alb.convert("L").resize(msz)).astype(np.float32) / 255.0
        met = np.clip(0.80 + 0.20 * (lum - lum.mean()) / (lum.std() + 1e-3) * 0.25, 0.70, 1.0)
    else:
        met = np.zeros((msz[1], msz[0]), np.float32)
    p = os.path.join(out_dir, name + "_met.jpg")
    Image.fromarray((met * 255).astype(np.uint8)).save(p, "JPEG", quality=80, optimize=True)
    kb["met"] = os.path.getsize(p) // 1024

    a = np.asarray(nrm.resize(_sz(nrm, 1024), Image.LANCZOS)).astype(np.float32) / 127.5 - 1.0
    ln = np.sqrt((a ** 2).sum(axis=2)) + 1e-6
    nx, ny, nz = a[..., 0] / ln, a[..., 1] / ln, a[..., 2] / ln
    slope = np.sqrt(nx * nx + ny * ny)
    ao = np.clip(1.0 - 0.72 * slope - 0.08 * (1.0 - nz), 0.25, 1.0)
    im = Image.fromarray((ao * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1.2))
    p = os.path.join(out_dir, name + "_ao.jpg")
    im.save(p, "JPEG", quality=82, optimize=True)
    kb["ao"] = os.path.getsize(p) // 1024
    return {"set": name, "kb": kb, "total_kb": sum(kb.values())}


def webp_previews(work_dir, out_dir, key, title, detail, slug=None, views=None, max_kb=190, min_kb=58):
    """Write WebP previews + renders/ copies from rendered PNGs (webp_only.py logic)."""
    views = views or config.DEFAULT_VIEWS
    adir = os.path.join(out_dir, slug) if slug else out_dir
    os.makedirs(os.path.join(adir, "renders"), exist_ok=True)
    results = []
    for cam, label, size in views:
        src = os.path.join(work_dir, "%s_%s.png" % (key, cam))
        if not os.path.isfile(src):
            # quick preview renders from p3lib.run use <key>_q_Cam_<view>.png
            alt = os.path.join(work_dir, "%s_q_Cam_%s.png" % (key, cam))
            if os.path.isfile(alt):
                src = alt
        if not os.path.isfile(src):
            results.append({"view": cam, "ok": False, "error": "missing " + src})
            continue
        shutil.copyfile(src, os.path.join(adir, "renders", cam + ".png"))
        im = Image.open(src).convert("RGB")
        if im.size != size:
            im = im.resize(size, Image.LANCZOS)
        lab = label or detail
        dst = os.path.join(adir, "%s %s.webp" % (title, lab))
        kb, quality = 0, 94
        for quality in range(94, 59, -2):
            im.save(dst, "WEBP", quality=quality, method=6)
            kb = os.path.getsize(dst) / 1024.0
            if kb <= max_kb:
                break
        if kb < min_kb:
            for quality in range(95, 101):
                im.save(dst, "WEBP", quality=quality, method=6)
                kb = os.path.getsize(dst) / 1024.0
                if kb >= min_kb:
                    break
        results.append({"view": cam, "ok": True, "file": dst, "kb": round(kb, 1), "size": list(im.size), "quality": quality})
    return results


def find_bpy_python(explicit=None):
    candidates = [explicit, os.environ.get("DF_BPY_PYTHON"),
                  "/workspace/.venv-bpy/bin/python",
                  os.path.join(config.REPO_DIR_DEFAULT, ".venv-bpy", "bin", "python")]
    for c in candidates:
        if c and os.path.isfile(c):
            return c
    return sys.executable


def _bpy_env(extra_pythonpath=None):
    env = dict(os.environ)
    lib_dir = "/workspace/.blenderdeps/root/usr/lib/x86_64-linux-gnu"
    if os.path.isdir(lib_dir):
        env["LD_LIBRARY_PATH"] = lib_dir + (":" + env["LD_LIBRARY_PATH"] if env.get("LD_LIBRARY_PATH") else "")
    if extra_pythonpath:
        env["PYTHONPATH"] = extra_pythonpath + (":" + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    return env


def run_bpy_script(script, args=None, bpy_python=None, timeout=900, extra_pythonpath=None):
    """Run a p3lib-based model script (bpy) with the bundled assetlib on PYTHONPATH."""
    py = find_bpy_python(bpy_python)
    assetlib = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assetlib")
    env = _bpy_env(assetlib + ((":" + extra_pythonpath) if extra_pythonpath else ""))
    cmd = [py, script] + list(args or [])
    proc = subprocess.run(cmd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=timeout)
    log = proc.stdout.decode("utf-8", "replace")
    return {"ok": proc.returncode == 0, "returncode": proc.returncode, "script": script, "log": log[-4000:]}


def export_web_glb(blend, out, tex_px=640, quality=62, draco=False, bpy_python=None, timeout=300):
    """Run media_bpy.py in a bpy-capable Python (venv-bpy here) and return output log."""
    py = find_bpy_python(bpy_python)
    script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "media_bpy.py")
    cmd = [py, script, "--", blend, out, str(tex_px), str(quality)] + (["draco"] if draco else [])
    env = _bpy_env()
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    proc = subprocess.run(cmd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=timeout)
    log = proc.stdout.decode("utf-8", "replace")
    ok = proc.returncode == 0 and os.path.isfile(out) and os.path.getsize(out) > 0
    return {"ok": ok, "returncode": proc.returncode, "out": out, "bytes": os.path.getsize(out) if os.path.isfile(out) else 0, "log": log[-2000:]}

