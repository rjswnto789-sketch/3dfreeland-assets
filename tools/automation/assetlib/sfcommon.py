"""sfcommon.py — shared modelling / studio / export helpers for the SF batch.

Wraps camlib (geometry) in millimetre-friendly calls and adds one studio that
scales with the subject, plus a four-camera rig and a GLB/.blend exporter.
"""
import math
import os
import sys

import bpy  # noqa: F401  (must precede bmesh)
import bmesh
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import camlib as C  # noqa: E402

TAU = 2 * math.pi
PI = math.pi
MM = 0.001
WS = os.environ.get("DF_WORKSPACE", "/workspace")
WORK = os.environ.get("DF_BPYWORK", os.path.join(WS, ".bpywork"))
SANS = "LiberationSans-Regular.ttf"
SANSB = "LiberationSans-Bold.ttf"
SERIF = "LiberationSerif-Regular.ttf"


# ------------------------------------------------------------------ maths
def rad(d):
    return math.radians(d)


def smoothstep(a, b, x):
    t = min(max((x - a) / (b - a), 0.0), 1.0)
    return t * t * (3.0 - 2.0 * t)


def bump(t, c, w):
    x = (t - c) / w
    if abs(x) >= 1.0:
        return 0.0
    return 0.5 * (1.0 + math.cos(PI * x))


def apply_all(objs, M):
    for ob in objs:
        ob.matrix_world = M @ ob.matrix_world


def at(az, r, z, y=0.0):
    """World point at azimuth `az` (0 = +X, 90 = back +Y), radius r, height z."""
    a = rad(az)
    return Vector((r * math.cos(a), r * math.sin(a), z))


class Track:
    def __enter__(self):
        self.before = set(bpy.data.objects)
        return self

    def __getattr__(self, name):
        if name == 'objs':
            return [ob for ob in bpy.data.objects if ob not in self.before]
        raise AttributeError(name)

    def __exit__(self, *a):
        self.objs = [ob for ob in bpy.data.objects if ob not in self.before]
        return False


# ------------------------------------------------------------------ geometry
def rev(loop, name, mat, center=(0, 0, 0), axis='Z', seg=128, knurl=None,
        sharp=34.0, uv=None):
    """Revolve a cross-section given in MILLIMETRES around an axis in metres.

    `knurl` is (ridges, amplitude_mm, pitch_mm_or_None).
    """
    if knurl:
        n, amp, pitch = knurl
        knurl = (n, amp * MM, pitch * MM if pitch else None)
    loop = [(r * MM, t * MM) for (r, t) in loop]
    return C.revolve(loop, seg, name, mat, center=center, axis=axis,
                     knurl=knurl, sharp_angle=sharp, uv_tile=uv)


def box(size, name, mat, bevel=1.0, seg=3, loc=(0, 0, 0), rot=(0, 0, 0),
        sharp=34.0, uv=None):
    """Beveled block; size in millimetres, location in metres."""
    sx, sy, sz = (v * MM for v in size)
    ob = C.box_beveled((sx, sy, sz), name, mat, bevel=bevel * MM, seg=seg,
                       loc=loc, sharp_angle=sharp, uv_tile=uv)
    if any(rot):
        ob.rotation_euler = rot
    return ob


def plate(pts_mm, z0, z1, name, mat, sharp=34.0, uv=None, bevel=0.0):
    """Extrude a polygon (mm, XY) from z0 to z1 (mm)."""
    ob = C.prism([(x * MM, y * MM) for (x, y) in pts_mm], z0 * MM, z1 * MM,
                 name, mat, bevel=bevel * MM, sharp_angle=sharp,
                 uv_tile=uv)
    return ob


def hex_out(r, rot=0.0, n=6):
    return [(r * math.cos(rot + TAU * k / n), r * math.sin(rot + TAU * k / n))
            for k in range(n)]


