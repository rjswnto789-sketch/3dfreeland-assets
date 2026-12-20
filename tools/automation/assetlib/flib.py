"""flib.py — furniture geometry helpers on top of camlib / sfcommon / nlib.

Dimensions in millimetres, placements in metres (same convention as sfcommon).

  se_ring        superellipse outline (rounded rectangle family)
  thick_shell    molded shell: domed top, bull-nose rim, underside (plywood)
  pillow         upholstered cushion: tufted dome, rolled edge
  piping_loop    closed piping cord around a cushion edge
  button         leather-covered tuft button sitting in a dent
  star_base      die-cast swivel base: arms, hub, column
  glide          adjustable levelling foot with a felt pad
  beam           square / round tube between two points
  weld_bead      a short cove of weld along a joint
  band           thin metal strap around a shell rim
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
import nlib as N  # noqa: E402

TAU, PI, MM = F.TAU, F.PI, F.MM
rad = F.rad


# ------------------------------------------------------------------ outlines
def se_ring(a, b, p=4.0, n=180, phase=0.0):
    """Superellipse outline (mm). p=2 circle, p=4..8 rounded rectangle."""
    pts = []
    for i in range(n):
        t = TAU * i / n + phase
        ct, st = math.cos(t), math.sin(t)
        x = a * math.copysign(abs(ct) ** (2.0 / p), ct)
        y = b * math.copysign(abs(st) ** (2.0 / p), st)
        pts.append((x, y))
    return pts


def se_scale(pts, k):
    return [(x * k, y * k) for (x, y) in pts]


# ------------------------------------------------------------------ shells
def _ring_at(pts, z):
    return [Vector((x * MM, y * MM, z * MM)) for (x, y) in pts]


def thick_shell(name, mat, a, b, zfun, thick, p=4.0, nseg=180, nring=24,
                rim=6, center=(0, 0, 0), bottom=None, uv_tile=0.45,
                rim_bulge=0.55, s_pow=1.35, sharp=46.0, s_min=0.004):
    """Molded shell with a bull-nose rim.

    a, b        half width / depth (mm)
    zfun        f(x_mm, y_mm) -> height in mm, measured from the centre plane
    thick       edge thickness (mm)
    bottom      optional f(x_mm, y_mm) -> underside height (default zfun-thick)
    """
    cx, cy, cz = (v * MM for v in center)
    out = se_ring(a, b, p, nseg)

    def top_z(x, y):
        return zfun(x, y)

    def bot_z(x, y):
        if bottom is not None:
            return bottom(x, y)
        return zfun(x, y) - thick

    rings = []
    # ---- top surface: inner -> outer
    for j in range(nring):
        t = j / (nring - 1.0)
        s = max(s_min, t ** s_pow)
        pts = se_scale(out, s)
        rings.append(_ring_at([(x, y) for (x, y) in pts],
                             0.0))  # placeholder, filled below
        for k, (x, y) in enumerate(pts):
            rings[-1][k] = Vector((cx + x * MM, cy + y * MM,
                                   cz + top_z(x, y) * MM))
    # ---- rim: top outer -> bottom outer
    zt = top_z(a, 0.0)
    for k in range(1, rim):
        ph = PI * k / rim
        off = thick * 0.5 * rim_bulge * math.sin(ph)
        s = 1.0 + off / max(a, 1e-6)
        pts = se_scale(out, s)
        zz = zt - thick * 0.5 * (1.0 - math.cos(ph))
        rings.append([Vector((cx + x * MM, cy + y * MM, cz + zz * MM))
                      for (x, y) in pts])
    # ---- underside: outer -> inner
    for j in range(nring - 1, -1, -1):
        t = j / (nring - 1.0)
        s = max(s_min, t ** s_pow)
        pts = se_scale(out, s)
        rings.append([Vector((cx + x * MM, cy + y * MM,
                              cz + bot_z(x, y) * MM)) for (x, y) in pts])
    return C.loft(rings, name, mat, closed_ends=True, sharp_angle=sharp,
                  uv_tile=uv_tile)


def pillow(name, mat, a, b, h_top, h_edge, h_bot, p=3.2, nseg=160, nring=22,
           rim=5, center=(0, 0, 0), tufts=(), uv_tile=0.16, dip=16.0,
           petal=5.0, sharp=52.0, dome_pow=0.55, seams=(), seam_w=7.0,
           seam_depth=7.0, sag=0.0, border=None, edge_t=24.0,
           dent_r=26.0, petal_r=30.0, petal_w=20.0, puffs=()):
    """Upholstered cushion: tailored top with tuft pulls, boxing edge, soft base.

    h_top   : top height at the centre (mm, from the cushion's datum)
    h_edge  : top height at the rim (the crown falls from h_top to h_edge)
    edge_t  : rim (boxing) height, so the edge is a real band, not a knife edge
    h_bot   : how far the underside dips below the boxing band at the centre
    tufts   : [(x_mm, y_mm, phase)] button positions
    seams   : [((x0,y0),(x1,y1))] creased seam lines (diamond tufting)
    """
    def dent(x, y):
        d = 0.0
        for (bx, by, ph) in tufts:
            dx, dy = x - bx, y - by
            r = math.hypot(dx, dy)
            if r > 90.0:
                continue
            d -= dip * math.exp(-(r / dent_r) ** 2)
            if r > 1e-3:
                ang = math.atan2(dy, dx)
                d += petal * math.cos(6.0 * ang + ph) * \
                    math.exp(-((r - petal_r) / petal_w) ** 2)
        for (px, py, pa, pr) in puffs:
            r = math.hypot(x - px, y - py)
            if r < pr * 3.0:
                d += pa * math.exp(-(r / pr) ** 2)
        for ((x0, y0), (x1, y1)) in seams:
            vx, vy = x1 - x0, y1 - y0
            L2 = vx * vx + vy * vy
            if L2 < 1e-6:
                continue
            t = max(0.0, min(1.0, ((x - x0) * vx + (y - y0) * vy) / L2))
            px, py = x0 + vx * t, y0 + vy * t
            dline = math.hypot(x - px, y - py)
            d -= seam_depth * math.exp(-(dline / seam_w) ** 2)
        return d

    def s_of(x, y):
        return min(1.0, (abs(x / a) ** p + abs(y / b) ** p) ** (1.0 / p))

    def top(x, y):
        s = s_of(x, y)
        z = h_edge + (h_top - h_edge) * max(0.0, 1.0 - s ** 2.2) ** dome_pow
        z += dent(x, y)
        if border:
            bs, bd = border
            z -= bd * math.exp(-((s - bs) / 0.030) ** 2)
        if sag:
            z -= sag * max(0.0, 1.0 - (x / a) ** 2)
        return z

    def bot(x, y):
        s = s_of(x, y)
        return h_edge - edge_t - h_bot * max(0.0, 1.0 - s ** 2.0) ** 0.7

    return thick_shell(name, mat, a, b, top, edge_t, p=p, nseg=nseg,
                       nring=nring, rim=rim, center=center, bottom=bot,
                       uv_tile=uv_tile, rim_bulge=0.95, s_pow=1.5, sharp=sharp)


# ------------------------------------------------------------------ cords
def _closed_tube(pts, r, name, mat, sides=12, sharp=60.0):
    """Sweep a circle along a closed polyline (piping cord)."""
    P = [Vector(p) for p in pts]
    n = len(P)
    tg = []
    for i in range(n):
        tg.append((P[(i + 1) % n] - P[i - 1]).normalized())
    rings = []
    prev = None
    for i, p in enumerate(P):
        t = tg[i]
        if prev is None:
            ref = Vector((0, 0, 1))
            n1 = (ref - t * ref.dot(t)).normalized()
        else:
            n1 = prev - t * prev.dot(t)
            n1 = n1.normalized() if n1.length > 1e-7 else Vector((1, 0, 0))
        n2 = t.cross(n1).normalized()
        prev = n1
        rr = r[i] if isinstance(r, (list, tuple)) else r
        rings.append([p + n1 * (rr * math.cos(TAU * k / sides))
                      + n2 * (rr * math.sin(TAU * k / sides))
                      for k in range(sides)])
    return C.loft_cycle(rings, name, mat, sharp_angle=sharp)


def piping_loop(name, mat, a, b, z, r=4.0, p=3.2, nseg=200, center=(0, 0, 0),
                bulge=0.0, sides=12):
    cx, cy, cz = (v * MM for v in center)
    pts = se_ring(a + bulge, b + bulge, p, nseg)
    path = [Vector((cx + x * MM, cy + y * MM, cz + z * MM)) for (x, y) in pts]
    return _closed_tube(path, r * MM, name, mat, sides=sides)


def button(name, mat, center, r=9.0, dome=3.2, seg=28):
    loop = [(0.0, dome), (r * 0.55, dome * 0.86), (r * 0.86, dome * 0.55),
            (r, 0.6), (r * 1.06, 0.0), (r * 1.06, -2.2),
            (r * 0.55, -2.6), (0.0, -2.6)]
    return F.rev(loop, name, mat, center=center, axis='Z', seg=seg, sharp=44.0)


# ------------------------------------------------------------------ base
def beam(name, mat, p0, p1, w, h, u=None, seg=3, sharp=34.0, uv_tile=None):
    """Rounded rectangular bar between two points (mm)."""
    A = Vector(p0) * MM
    B = Vector(p1) * MM
    d = B - A
    L = d.length
    ob = C.box_beveled((w * MM, L, h * MM), name, mat,
                       bevel=min(w, h) * 0.12 * MM, seg=seg, sharp_angle=sharp,
                       uv_tile=uv_tile)
    ob.matrix_world = Matrix.Translation((A + B) * 0.5) @ \
        d.to_track_quat('Y', 'Z').to_matrix().to_4x4()
    return ob


def star_base(mats, hub_z, arms=5, r_out=300.0, col_r=30.0, col_top=None,
              arm_hub=(78.0, 52.0), arm_tip=(34.0, 20.0), tip_z=16.0,
              rib=True, twist=0.0, glide_r=15.0, nsec=16, nspline=26):
    """Die-cast swivel base: tapered arms, hub, column, a glide under each tip.

    hub_z  : height of the arm roots under the seat (mm)
    """
    m_body = mats['cast']
    m_glide = mats['glide']
    m_pad = mats['pad']
    hub = 46.0
    for k in range(arms):
        a = TAU * k / arms + twist
        dx, dy = math.cos(a), math.sin(a)
        tx, ty = -dy, dx
        rings = []
        for j in range(nspline):
            t = j / (nspline - 1.0)
            rr = hub + (r_out - hub) * t
            w = arm_hub[0] + (arm_tip[0] - arm_hub[0]) * t ** 0.8
            h = arm_hub[1] + (arm_tip[1] - arm_hub[1]) * t ** 1.15
            zc = hub_z - (hub_z - tip_z - h * 0.5) * t ** 5.0
            sec = se_ring(w * 0.5, h * 0.5, 3.0, nsec)
            ring = []
            for (u, v) in sec:
                # slight crown along the arm so the casting reads as cast
                ring.append(Vector(((rr + 0.0) * dx * MM + tx * u * MM,
                                    (rr + 0.0) * dy * MM + ty * u * MM,
                                    (zc + v) * MM)))
            rings.append(ring)
        C.loft(rings, "베이스_다리%d" % k, m_body, closed_ends=True,
               sharp_angle=38.0, uv_tile=0.12)
        if rib:
            # a subtle stiffening rib along the top of the arm
            r2 = []
            for j in range(nspline // 2):
                t = j / (nspline // 2 - 1.0)
                rr = hub * 0.9 + (r_out * 0.86 - hub) * t
                w = 11.0 - 4.0 * t
                zc = hub_z - (hub_z - tip_z - 10.0) * t ** 5.0 + \
                    (arm_hub[1] * (1 - t) + arm_tip[1] * t) * 0.5
                sec = se_ring(w * 0.5, 3.0, 2.4, 10)
                r2.append([Vector(((rr) * dx * MM + tx * u * MM,
                                   (rr) * dy * MM + ty * u * MM,
                                   (zc + v) * MM)) for (u, v) in sec])
            C.loft(r2, "베이스_리브%d" % k, m_body, closed_ends=True,
                   sharp_angle=42.0, uv_tile=0.10)
        # glide under the tip (felt pad sits on the floor, nothing below z=0)
        gx, gy = r_out * dx, r_out * dy
        F.rev([(0.0, 1.2), (glide_r * 0.86, 1.2), (glide_r, 2.6),
               (glide_r, 6.4), (glide_r * 0.80, 7.6), (0.0, 7.6)],
              "글라이드%d" % k, m_glide, center=(gx * MM, gy * MM, 0.0),
              axis='Z', seg=28, sharp=40.0)
        F.rev([(0.0, 0.0), (glide_r * 0.95, 0.0), (glide_r * 0.95, 1.4),
               (0.0, 1.4)], "글라이드_패드%d" % k, m_pad,
              center=(gx * MM, gy * MM, 0.0), axis='Z', seg=24, sharp=40.0)
    # hub + column
    top = col_top if col_top else hub_z + 60.0
    F.rev([(0.0, tip_z - 6.0), (col_r * 1.55, tip_z - 6.0),
           (col_r * 1.62, tip_z - 1.0), (col_r * 1.30, hub_z * 0.42),
           (col_r * 1.14, hub_z * 0.92), (col_r * 1.30, hub_z + 14.0),
           (col_r * 1.26, hub_z + 26.0), (col_r * 1.02, hub_z + 34.0),
           (col_r * 0.98, top - 26.0), (col_r * 1.10, top - 12.0),
           (col_r * 1.10, top - 2.0), (0.0, top - 2.0)],
          "베이스_칼럼", m_body, center=(0, 0, 0), axis='Z', seg=48,
          sharp=40.0, uv=None)
    # bearing housing ring where the column meets the seat plate
    F.rev([(col_r * 1.10, top - 3.0), (col_r * 1.62, top - 3.0),
           (col_r * 1.68, top + 1.5), (col_r * 1.62, top + 6.0),
           (col_r * 1.10, top + 6.0)],
          "베이스_베어링", m_body, center=(0, 0, 0), axis='Z', seg=56,
          sharp=40.0, uv=None)
    # seat plate spreading the load into the shell underside
    plate_r = col_r * 5.2
    F.rev([(0.0, top + 6.0), (plate_r, top + 6.0), (plate_r, top + 11.0),
           (plate_r * 0.94, top + 13.0), (0.0, top + 13.0)],
          "베이스_시트플레이트", m_body, center=(0, 0, 0), axis='Z', seg=56,
          sharp=40.0, uv=None)
    return


def glide(name, mat_body, mat_pad, x, y, r=14.0, thread_h=10.0, pad=True):
    """Threaded levelling glide (mm, standing on z=0; nothing below the floor)."""
    z0 = 1.0 if pad else 0.0
    F.rev([(0.0, z0), (r * 0.92, z0), (r, z0 + 1.4), (r, z0 + 4.6),
           (r * 0.72, z0 + 6.2), (r * 0.46, z0 + 6.8),
           (r * 0.46, thread_h), (0.0, thread_h)],
          name, mat_body, center=(x * MM, y * MM, 0.0), axis='Z', seg=26,
          knurl=(28, 0.35, None), sharp=42.0)
    if pad:
        F.rev([(0.0, 0.0), (r * 0.92, 0.0), (r * 0.92, 1.1), (0.0, 1.1)],
              name + "_패드", mat_pad, center=(x * MM, y * MM, 0.0),
              axis='Z', seg=22, sharp=40.0)


def ribbon(name, mat, path, w, t, up=(0, 0, 1), p=3.2, nsec=20, sharp=46.0,
           uv_tile=0.3, taper=1.0):
    """Bent-plywood rail: a rounded rectangular section swept along `path`.

    path : [(x, y, z) mm]
    w, t : width (horizontal, along `up` x tangent) and thickness (mm)
    """
    P = [Vector(v) * MM for v in path]
    tg = F.tangents(P)
    Up = Vector(up).normalized()
    rings = []
    n = len(P)
    for i, pt in enumerate(P):
        T = tg[i]
        S = Up.cross(T)
        if S.length < 1e-6:
            S = Vector((1, 0, 0))
        S.normalize()
        U = T.cross(S).normalized()
        k = 1.0 if taper == 1.0 else (1.0 - (1.0 - taper) * abs(i / (n - 1.0) * 2 - 1))
        sec = se_ring(w * 0.5 * k, t * 0.5 * k, p, nsec)
        rings.append([pt + S * (u * MM) + U * (v * MM) for (u, v) in sec])
    return C.loft(rings, name, mat, closed_ends=True, sharp_angle=sharp,
                  uv_tile=uv_tile)


def weld_bead(name, mat, p0, p1, r=2.6, sides=8, n=18):
    """A short cove of weld metal along a joint line (mm)."""
    A = Vector(p0) * MM
    B = Vector(p1) * MM
    pts = [A + (B - A) * (i / (n - 1.0)) for i in range(n)]
    rads = [r * MM * (0.55 + 0.45 * math.sin(PI * i / (n - 1.0)) ** 0.5)
            for i in range(n)]
    return F.tube(pts, rads, name, mat, sides=sides, sharp=64.0)


def band(name, mat, a, b, z0, z1, thick=2.5, p=4.0, nseg=180,
         center=(0, 0, 0), inset=0.0):
    """Thin strap / seam band wrapping a shell rim (mm)."""
    cx, cy, cz = (v * MM for v in center)
    rings = []
    for z, k in ((z0, 0.0), (z1, 0.0)):
        pts = se_ring(a + inset, b + inset, p, nseg)
        rings.append([Vector((cx + x * MM, cy + y * MM, cz + z * MM))
                      for (x, y) in pts])
    C.loft_cycle(rings, name, mat, sharp_angle=52.0, uv_tile=None)
    return




# ------------------------------------------------------------------ panels
def offset_pts(pts, d):
    """Offset a CCW polygon inward by `d` (mm), mitring the corners."""
    n = len(pts)
    out = []
    for i in range(n):
        p0, p1, p2 = pts[i - 1], pts[i], pts[(i + 1) % n]
        t1 = (p1[0] - p0[0], p1[1] - p0[1])
        t2 = (p2[0] - p1[0], p2[1] - p1[1])
        o1 = (t1[1], -t1[0])
        o2 = (t2[1], -t2[0])
        l1 = math.hypot(*o1) or 1.0
        l2 = math.hypot(*o2) or 1.0
        ox = o1[0] / l1 + o2[0] / l2
        oy = o1[1] / l1 + o2[1] / l2
        lo = math.hypot(ox, oy) or 1.0
        out.append((p1[0] - d * ox / lo, p1[1] - d * oy / lo))
    return out


def slab(name, mat, w, d, h, z0, center=(0, 0, 0), r=12.0, chamfer=1.6,
         seg=18, extra=4, side=5, uv_tile=0.3, sharp=40.0, bulge=0.0):
    """Solid board (shelf, plank) with a mitred chamfer top and bottom.

    w, d, h : width (X), depth (Y), thickness (Z) in mm
    z0      : underside height (mm)
    """
    cx, cy, cz = (v * MM for v in center)
    base = [(x / MM, y / MM) for (x, y) in
            C.rounded_rect(w * MM, d * MM, r * MM, seg, extra)]
    rings = []

    def ring(pts, z):
        return [Vector((cx + x * MM, cy + y * MM, cz + z * MM))
                for (x, y) in pts]

    ch = chamfer
    rings.append(ring(offset_pts(base, ch * 2.2), z0))          # bottom face
    rings.append(ring(offset_pts(base, ch * 0.55), z0))
    rings.append(ring(offset_pts(base, 0.0), z0 + ch * 0.42))   # bottom edge
    for i in range(1, side):
        t = i / float(side)
        zz = z0 + ch * 0.42 + (h - 2 * ch * 0.42) * t
        k = bulge * math.sin(PI * t)
        rings.append(ring(offset_pts(base, -k), zz))
    rings.append(ring(offset_pts(base, 0.0), z0 + h - ch * 0.42))  # top edge
    rings.append(ring(offset_pts(base, ch * 0.55), z0 + h))
    rings.append(ring(offset_pts(base, ch * 2.2), z0 + h))         # top face
    return C.loft(rings, name, mat, closed_ends=True, sharp_angle=sharp,
                  uv_tile=uv_tile)


def book(name, mat_cover, mat_spine, mat_pages, thick, width, height,
         center=(0, 0, 0), rot_z=0.0, board=2.6, pages_in=1.6):
    """Hardcover book standing upright (mm).

    thick : across the shelf (X)   width : depth into the shelf (Y)
    height: spine height (Z)      centre is the bottom centre of the book
    """
    cx, cy, cz = center
    R = Matrix.Rotation(rad(rot_z), 4, 'Z')

    def place(ob, dx, dy, dz):
        ob.matrix_world = (Matrix.Translation(Vector((cx * MM, cy * MM, cz * MM)))
                           @ R
                           @ Matrix.Translation(Vector((dx * MM, dy * MM, dz * MM)))
                           @ ob.matrix_world)
        return ob

    hh = height * 0.5
    for sgn in (-1, 1):
        ob = C.box_beveled((board * MM, width * MM, height * MM),
                           name + "_cover%d" % (sgn > 0), mat_cover,
                           bevel=0.9 * MM, seg=3, sharp_angle=40.0,
                           uv_tile=0.11)
        place(ob, sgn * (thick * 0.5 - board * 0.5), 0.0, hh)
    sp = C.box_beveled((thick * MM, board * MM, height * MM),
                       name + "_spine", mat_spine, bevel=1.8 * MM, seg=3,
                       sharp_angle=40.0, uv_tile=0.09)
    place(sp, 0.0, -width * 0.5 + board * 0.5, hh)
    pg = C.box_beveled(((thick - 2 * board - 2 * pages_in) * MM,
                        (width - board - 1.6) * MM,
                        (height - 7.0) * MM), name + "_pages", mat_pages,
                       bevel=0.8 * MM, seg=2, sharp_angle=44.0, uv_tile=0.075)
    place(pg, 0.0, 0.8, hh)
    return [sp, pg]


# ------------------------------------------------------------------ checks
def bbox_report(limit=0.9):
    """Print the largest object extents so mm/m mistakes show up at once."""
    items = []
    for ob in bpy.context.scene.objects:
        if ob.type != 'MESH':
            continue
        bb = [ob.matrix_world @ Vector(c) for c in ob.bound_box]
        dx = max(v.x for v in bb) - min(v.x for v in bb)
        dy = max(v.y for v in bb) - min(v.y for v in bb)
        dz = max(v.z for v in bb) - min(v.z for v in bb)
        items.append((max(dx, dy, dz), ob.name, dx, dy, dz))
    items.sort(reverse=True)
    for (m, nm, dx, dy, dz) in items[:12]:
        print("  %-26s dx %.3f dy %.3f dz %.3f" % (nm, dx, dy, dz))
    bad = [i for i in items if i[0] > limit]
    if bad:
        print("  ⚠ LARGE:", [(b[1], round(b[0], 2)) for b in bad])


def mesh_stats():
    tris = 0
    objs = 0
    for ob in bpy.context.scene.objects:
        if ob.type != 'MESH' or ob.name.startswith("스튜디오"):
            continue
        objs += 1
        me = ob.data
        for p in me.polygons:
            tris += max(1, len(p.vertices) - 2)
    return tris, objs
