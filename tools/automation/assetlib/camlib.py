"""camlib.py — precise mechanical-geometry helpers for the rangefinder camera.

Everything is modelled in metres in Blender's Z-up space:
  X = camera width (photographer's right is +X, seen from behind)
  Y = depth  (lens points toward -Y)
  Z = height (0 = table)

Surfaces are turned/shaped from technical cross-sections, so every part is a
closed, manifold solid with real chamfers — no primitive boxes.
"""
import math
import os

import bpy  # noqa: F401  (must precede bmesh)
import bmesh
from mathutils import Matrix, Vector

TAU = 2 * math.pi
HERE = os.path.dirname(os.path.abspath(__file__))
TEX = os.path.join(HERE, "tex")
MATS = {}
FONT_DIR = "/usr/share/fonts/truetype/liberation"


# ------------------------------------------------------------------ colour
def _lin(c):
    c = c / 255.0
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def hex_rgb(h):
    return (_lin((h >> 16) & 255), _lin((h >> 8) & 255), _lin(h & 255))


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    MATS.clear()


# ------------------------------------------------------------------ materials
def mat(name, color=0x808080, rough=0.6, metal=0.0, alpha=1.0, coat=0.0,
        coat_rough=0.05, ior=1.45, emit=0.0, tex=None, tile=0.05,
        normal_strength=1.0):
    """Get-or-create a Principled material. `tex` = base path of an alb/nrm/rgh set."""
    if name in MATS:
        return MATS[name]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes.get("Principled BSDF")
    b.inputs["Metallic"].default_value = metal
    b.inputs["IOR"].default_value = ior
    m["tile"] = tile
    m["textured"] = 1 if tex else 0
    if tex:
        def img(path, non_color=False):
            n = nt.nodes.new("ShaderNodeTexImage")
            im = bpy.data.images.load(path, check_existing=True)
            if non_color:
                im.colorspace_settings.name = 'Non-Color'
            n.image = im
            n.interpolation = 'Cubic'
            n.extension = 'REPEAT'
            return n

        ta = img(os.path.join(TEX, tex + "_alb.jpg"))
        nt.links.new(ta.outputs['Color'], b.inputs['Base Color'])
        tr = img(os.path.join(TEX, tex + "_rgh.jpg"), True)
        sep = nt.nodes.new("ShaderNodeSeparateColor")
        nt.links.new(tr.outputs['Color'], sep.inputs['Color'])
        nt.links.new(sep.outputs['Green'], b.inputs['Roughness'])
        tn = img(os.path.join(TEX, tex + "_nrm.jpg"), True)
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nm.inputs['Strength'].default_value = normal_strength
        nt.links.new(tn.outputs['Color'], nm.inputs['Color'])
        nt.links.new(nm.outputs['Normal'], b.inputs['Normal'])
        m.diffuse_color = (0.25, 0.25, 0.25, 1.0)
    else:
        r, g, bl = hex_rgb(color)
        b.inputs["Base Color"].default_value = (r, g, bl, 1.0)
        b.inputs["Roughness"].default_value = rough
        m.diffuse_color = (r, g, bl, alpha)
    if coat > 0:
        b.inputs["Coat Weight"].default_value = coat
        b.inputs["Coat Roughness"].default_value = coat_rough
    if emit > 0:
        er, eg, eb = hex_rgb(color)
        b.inputs["Emission Color"].default_value = (er, eg, eb, 1.0)
        b.inputs["Emission Strength"].default_value = emit
    if alpha < 1.0:
        b.inputs["Alpha"].default_value = alpha
        try:
            m.surface_render_method = 'BLENDED'
        except Exception:
            pass
    MATS[name] = m
    return m


