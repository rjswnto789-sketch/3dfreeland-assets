"""3DFreeland Blender asset authoring helpers (reused from the 12th-batch build).

p3lib.py is the modelling layer; it builds on camlib, sfcommon, flib, nlib and
nordlib. Run a model script with the bpy-capable Python and this folder on
PYTHONPATH, e.g.:

    python3 tools/automation/dfauto.py build-asset --script path/to/make_model.py --quick

The helpers are imported inside Blender (they require bpy/bmesh/mathutils).
"""
