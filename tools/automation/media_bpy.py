"""media_bpy.py — bpy-side helper for the web GLB export (reused from export_web_glb.py).

  <bpy-python> media_bpy.py -- <ship.blend> <out.glb> [tex_px] [quality] [draco]

The geometry stays exactly what the release ZIP packs; only the embedded
textures are resampled and optionally Draco-compressed so the web preview GLB
stays small.
"""
import os
import sys


def export_web_glb(blend, out, px=640, q=62, draco=False):
    import bpy
    bpy.ops.wm.open_mainfile(filepath=blend)
    for im in bpy.data.images:
        if im.source == "FILE" and im.size[0] > px:
            im.scale(px, px)
            try:
                im.pack()
            except Exception as exc:
                print("pack warn", im.name, exc)
    bpy.ops.object.select_all(action="DESELECT")
    n = 0
    for ob in bpy.context.scene.objects:
        if ob.type == "MESH" and not ob.name.startswith("스튜디오"):
            ob.select_set(True)
            n += 1
    kw = dict(filepath=out, export_format="GLB", use_selection=True,
              export_apply=True, export_yup=True, export_materials="EXPORT",
              export_image_format="JPEG", export_jpeg_quality=q,
              export_cameras=False, export_lights=False, export_extras=False)
    if draco:
        kw.update(export_draco_mesh_compression_enable=True,
                  export_draco_mesh_compression_level=6,
                  export_draco_position_quantization=14,
                  export_draco_normal_quantization=10,
                  export_draco_texcoord_quantization=12)
    bpy.ops.export_scene.gltf(**kw)
    print("web glb:", n, "meshes,", "%.2f MiB" % (os.path.getsize(out) / 1048576.0))
    return {"meshes": n, "bytes": os.path.getsize(out), "out": out}


if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    blend, out = argv[0], argv[1]
    px = int(argv[2]) if len(argv) > 2 else 640
    q = int(argv[3]) if len(argv) > 3 else 62
    draco = "draco" in argv[3:]
    export_web_glb(blend, out, px, q, draco)
