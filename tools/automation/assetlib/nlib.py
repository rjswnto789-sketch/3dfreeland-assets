"""nlib.py — organic geometry helpers on top of camlib / sfcommon / gwlib.

Millimetres for dimensions, metres for placements, like sfcommon.

  limb        tapered, ridged tube along a curved spine (trunks, branches, stems)
  boulder     lumpy stone solid with a flat base (rocks, slabs, geode body)
  cushion     low moss cushion / lichen pad
  crystal     faceted prism with pyramidal tip (amethyst, calcite)
  leaf        flat maple leaf polygon with cupping and per-leaf UVs
  needles     bundle of drooping pine needles (one tuft)
  cap / gills / stem   mushroom parts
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
import gwlib as G  # noqa: E402

TAU, PI, MM = F.TAU, F.PI, F.MM
rad = F.rad


# ------------------------------------------------------------------ materials
def strip_rgh(m, rough):
    """Drop the roughness texture (glTF re-encodes those as fat PNGs) and use a
    scalar roughness instead — keeps the GLB inside the upload budget."""
    b = m.node_tree.nodes.get("Principled BSDF")
    for l in list(b.inputs["Roughness"].links):
        m.node_tree.links.remove(l)
    b.inputs["Roughness"].default_value = rough
    for nd in list(m.node_tree.nodes):
        if nd.type == 'TEX_IMAGE' and nd.image is not None \
                and "rgh" in nd.image.name and not nd.outputs['Color'].links:
            m.node_tree.nodes.remove(nd)
    return m


def nmat(name, tex=None, tile=0.06, col_mult=None, rgh_mult=1.0, metal=0.0,
         normal_strength=1.0, spec=0.5, coat=0.0, rough=0.5, color=0x808080,
         emit=None, emit_strength=None, alpha=1.0, sheen=0.0, rgh_tex=False,
         ior=1.45):
    """Principled material from a procedural texture set (or flat colour)."""
    if tex and not rgh_tex:
        m = C.mat(name, color, rough=rough, tile=tile, metal=metal,
                  normal_strength=normal_strength, coat=coat, alpha=alpha,
                  ior=ior)
        # load albedo + normal only, then set a scalar roughness
        nt = m.node_tree
        b = nt.nodes.get("Principled BSDF")
        ta = nt.nodes.new("ShaderNodeTexImage")
        im = bpy.data.images.load(os.path.join(C.TEX, tex + "_alb.jpg"),
                                  check_existing=True)
        ta.image = im
        ta.interpolation = 'Cubic'
        ta.extension = 'REPEAT'
        nt.links.new(ta.outputs['Color'], b.inputs['Base Color'])
        tn = nt.nodes.new("ShaderNodeTexImage")
        imn = bpy.data.images.load(os.path.join(C.TEX, tex + "_nrm.jpg"),
                                   check_existing=True)
        imn.colorspace_settings.name = 'Non-Color'
        tn.image = imn
        tn.interpolation = 'Linear'
        tn.extension = 'REPEAT'
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nm.inputs['Strength'].default_value = normal_strength
        nt.links.new(tn.outputs['Color'], nm.inputs['Color'])
        nt.links.new(nm.outputs['Normal'], b.inputs['Normal'])
        m["textured"] = 1
        m["tile"] = tile
        m.diffuse_color = (0.25, 0.25, 0.25, 1.0)
    else:
        m = C.mat(name, color, rough=rough, tex=tex, tile=tile, metal=metal,
                  normal_strength=normal_strength, coat=coat, alpha=alpha,
                  ior=ior)
        F.tune(m, spec=spec, sheen=sheen, rgh_mult=rgh_mult, col_mult=col_mult,
               nrm_strength=normal_strength)
        return m
    F.tune(m, spec=spec, sheen=sheen, rgh_mult=rgh_mult, col_mult=col_mult,
           nrm_strength=normal_strength)
    if emit is not None:
        b = m.node_tree.nodes.get("Principled BSDF")
        r, g, bl = C.hex_rgb(emit)
        b.inputs["Emission Color"].default_value = (r, g, bl, 1.0)
        b.inputs["Emission Strength"].default_value = emit_strength or 2.0
    return m


def flat(name, color, rough=0.6, metal=0.0, coat=0.0, spec=0.5, alpha=1.0,
         ior=1.45, sheen=0.0):
    m = C.mat(name, color, rough=rough, metal=metal, coat=coat, alpha=alpha,
              ior=ior)
    F.tune(m, spec=spec, sheen=sheen)
    return m


def glow(name, color, strength=4.0, base=0x101010, rough=0.4):
    """Emissive material with a dark base so the colour reads as its own light."""
    m = C.mat(name, base, rough=rough)
    b = m.node_tree.nodes.get("Principled BSDF")
    r, g, bl = C.hex_rgb(color)
    b.inputs["Base Color"].default_value = (r * 0.9, g * 0.9, bl * 0.9, 1.0)
    b.inputs["Emission Color"].default_value = (r, g, bl, 1.0)
    b.inputs["Emission Strength"].default_value = strength
    return m


# ------------------------------------------------------------------ meshing
def _mesh_from_rings(rings, uvs, name, mat, closed_ends=True, sharp=44.0):
    bm = bmesh.new()
    uvl = bm.loops.layers.uv.verify()
    bv = [[bm.verts.new(p) for p in ring] for ring in rings]
    n = len(rings[0])
    for i in range(len(rings) - 1):
        for k in range(n):
            l = (k + 1) % n
            a, b_, c_, d = bv[i][k], bv[i][l], bv[i + 1][l], bv[i + 1][k]
            if len({a, b_, c_, d}) < 3:
                continue
            try:
                f = bm.faces.new((a, b_, c_, d))
            except ValueError:
                continue
            f.loops[0][uvl].uv = uvs[i][k]
            f.loops[1][uvl].uv = uvs[i][l]
            f.loops[2][uvl].uv = uvs[i + 1][l]
            f.loops[3][uvl].uv = uvs[i + 1][k]
    if closed_ends:
        try:
            f0 = bm.faces.new(list(reversed(bv[0])))
            for lp in f0.loops:
                lp[uvl].uv = (0.5, 0.5)
        except ValueError:
            pass
        try:
            f1 = bm.faces.new(bv[-1])
            for lp in f1.loops:
                lp[uvl].uv = (0.5, 0.5)
        except ValueError:
            pass
    return C._finish(bm, name, mat, sharp, 0)


def _frames(P, ref=(0, 1, 0)):
    """World-referenced frames: a fixed reference keeps the UV seam (and the
    texture's vertical grain) from twisting along a curved spine."""
    tg = F.tangents(P)
    R = Vector(ref).normalized()
    out = []
    prev = None
    for i, t in enumerate(tg):
        d = R - t * R.dot(t)
        if d.length > 0.15:
            n1 = d.normalized()
        elif prev is not None:
            n1 = (prev - t * prev.dot(t)).normalized()
        else:
            alt = Vector((1, 0, 0)) if abs(R.x) < 0.9 else Vector((1, 0, 0))
            n1 = (alt - t * alt.dot(t)).normalized()
        n2 = t.cross(n1).normalized()
        prev = n1
        out.append((t, n1, n2))
    return out


def spine_curve(pts_mm, radii, per=7):
    """Densify a control spine with a Catmull-Rom curve, interpolating radii."""
    P = [Vector(p) for p in pts_mm]
    dense = F.catmull(P, per=per)
    n = len(dense)
    seg = len(P) - 1
    out_r = []
    for i in range(n):
        t = i / (n - 1.0) * seg
        k = min(int(t), seg - 1)
        f = t - k
        out_r.append(radii[k] + (radii[k + 1] - radii[k]) * f)
    return [(p.x, p.y, p.z) for p in dense], out_r


def limb(name, mat, spine, radii, sides=18, ridges=None, tile=0.055, cap=True,
         sharp=46.0, wobble=0.0, seed=0, ease=None):
    """Tapered tube along a spine.

    spine  : [(x, y, z) mm]
    radii  : [r mm] (same length as spine) or a single value
    ridges : (count, relative_amp, twist_per_metre) — bark ridges as real geometry
    wobble : radial lumpiness (0..1) for gnarl / knots
    """
    P = [Vector(p) * MM for p in spine]
    if not isinstance(radii, (list, tuple)):
        radii = [radii] * len(P)
    radii = [max(0.35, r) * MM for r in radii]
    fr = _frames(P)
    acc = [0.0]
    for i in range(1, len(P)):
        acc.append(acc[-1] + (P[i] - P[i - 1]).length)
    rng = None
    if wobble > 0:
        import random
        rng = random.Random(seed)
    ph = [rng.uniform(0, TAU) for _ in range(6)] if rng else [0] * 6
    rings, uvs = [], []
    for i, p in enumerate(P):
        t, n1, n2 = fr[i]
        r = radii[i]
        ring = []
        for k in range(sides):
            th = TAU * k / sides
            rr = r
            if ridges:
                cnt, amp, twist = ridges
                rr = r * (1.0 + amp * math.sin(cnt * th + twist * acc[i]))
            if wobble > 0:
                u = acc[i] / max(acc[-1], 1e-6)
                rr *= 1.0 + wobble * (0.55 * math.sin(3.0 * th + 7.0 * u + ph[0])
                                      + 0.30 * math.sin(5.0 * th - 4.0 * u + ph[1])
                                      + 0.18 * math.sin(2.0 * th + 11.0 * u + ph[2]))
            ring.append(p + n1 * (rr * math.cos(th)) + n2 * (rr * math.sin(th)))
        rings.append(ring)
        ustep = TAU * r / tile / sides
        uvs.append([(k * ustep, acc[i] / tile) for k in range(sides)])
    return _mesh_from_rings(rings, uvs, name, mat, closed_ends=cap, sharp=sharp)


def wave(seed, k=5):
    """Deterministic smooth 2-D wave field on the sphere (for stone lumps)."""
    import random
    rnd = random.Random(seed)
    coef = [(rnd.uniform(1.4, 3.6), rnd.uniform(0.8, 2.8),
             rnd.uniform(0, TAU), 1.0 / (1.0 + 0.55 * i)) for i in range(k)]

    def f(th, ph):
        s = 0.0
        for (a, b, c, w) in coef:
            s += w * math.sin(a * th + c) * math.sin(b * ph + c * 1.7)
        return s / 1.7
    return f


def boulder(name, mat, center, rx, ry, rz, seed=1, lump=0.16, nseg=44,
            nring=22, flat=None, tile=0.16, sharp=40.0, facets=0.0):
    """Lumpy stone solid; `flat` clamps the bottom to a plane (z of centre)."""
    f = wave(seed)
    cx, cy, cz = (v * MM for v in center)
    rx, ry, rz = rx * MM, ry * MM, rz * MM
    flat = None if flat is None else flat * MM
    rings, uvs = [], []
    rmean = (rx + ry) * 0.5
    for j in range(nring + 1):
        ph = PI * j / nring
        ring, uv = [], []
        for i in range(nseg):
            th = TAU * i / nseg
            m = 1.0 + lump * f(th, ph)
            if facets:
                m += facets * (0.5 + 0.5 * math.cos(6.0 * th)) * \
                    (0.5 + 0.5 * math.cos(5.0 * ph))
            x = cx + rx * m * math.sin(ph) * math.cos(th)
            y = cy + ry * m * math.sin(ph) * math.sin(th)
            z = cz + rz * m * math.cos(ph)
            if flat is not None and z < flat:
                z = flat
            ring.append(Vector((x, y, z)))
            uv.append((i / nseg * TAU * rmean / tile, ph * rz / tile))
        rings.append(ring)
        uvs.append(uv)
    return _mesh_from_rings(rings, uvs, name, mat, closed_ends=True,
                            sharp=sharp)


def cushion(name, mat, center, rx, ry, h, seed=3, lump=0.30, nseg=36,
            nring=8, tile=0.05, tilt=0.0):
    """Low moss / lichen cushion: domed, wavy outline, rim buried below centre."""
    f = wave(seed, 4)
    cx, cy, cz = (v * MM for v in center)
    rx, ry, h = rx * MM, ry * MM, h * MM
    tilt = tilt * MM
    rings, uvs = [], []
    for j in range(nring + 1):
        s = j / nring
        ring, uv = [], []
        for i in range(nseg):
            th = TAU * i / nseg
            m = 1.0 + lump * f(th, 1.2) * s
            r = rx * s * m
            x = cx + r * math.cos(th)
            y = cy + (ry / rx) * r * math.sin(th)
            if j == 0:
                z = cz + h
            elif j == nring:
                z = cz - h * 0.45          # rim tucked under the surface
            else:
                z = cz + h * (1.0 - s * s) ** 0.55 * (1.0 + 0.20 * f(th, 2.1))
            if tilt:
                z += tilt * (x - cx)
            ring.append(Vector((x, y, z)))
            uv.append((i / nseg * TAU * rx / tile, s * rx / tile))
        rings.append(ring)
        uvs.append(uv)
    return _mesh_from_rings(rings, uvs, name, mat, closed_ends=True, sharp=52.0)


def crystal(name, mat, base, direction, length, width, sides=6, taper=0.86,
            tip=0.22, twist=0.0, sharp=8.0, uv_scale=None):
    """Faceted crystal prism: `base` (mm) points along `direction`."""
    B = Vector(base) * MM
    D = Vector(direction).normalized()
    ref = Vector((0, 0, 1)) if abs(D.z) < 0.9 else Vector((1, 0, 0))
    n1 = (ref - D * ref.dot(D)).normalized()
    n2 = D.cross(n1).normalized()
    L = length * MM
    W = width * MM * 0.5
    bm = bmesh.new()
    lo, mid = [], []
    for k in range(sides):
        a = TAU * k / sides + twist
        lo.append(bm.verts.new(B + n1 * (W * math.cos(a)) + n2 * (W * math.sin(a))))
    for k in range(sides):
        a = TAU * k / sides + twist
        r = W * taper
        mid.append(bm.verts.new(B + D * (L * (1.0 - tip)) + n1 * (r * math.cos(a))
                                + n2 * (r * math.sin(a))))
    apex = bm.verts.new(B + D * L)
    bot = bm.verts.new(B - D * (W * 0.15))
    for k in range(sides):
        j = (k + 1) % sides
        bm.faces.new((lo[k], lo[j], mid[j], mid[k]))
        bm.faces.new((mid[k], mid[j], apex))
        bm.faces.new((lo[j], lo[k], bot))
    ob = C._finish(bm, name, mat, sharp, 0)
    # simple UV: u around, v along the prism
    uvl = ob.data.uv_layers.new(name="UVMap")
    for lp in ob.data.loops:
        co = lp.vert.co - B
        h = max(0.0, co.dot(D))
        ang = math.atan2(co.dot(n2), co.dot(n1)) % TAU
        s = uv_scale or 0.09
        lp[uvl].uv = (ang / TAU * 3.0, h / s)
    return ob


# ------------------------------------------------------------------ foliage
LEAF_HALF = [(0.03, 0.015), (0.11, 0.14), (0.17, 0.33), (0.235, 0.20),
             (0.33, 0.42), (0.40, 0.24), (0.50, 0.36), (0.60, 0.20),
             (0.74, 0.26), (0.82, 0.12), (0.93, 0.07)]


def leaf(name, mat, base, normal, up, length, twist=0.0, cup=0.22,
         droop=0.0, sharp=70.0):
    """One flat maple leaf (double-sided polygon, n-gon triangulated).

    base   : petiole point (mm)
    normal : leaf face direction (unit)
    up     : direction the midrib points (unit)
    """
    B = Vector(base) * MM
    N = Vector(normal).normalized()
    U = Vector(up).normalized()
    U = (U - N * U.dot(N)).normalized()
    S = N.cross(U).normalized()
    bm = bmesh.new()
    pts = [(0.0, 0.0)]
    for (x, y) in LEAF_HALF:
        pts.append((x, y))
    for (x, y) in reversed(LEAF_HALF[1:]):
        pts.append((x, -y))
    pts.append((1.0, 0.0))
    verts = []
    L = length * MM
    for (x, y) in pts:
        # cup the blade: lift the centre, curl the tips down a little
        z = cup * L * (0.16 * (1.0 - y * 0.9) - 0.34 * y * y) - droop * L * x * x
        p = B + U * (x * L) + S * (y * L * 0.62) + N * (z + 0.0)
        if twist:
            ang = twist * x
            p = B + U * (x * L) + (S * math.cos(ang) + N * math.sin(ang)) * (y * L * 0.62) \
                + N * z
        verts.append(bm.verts.new(p))
    try:
        bm.faces.new(verts)
    except ValueError:
        pass
    ob = C._finish(bm, name, mat, sharp, 0)
    uvl = ob.data.uv_layers.new(name="UVMap")
    me = ob.data
    for i, lp in enumerate(me.loops):
        co = (me.vertices[lp.vertex_index].co - B)
        u = max(0.0, min(1.0, co.dot(U) / L))
        v = 0.5 + max(-0.5, min(0.5, co.dot(S) / (L * 0.62) * 0.5))
        uvl.data[i].uv = (u, v)
    return ob


def needles(bm, base, direction, length, count=9, spread=0.85, droop=0.35,
            width=1.15, seed=0, sides=None):
    """Append a tuft of pine needles (thin tapered blades) to bmesh `bm`."""
    import random
    rnd = random.Random(seed)
    B = Vector(base) * MM
    D = Vector(direction).normalized()
    ref = Vector((0, 0, 1)) if abs(D.z) < 0.9 else Vector((1, 0, 0))
    n1 = (ref - D * ref.dot(D)).normalized()
    n2 = D.cross(n1).normalized()
    for i in range(count):
        a = rnd.uniform(0, TAU)
        sp = spread * rnd.uniform(0.35, 1.0)
        d = (D + (n1 * math.cos(a) + n2 * math.sin(a)) * sp
             + Vector((0, 0, -droop * rnd.uniform(0.3, 1.0)))).normalized()
        L = length * rnd.uniform(0.72, 1.12) * MM
        # blade plane: pick a lateral direction perpendicular to d
        lat = d.cross(Vector((0, 0, 1)))
        if lat.length < 1e-5:
            lat = d.cross(Vector((1, 0, 0)))
        lat = lat.normalized() * (width * 0.5 * MM * rnd.uniform(0.72, 1.30))
        mid = B + d * (L * 0.55)
        tip = B + d * L
        q = [B - lat, B + lat, mid + lat * 0.75, mid - lat * 0.75]
        v = [bm.verts.new(p) for p in q]
        t = bm.verts.new(tip)
        try:
            bm.faces.new((v[0], v[1], v[2], v[3]))
            bm.faces.new((v[3], v[2], t))
        except ValueError:
            pass


def needle_tuft(name, mat, base, direction, length, count=9, spread=0.85,
                droop=0.35, seed=0, sharp=70.0):
    bm = bmesh.new()
    needles(bm, base, direction, length, count, spread, droop, seed=seed)
    return C._finish(bm, name, mat, sharp, 0)


# ------------------------------------------------------------------ mushrooms
def cap(name, mat, center, r, h, seg=36, scallop=(9, 0.06), sharp=48.0):
    """Round cap: domed top, thin downturned rim, open underside."""
    loop = [(0.0, h), (r * 0.30, h * 0.985), (r * 0.60, h * 0.90),
            (r * 0.82, h * 0.72), (r * 0.95, h * 0.44), (r * 1.0, h * 0.16),
            (r * 0.985, h * 0.02), (r * 0.93, -h * 0.04),
            (r * 0.72, -h * 0.07), (r * 0.45, -h * 0.05),
            (r * 0.30, -h * 0.02)]
    kn = None
    if scallop:
        kn = (scallop[0], r * scallop[1], None)
    c = tuple(v * MM for v in center)
    return F.rev(loop, name, mat, center=c, axis='Z', seg=seg, knurl=kn,
                 sharp=sharp)


def gills(name, mat, center, r_in, r_out, z, drop, blades=44, thick=0.9,
          sharp=60.0):
    """Radial gill blades under a cap, as one mesh."""
    cx, cy, cz = center
    bm = bmesh.new()
    for i in range(blades):
        a = TAU * i / blades
        for (r0, r1, zz0, zz1) in ((r_in, r_out, z, z - drop),):
            p0 = Vector((cx + r0 * math.cos(a) * MM, cy + r0 * math.sin(a) * MM,
                         (cz + zz0) * MM))
            p1 = Vector((cx + r1 * math.cos(a) * MM, cy + r1 * math.sin(a) * MM,
                         (cz + zz1) * MM))
            t = (p1 - p0).normalized()
            side = Vector((-math.sin(a), math.cos(a), 0)) * (thick * 0.5 * MM)
            up = Vector((0, 0, 1)) * (drop * 0.55 * MM)
            q = [p0 - side, p0 + side, p1 + side, p1 - side]
            lo = [bm.verts.new(p) for p in q]
            hi = [bm.verts.new(p + up) for p in q]
            try:
                bm.faces.new((lo[0], lo[1], lo[2], lo[3]))
                bm.faces.new((hi[3], hi[2], hi[1], hi[0]))
                bm.faces.new((lo[0], lo[3], hi[3], hi[0]))
                bm.faces.new((lo[1], hi[1], hi[2], lo[2]))
            except ValueError:
                pass
            del t
    return C._finish(bm, name, mat, sharp, 0)


def stem(name, mat, base, top, r0, r1, bow=(0, 0, 0), sides=14):
    """Curved mushroom stem between two points (mm)."""
    p0 = Vector(base)
    p1 = Vector(top)
    bv = Vector(bow)
    path = F.catmull([(p0) * MM, (p0 + (p1 - p0) * 0.35 + bv) * MM,
                      (p0 + (p1 - p0) * 0.72 + bv * 0.6) * MM, p1 * MM], per=8)
    n = len(path)
    rads = [r0 + (r1 - r0) * (i / (n - 1.0)) for i in range(n)]
    return F.tube(path, [r * MM for r in rads], name, mat, sides=sides,
                  sharp=46.0)


def shelf(name, mat, center, radius, thick, angle_deg, tilt_deg, lobes=7,
          seed=1, sharp=46.0):
    """Bracket fungus: a fan / half-disc shelf growing off a trunk."""
    import random
    rnd = random.Random(seed)
    N = 40
    bm = bmesh.new()
    pts_lo, pts_hi = [], []
    for i in range(N + 1):
        t = i / N
        a = PI * (t - 0.5) * 1.05
        r = radius * (1.0 + 0.10 * math.sin(lobes * PI * t + rnd.uniform(0, 1)))
        x = -abs(math.cos(a)) * 0.02
        y = math.cos(a) * r
        z = -abs(math.sin(a)) * r * 0.30
        pts_lo.append(Vector((x, y, z)))
        pts_hi.append(Vector((x, y * 0.97, z - thick * (1.0 - abs(math.sin(a)) * 0.5))))
    m = Matrix.Rotation(rad(angle_deg), 4, 'Z') @ Matrix.Rotation(rad(tilt_deg), 4, 'X')
    T = Matrix.Translation(Vector(center) * MM)
    lo = [bm.verts.new(T @ (m @ (p * MM))) for p in pts_lo]
    hi = [bm.verts.new(T @ (m @ (p * MM))) for p in pts_hi]
    for i in range(N):
        try:
            bm.faces.new((lo[i], lo[i + 1], hi[i + 1], hi[i]))
        except ValueError:
            pass
    try:
        bm.faces.new(list(reversed(lo)))
        bm.faces.new(hi)
    except ValueError:
        pass
    return C._finish(bm, name, mat, sharp,
                     ("box", 0.06))


# ------------------------------------------------------------------ bookkeeping
def save_stats(key, name, tris, objs, mats):
    """Write mesh/asset stats for the packaging script."""
    import json
    glb = os.path.join(F.WS, "downloads", name + ".glb")
    blend = os.path.join(F.WORK, key + ".blend")
    d = {"key": key, "name": name, "tris": tris, "objects": objs,
         "materials": mats,
         "glb_mb": round(os.path.getsize(glb) / 1048576.0, 2) if os.path.exists(glb) else None,
         "blend_mb": round(os.path.getsize(blend) / 1048576.0, 2) if os.path.exists(blend) else None}
    with open(os.path.join(F.WORK, key + "_stats.json"), "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    print("STATS_JSON", d)


def merge_by_material(keep=("스튜디오",)):
    """Join every mesh that shares a material into one object (fewer glTF nodes)."""
    groups = {}
    for ob in list(bpy.context.scene.objects):
        if ob.type != 'MESH' or ob.name.startswith(keep[0]):
            continue
        mats = tuple(m.name for m in ob.data.materials if m)
        groups.setdefault(mats, []).append(ob)
    out = []
    for mats, objs in groups.items():
        if len(objs) < 2:
            out.extend(objs)
            continue
        bpy.ops.object.select_all(action='DESELECT')
        for ob in objs:
            ob.select_set(True)
        bpy.context.view_layer.objects.active = objs[0]
        bpy.ops.object.join()
        joined = bpy.context.view_layer.objects.active
        joined.name = "병합_" + (mats[0] if mats else "무재질")[:12]
        out.append(joined)
    return out


def cap_emission(strength=1.0):
    """Fold emission strength into the colour so the GLB needs no
    KHR_materials_emissive_strength extension."""
    for m in bpy.data.materials:
        if not m.use_nodes:
            continue
        b = m.node_tree.nodes.get("Principled BSDF")
        if b is None:
            continue
        try:
            s = b.inputs["Emission Strength"].default_value
            if s > 1.0:
                c = b.inputs["Emission Color"].default_value
                k = min(1.0, s)
                b.inputs["Emission Color"].default_value = (
                    min(1.0, c[0] * k), min(1.0, c[1] * k), min(1.0, c[2] * k), 1.0)
                b.inputs["Emission Strength"].default_value = strength
        except Exception:
            pass
