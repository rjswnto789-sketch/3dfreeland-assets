"""f10lib.py — shared helpers for the 3DFreeland furniture 10-piece collection.

Millimetre dimensions, metre placements (same convention as sfcommon/nordlib).
Layers on camlib (C) / sfcommon (F) / flib (Q) / nlib (N) / nordlib (L).
"""
import json
import math
import os
import sys

import bpy  # noqa: F401  (must precede bmesh)
import bmesh
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import camlib as C  # noqa: E402
import sfcommon as F  # noqa: E402
import flib as Q  # noqa: E402
import nlib as N  # noqa: E402
import nordlib as L  # noqa: E402

TAU, PI, MM = F.TAU, F.PI, F.MM
rad = F.rad
DOWN10 = os.path.join(F.WS, "downloads", "3dfreeland_hq12_10")

# ------------------------------------------------------------------ materials


def mat(name, tex, tile, col=None, rough=0.55, rgh_tex=True, nrm=1.0,
        spec=0.42, metal=0.0, rgh_mult=1.0, coat=0.0):
    """Textured PBR material `name` from procedural set `tex` in tex/."""
    return N.nmat(name, tex=tex, tile=tile, normal_strength=nrm, spec=spec,
                  rough=rough, col_mult=col, rgh_tex=rgh_tex, metal=metal,
                  rgh_mult=rgh_mult, coat=coat)


def flat(name, color, rough=0.55, metal=0.0, spec=0.5, coat=0.0, alpha=1.0,
         emit=None, emit_strength=None):
    m = N.flat(name, color, rough=rough, metal=metal, spec=spec, coat=coat,
               alpha=alpha)
    if emit is not None:
        b = m.node_tree.nodes.get("Principled BSDF")
        r, g, bl = C.hex_rgb(emit)
        b.inputs["Emission Color"].default_value = (r, g, bl, 1.0)
        b.inputs["Emission Strength"].default_value = emit_strength or 2.0
    return m


# ------------------------------------------------------------------ basic solids
def swap_uv(ob):
    """Rotate box-projected UVs 90 deg so the wood grain runs along X."""
    me = ob.data
    if not me.uv_layers:
        return ob
    for d in me.uv_layers.active.data:
        u, v = d.uv
        d.uv = (v, u)
    return ob


def box(name, mat_, w, d, h, x=0.0, y=0.0, z=0.0, bevel=1.5, seg=3,
        sharp=40.0, uv=None, rot=None, grain_x=False):
    """Beveled block. (x, y) centre, z = underside, all mm."""
    ob = F.box((w, d, h), name, mat_, bevel=bevel, seg=seg,
               loc=(x * MM, y * MM, (z + h * 0.5) * MM), sharp=sharp, uv=uv)
    if rot:
        ob.rotation_euler = rot
    if grain_x:
        swap_uv(ob)
    return ob


def beam(name, mat_, p0, p1, w, h, u=None, seg=3, sharp=34.0, uv_tile=0.3,
         grain_x=False):
    """Rounded bar between two points (mm). w across, h along up."""
    ob = Q.beam(name, mat_, p0, p1, w, h, u=u, seg=seg, sharp=sharp,
                uv_tile=uv_tile)
    if grain_x:
        swap_uv(ob)
    return ob


def slab(name, mat_, w, d, h, z0, x=0.0, y=0.0, r=12.0, chamfer=1.6,
         seg=16, extra=3, side=5, uv_tile=0.3, sharp=40.0, bulge=0.0,
         grain_x=False):
    """Board with chamfered edges. (x, y) centre, z0 underside (mm)."""
    ob = Q.slab(name, mat_, w, d, h, z0, center=(x, y, 0.0), r=r,
                chamfer=chamfer, seg=seg, extra=extra, side=side,
                uv_tile=uv_tile, sharp=sharp, bulge=bulge)
    if grain_x:
        swap_uv(ob)
    return ob


