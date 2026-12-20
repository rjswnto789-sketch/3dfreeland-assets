"""3DFreeland automation toolkit.

One CLI pipeline that turns new 3DFreeland assets into every recurring output:
standard asset schema + validation, bilingual metadata / SEO / JSON-LD,
sitemap.xml, Blogger post HTML package, Pinterest / X batch outputs, API sync
and the Blender asset media helpers (tex2k, web GLB export, WebP previews).

Run from the repository root:

    python3 -m tools.automation pipeline --latest 10 --out dist/automation

or directly:

    python3 tools/automation/dfauto.py --help
"""

__version__ = "1.0.0"