def hexbolt(name, mat, center, r=4.0, h=2.2, axis='Z', rot=0.0, washer=None):
    """Hex-head bolt: shank washer + hex head with a chamfered crown."""
    loop = [(0.0, -0.6), (r * 1.55, -0.6), (r * 1.55, 0.0),
            (r * 1.48, 0.18), (r * 1.48, 0.32), (r * 1.35, 0.55),
            (r * 0.95, 0.75), (0.0, 0.80)]
    rev(loop, name + "_washer", mat, center=center, axis=axis, seg=24,
        sharp=44.0)
    # hex head as a prism oriented to the axis
    pts = [(x * MM, y * MM) for (x, y) in hex_out(r)]
    bm = bmesh.new()
    lo = [bm.verts.new((x, y, 0.0)) for x, y in pts]
    hi = [bm.verts.new((x * 0.92, y * 0.92, h * 0.80 * MM)) for x, y in pts]
    cr = [bm.verts.new((x * 0.78, y * 0.78, h * MM))
          for (x, y) in pts]
    n = len(pts)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((lo[i], lo[j], hi[j], hi[i]))
        bm.faces.new((hi[i], hi[j], cr[j], cr[i]))
    bm.faces.new(list(reversed(lo)))
    bm.faces.new(cr)
    ob = C._finish(bm, name, mat, 40.0, ("box", 0.004))
    rot_m = Matrix.Rotation(rad(rot), 4, 'Z')
    if axis == 'Z':
        M = Matrix.Translation(Vector(center)) @ rot_m
    elif axis == 'X':
        M = (Matrix.Translation(Vector(center))
             @ Matrix.Rotation(rad(90), 4, 'Y') @ rot_m)
    else:  # 'Y'
        M = (Matrix.Translation(Vector(center))
             @ Matrix.Rotation(rad(-90), 4, 'X') @ rot_m)
    ob.matrix_world = M
    return ob


def catmull(pts, per=14):
    P = [Vector(p) for p in pts]
    P = [P[0] + (P[0] - P[1])] + P + [P[-1] + (P[-1] - P[-2])]
    out = []
    for i in range(1, len(P) - 2):
        p0, p1, p2, p3 = P[i - 1], P[i], P[i + 1], P[i + 2]
        for k in range(per):
            t = k / per
            t2, t3 = t * t, t * t * t
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * t
                              + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2
                              + (-p0 + 3 * p1 - 3 * p2 + p3) * t3))
    out.append(Vector(pts[-1]))
    return out


def bezier(p0, p1, p2, p3, n=64):
    P = [Vector(p0), Vector(p1), Vector(p2), Vector(p3)]
    out = []
    for i in range(n + 1):
        t = i / n
        u = 1 - t
        out.append(P[0] * (u ** 3) + P[1] * (3 * u * u * t)
                   + P[2] * (3 * u * t * t) + P[3] * (t ** 3))
    return out


def tangents(pts):
    n = len(pts)
    out = []
    for i in range(n):
        if i == 0:
            t = pts[1] - pts[0]
        elif i == n - 1:
            t = pts[-1] - pts[-2]
        else:
            t = pts[i + 1] - pts[i - 1]
        if t.length < 1e-9:
            t = Vector((0, 0, 1))
        out.append(t.normalized())
    return out


def tube(pts, rads, name, mat, sides=14, sharp=60.0, cap=True, uv=None):
    """Sweep a circle of varying radius along a polyline (parallel transport)."""
    pts = [Vector(p) for p in pts]
    tg = tangents(pts)
    if not isinstance(rads, (list, tuple)):
        rads = [rads] * len(pts)
    elif len(rads) == 1:
        rads = [rads[0]] * len(pts)
    rings = []
    prev = None
    for i, p in enumerate(pts):
        t = tg[i]
        if prev is None:
            ref = Vector((0, 0, 1)) if abs(t.z) < 0.9 else Vector((1, 0, 0))
            n1 = (ref - t * ref.dot(t)).normalized()
        else:
            n1 = prev - t * prev.dot(t)
            n1 = n1.normalized() if n1.length > 1e-7 else Vector((1, 0, 0))
        n2 = t.cross(n1)
        prev = n1
        r = rads[i]
        rings.append([p + n1 * (r * math.cos(TAU * k / sides))
                      + n2 * (r * math.sin(TAU * k / sides))
                      for k in range(sides)])
    return C.loft(rings, name, mat, closed_ends=cap, sharp_angle=sharp,
                  uv_tile=uv)


