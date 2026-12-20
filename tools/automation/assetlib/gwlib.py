"""gwlib.py — fantasy-prop geometry helpers on top of camlib / sfcommon.

Everything takes MILLIMETRES for dimensions and METRES for placements, like
sfcommon.  Added here: faceted gems, rune strokes, spur gears, strap sweeps,
arch paths, rivets, chains and wing/feather plates.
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
import sfcommon as F  # noqa: E402

TAU, PI, MM = F.TAU, F.PI, F.MM
rad = F.rad


# ------------------------------------------------------------------ gems
def gem(name, mat, center, r, axis='Z', sides=10, crown=0.20, pavilion=0.62,
        table=0.55, sharp=6.0):
    """Faceted cut gem: table + crown facets + girdle + pavilion to a culet."""
    bm = bmesh.new()
    girdle, tr, tab = [], [], []
    for i in range(sides):
        a = TAU * i / sides
        girdle.append(bm.verts.new((r * math.cos(a) * MM,
                                    r * math.sin(a) * MM, 0.0)))
        tr.append(bm.verts.new((r * table * math.cos(a) * MM,
                                r * table * math.sin(a) * MM,
                                r * crown * MM)))
    culet = bm.verts.new((0.0, 0.0, -r * pavilion * MM))
    for i in range(sides):
        j = (i + 1) % sides
        bm.faces.new((girdle[i], girdle[j], tr[j]))
        bm.faces.new((girdle[j], girdle[i], culet))
    bm.faces.new(tr)
    # girdle band (thin ring) so the outline is not razor thin
    ob = C._finish(bm, name, mat, sharp, None)
    rot = Matrix.Identity(4)
    if axis == 'X':
        rot = Matrix.Rotation(rad(90), 4, 'Y')
    elif axis == 'Y':
        rot = Matrix.Rotation(rad(-90), 4, 'X')
    ob.matrix_world = Matrix.Translation(Vector(center)) @ rot
    return ob


def cabochon(name, mat, center, r, h, axis='Z', seg=48):
    """Smooth domed stone (cabochon) for smaller jewels."""
    loop = [(0.0, h), (r * 0.55, h * 0.90), (r * 0.86, h * 0.62),
            (r, h * 0.22), (r, -0.6), (r * 0.6, -1.0), (0.0, -1.0)]
    return F.rev(loop, name, mat, center=center, axis=axis, seg=seg,
                 sharp=44.0)


# ------------------------------------------------------------------ runes
# segment lists in a 0..1 box (u across, v along); v=0 bottom
RUNES = {
    'a': [[(0.10, 0.00), (0.10, 1.00)], [(0.10, 0.55), (0.75, 0.85)],
          [(0.10, 0.55), (0.75, 0.25)]],
    'b': [[(0.06, 1.00), (0.50, 0.72), (0.50, 0.00)],
          [(0.50, 0.72), (0.94, 1.00)], [(0.50, 0.42), (0.90, 0.20)]],
    'c': [[(0.90, 0.00), (0.10, 0.00), (0.10, 0.55), (0.62, 0.55)],
          [(0.10, 0.55), (0.10, 1.00), (0.72, 1.00)]],
    'd': [[(0.12, 0.00), (0.12, 1.00)], [(0.12, 1.00), (0.88, 0.62)],
          [(0.12, 0.30), (0.88, 0.62)], [(0.88, 0.62), (0.88, 0.10)]],
}


def rune_strokes(bm, segs, origin, udir, vdir, ndir, su, sv, w, h):
    """Append one rune's strokes as thin prisms onto `bm` (all in metres)."""
    O = Vector(origin)
    U = Vector(udir).normalized() * MM
    V = Vector(vdir).normalized() * MM
    N = Vector(ndir).normalized() * MM
    pairs = []
    for seg in segs:
        for k in range(len(seg) - 1):
            pairs.append((seg[k], seg[k + 1]))
    for (p0, p1) in pairs:
        a = O + U * ((p0[0] - 0.5) * su) + V * (p0[1] * sv)
        b = O + U * ((p1[0] - 0.5) * su) + V * (p1[1] * sv)
        d = b - a
        if d.length < 1e-9:
            continue
        t = d.normalized()
        side = N.cross(t).normalized()
        if side.length < 1e-6:
            side = U
        corners = []
        for sgn in (-1, 1):
            p = a if sgn < 0 else b
            corners.append((p + side * (w * 0.5 * MM)
                            + t * (sgn * w * 0.5 * MM),
                            p - side * (w * 0.5 * MM)
                            + t * (sgn * w * 0.5 * MM)))
        (a1, a2), (b1, b2) = corners
        lo = [bm.verts.new(p) for p in (a1, a2, b2, b1)]
        hi = [bm.verts.new(p + N * h) for p in (a1, a2, b2, b1)]
        for k in range(4):
            j = (k + 1) % 4
            try:
                bm.faces.new((lo[k], lo[j], hi[j], hi[k]))
            except ValueError:
                pass
        try:
            bm.faces.new(list(reversed(lo)))
            bm.faces.new(hi)
        except ValueError:
            pass


