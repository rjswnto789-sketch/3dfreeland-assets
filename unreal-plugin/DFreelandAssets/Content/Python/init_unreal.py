# -*- coding: utf-8 -*-
"""3DFreeland Free 3D Assets — Unreal Editor auto-run entry point (MIT License).

Unreal's Python Editor Script Plugin executes every enabled plugin's
`Content/Python/init_unreal.py` at editor startup. This registers the menu entry:

    Tools > 3DFreeland Asset Browser

which opens the asset browser (Qt window, Tkinter window, or local Web UI —
whichever is available in the editor; see dfreeland_browser.open_browser()).
"""

import unreal

MENU_SECTION = "3DFreeland"
ENTRY_NAME = "DFreelandAssets_Browser"
MENU_LABEL = "3DFreeland Asset Browser"
MENU_TOOLTIP = ("3DFreeland 무료 3D 에셋 검색 · 원클릭 GLB/FBX 임포트 → 현재 레벨에 바닥 z=0 배치"
                " (CC BY 4.0)")
MENU_COMMAND = ("import importlib, dfreeland_browser; importlib.reload(dfreeland_browser); "
                "dfreeland_browser.open_browser()")
MENU_PATHS = ("LevelEditor.MainMenu.Tools", "LevelEditor.MainMenu.Window")
_REGISTERED_FLAG = "_dfreeland_assets_menu_registered"


def _find_menu(menus):
    for path in MENU_PATHS:
        try:
            menu = menus.find_menu(path)
        except Exception:
            menu = None
        if menu is not None:
            return menu
    return None


def register_menu():
    """Add `3DFreeland Asset Browser` to the Tools menu. Returns True on success."""
    menus = unreal.ToolMenus.get()
    menu = _find_menu(menus)
    if menu is None:
        unreal.log_warning("[3DFreeland] Level Editor Tools menu not found — skipped menu registration.")
        return False
    entry = unreal.ToolMenuEntry(name=ENTRY_NAME, type=unreal.MultiBlockType.MENU_ENTRY)
    entry.set_label(MENU_LABEL)
    entry.set_tool_tip(MENU_TOOLTIP)
    entry.set_string_command(unreal.ToolMenuStringCommandType.PYTHON, "", MENU_COMMAND)
    menu.add_menu_entry(MENU_SECTION, entry)
    try:
        menus.refresh_all_widgets()
    except Exception:
        pass
    return True


def main():
    try:
        if getattr(unreal, _REGISTERED_FLAG, False):
            return True
        if register_menu():
            try:
                setattr(unreal, _REGISTERED_FLAG, True)
            except Exception:
                pass
            unreal.log("[3DFreeland] Asset Browser menu registered: Tools > 3DFreeland Asset Browser")
            return True
    except Exception as exc:
        try:
            unreal.log_warning("[3DFreeland] menu registration failed: %s: %s" % (type(exc).__name__, exc))
        except Exception:
            pass
    return False


main()