def helix(name, mat, center, radius, z0, z1, turns, wire, pts_per=24,
          sides=8):
    """Coil spring: a tube following a helix (all in millimetres)."""
    P = []
    n = int(turns * pts_per)
    for i in range(n + 1):
        t = i / n
        a = TAU * turns * t
        P.append(Vector((center[0] + radius * math.cos(a) * MM,
                         center[1] + radius * math.sin(a) * MM,
                         (z0 + (z1 - z0) * t) * MM)))
    return tube(P, wire * MM, name, mat, sides=sides, sharp=60.0)


# ------------------------------------------------------------------ material tweaks
def tune(m, spec=0.5, sheen=0.0, aniso=0.0, rgh_mult=1.0, col_mult=None,
         coat=0.0, nrm_linear=True, nrm_strength=None, emit_col=None,
         emit_strength=None):
    b = m.node_tree.nodes.get("Principled BSDF")
    for key, val in (("Specular IOR Level", spec), ("Sheen Weight", sheen),
                     ("Anisotropic", aniso), ("Coat Weight", coat)):
        try:
            b.inputs[key].default_value = val
        except Exception:
            pass
    if nrm_strength is not None:
        for nd in m.node_tree.nodes:
            if nd.type == 'NORMAL_MAP':
                nd.inputs['Strength'].default_value = nrm_strength
    if nrm_linear:
        for nd in m.node_tree.nodes:
            if nd.type == 'TEX_IMAGE' and nd.image and "nrm" in nd.image.name:
                nd.interpolation = 'Linear'
    if emit_col is not None:
        er, eg, eb = C.hex_rgb(emit_col)
        b.inputs["Emission Color"].default_value = (er, eg, eb, 1.0)
        if emit_strength is not None:
            b.inputs["Emission Strength"].default_value = emit_strength
    if col_mult:
        nt = m.node_tree
        if b.inputs["Base Color"].is_linked:
            src = b.inputs["Base Color"].links[0].from_socket
            mix = nt.nodes.new("ShaderNodeMix")
            mix.data_type = 'RGBA'
            mix.blend_type = 'MULTIPLY'
            mix.inputs["Factor"].default_value = 1.0
            nt.links.new(src, mix.inputs[6])
            mix.inputs[7].default_value = (col_mult[0], col_mult[1],
                                           col_mult[2], 1.0)
            nt.links.new(mix.outputs[2], b.inputs["Base Color"])
        else:
            c = b.inputs["Base Color"].default_value
            b.inputs["Base Color"].default_value = (c[0] * col_mult[0],
                                                    c[1] * col_mult[1],
                                                    c[2] * col_mult[2], 1.0)
    if rgh_mult != 1.0:
        nt = m.node_tree
        if b.inputs["Roughness"].is_linked:
            src = b.inputs["Roughness"].links[0].from_socket
            mul = nt.nodes.new("ShaderNodeMath")
            mul.operation = 'MULTIPLY'
            mul.inputs[1].default_value = rgh_mult
            nt.links.new(src, mul.inputs[0])
            nt.links.new(mul.outputs[0], b.inputs["Roughness"])
        else:
            b.inputs["Roughness"].default_value *= rgh_mult
    return m


def emissive(name, color, strength=2.5, rough=0.35, base=None):
    m = C.mat(name, base if base is not None else color, rough=rough,
              emit=1.0)
    b = m.node_tree.nodes.get("Principled BSDF")
    r, g, bl = C.hex_rgb(color)
    b.inputs["Emission Color"].default_value = (r, g, bl, 1.0)
    b.inputs["Emission Strength"].default_value = strength
    if base is None:
        b.inputs["Base Color"].default_value = (r * 0.2, g * 0.2, bl * 0.2, 1)
    return m


def glass(name, color=0xCFE9F2, alpha=0.10, rough=0.02, coat=0.30):
    return C.mat(name, color, rough=rough, alpha=alpha, coat=coat,
                 coat_rough=0.02, ior=1.47)


def clear_uv_name(ob):
    return ob


# ------------------------------------------------------------------ text
def engrave(name, mat, pieces, depth=0.06, sharp=62.0):
    tg = C.TextGroup(name, mat)
    for (body, loc, n, up, size, font) in pieces:
        tg.add(body, Vector(loc) * MM, n, up, size * MM, font=font,
               depth=depth * MM)
    return tg.build(sharp_angle=sharp)