def rune_row(name, mat, text, origin, udir, vdir, ndir, su, sv, w=1.15,
             h=0.30, gap=0.55, sharp=50.0):
    """A row of rune glyphs along `udir`; one mesh."""
    bm = bmesh.new()
    U = Vector(udir).normalized()
    step = su * (1.0 + gap)
    n = len(text)
    for i, ch in enumerate(text):
        segs = RUNES.get(ch)
        if not segs:
            continue
        o = (Vector(origin) * MM
             + U * ((i - (n - 1) / 2.0) * step * MM))
        rune_strokes(bm, segs, o, udir, vdir, ndir, su, sv, w, h * MM)
    return C._finish(bm, name, mat, sharp, None)


# ------------------------------------------------------------------ gears
def gear(name, mat, center, r_out, teeth, thick, axis='Z', hub=0.30,
         spokes=5, tooth_h=0.14, sharp=30.0):
    """Spoked spur gear: toothed rim disc + hub boss + raised spokes."""
    bm = bmesh.new()
    ro = r_out
    rr = r_out * (1.0 - tooth_h)
    pts = []
    for i in range(teeth):
        a0 = TAU * i / teeth
        w = TAU / teeth
        for (fr, fa) in ((0.5, 0.0), (0.30, 0.22), (0.30, 0.60), (0.5, 0.78)):
            a = a0 + w * fa
            r = ro if fa in (0.22, 0.60) else rr
            pts.append((r * math.cos(a), r * math.sin(a)))
    n = len(pts)
    lo = [bm.verts.new((x * MM, y * MM, -thick * 0.5 * MM)) for x, y in pts]
    hi = [bm.verts.new((x * MM, y * MM, thick * 0.5 * MM)) for x, y in pts]
    for i in range(n):
        j = (i + 1) % n
        try:
            bm.faces.new((lo[i], lo[j], hi[j], hi[i]))
        except ValueError:
            pass
    bm.faces.new(list(reversed(lo)))
    bm.faces.new(hi)
    disc = C._finish(bm, name, mat, sharp, None)
    # hub + spokes sit on top of the disc
    hobjs = []
    hobjs.append(F.rev([(0.0, -thick * 0.5), (r_out * hub, -thick * 0.5),
                        (r_out * hub, thick * 0.62), (r_out * hub * 0.82,
                                                      thick * 0.80),
                        (0.0, thick * 0.80)],
                       name + "_hub", mat, center=(0, 0, 0), axis='Z', seg=32,
                       sharp=40.0))
    for k in range(spokes):
        a = TAU * k / spokes
        L = r_out * (1.0 - hub - 0.06)
        ob = F.box((L, r_out * 0.15, thick * 0.55), name + "_spoke%d" % k, mat,
                   bevel=0.4, seg=2)
        ob.location = ((r_out * (hub + 0.02) + L * 0.5) * MM * math.cos(a),
                       (r_out * (hub + 0.02) + L * 0.5) * MM * math.sin(a),
                       (thick * 0.30) * MM)
        ob.rotation_euler = (0, 0, a)
        hobjs.append(ob)
    M = Matrix.Translation(Vector(center) * MM)
    if axis == 'X':
        M = M @ Matrix.Rotation(rad(90), 4, 'Y')
    elif axis == 'Y':
        M = M @ Matrix.Rotation(rad(-90), 4, 'X')
    bpy.context.view_layer.update()
    objs = [disc] + hobjs
    for ob in objs:
        ob.matrix_world = M @ ob.matrix_world
    return objs