# ------------------------------------------------------------------ meshing
def _finish(bm, name, material, sharp_angle=34.0, uv=None):
    if uv is None and getattr(material, "node_tree", None) is not None \
            and material.get("textured"):
        uv = ("box", material.get("tile", 0.05))
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=2e-7)
    try:
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    except Exception:
        pass
    lim = math.radians(sharp_angle)
    for e in bm.edges:
        if len(e.link_faces) == 2:
            try:
                e.smooth = e.calc_face_angle(3.15) < lim
            except Exception:
                e.smooth = True
        else:
            e.smooth = False
    for f in bm.faces:
        f.smooth = True
    bm.normal_update()
    if uv:
        mode, tile = uv
        uvl = bm.loops.layers.uv.verify()
        for f in bm.faces:
            n = f.normal
            ax = max(range(3), key=lambda k: abs(n[k]))
            for lp in f.loops:
                co = lp.vert.co
                if ax == 0:
                    u, v = co.y, co.z
                elif ax == 1:
                    u, v = co.x, co.z
                else:
                    u, v = co.x, co.y
                lp[uvl].uv = (u / tile, v / tile)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.validate(verbose=False)
    ob = bpy.data.objects.new(name, me)
    ob.data.materials.append(material)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def mat_of(name_or_mat):
    return name_or_mat if hasattr(name_or_mat, "node_tree") else MATS[name_or_mat]


def uv_for(name_or_mat):
    """(mode, tile) for a material, from its `tile` size."""
    m = mat_of(name_or_mat)
    t = m.get("tile", 0.05)
    return ("cyl" if m.get("cyluv") else "box", t)


# ------------------------------------------------------------------ revolve
def revolve(loop, seg, name, material, center=(0, 0, 0), axis='Y', knurl=None,
            sharp_angle=34.0, uv_tile=None, taper=None):
    """Revolve a closed 2-D cross-section (r, t) around `axis`.

    loop     : [(r, t), ...] closed polygon, CCW in (r, t); r=0 allowed (poles)
    axis     : 'Y' + t goes toward -Y (lens front), 'Z' + t goes up
    knurl    : (ridges, amp, pitch_mm_or_None) straight or diamond knurling
    taper    : optional f(t_index) radius multiplier
    """
    cx, cy, cz = center
    n = len(loop)
    verts = []
    ring_uv = []
    for i in range(seg):
        th = TAU * i / seg
        c, s = math.cos(th), math.sin(th)
        col = []
        for k, (r, t) in enumerate(loop):
            rr = r
            if knurl:
                ridges, amp, pitch = knurl
                if pitch:
                    rr = r + amp * 0.5 * (math.sin(ridges * th + TAU * t / pitch)
                                          + math.sin(ridges * th - TAU * t / pitch))
                else:
                    rr = r + amp * (0.5 + 0.5 * math.cos(ridges * th))
            if taper:
                rr *= taper
            if axis == 'Y':
                p = (cx + rr * c, cy - t, cz + rr * s)
            elif axis == 'X':
                p = (cx + t, cy + rr * c, cz + rr * s)
            else:
                p = (cx + rr * c, cy + rr * s, cz + t)
            col.append(Vector(p))
        verts.append(col)
        ring_uv.append([(i / seg, k) for k in range(n)])

    bm = bmesh.new()
    bv = [[bm.verts.new(p) for p in col] for col in verts]
    for i in range(seg):
        j = (i + 1) % seg
        for k in range(n):
            l = (k + 1) % n
            a, b_, c_, d = bv[i][k], bv[j][k], bv[j][l], bv[i][l]
            if len({a, b_, c_, d}) < 3:
                continue
            try:
                bm.faces.new((a, b_, c_, d))
            except ValueError:
                pass
    if uv_tile:
        uvl = bm.loops.layers.uv.verify()
        # circumference at the largest radius, then per-vertex angle
        rmax = max(r for r, _ in loop)
        circ = TAU * rmax
        for i in range(seg):
            j = (i + 1) % seg
            for k in range(n):
                l = (k + 1) % n
                for (ci, kk) in ((i, k), (j, k), (j, l), (i, l)):
                    pass
        for f in bm.faces:
            for lp in f.loops:
                co = lp.vert.co
                if axis == 'Y':
                    ang = math.atan2(co.z - cz, co.x - cx) % TAU
                    u = ang / TAU * circ / uv_tile
                    v = (cy - co.y) / uv_tile
                elif axis == 'X':
                    ang = math.atan2(co.z - cz, co.y - cy) % TAU
                    u = ang / TAU * circ / uv_tile
                    v = (co.x - cx) / uv_tile
                else:
                    ang = math.atan2(co.y - cy, co.x - cx) % TAU
                    u = ang / TAU * circ / uv_tile
                    v = (co.z - cz) / uv_tile
                lp[uvl].uv = (u, v)
    return _finish(bm, name, material, sharp_angle, None)