# ------------------------------------------------------------------ studio
def _area(sc, loc, look, energy, sx, sy, color, name):
    ld = bpy.data.lights.new(name, 'AREA')
    ld.energy = energy
    ld.shape = 'RECTANGLE'
    ld.size = sx
    ld.size_y = sy
    ld.color = color
    ob = bpy.data.objects.new(name, ld)
    sc.collection.objects.link(ob)
    ob.location = Vector(loc)
    dv = Vector(look) - Vector(loc)
    ob.rotation_euler = dv.to_track_quat('-Z', 'Y').to_euler()
    return ob


def studio(sc, quick=False, S=0.12, cz=0.05, exposure=-0.30, samples=48,
           res=(1100, 770), floor_col=0x14161A, wall_h=3.2, back_y=2.4,
           key_boost=1.0, cool=False):
    """Dark studio scaled to the subject: S = subject size in metres."""
    sc.render.engine = 'CYCLES'
    sc.cycles.device = 'CPU'
    sc.cycles.samples = 16 if quick else samples
    sc.cycles.use_denoising = True
    sc.cycles.max_bounces = 12
    sc.cycles.transmission_bounces = 14
    sc.cycles.transparent_max_bounces = 16
    sc.cycles.caustics_reflective = False
    sc.cycles.caustics_refractive = False
    sc.render.resolution_x = res[0] if not quick else res[0] // 2
    sc.render.resolution_y = res[1] if not quick else res[1] // 2
    sc.render.resolution_percentage = 100
    sc.render.film_transparent = False
    sc.view_settings.view_transform = 'AgX'
    sc.view_settings.look = 'AgX - Medium High Contrast'
    sc.view_settings.exposure = exposure
    sc.render.image_settings.file_format = 'PNG'
    sc.render.image_settings.color_mode = 'RGB'
    sc.render.threads_mode = 'FIXED'
    sc.render.threads = 3

    k = S / 0.12
    w = bpy.data.worlds.new("World")
    sc.world = w
    w.use_nodes = True
    nt = w.node_tree
    bg = nt.nodes["Background"]
    bg.inputs[1].default_value = 1.0
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    nt.links.new(tc.outputs["Generated"], sep.inputs["Vector"])
    nt.links.new(sep.outputs["Z"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bg.inputs["Color"])
    cr = ramp.color_ramp
    cr.elements[0].position = 0.02
    cr.elements[0].color = (0.014, 0.016, 0.020, 1.0)
    cr.elements[1].position = 0.45
    if cool:
        cr.elements[1].color = (0.038, 0.044, 0.056, 1.0)
    else:
        cr.elements[1].color = (0.042, 0.045, 0.052, 1.0)
    e = cr.elements.new(0.72)
    e.color = (0.150, 0.158, 0.175, 1.0) if not cool else (0.125, 0.140, 0.165, 1.0)
    e = cr.elements.new(0.92)
    e.color = (0.620, 0.630, 0.660, 1.0)

    m_floor = C.mat("스튜디오_바닥", floor_col, rough=0.42)

    # cyclorama: floor + quarter-round cove + back wall, one sheet
    prof = [(-4.6 * S, -0.004 * S)]
    for i in range(7):
        prof.append((-3.4 * S + 2.9 * S * i / 6.0, 0.0))
    R = 0.95 * S
    for i in range(9):
        a = -PI / 2 + (PI / 2) * (i / 8.0)
        cy = (back_y - R) * S
        prof.append((cy + R * math.cos(a), R + R * math.sin(a)))
    prof.append((back_y * S, wall_h * S))
    hw = 5.0 * S
    bm = bmesh.new()
    left = [bm.verts.new((-hw, y, z)) for (y, z) in prof]
    right = [bm.verts.new((hw, y, z)) for (y, z) in prof]
    for i in range(len(prof) - 1):
        bm.faces.new((left[i], left[i + 1], right[i + 1], right[i]))
    C._finish(bm, "스튜디오_바닥", m_floor, 80.0, None)

    def rel(p):
        return (p[0] * S, p[1] * S, cz + p[2] * S)

    tgt = (0.0, 0.0, cz)
    E = (S / 0.12) ** 2
    _area(sc, rel((-2.10, -2.60, 1.85)), tgt, 5.2 * E * key_boost,
          3.6 * S, 3.0 * S, (1.0, 0.972, 0.938), "Key")
    _area(sc, rel((2.70, -2.30, 0.55)), tgt, 2.30 * E,
          5.6 * S, 4.2 * S, (0.88, 0.94, 1.0), "Fill")
    _area(sc, rel((-1.90, -0.60, 1.30)), tgt, 2.10 * E,
          0.55 * S, 3.8 * S, (1.0, 0.99, 0.97), "StripL")
    _area(sc, rel((1.90, 0.60, 1.10)), tgt, 1.90 * E,
          0.55 * S, 3.4 * S, (0.92, 0.96, 1.0), "StripR")
    _area(sc, rel((0.55, 1.75, 1.45)), tgt, 4.2 * E,
          2.8 * S, 1.5 * S, (1.0, 0.952, 0.885), "Rim")
    _area(sc, rel((0.0, -1.70, -0.28)), (0.0, -0.25 * S, cz - 0.05 * S),
          0.75 * E, 2.4 * S, 1.1 * S, (1.0, 0.96, 0.90), "Bounce")
    _area(sc, rel((-0.9, -1.2, -0.45)), (0.0, 0.0, cz - 0.10 * S),
          0.45 * E, 1.6 * S, 0.8 * S, (0.86, 0.93, 1.0), "Under")
    _area(sc, rel((0.0, 0.0, 2.35)), tgt, 1.60 * E,
          1.8 * S, 1.8 * S, (1.0, 0.98, 0.95), "Top")
    if cool:
        _area(sc, rel((-1.6, -1.9, -0.35)), (0.0, 0.0, cz - 0.25 * S),
              1.8 * E, 1.4 * S, 0.6 * S, (0.62, 0.86, 1.0), "CoolLow")
    return sc


def orbit(az_deg, el_deg, dist, look):
    a, e = rad(az_deg), rad(el_deg)
    dv = Vector((math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e),
                 math.sin(e)))
    return Vector(look) + dv * dist