def rev(name, mat_, loop, x=0.0, y=0.0, z=0.0, seg=48, sharp=40.0, axis='Z',
        uv=None, knurl=None):
    """Revolve an (r, t) mm profile around a vertical axis at (x, y, z)."""
    return F.rev(loop, name, mat_, center=(x * MM, y * MM, z * MM),
                 axis=axis, seg=seg, knurl=knurl, sharp=sharp, uv=uv)


def cyl(name, mat_, x, y, r0, r1, h, z0=0.0, seg=32, sharp=40.0, uv=None,
        bevel=0.0):
    """Solid (or slightly tapered) cylinder, z0 to z0+h (mm)."""
    if bevel > 0 and abs(r0 - r1) < 1e-6:
        loop = [(0.0, z0), (r0 - bevel, z0), (r0, z0 + bevel),
                (r0, z0 + h - bevel), (r0 - bevel, z0 + h), (0.0, z0 + h)]
    else:
        loop = [(0.0, z0), (r0, z0), (r1, z0 + h), (0.0, z0 + h)]
    return rev(name, mat_, loop, x=x, y=y, seg=seg, sharp=sharp, uv=uv)


def tube(name, mat_, pts, r, sides=10, sharp=60.0, cap=True):
    """Circle swept along a polyline; pts mm, r mm (scalar or list)."""
    P = [Vector(p) * MM for p in pts]
    if isinstance(r, (list, tuple)):
        R = [v * MM for v in r]
    else:
        R = r * MM
    return F.tube(P, R, name, mat_, sides=sides, sharp=sharp, cap=cap)


def rod(name, mat_, p0, p1, r, sides=12, sharp=50.0, cap=True):
    return tube(name, mat_, [p0, p1], r, sides=sides, sharp=sharp, cap=cap)


def leg_sq(name, mat_, x, y, wb, wt, h, z0=0.0, r=6.0, seg=8, extra=2,
           dx=0.0, dy=0.0, uv_tile=0.30, sharp=40.0, nlev=3):
    """Square tapered leg: bottom (x, y) width wb -> top width wt at +dx/+dy."""
    rings = []
    for i in range(nlev + 1):
        t = i / float(nlev)
        w = wb + (wt - wb) * t
        cx = x + dx * t
        cy = y + dy * t
        z = z0 + h * t
        rr = min(r, w * 0.45)
        pts = C.rounded_rect(w * MM, w * MM, rr * MM, seg, extra)
        rings.append([Vector((cx * MM + px, cy * MM + py, z * MM))
                      for (px, py) in pts])
    return C.loft(rings, name, mat_, closed_ends=True, sharp_angle=sharp,
                  uv_tile=uv_tile)


def leg_round(name, mat_, x, y, rb, rt, h, z0=0.0, seg=20, tie=None,
              uv_tile=None, sharp=44.0):
    """Tapered round leg (mm). tie = optional list of extra (t, r) points."""
    pts = [(0.0, t) for t in ()]
    loop = [(0.0, z0), (rb, z0)]
    if tie:
        for (t, r) in tie:
            loop.append((r, z0 + h * t))
    loop += [(rt, z0 + h), (0.0, z0 + h)]
    del pts
    return rev(name, mat_, loop, x=x, y=y, seg=seg, sharp=sharp, uv=uv_tile)


def disc(name, mat_, x, y, z, r, h, seg=24, bevel=0.6, sharp=44.0):
    return cyl(name, mat_, x, y, r, r, h, z0=z, seg=seg, sharp=sharp,
               bevel=bevel)