# ------------------------------------------------------------------ prisms
def rounded_rect(w, h, r, seg=16, extra=4):
    """CCW rounded-rectangle outline in the (x, y) plane, centred."""
    r = min(r, w / 2 - 1e-6, h / 2 - 1e-6)
    hw, hh = w / 2 - r, h / 2 - r
    pts = []
    corners = [(hw, hh, 0), (-hw, hh, 90), (-hw, -hh, 180), (hw, -hh, 270)]
    for (ox, oy, a0) in corners:
        for i in range(seg + 1):
            a = math.radians(a0 + 90.0 * i / seg)
            pts.append((ox + r * math.cos(a), oy + r * math.sin(a)))
    if extra:
        dense = []
        for i in range(len(pts)):
            a = pts[i]
            b = pts[(i + 1) % len(pts)]
            dense.append(a)
            for k in range(1, extra):
                dense.append((a[0] + (b[0] - a[0]) * k / extra,
                              a[1] + (b[1] - a[1]) * k / extra))
        pts = dense
    # de-dup near-identical points
    out = []
    for p in pts:
        if not out or abs(p[0] - out[-1][0]) + abs(p[1] - out[-1][1]) > 1e-7:
            out.append(p)
    return out


def prism(outline, z0, z1, name, material, bevel=0.0, bevel_seg=3,
          sharp_angle=34.0, uv_tile=None, offset=(0, 0)):
    bm = bmesh.new()
    ox, oy = offset
    lo = [bm.verts.new((x + ox, y + oy, z0)) for x, y in outline]
    hi = [bm.verts.new((x + ox, y + oy, z1)) for x, y in outline]
    n = len(outline)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((lo[i], lo[j], hi[j], hi[i]))
    bm.faces.new(list(reversed(lo)))
    bm.faces.new(hi)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    if bevel > 0:
        bm.normal_update()
        edges = [e for e in bm.edges
                 if len(e.link_faces) == 2 and abs(e.link_faces[0].normal.z) > 0.9
                 and abs(e.link_faces[1].normal.z) < 0.5]
        if edges:
            bmesh.ops.bevel(bm, geom=edges, offset=bevel, offset_type='OFFSET',
                            segments=bevel_seg, profile=0.5, affect='EDGES',
                            clamp_overlap=True)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return _finish(bm, name, material, sharp_angle,
                   ("box", uv_tile) if uv_tile else None)


def box_beveled(size, name, material, bevel=0.001, seg=3, loc=(0, 0, 0),
                sharp_angle=34.0, uv_tile=None, rot=(0, 0, 0)):
    """A die-cast style block: all 12 edges rounded, then placed."""
    sx, sy, sz = size
    outline = rounded_rect(sx, sy, 0.0, 1, 1)
    bm = bmesh.new()
    v = [bm.verts.new((x, y, -sz / 2)) for x, y in outline]
    w = [bm.verts.new((x, y, sz / 2)) for x, y in outline]
    for i in range(len(outline)):
        j = (i + 1) % len(outline)
        bm.faces.new((v[i], v[j], w[j], w[i]))
    bm.faces.new(list(reversed(v)))
    bm.faces.new(w)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    if bevel > 0:
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel, offset_type='OFFSET',
                        segments=seg, profile=0.5, affect='EDGES', clamp_overlap=True)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    ob = _finish(bm, name, material, sharp_angle,
                 ("box", uv_tile) if uv_tile else None)
    ob.location = loc
    if any(rot):
        ob.rotation_euler = rot
    return ob