def cam(sc, name, az, el, dist, look, lens=62.0, fstop=20.0, focus=None,
        shift_y=0.0):
    cd = bpy.data.cameras.new(name)
    cd.lens = lens
    cd.sensor_width = 36.0
    cd.dof.use_dof = True
    cd.dof.aperture_fstop = fstop
    cd.shift_y = shift_y
    co = bpy.data.objects.new(name, cd)
    sc.collection.objects.link(co)
    co.location = orbit(az, el, dist, look)
    dv = Vector(look) - co.location
    co.rotation_euler = dv.to_track_quat('-Z', 'Y').to_euler()
    cd.dof.focus_distance = focus if focus else dv.length
    return co


def four_cams(sc, cams):
    """cams: list of (name, az, el, dist, look, lens, fstop)."""
    for i, (nm, az, el, dist, look, lens, fstop) in enumerate(cams):
        cam(sc, nm, az, el, dist, look, lens, fstop,
            focus=dist if i == 0 else None)
    sc.camera = bpy.data.objects[cams[0][0]]


# ------------------------------------------------------------------ output
def stats():
    return C.stats()


def export(path_glb, path_blend, skip=("스튜디오",)):
    # never ship KHR_materials_sheen: zero every material's Sheen Weight
    for m in bpy.data.materials:
        if m.node_tree:
            b = m.node_tree.nodes.get("Principled BSDF")
            if b is not None:
                for key in ("Sheen Weight",):
                    try:
                        b.inputs[key].default_value = 0.0
                    except Exception:
                        pass
    bpy.ops.object.select_all(action='DESELECT')
    n = 0
    for ob in bpy.context.scene.objects:
        if ob.type == 'MESH' and not ob.name.startswith(skip):
            ob.select_set(True)
            n += 1
    bpy.ops.export_scene.gltf(
        filepath=path_glb, export_format='GLB', use_selection=True,
        export_apply=True, export_yup=True, export_materials='EXPORT',
        export_image_format='JPEG', export_jpeg_quality=86,
        export_cameras=False, export_lights=False,
        export_extras=False)
    print("  glb ->", path_glb, os.path.getsize(path_glb) // 1024, "KB",
          "objects", n)
    try:
        bpy.ops.file.pack_all()
    except Exception as e:
        print("  pack warning:", e)
    bpy.ops.wm.save_as_mainfile(filepath=path_blend)
    print("  blend ->", path_blend, os.path.getsize(path_blend) // 1024, "KB")
