"""nordlib.py — extra geometry helpers for the Nordic furniture batch.

Millimetres for dimensions, metres for placements (same as sfcommon).

  path2d       smooth a list of (y, z) control points (mm) into a polyline
  ribbon_x     sweep a rounded section along a YZ path, width along X
               (bent-lamination side frames, arm rails)
  laminate     the same sweep split into N plies with glue lines
  bezel        thin rounded band / strap following a YZ path
  dome_panel   gently dished panel of constant thickness (seat decks, backs)
  zip_teeth    a run of small moulded zipper teeth along a line
  marquise     rounded strap of library leather (pulls, ties)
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
import flib as Q  # noqa: E402

TAU, PI, MM = F.TAU, F.PI, F.MM
rad = F.rad


# ------------------------------------------------------------------ paths
def path2d(ctrl, per=10):
    """Smooth (y, z) control points into a dense (y, z) polyline (mm)."""
    pts = [Vector((p[0], p[1], 0.0)) for p in ctrl]
    sm = F.catmull(pts, per)
    return [(v.x, v.y) for v in sm]


def _frames2d(path):
    P = [Vector((0.0, y, z)) for (y, z) in path]
    T = F.tangents(P)
    A1 = Vector((1.0, 0.0, 0.0))
    A2 = []
    for t in T:
        a = t.cross(A1)
        if a.length < 1e-9:
            a = Vector((0.0, 1.0, 0.0))
        A2.append(a.normalized())
    return P, A2


def ribbon_x(name, mat, path, w, t, x=0.0, v_off=0.0, nsec=20, p=3.4,
             sharp=44.0, uv_tile=0.30, taper=1.0, uv_rot=None):
    """Sweep a rounded rectangular section along a YZ path.

    w  : width in X (mm)      t : thickness in the path plane (mm)
    x  : side offset (mm)     v_off : shift across the thickness (mm)
    """
    P, A2 = _frames2d(path)
    n = len(P)
    # the section's second axis must follow A2, not world X/Y
    rings2 = []
    for i, pt in enumerate(P):
        k = 1.0 if taper == 1.0 else \
            (1.0 - (1.0 - taper) * abs(i / (n - 1.0) * 2 - 1))
        sec = Q.se_ring(w * 0.5 * k, t * 0.5 * k, p, nsec)
        off = pt + A2[i] * (v_off * MM)
        rings2.append([Vector((x * MM + u * MM,
                               off.y * MM + A2[i].y * v * MM,
                               off.z * MM + A2[i].z * v * MM))
                       for (u, v) in sec])
    return C.loft(rings2, name, mat, closed_ends=True, sharp_angle=sharp,
                  uv_tile=uv_tile)


def laminate(name, mat_face, mat_edge, path, w, t_total, plies=3, gap=0.5,
             x=0.0, nsec=18, p=3.4, sharp=46.0, uv_tile=0.30,
             mat_glue=None):
    """Bent lamination: `plies` boards of equal thickness with glue lines.

    The gaps between plies are filled with a narrow glue ribbon so no open
    groove shows: the joint reads as a fine dark line, the way a real pressed
    lamination does.
    """
    t = (t_total - gap * (plies - 1)) / float(plies)
    for k in range(plies):
        v = (k - (plies - 1) * 0.5) * (t + gap)
        # each ply is a hair narrower than the one outside it, so the side
        # faces step by a fraction of a millimetre: a lamination line without
        # an open groove that would render as a black crack
        wk = w - 0.55 * abs(k - (plies - 1) * 0.5) * 2.0
        ribbon_x("%s_적층%d" % (name, k), mat_face if k % 2 == 0 else mat_edge,
                 path, wk, t, x=x, v_off=v, nsec=nsec, p=p, sharp=sharp,
                 uv_tile=uv_tile)
        if mat_glue is not None and k < plies - 1:
            vg = v + (t + gap) * 0.5
            ribbon_x("%s_접착%d" % (name, k), mat_glue, path, w * 0.985,
                     gap + 0.06, x=x, v_off=vg, nsec=nsec, p=1.2,
                     sharp=60.0, uv_tile=None)
    return


def bezel(name, mat, path, w, t, x=0.0, nsec=12, p=2.6, sharp=50.0):
    return ribbon_x(name, mat, path, w, t, x=x, nsec=nsec, p=p, sharp=sharp,
                    uv_tile=None)


# ------------------------------------------------------------------ panels
def dome_panel(name, mat, a, b, zfun, thick, p=3.0, nseg=150, nring=26,
               center=(0, 0, 0), uv_tile=0.4, sharp=44.0):
    """Flat-ish panel of constant thickness with a gentle dish (mm)."""
    return Q.thick_shell(name, mat, a, b, zfun, thick=thick, p=p, nseg=nseg,
                         nring=nring, rim=4, center=center, uv_tile=uv_tile,
                         rim_bulge=0.55, s_pow=1.6, sharp=sharp)


# ------------------------------------------------------------------ hardware
def zip_teeth(name, mat, p0, p1, pitch=9.0, w=3.4, h=2.0, tape_w=9.0,
              tape_mat=None, normal=(0, 0, 1), up=(0, 0, 1)):
    """Moulded zipper: two rows of staggered teeth plus the tapes beneath."""
    A = Vector(p0) * MM if max(abs(v) for v in p0) > 1.5 else Vector(p0)
    B = Vector(p1) * MM if max(abs(v) for v in p1) > 1.5 else Vector(p1)
    d = B - A
    L = d.length
    T = d.normalized()
    N = Vector(normal).normalized()
    S = T.cross(N).normalized()
    nteeth = max(4, int(L / (pitch * MM)))
    for row in (0, 1):
        for i in range(nteeth):
            t = (i + 0.5) / nteeth
            base = A + d * t + S * ((row - 0.5) * w * MM)
            ob = C.box_beveled((w * MM * 0.42, pitch * MM * 0.52, h * MM),
                               "%s_이%d%d" % (name, row, i), mat,
                               bevel=0.5 * MM, seg=1, sharp_angle=40.0,
                               uv_tile=None)
            M = Matrix.Translation(base) @ \
                T.to_track_quat('Y', 'Z').to_matrix().to_4x4()
            ob.matrix_world = M @ ob.matrix_world
    if tape_mat is not None:
        for row in (0, 1):
            off = S * ((row - 0.5) * (w + tape_w * 0.5) * MM)
            ob = C.box_beveled((tape_w * MM, L, 0.9 * MM),
                               "%s_테이프%d" % (name, row), tape_mat,
                               bevel=0.35 * MM, seg=2, sharp_angle=40.0,
                               uv_tile=0.05)
            M = Matrix.Translation(A + d * 0.5 + off) @ \
                T.to_track_quat('Y', 'Z').to_matrix().to_4x4()
            ob.matrix_world = M @ ob.matrix_world


def strap(name, mat, p0, p1, w=26.0, t=3.0, normal=(0, -1, 0), bevel=1.0):
    """Flat leather / webbing strap between two world points (mm)."""
    A = Vector(p0) * MM
    B = Vector(p1) * MM
    d = B - A
    ob = C.box_beveled((w * MM, d.length, t * MM), name, mat,
                       bevel=bevel * MM, seg=2, sharp_angle=40.0,
                       uv_tile=None)
    M = Matrix.Translation((A + B) * 0.5) @ \
        d.to_track_quat('Y', Vector(normal)).to_matrix().to_4x4()
    ob.matrix_world = M @ ob.matrix_world
    return ob


# ------------------------------------------------------------------ panels
def notch_plate(name, mat, w, h, t, notch_r, nx=26, ny=22, notch_f=1.0,
                uv_tile=0.4, sharp=38.0):
    """Upright plate (XZ plane, thickness t in -Y) with a round bite taken
    out of the top edge: a measured finger pull for handle-less doors."""
    bm = bmesh.new()
    xs = [-w * 0.5 + w * i / (nx - 1.0) for i in range(nx)]
    zt = []
    for x in xs:
        d = abs(x)
        zt.append(h - notch_f * math.sqrt(max(0.0, notch_r ** 2 - d ** 2)))
    front = []
    back = []
    for i, x in enumerate(xs):
        colf = []
        colb = []
        for j in range(ny):
            z = zt[i] * j / (ny - 1.0)
            colf.append(bm.verts.new((x * MM, 0.0, z * MM)))
            colb.append(bm.verts.new((x * MM, -t * MM, z * MM)))
        front.append(colf)
        back.append(colb)
    for i in range(nx - 1):
        for j in range(ny - 1):
            bm.faces.new((front[i][j], front[i + 1][j],
                          front[i + 1][j + 1], front[i][j + 1]))
            bm.faces.new((back[i][j + 1], back[i + 1][j + 1],
                          back[i + 1][j], back[i][j]))
    # side walls
    for i in (0, nx - 1):
        for j in range(ny - 1):
            bm.faces.new((front[i][j], front[i][j + 1],
                          back[i][j + 1], back[i][j]))
    # bottom edge
    for i in range(nx - 1):
        bm.faces.new((front[i][0], back[i][0], back[i + 1][0], front[i + 1][0]))
    # top edge (follows the notch)
    for i in range(nx - 1):
        jf = ny - 1
        bm.faces.new((front[i][jf], front[i + 1][jf],
                      back[i + 1][jf], back[i][jf]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return C._finish(bm, name, mat, sharp, ("box", uv_tile))


def basket(name, mat, mat_rim, mat_strap, a0, b0, a1, b1, h, z0,
           taper_curve=1.0, wall=7.0, rim_r=8.0, nseg=96, rings=8,
           uv_tile=0.2, handles=True):
    """Soft felt storage basket: tapered wall, rolled rim, leather cord pulls."""
    def outline(a, b):
        return Q.se_ring(a, b, 3.2, nseg)

    outer = []
    inner = []
    for j in range(rings + 1):
        t = j / float(rings)
        a = a0 + (a1 - a0) * t ** taper_curve
        b = b0 + (b1 - b0) * t ** taper_curve
        outer.append([Vector((x * MM, y * MM, (z0 + h * t) * MM))
                      for (x, y) in outline(a, b)])
        inner.append([Vector((x * MM, y * MM, (z0 + wall + (h - wall) * t) * MM))
                      for (x, y) in outline(a - wall, b - wall)])
    C.loft(outer, name + "_벽", mat, closed_ends=False, sharp_angle=44.0,
           uv_tile=uv_tile)
    C.loft(list(reversed(inner)), name + "_안벽", mat, closed_ends=False,
           sharp_angle=44.0, uv_tile=uv_tile)
    # floor of the basket
    fl = [[Vector((x * MM, y * MM, (z0 + wall * 0.55) * MM))
           for (x, y) in outline(a0 - wall * 0.45, b0 - wall * 0.45)],
          [Vector((x * MM, y * MM, (z0 + wall) * MM))
           for (x, y) in outline(a0 - wall, b0 - wall)]]
    C.loft(fl, name + "_바닥", mat, closed_ends=True, sharp_angle=44.0,
           uv_tile=uv_tile)
    # rolled rim: a thick cord swept round the top outline
    rim = [Vector((x * MM, y * MM, (z0 + h + rim_r * 0.35) * MM))
           for (x, y) in outline(a1 - wall * 0.5, b1 - wall * 0.5)]
    Q._closed_tube(rim, rim_r * MM, name + "_테두리", mat_rim, sides=14)
    if handles:
        for sy in (-1, 1):
            yb = sy * (b1 - wall * 0.5)
            p = [Vector((x * MM, (yb - sy * 4.0 * abs(x) / 120.0) * MM,
                         (z0 + h * 0.80 + 74.0 * (1.0 - (x / 78.0) ** 2)) * MM))
                 for x in (-78.0, -60.0, -34.0, 0.0, 34.0, 60.0, 78.0)]
            F.tube(p, 5.2 * MM, name + "_손잡이", mat_strap, sides=12,
                   sharp=60.0)
            for sx in (-1, 1):
                F.rev([(0.0, 0.0), (7.0, 0.0), (7.4, 1.2), (6.4, 2.4),
                       (0.0, 2.4)], name + "_리벳", mat_strap,
                      center=(sx * 78.0 * MM, (yb - sy * 3.0) * MM,
                              (z0 + h * 0.80 + 6.0) * MM),
                      axis='Y', seg=16, sharp=44.0)


def woven_basket(name, mat, mat_rim, a0, b0, a1, b1, h, z0, hoops=10,
                 stakes=24, nseg=68, hoop_r=4.0, uv_tile=0.16, wall=6.0):
    """Rattan-style basket: a tapered body wrapped with rattan hoops and
    vertical stakes, exactly how the real thing is woven."""
    def outline(a, b):
        return Q.se_ring(a, b, 3.2, nseg)

    body = []
    for j in range(4):
        t = j / 3.0
        a = a0 + (a1 - a0) * t
        b = b0 + (b1 - b0) * t
        body.append([Vector((x * MM, y * MM, (z0 + h * t) * MM))
                     for (x, y) in outline(a, b)])
    C.loft(body, name + "_몸", mat, closed_ends=True, sharp_angle=44.0,
           uv_tile=uv_tile)
    for k in range(hoops):
        t = (k + 0.55) / (hoops + 0.2)
        a = a0 + (a1 - a0) * t
        b = b0 + (b1 - b0) * t
        z = z0 + h * t
        pts = [Vector((x * MM, y * MM, z * MM)) for (x, y) in outline(a, b)]
        Q._closed_tube(pts, hoop_r * MM, name + "_띠%d" % k,
                       mat_rim if k % 3 == 1 else mat, sides=7)
    for k in range(stakes):
        ang = TAU * k / stakes
        ca, sa = math.cos(ang), math.sin(ang)
        p0 = Vector((ca * (a0 + hoop_r) * MM, sa * (b0 + hoop_r) * MM,
                     (z0 + hoop_r) * MM))
        p1 = Vector((ca * (a1 + hoop_r) * MM, sa * (b1 + hoop_r) * MM,
                     (z0 + h - hoop_r) * MM))
        ob = C.box_beveled((hoop_r * 1.5 * MM, hoop_r * 1.2 * MM,
                            (p1 - p0).length), name + "_기둥%d" % k, mat,
                           bevel=1.2 * MM, seg=1, sharp_angle=42.0,
                           uv_tile=None)
        ob.matrix_world = Matrix.Translation((p0 + p1) * 0.5) @ \
            (p1 - p0).to_track_quat('Z', 'X').to_matrix().to_4x4()
    # rim: a doubled hoop that closes the weave
    pts = [Vector((x * MM, y * MM, (z0 + h) * MM))
           for (x, y) in outline(a1 + hoop_r * 0.5, b1 + hoop_r * 0.5)]
    Q._closed_tube(pts, hoop_r * 1.5 * MM, name + "_테두리", mat_rim, sides=10)


def blade(name, mat, base, up, side, length, width, bend=0.10, fold=0.22,
          rings=11, uv_tile=0.12, sharp=52.0):
    """Long tapering leaf blade (sansevieria style) with a centre fold."""
    B = Vector(base) * MM
    U = Vector(up).normalized()
    S = Vector(side).normalized()
    Nn = U.cross(S).normalized()
    rr = []
    for i in range(rings):
        t = i / (rings - 1.0)
        w = width * (0.10 + 0.90 * math.sin(PI * min(1.0, t * 0.94 + 0.03)) ** 0.55)
        f = width * fold * (0.35 + 0.65 * math.sin(PI * t) ** 0.4)
        c = B + U * (length * t * MM) + Nn * (bend * length * t * t * MM)
        sec = [(-0.5, 0.0), (-0.30, -0.55), (0.0, -0.75), (0.30, -0.55),
               (0.5, 0.0), (0.30, 0.55), (0.0, 0.75), (-0.30, 0.55)]
        rr.append([c + S * (u * w * MM) + Nn * (v * f * MM) for (u, v) in sec])
    return C.loft(rr, name, mat, closed_ends=True, sharp_angle=sharp,
                  uv_tile=uv_tile)