def torus(R, r, name, material, center=(0, 0, 0), seg_major=64, seg_minor=12,
          arc=TAU, axis='Z', sharp_angle=50.0):
    """Ring; with arc < TAU it is a split ring (open ends capped)."""
    bm = bmesh.new()
    cx, cy, cz = center
    cols = []
    closed = abs(arc - TAU) < 1e-6
    nmaj = seg_major if closed else seg_major + 1
    for i in range(nmaj):
        a = arc * i / seg_major
        col = []
        for j in range(seg_minor):
            b = TAU * j / seg_minor
            rr = R + r * math.cos(b)
            zz = r * math.sin(b)
            x, y = rr * math.cos(a), rr * math.sin(a)
            if axis == 'Z':
                p = (x, y, zz)
            elif axis == 'Y':
                p = (x, zz, y)
            else:
                p = (zz, x, y)
            col.append(Vector((p[0] + cx, p[1] + cy, p[2] + cz)))
        cols.append(col)
    bv = [[bm.verts.new(p) for p in col] for col in cols]
    for i in range(seg_major if closed else seg_major):
        j = (i + 1) % nmaj if closed else i + 1
        for k in range(seg_minor):
            l = (k + 1) % seg_minor
            try:
                bm.faces.new((bv[i][k], bv[j][k], bv[j][l], bv[i][l]))
            except ValueError:
                pass
    if not closed:
        bm.faces.new(list(reversed(bv[0])))
        bm.faces.new(bv[-1])
    return _finish(bm, name, material, sharp_angle)


def loft_cycle(rings, name, material, sharp_angle=34.0, uv_tile=None):
    """Bridge rings in a closed cycle (no caps) — frames, bezels, sweeps."""
    bm = bmesh.new()
    bv = [[bm.verts.new(p) for p in ring] for ring in rings]
    n = len(rings[0])
    m = len(rings)
    for i in range(m):
        j = (i + 1) % m
        for k in range(n):
            l = (k + 1) % n
            try:
                bm.faces.new((bv[i][k], bv[i][l], bv[j][l], bv[j][k]))
            except ValueError:
                pass
    return _finish(bm, name, material, sharp_angle,
                   ("box", uv_tile) if uv_tile else None)


def loft(rings, name, material, closed_ends=True, sharp_angle=34.0, uv_tile=None):
    """Bridge a list of equal-length vertex rings (list of Vector)."""
    bm = bmesh.new()
    bv = [[bm.verts.new(p) for p in ring] for ring in rings]
    n = len(rings[0])
    for i in range(len(rings) - 1):
        for k in range(n):
            l = (k + 1) % n
            try:
                bm.faces.new((bv[i][k], bv[i][l], bv[i + 1][l], bv[i + 1][k]))
            except ValueError:
                pass
    if closed_ends:
        bm.faces.new(list(reversed(bv[0])))
        bm.faces.new(bv[-1])
    return _finish(bm, name, material, sharp_angle,
                   ("box", uv_tile) if uv_tile else None)


def poly_plate(pts2d, z0, z1, name, material, sharp_angle=34.0, uv_tile=None):
    """Extrude an arbitrary convex-ish polygon given as (x, y) points."""
    bm = bmesh.new()
    lo = [bm.verts.new((x, y, z0)) for x, y in pts2d]
    hi = [bm.verts.new((x, y, z1)) for x, y in pts2d]
    n = len(pts2d)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((lo[i], lo[j], hi[j], hi[i]))
    bm.faces.new(list(reversed(lo)))
    bm.faces.new(hi)
    return _finish(bm, name, material, sharp_angle,
                   ("box", uv_tile) if uv_tile else None)


# ------------------------------------------------------------------ text
_FONTS = {}