# ------------------------------------------------------------------ sweeps
def sweep_rect(path_pts, widths, thicks, name, mat, up=(0, 0, 1),
               sharp=36.0, uv=None, taper_ends=True):
    """Sweep a rectangular section along a path (straps, banding, rails).

    path_pts in metres; widths/thicks in metres (scalar or per-point).
    """
    P = [Vector(p) for p in path_pts]
    tg = F.tangents(P)
    if not isinstance(widths, (list, tuple)):
        widths = [widths] * len(P)
    if not isinstance(thicks, (list, tuple)):
        thicks = [thicks] * len(P)
    upv = Vector(up).normalized()
    rings = []
    for i, p in enumerate(P):
        t = tg[i]
        n1 = upv - t * upv.dot(t)
        if n1.length < 1e-6:
            n1 = Vector((1, 0, 0)) - t * t.x
        n1.normalize()
        n2 = t.cross(n1).normalized()
        w = widths[i] * 0.5
        h = thicks[i] * 0.5
        rings.append([p + n2 * w + n1 * h, p - n2 * w + n1 * h,
                      p - n2 * w - n1 * h, p + n2 * w - n1 * h])
    return C.loft(rings, name, mat, closed_ends=True, sharp_angle=sharp,
                  uv_tile=uv)


def arch_path(y0, y1, z0, z1, n=22, rise=None):
    """Half-ellipse arch from (x=0,y0,z1) over the top to (0,y1,z0) (mm)."""
    out = []
    cy = (y0 + y1) * 0.5
    ry = (y1 - y0) * 0.5
    rz = (z1 - z0) if rise is None else rise
    for i in range(n + 1):
        a = PI * i / n
        out.append(Vector((0.0, (cy + ry * math.cos(a)) * MM,
                           (z0 + rz * math.sin(a)) * MM)))
    return out


def gothic_arch(y, z_spring, height, width, n=18):
    """Two-centred gothic arch outline points in the YZ plane (mm)."""
    pts = []
    hw = width * 0.5
    for i in range(n + 1):
        a = PI * 0.5 * i / n
        pts.append(Vector((0.0, (-hw + hw * (1 - math.cos(a))) * MM,
                           (z_spring + height * math.sin(a)) * MM)))
    for i in range(n + 1):
        a = PI * 0.5 * (1 - i / n)
        pts.append(Vector((0.0, (hw - hw * (1 - math.cos(a))) * MM,
                           (z_spring + height * math.sin(a)) * MM)))
    del y
    return pts


def rivet(name, mat, center, r=3.0, h=1.6, axis='Z'):
    loop = [(0.0, -0.6), (r * 1.05, -0.6), (r * 1.05, 0.0), (r, h * 0.45),
            (r * 0.72, h * 0.85), (r * 0.34, h), (0.0, h * 1.02)]
    return F.rev(loop, name, mat, center=center, axis=axis, seg=18, sharp=46.0)


def rivet_row(name, mat, p0, p1, n, r=3.0, h=1.6, axis='Z', offsets=None):
    """A row of rivets from p0 to p1 (mm list). Returns list of objects."""
    out = []
    for i in range(n):
        t = 0.0 if n == 1 else i / (n - 1.0)
        c = Vector(p0) + (Vector(p1) - Vector(p0)) * t
        if offsets:
            c = c + Vector(offsets[i % len(offsets)])
        out.append(rivet(name + "_%d" % i, mat, (c.x * MM, c.y * MM, c.z * MM),
                         r=r, h=h, axis=axis))
    return out