def dowel(name, mat_, x, y, z, r=4.0, h=1.6, axis='Z', seg=14):
    """Small wooden peg; axis 'Z' (top face on z) or 'Y' / 'X' face."""
    loop = [(0.0, 0.0), (r, 0.0), (r, h - 0.5), (r - 0.7, h), (0.0, h)]
    if axis == 'Z':
        return rev(name, mat_, loop, x=x, y=y, z=z, seg=seg, sharp=40.0)
    ob = rev(name, mat_, loop, x=0.0, y=0.0, z=0.0, seg=seg, sharp=40.0)
    if axis == 'Y':
        M = Matrix.Translation(Vector((x * MM, y * MM, z * MM))) @ \
            Matrix.Rotation(rad(-90), 4, 'X')
    elif axis == 'Y-':
        M = Matrix.Translation(Vector((x * MM, y * MM, z * MM))) @ \
            Matrix.Rotation(rad(90), 4, 'X')
    elif axis == 'X':
        M = Matrix.Translation(Vector((x * MM, y * MM, z * MM))) @ \
            Matrix.Rotation(rad(90), 4, 'Y')
    else:
        M = Matrix.Translation(Vector((x * MM, y * MM, z * MM))) @ \
            Matrix.Rotation(rad(-90), 4, 'Y')
    ob.matrix_world = M @ ob.matrix_world
    return ob


def button(name, mat_, x, y, z, r=11.0, dome=3.4, seg=20):
    """Upholstery button / cap, centre in mm on top of z."""
    return Q.button(name, mat_, center=(x * MM, y * MM, z * MM), r=r, dome=dome,
                    seg=seg)


# ------------------------------------------------------------------ piping


def piping(name, mat_, w, d, z, cx=0.0, cy=0.0, r=4.5, p=3.4, nseg=140,
           bulge=0.0, sides=10, zc=None):
    """Closed piping cord around a rounded-rectangle outline (mm).

    z: cord centre height. If zc is given it is the absolute centre height
    (same thing, kept for readability).
    """
    zz = z if zc is None else zc
    return Q.piping_loop(name, mat_, w * 0.5, d * 0.5, zz, r=r, p=p,
                         nseg=nseg, center=(cx, cy, 0.0), bulge=bulge,
                         sides=sides)


def pillow(name, mat_, w, d, cx, cy, cz, h_top, h_edge, edge_t=42.0,
           h_bot=20.0, p=3.2, nseg=130, nring=17, rim=4, uv_tile=0.16,
           dome_pow=0.42, sag=0.0, border=None, seams=(), seam_w=12.0,
           seam_depth=7.0, tufts=(), dip=14.0, sharp=52.0):
    return Q.pillow(name, mat_, w * 0.5, d * 0.5, h_top, h_edge, h_bot, p=p,
                    nseg=nseg, nring=nring, rim=rim, center=(cx, cy, cz),
                    uv_tile=uv_tile, dome_pow=dome_pow, sag=sag,
                    border=border, seams=seams, seam_w=seam_w,
                    seam_depth=seam_depth, tufts=tufts, dip=dip,
                    edge_t=edge_t, sharp=sharp)


def shell(name, mat_, a, b, zfun, thick, p=4.0, nseg=120, nring=18, rim=5,
          center=(0, 0, 0), bottom=None, uv_tile=0.4, rim_bulge=0.6,
          s_pow=1.5, sharp=44.0):
    return Q.thick_shell(name, mat_, a, b, zfun, thick, p=p, nseg=nseg,
                         nring=nring, rim=rim, center=center, bottom=bottom,
                         uv_tile=uv_tile, rim_bulge=rim_bulge, s_pow=s_pow,
                         sharp=sharp)


# ------------------------------------------------------------------ misc
def scene_bbox():
    lo = [1e9, 1e9, 1e9]
    hi = [-1e9, -1e9, -1e9]
    for ob in bpy.context.scene.objects:
        if ob.type != 'MESH' or ob.name.startswith('스튜디오'):
            continue
        for c in ob.bound_box:
            w = ob.matrix_world @ Vector(c)
            for k in range(3):
                lo[k] = min(lo[k], w[k])
                hi[k] = max(hi[k], w[k])
    return lo, hi