def get_font(name="LiberationSans-Regular.ttf"):
    if name not in _FONTS:
        p = os.path.join(FONT_DIR, name)
        if os.path.exists(p):
            _FONTS[name] = bpy.data.fonts.load(p)
        else:
            _FONTS[name] = None
    return _FONTS[name]


def face_matrix(normal, up):
    N = Vector(normal).normalized()
    U = Vector(up).normalized()
    T = U.cross(N).normalized()
    U = N.cross(T).normalized()
    return Matrix(((T.x, U.x, N.x, 0), (T.y, U.y, N.y, 0), (T.z, U.z, N.z, 0),
                   (0, 0, 0, 1)))


def _bm_append(dst, me, mtx):
    tmp = bmesh.new()
    tmp.from_mesh(me)
    bmesh.ops.transform(tmp, matrix=mtx, verts=tmp.verts)
    vmap = {}
    for v in tmp.verts:
        vmap[v] = dst.verts.new(v.co)
    for f in tmp.faces:
        try:
            dst.faces.new([vmap[v] for v in f.verts])
        except ValueError:
            pass
    tmp.free()


class TextGroup:
    """Collect engraved glyphs and emit them as ONE mesh object."""

    def __init__(self, name, material):
        self.name = name
        self.material = material
        self.bm = bmesh.new()
        self.items = []

    def add(self, body, loc, normal, up, size, font="LiberationSans-Regular.ttf",
            depth=0.00005, spacing=1.0, align='CENTER'):
        self.items.append((body, Vector(loc), face_matrix(normal, up), size,
                           font, depth, spacing, align))

    def build(self, sharp_angle=60.0):
        for (body, loc, R, size, font, depth, spacing, align) in self.items:
            cu = bpy.data.curves.new("tmp_curve", 'FONT')
            cu.body = body
            cu.size = size
            cu.align_x = align
            cu.align_y = 'CENTER'
            cu.space_character = spacing
            cu.extrude = depth * 0.5
            cu.offset = -depth * 0.30
            cu.resolution_u = 3
            cu.fill_mode = 'BOTH'
            if get_font(font):
                cu.font = get_font(font)
            ob = bpy.data.objects.new("tmp_text", cu)
            bpy.context.scene.collection.objects.link(ob)
            bpy.context.view_layer.update()
            dg = bpy.context.evaluated_depsgraph_get()
            ev = ob.evaluated_get(dg)
            me = bpy.data.meshes.new_from_object(ev)
            mt = Matrix.Translation(loc) @ R
            _bm_append(self.bm, me, mt)
            bpy.data.meshes.remove(me)
            bpy.data.objects.remove(ob, do_unlink=True)
            bpy.data.curves.remove(cu)
        return _finish(self.bm, self.name, self.material, sharp_angle, None)


def curved_text(tg, body, center, radius, ang_deg, size, axis='Z', normal=None,
                inward=False, radial_up=True, font=None, **kw):
    """Place text on a cylinder/dial face at angle `ang_deg`."""
    a = math.radians(ang_deg)
    cx, cy, cz = center
    if axis == 'Z':
        loc = (cx + radius * math.cos(a), cy + radius * math.sin(a), cz)
        n = normal or (0, 0, 1)
        up = (math.cos(a), math.sin(a), 0) if radial_up else (0, 1, 0)
    else:  # axis along Y, text wraps the barrel facing outward
        loc = (cx + radius * math.cos(a), cy, cz + radius * math.sin(a))
        n = normal or (math.cos(a), 0, math.sin(a))
        up = (0, 0, 1) if radial_up else (0, 1, 0)
    if inward:
        n = tuple(-v for v in n)
        up = tuple(-v for v in up)
    tg.add(body, loc, n, up, size, font=font or "LiberationSans-Regular.ttf", **kw)


# ------------------------------------------------------------------ scene
def stats():
    tris = 0
    objs = 0
    for ob in bpy.context.scene.objects:
        if ob.type != 'MESH':
            continue
        objs += 1
        me = ob.data
        me.calc_loop_triangles()
        tris += len(me.loop_triangles)
    return tris, objs