def chain(name, mat, path_pts, link_r=2.4, wire=0.75, step=0.55, side=10,
          sharp=52.0):
    """Alternating torus links along a path (metres in, one mesh)."""
    P = [Vector(p) for p in path_pts]
    tg = F.tangents(P)
    objs = []
    acc = 0.0
    sign = 1
    prev = P[0]
    idx = 0
    for i in range(1, len(P)):
        seg = (P[i] - P[i - 1]).length
        acc += seg
        while acc >= step:
            acc -= step
            p = P[i - 1] + (P[i] - P[i - 1]) * (1.0 - acc / seg)
            t = tg[i]
            ref = Vector((0, 0, 1)) if abs(t.z) < 0.85 else Vector((0, 1, 0))
            n1 = (ref - t * ref.dot(t)).normalized()
            n2 = t.cross(n1)
            M = Matrix.Translation(p) @ Matrix.Rotation(
                sign * rad(90) * 0.5, 4, n2.normalized())
            with F.Track() as tr:
                C.torus(link_r * MM, wire * MM, name + "_l%d" % idx, mat,
                        seg_major=side, seg_minor=6)
            ob = tr.objs[0]
            ob.matrix_world = M @ Matrix.Rotation(rad(90), 4, 'X') \
                @ ob.matrix_world
            objs.append(ob)
            sign *= -1
            idx += 1
            del prev
    del objs
    # merge into one object by joining
    meshes = [ob for ob in bpy.data.objects
              if ob.name.startswith(name + "_l")]
    if not meshes:
        return None
    bpy.ops.object.select_all(action='DESELECT')
    for ob in meshes:
        ob.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    bpy.ops.object.join()
    out = bpy.context.view_layer.objects.active
    out.name = name
    return out


def feather(name, mat, length, root_w, tip_ratio=0.06, thick=6.0, curve=0.15,
            bevel=0.5):
    """A tapered pointed plate in local XY (x = length), extruded in Z."""
    bm = bmesh.new()
    pts = []
    n = 14
    for i in range(n + 1):
        t = i / n
        w = root_w * 0.5 * (1 - (1 - tip_ratio) * t ** 1.35) \
            * (0.55 + 0.45 * (1 - t) ** 0.3 + 0.55 * (1 - t) ** 3)
        z = curve * length * math.sin(PI * t) * 0.10
        pts.append((t * length, w, z))
    lo = [(p[0] * MM, p[1] * MM, p[2] * MM) for p in pts]
    hi = [(p[0] * MM, -p[1] * MM, p[2] * MM) for p in reversed(pts)]
    outline = lo + hi
    ob = C.prism(outline, -thick * 0.5 * MM, thick * 0.5 * MM, name, mat,
                 bevel=bevel * MM, bevel_seg=2, sharp_angle=34.0)
    return ob


def plate_prism(name, mat, pts2d, z0, z1, bevel=0.8, sharp=34.0):
    """Polygon (mm, XY) extruded between z0..z1 mm with a bevelled rim."""
    return F.plate(pts2d, z0, z1, name, mat, sharp=sharp, bevel=bevel)


def spiral(name, mat, center, radius, t0, t1, turns, wire, axis='Z', sides=8):
    """Helical tube (grip wrap) in mm around `axis`."""
    P = []
    n = max(8, int(turns * 26))
    for i in range(n + 1):
        f = i / n
        a = TAU * turns * f
        t = t0 + (t1 - t0) * f
        r = radius if not isinstance(radius, (list, tuple)) else \
            radius[0] + (radius[1] - radius[0]) * f
        if axis == 'Z':
            P.append(Vector((center[0] + r * math.cos(a) * MM,
                             center[1] + r * math.sin(a) * MM, t * MM)))
        else:
            P.append(Vector((t * MM, center[0] + r * math.cos(a) * MM,
                             center[1] + r * math.sin(a) * MM)))
    return F.tube(P, wire * MM, name, mat, sides=sides, sharp=58.0)


def claw(name, mat, p0, p1, bulge=(0, 0, 0), r0=3.0, r1=1.2, sides=10):
    """Curved tapering claw/setting prong between two points (mm)."""
    Pm = [Vector(p0) * MM, (Vector(p0) + Vector(bulge)) * MM,
          (Vector(p1) + Vector(bulge) * 0.4) * MM, Vector(p1) * MM]
    path = F.catmull(Pm, per=8)
    n = len(path)
    rads = [((r0 + (r1 - r0) * (i / (n - 1.0)))) * MM for i in range(n)]
    return F.tube(path, rads, name, mat, sides=sides, sharp=56.0)


def strap_arch(name, mat, x, y0, y1, z0, z1, width, thick, n=22, rise=None):
    """A strap band running over an arch at a fixed x (all mm)."""
    path = arch_path(y0, y1, z0, z1, n=n, rise=rise)
    path = [Vector((x * MM, p.y, p.z)) for p in path]
    return sweep_rect(path, width * MM, thick * MM, name, mat,
                      up=(1, 0, 0), sharp=40.0)