def lowest():
    best = (1e9, '')
    for ob in bpy.context.scene.objects:
        if ob.type != 'MESH' or ob.name.startswith('스튜디오'):
            continue
        for v in ob.data.vertices:
            z = (ob.matrix_world @ v.co).z
            if z < best[0]:
                best = (z, ob.name)
    return best


def hide_lights(sc):
    for ob in sc.objects:
        if ob.type == 'LIGHT':
            ob.visible_camera = False


def save_stats(key, name, asset_id, tris, objs, nmats, size_mm):
    glb = os.path.join(DOWN10, asset_id, name + ".glb")
    d = {"key": key, "id": asset_id, "name": name, "tris": tris,
         "objects": objs, "materials": nmats,
         "glb_mb": round(os.path.getsize(glb) / 1048576.0, 2)
         if os.path.exists(glb) else None,
         "size_mm": size_mm}
    with open(os.path.join(F.WORK, key + "_stats.json"), "w",
              encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    return d


def run(name, key, asset_id, build, studio_fn):
    """Standard main(): --quick renders preview PNGs; otherwise GLB + blend."""
    quick = "--quick" in sys.argv
    sc = build()
    bpy.context.view_layer.update()
    tris, objs = Q.mesh_stats()
    lo, hi = scene_bbox()
    size_mm = [int(round((hi[i] - lo[i]) / MM)) for i in range(3)]
    print("STATS tris=%d objects=%d materials=%d" %
          (tris, objs, len(bpy.data.materials)))
    print("BBOX", [round(v, 4) for v in lo], [round(v, 4) for v in hi],
          size_mm)
    print("LOWEST", round(lowest()[0], 4), lowest()[1])
    studio_fn(sc, quick)
    if quick:
        which = [a for a in sys.argv if a.startswith("Cam_")]
        for nm in (which or ["Cam_Hero", "Cam_Detail", "Cam_Side", "Cam_Top"]):
            sc.camera = bpy.data.objects[nm]
            sc.render.filepath = "%s/%s_q_%s.png" % (F.WORK, key, nm)
            bpy.ops.render.render(write_still=True)
            print("quick ->", sc.render.filepath)
    else:
        outdir = os.path.join(DOWN10, asset_id)
        os.makedirs(outdir, exist_ok=True)
        F.export(os.path.join(outdir, name + ".glb"),
                 os.path.join(F.WORK, key + ".blend"))
        save_stats(key, name, asset_id, tris, objs, len(bpy.data.materials),
                   size_mm)


# ================================================================== p3 extras
# (copied / adapted from sf5lib + sf3lib helpers used by the demand batch)

def quad_uv(name, mat_, o, U, V2, w, h, uvbox=(0.0, 0.0, 1.0, 1.0), sharp=60.0):
    """Flat textured quad (metres origin, mm w x h) with explicit UVs that
    survive textured materials (camlib._finish would box-UV otherwise)."""
    flagged = mat_.get("textured", 0) if hasattr(mat_, "get") else 0
    try:
        mat_["textured"] = 0
        bm = bmesh.new()
        O = Vector(o)
        UU = Vector(U).normalized()
        VV = Vector(V2).normalized()
        corners = [(0, 0), (1, 0), (1, 1), (0, 1)]
        vs = [bm.verts.new(O + UU * (fu * w * MM) + VV * (fv * h * MM))
              for (fu, fv) in corners]
        uvl = bm.loops.layers.uv.verify()
        f = bm.faces.new(vs)
        f.normal_update()
        u0, v0, u1, v1 = uvbox
        for li, (fu, fv) in zip(f.loops, corners):
            li[uvl].uv = (u0 + (u1 - u0) * fu, v0 + (v1 - v0) * fv)
        return C._finish(bm, name, mat_, sharp, None)
    finally:
        try:
            mat_["textured"] = flagged
        except Exception:
            pass


def grid_patch(name, mat_, rows, uvrows, sharp=56.0):
    """Grid of metre points with per-point UVs (no box-UV overwrite)."""
    bm = bmesh.new()
    vs = [[bm.verts.new(Vector(p)) for p in row] for row in rows]
    for i in range(len(rows) - 1):
        for j in range(len(rows[0]) - 1):
            try:
                bm.faces.new((vs[i][j], vs[i][j + 1], vs[i + 1][j + 1],
                              vs[i + 1][j]))
            except ValueError:
                pass
    uvl = bm.loops.layers.uv.verify()
    for f in bm.faces:
        for lp in f.loops:
            k = (round(lp.vert.co.x, 5), round(lp.vert.co.y, 5),
                 round(lp.vert.co.z, 5))
            for i, row in enumerate(rows):
                done = False
                for j, p in enumerate(row):
                    if (round(p[0], 5), round(p[1], 5), round(p[2], 5)) == k:
                        lp[uvl].uv = uvrows[i][j]
                        done = True
                        break
                if done:
                    break
    flagged = mat_.get("textured", 0) if hasattr(mat_, "get") else 0
    try:
        mat_["textured"] = 0
        return C._finish(bm, name, mat_, sharp, None)
    finally:
        try:
            mat_["textured"] = flagged
        except Exception:
            pass


def panel3d(pts_mm, thick, name, mat_, origin=(0, 0, 0), U=(1, 0, 0),
            V2=(0, 1, 0), N=(0, 0, 1), cham=0.0, sharp=32.0, bevel_seg=2,
            uv=None):
    """Extruded outline (mm, local U-V plane) centred on origin (metres)."""
    outline = [(x * MM, y * MM) for (x, y) in pts_mm]
    ob = C.prism(outline, -thick * MM * 0.5, thick * MM * 0.5, name, mat_,
                 bevel=cham * MM, bevel_seg=bevel_seg, sharp_angle=sharp,
                 uv_tile=uv)
    Uv, Vv, Nv = Vector(U).normalized(), Vector(V2).normalized(), \
        Vector(N).normalized()
    o = Vector(origin)
    M = Matrix(((Uv.x, Vv.x, Nv.x, o.x), (Uv.y, Vv.y, Nv.y, o.y),
                (Uv.z, Vv.z, Nv.z, o.z), (0, 0, 0, 1)))
    ob.matrix_world = M
    return ob


def bolt_any(name, mat_, center, normal, r=8.0, h=6.0, rot=0.0, seg=16):
    """Hex bolt: washer + chamfered hex head pointing along `normal`."""
    c = Vector(center)
    n = Vector(normal).normalized()
    q = n.to_track_quat('Z', 'Y').to_matrix().to_4x4()
    M = Matrix.Translation(c) @ q @ Matrix.Rotation(rot, 4, 'Z')
    out = []
    w = F.rev([(0.0, -0.8), (r * 1.55, -0.8), (r * 1.55, -0.1),
               (r * 1.45, 0.45), (r * 1.05, 0.85), (0.0, 0.90)],
              name + "_washer", mat_, center=(0, 0, 0), axis='Z', seg=seg,
              sharp=44.0)
    w.matrix_world = M @ w.matrix_world
    pts = [(x * MM, y * MM) for (x, y) in F.hex_out(r)]
    bm = bmesh.new()
    lo = [bm.verts.new((x, y, 0.55 * MM)) for x, y in pts]
    hi = [bm.verts.new((x * 0.93, y * 0.93, (h - 1.0) * MM)) for x, y in pts]
    cr = [bm.verts.new((x * 0.76, y * 0.76, h * MM)) for x, y in pts]
    for i in range(6):
        j = (i + 1) % 6
        bm.faces.new((lo[i], lo[j], hi[j], hi[i]))
        bm.faces.new((hi[i], hi[j], cr[j], cr[i]))
    bm.faces.new(list(reversed(lo)))
    bm.faces.new(cr)
    hd = C._finish(bm, name + "_head", mat_, 40.0, ("box", 0.004))
    hd.matrix_world = M
    out += [w, hd]
    return out


def ring_band(name, mat_, center, r_in, r_out, z0, z1, axis='Z', seg=64,
              sharp=38.0, cham=2.0):
    c = Vector(center)
    if cham > 0:
        loop = [(r_in, z0), (r_out - cham, z0), (r_out, z0 + cham),
                (r_out, z1 - cham), (r_out - cham, z1), (r_in, z1)]
    else:
        loop = [(r_in, z0), (r_out, z0), (r_out, z1), (r_in, z1)]
    return F.rev(loop, name, mat_, center=(c.x, c.y, c.z), axis=axis, seg=seg,
                 sharp=sharp)


def rev_on(loop, name, mat_, center, normal=(0, 0, 1), seg=40, sharp=36.0,
           knurl=None):
    """Revolve a mm profile at local origin so +Z points along `normal` at
    `center` (metres)."""
    ob = F.rev(loop, name, mat_, center=(0, 0, 0), axis='Z', seg=seg,
               knurl=knurl, sharp=sharp)
    n = Vector(normal).normalized()
    ob.matrix_world = (Matrix.Translation(Vector(center))
                       @ n.to_track_quat('Z', 'Y').to_matrix().to_4x4())
    return ob


def text3d(name, mat_, items, sharp=62.0, depth=0.12):
    """Engraved/raised glyphs as one mesh.  items = [(body, loc_mm, normal,
    up, size_mm[, font])]."""
    tg = C.TextGroup(name, mat_)
    for it in items:
        body, loc, normal, up, size = it[:5]
        fnt = it[5] if len(it) > 5 else "LiberationSans-Bold.ttf"
        tg.add(body, Vector(loc) * MM, normal, up, size * MM, font=fnt,
               depth=depth * MM)
    return tg.build(sharp_angle=sharp)


def cyl_y(name, mat_, x, y0, y1, z, r, seg=32, sharp=40.0, bevel=0.0,
          cham=None):
    """Horizontal cylinder along Y between y0..y1 (mm), centred at (x, z)."""
    L = y1 - y0
    if cham is None:
        b = bevel
    else:
        b = cham
    loop = [(0.0, 0.0), (r - b, 0.0), (r, b), (r, L - b), (r - b, L),
            (0.0, L)] if b > 0 else [(0.0, 0.0), (r, 0.0), (r, L), (0.0, L)]
    ob = F.rev(loop, name, mat_, center=(0, 0, 0), axis='Y', seg=seg,
               sharp=sharp)
    # axis='Y' with t going toward -Y: shift so the bar starts at y1
    ob.location = (x * MM, y1 * MM, z * MM)
    return ob


def cyl_x(name, mat_, x0, x1, y, z, r, seg=32, sharp=40.0, b=0.0):
    """Horizontal cylinder along +X between x0..x1 (mm) at (y, z)."""
    L = x1 - x0
    loop = [(0.0, 0.0), (r - b, 0.0), (r, b), (r, L - b), (r - b, L),
            (0.0, L)] if b > 0 else [(0.0, 0.0), (r, 0.0), (r, L), (0.0, L)]
    ob = F.rev(loop, name, mat_, center=(0, 0, 0), axis='X', seg=seg,
               sharp=sharp)
    ob.location = (x0 * MM, y * MM, z * MM)
    return ob


def screen_mat(name, tex, strength=1.0, rough=0.16):
    """Self-lit screen: albedo texture drives Base Color + Emission."""
    m = C.mat(name, 0x05070A, rough=rough)
    F.tune(m, spec=0.5)
    nt = m.node_tree
    b = nt.nodes.get("Principled BSDF")
    ta = nt.nodes.new("ShaderNodeTexImage")
    im = bpy.data.images.load(os.path.join(C.TEX, tex + "_alb.jpg"),
                              check_existing=True)
    ta.image = im
    ta.interpolation = 'Linear'
    ta.extension = 'EXTEND'
    nt.links.new(ta.outputs['Color'], b.inputs['Base Color'])
    nt.links.new(ta.outputs['Color'], b.inputs['Emission Color'])
    b.inputs['Emission Strength'].default_value = strength
    m["textured"] = 0
    return m


def glass_mat(name, color=0xBFD8E6, alpha=0.30, rough=0.03, coat=0.35):
    """Viewer-safe glass (alpha >= 0.30 so it reads in the web viewer)."""
    m = C.mat(name, color, rough=rough, alpha=alpha, coat=coat,
              coat_rough=0.02, ior=1.47)
    F.tune(m, spec=0.6)
    return m


def bar_v(name, mat_, x, y, z0, z1, r=13.0, seg=24, sharp=44.0):
    """Vertical round bar with domed ends (mm z0..z1 at x, y)."""
    d = r * 0.55
    loop = [(0.0, z0), (r - d, z0), (r, z0 + d), (r, z1 - d), (r - d, z1),
            (0.0, z1)]
    return rev(name, mat_, loop, x=x, y=y, z=0.0, seg=seg, sharp=sharp)


def bar_x(name, mat_, x0, x1, y, z, r=13.0, seg=24, sharp=44.0):
    """Horizontal round bar along X with domed ends (mm)."""
    L = x1 - x0
    d = r * 0.55
    loop = [(0.0, 0.0), (r - d, 0.0), (r, d), (r, L - d), (r - d, L),
            (0.0, L)]
    ob = F.rev(loop, name, mat_, center=(0, 0, 0), axis='X', seg=seg,
               sharp=sharp)
    ob.location = (x0 * MM, y * MM, z * MM)
    return ob


def bar_y(name, mat_, y0, y1, x, z, r=13.0, seg=24, sharp=44.0):
    """Horizontal round bar along Y with domed ends (mm)."""
    L = y1 - y0
    d = r * 0.55
    loop = [(0.0, 0.0), (r - d, 0.0), (r, d), (r, L - d), (r - d, L),
            (0.0, L)]
    ob = F.rev(loop, name, mat_, center=(0, 0, 0), axis='Y', seg=seg,
               sharp=sharp)
    ob.location = (x * MM, y1 * MM, z * MM)
    return ob


def frame_tube(name, mat_, cx, y, cz, w, h, rr, radius, nseg=20, extra=5,
               sides=10, sharp=60.0):
    """Closed rounded-rectangle tube in the XZ plane facing -Y (mm inputs).

    Useful for rolled door edges, gasket seams and bezel trims.
    """
    ring = C.rounded_rect(w * MM, h * MM, rr * MM, nseg, extra)
    pts = [Vector((cx * MM + px, y * MM, cz * MM + py)) for (px, py) in ring]
    return F.tube(pts + [pts[0]], radius * MM, name, mat_, sides=sides,
                  sharp=sharp)


def frame_tube_xz(name, mat_, cx, cz, w, h, rr, y, thickness, depth,
                  nseg=20, extra=5, sharp=44.0):
    """Extruded rounded-rectangle gasket ring in the XZ plane (along Y)."""
    ring = C.rounded_rect(w * MM, h * MM, rr * MM, nseg, extra)
    rings = []
    for yy in (y - depth * 0.5, y + depth * 0.5):
        rings.append([Vector((cx * MM + px, yy * MM, cz * MM + py))
                      for (px, py) in ring])
    # loft closed between the two outlines with an inward offset profile
    outer = C.rounded_rect(w * MM, h * MM, rr * MM, nseg, extra)
    inner = C.rounded_rect((w - thickness * 2) * MM, (h - thickness * 2) * MM,
                           max(rr - thickness, 1.0) * MM, nseg, extra)
    secs = []
    for yy in (y - depth * 0.5, y + depth * 0.5):
        sec = []
        for (px, py), (qx, qy) in zip(outer, inner):
            sec.append((px, py, qx, qy))
        secs.append(sec)
    # build as four loft rings (outer-back, outer-front, inner-front, inner-back)
    def mk(out_, yy):
        return [Vector((cx * MM + px, yy * MM, cz * MM + py))
                for (px, py) in out_]
    r0 = mk(outer, y - depth * 0.5)
    r1 = mk(outer, y + depth * 0.5)
    r2 = mk(inner, y + depth * 0.5)
    r3 = mk(inner, y - depth * 0.5)
    n = len(r0)
    bm = bmesh.new()
    R = [[bm.verts.new(p) for p in r] for r in (r0, r1, r2, r3)]
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((R[0][i], R[0][j], R[1][j], R[1][i]))
        bm.faces.new((R[1][i], R[1][j], R[2][j], R[2][i]))
        bm.faces.new((R[2][i], R[2][j], R[3][j], R[3][i]))
        bm.faces.new((R[3][i], R[3][j], R[0][j], R[0][i]))
    return C._finish(bm, name, mat_, sharp, None)


# ================================================================== hq2 extras

def shift_all(dx=0.0, dy=0.0, dz=0.0):
    """Translate every model mesh (mm) — used to lift a build onto its feet."""
    for ob in bpy.context.scene.objects:
        if ob.type == 'MESH' and not ob.name.startswith('스튜디오'):
            ob.location.x += dx * MM
            ob.location.y += dy * MM
            ob.location.z += dz * MM


def vquad(name, mat_, cx, y, cz, w, h, flip=False, uvbox=(0.0, 0.0, 1.0, 1.0),
          sharp=60.0):
    """Flat quad in the XZ plane at y (metres: cx, y, cz; mm: w, h).
    Default faces -Y (front); flip=True faces +Y."""
    o = ((cx - w * 0.5) * MM, y, (cz - h * 0.5) * MM) if not flip else \
        ((cx + w * 0.5) * MM, y, (cz - h * 0.5) * MM)
    U = (1, 0, 0) if not flip else (-1, 0, 0)
    return quad_uv(name, mat_, o, U, (0, 0, 1), w, h, uvbox=uvbox, sharp=sharp)


def hquad(name, mat_, x, cy, z, w, d, flip=False, uvbox=(0.0, 0.0, 1.0, 1.0),
          sharp=60.0):
    """Flat horizontal quad at height z (metres: x, cy, z; mm: w, d). Faces +Z."""
    if not flip:
        o = ((x - w * 0.5) * MM, (cy - d * 0.5) * MM, z)
        V2 = (0, 1, 0)
    else:
        o = ((x - w * 0.5) * MM, (cy + d * 0.5) * MM, z)
        V2 = (0, -1, 0)
    return quad_uv(name, mat_, o, (1, 0, 0), V2, w, d, uvbox=uvbox, sharp=sharp)


def louver_x(name, mat_, x0, x1, y, z0, n, pitch, sw, sh, bevel=1.5, seg=1,
             tilt=0.0):
    """Row of horizontal slats along X facing -Y (vent grille)."""
    out = []
    for i in range(n):
        out.append(box(name, mat_, x1 - x0, sw, sh, (x0 + x1) * 0.5, y,
                       z0 + i * pitch, bevel=bevel, seg=seg,
                       rot=(rad(tilt), 0.0, 0.0)))
    return out


def louver_y(name, mat_, y0, y1, x, z0, n, pitch, sw, sh, bevel=1.5, seg=1,
             tilt=0.0):
    """Row of horizontal slats along Y facing -X/+X."""
    out = []
    for i in range(n):
        out.append(box(name, mat_, sw, y1 - y0, sh, x, (y0 + y1) * 0.5,
                       z0 + i * pitch, bevel=bevel, seg=seg,
                       rot=(0.0, rad(tilt), 0.0)))
    return out
