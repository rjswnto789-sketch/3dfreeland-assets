# -*- coding: utf-8 -*-
"""Minimal in-memory stub of the `unreal` module for unit tests (no Unreal Editor needed).

Implements just the surface used by dfreeland_importer.py / dfreeland_browser.py /
init_unreal.py: AssetImportTask, AssetToolsHelpers, EditorAssetLibrary metadata tags,
EditorActorSubsystem / UnrealEditorSubsystem, Paths, ToolMenus and the Slate tick hook.
"""

import os
import sys
import tempfile
import types


class Vector(object):
    def __init__(self, x=0.0, y=0.0, z=0.0):
        self.x = float(x)
        self.y = float(y)
        self.z = float(z)

    def __repr__(self):
        return "Vector(%.2f, %.2f, %.2f)" % (self.x, self.y, self.z)


class Rotator(object):
    def __init__(self, pitch=0.0, yaw=0.0, roll=0.0):
        self.pitch = float(pitch)
        self.yaw = float(yaw)
        self.roll = float(roll)


class _PropBag(object):
    def __init__(self, **kwargs):
        self._props = {}
        for key, value in kwargs.items():
            self._props[key] = value
            setattr(self, key, value)

    def set_editor_property(self, key, value):
        self._props[key] = value
        setattr(self, key, value)

    def get_editor_property(self, key, default=None):
        return self._props.get(key, default)


class AssetImportTask(_PropBag):
    def __init__(self):
        _PropBag.__init__(self, imported_object_paths=[])


class FbxImportUI(_PropBag):
    def __init__(self):
        _PropBag.__init__(
            self,
            import_mesh=False, import_as_skeletal=False, import_materials=True,
            import_textures=True, import_animations=False,
            automated_import_should_detect_type=False,
            mesh_type_to_import=None,
            static_mesh_import_data=_PropBag(combine_meshes=False, auto_generate_collision=True,
                                             generate_lightmap_u_vs=True, remove_degenerates=False,
                                             build_nanite=False),
        )


class FBXImportType(object):
    FBXIT_STATIC_MESH = "FBXIT_STATIC_MESH"
    FBXIT_SKELETAL_MESH = "FBXIT_SKELETAL_MESH"


class MultiBlockType(object):
    MENU_ENTRY = "MENU_ENTRY"
    SUB_MENU = "SUB_MENU"


class ToolMenuStringCommandType(object):
    PYTHON = "PYTHON"
    COMMAND = "COMMAND"


class ToolMenuEntry(object):
    def __init__(self, name="", type=None):  # noqa: A002 - unreal API name
        self.name = name
        self.type = type
        self.label = ""
        self.tool_tip = ""
        self.command = None

    def set_label(self, label):
        self.label = label

    def set_tool_tip(self, tip):
        self.tool_tip = tip

    def set_string_command(self, command_type, custom_type, string):
        self.command = {"type": command_type, "custom": custom_type, "string": string}


class StaticMesh(object):
    def __init__(self, name, bounds):
        self.name = name
        self.bounds = bounds  # ((minx,miny,minz),(maxx,maxy,maxz)) local to pivot

    def get_class(self):
        return types.SimpleNamespace(get_name=lambda: "StaticMesh")

    def __repr__(self):
        return "StaticMesh(%s)" % self.name


class OtherAsset(object):
    def __init__(self, name, class_name="Blueprint"):
        self.name = name
        self.class_name = class_name

    def get_class(self):
        return types.SimpleNamespace(get_name=lambda: self.class_name)


class FakeActor(object):
    def __init__(self, mesh, location, rotation):
        self.mesh = mesh
        self.location = Vector(location.x, location.y, location.z)
        self.rotation = rotation
        self.label = ""
        self.folder = ""
        self.tags = []
        self.props = {}
        self.location_set_calls = 0

    def get_actor_location(self):
        return Vector(self.location.x, self.location.y, self.location.z)

    def set_actor_location(self, new_location, sweep=False, teleport=False):
        self.location = Vector(new_location.x, new_location.y, new_location.z)
        self.location_set_calls += 1

    def get_actor_bounds(self, only_colliding=False, include_from_child_actors=False):
        (mn, mx) = self.mesh.bounds
        cx = (mn[0] + mx[0]) * 0.5
        cy = (mn[1] + mx[1]) * 0.5
        cz = (mn[2] + mx[2]) * 0.5
        ex = (mx[0] - mn[0]) * 0.5
        ey = (mx[1] - mn[1]) * 0.5
        ez = (mx[2] - mn[2]) * 0.5
        origin = Vector(self.location.x + cx, self.location.y + cy, self.location.z + cz)
        extent = Vector(ex, ey, ez)
        return (origin, extent)

    def set_actor_label(self, label):
        self.label = label

    def get_actor_label(self):
        return self.label

    def get_name(self):
        return self.label

    def set_folder_path(self, folder):
        self.folder = folder

    def set_editor_property(self, key, value):
        self.props[key] = value
        if key == "tags":
            self.tags = list(value)


class FakeToolMenu(object):
    def __init__(self, path):
        self.path = path
        self.entries = []  # [(section, entry)]

    def add_menu_entry(self, section, entry):
        self.entries.append((section, entry))
        return True


class FakeToolMenus(object):
    def __init__(self, engine):
        self.engine = engine
        self.menus = {"LevelEditor.MainMenu.Tools": FakeToolMenu("LevelEditor.MainMenu.Tools")}
        self.refresh_count = 0

    def find_menu(self, path):
        return self.menus.get(path)

    def refresh_all_widgets(self):
        self.refresh_count += 1


class FakeEngine(object):
    """Backing state for the fake unreal module."""

    def __init__(self, temp_root=None):
        self.temp_root = temp_root or tempfile.mkdtemp(prefix="df_unreal_stub_")
        self.content_dir = os.path.join(self.temp_root, "Content") + os.sep
        self.saved_dir = os.path.join(self.temp_root, "Saved") + os.sep
        os.makedirs(self.content_dir, exist_ok=True)
        os.makedirs(self.saved_dir, exist_ok=True)
        self.assets = {}            # object path -> asset object
        self.metadata = {}          # object path -> {key: value}
        self.saved_assets = []
        self.import_tasks = []      # every AssetImportTask passed to import_asset_tasks
        self.spawned = []
        self.logs = []
        self.warnings = []
        self.launched_urls = []
        self.registry_scans = []
        self.tick_callbacks = {}
        self.next_tick_handle = 1
        self.ext_behavior = {}      # ".glb" -> "ok" | "no_mesh" | "raise" | ["name1","name2"]
        self.bounds_by_name = {}
        self.default_bounds = ((-160.0, -75.0, 37.0), (40.0, 125.0, 237.0))
        self.viewport_camera = Vector(500.0, 100.0, 250.0)
        self.selected_actors = []
        self.tool_menus = FakeToolMenus(self)
        self.world = types.SimpleNamespace(name="EditorWorld")

    # -- asset registry ----------------------------------------------------
    def bounds_for(self, name):
        return self.bounds_by_name.get(name, self.default_bounds)

    def register_asset(self, path, asset):
        self.assets[path] = asset
        return path

    def canonical(self, path_or_obj):
        if not isinstance(path_or_obj, str):
            return None
        for path in self.assets:
            if path == path_or_obj or path.split(".")[0] == path_or_obj:
                return path
        return path_or_obj

    def handle_import(self, task):
        filename = task.get_editor_property("filename")
        ext = os.path.splitext(filename)[1].lower()
        behavior = self.ext_behavior.get(ext, "raise")
        if behavior == "raise":
            raise RuntimeError("stub: no importer registered for %s" % ext)
        destination_path = task.get_editor_property("destination_path")
        destination_name = task.get_editor_property("destination_name")
        if behavior == "no_mesh":
            path = "%s/%s_BP.%s_BP" % (destination_path, destination_name, destination_name)
            self.register_asset(path, OtherAsset(destination_name + "_BP"))
            task._props["imported_object_paths"] = [path]
            return
        names = behavior if isinstance(behavior, list) else [destination_name]
        registered = []
        for name in names:
            path = "%s/%s.%s" % (destination_path, name, name)
            self.register_asset(path, StaticMesh(name, self.bounds_for(name)))
            registered.append(path)
        task._props["imported_object_paths"] = registered


def install(engine=None):
    """Create a fake `unreal` module in sys.modules and return (module, engine)."""
    engine = engine or FakeEngine()
    unreal = types.ModuleType("unreal")

    unreal.Vector = Vector
    unreal.Rotator = Rotator
    unreal.StaticMesh = StaticMesh
    unreal.AssetImportTask = AssetImportTask
    unreal.FbxImportUI = FbxImportUI
    unreal.FBXImportType = FBXImportType
    unreal.MultiBlockType = MultiBlockType
    unreal.ToolMenuStringCommandType = ToolMenuStringCommandType
    unreal.ToolMenuEntry = ToolMenuEntry
    unreal.Path = types.SimpleNamespace(OBJECT_PATH=lambda p: p)

    class _Paths(object):
        @staticmethod
        def project_content_dir():
            return engine.content_dir

        @staticmethod
        def project_saved_dir():
            return engine.saved_dir

    unreal.Paths = _Paths

    class _AssetTools(object):
        def import_asset_tasks(self, tasks):
            for task in tasks:
                engine.import_tasks.append(task)
                engine.handle_import(task)

    class _AssetToolsHelpers(object):
        @staticmethod
        def get_asset_tools():
            return _AssetTools()

    unreal.AssetToolsHelpers = _AssetToolsHelpers

    class _EditorAssetLibrary(object):
        @staticmethod
        def list_assets(directory_path, recursive=True, include_folder=False):
            prefix = directory_path.rstrip("/") + "/"
            return sorted(p for p in engine.assets if p.startswith(prefix))

        @staticmethod
        def load_asset(asset_path):
            path = engine.canonical(asset_path)
            return engine.assets.get(path)

        @staticmethod
        def does_asset_exist(asset_path):
            return engine.canonical(asset_path) in engine.assets

        @staticmethod
        def set_metadata_tag(asset_path, key, value):
            path = engine.canonical(asset_path)
            engine.metadata.setdefault(path, {})[key] = value
            return True

        @staticmethod
        def get_metadata_tag(asset_path, key):
            path = engine.canonical(asset_path)
            return engine.metadata.get(path, {}).get(key)

        @staticmethod
        def save_asset(asset_path, only_if_is_dirty=False):
            engine.saved_assets.append(engine.canonical(asset_path))
            return True

        @staticmethod
        def save_directory(directory_path, only_if_is_dirty=False, recursive=True):
            return True

    unreal.EditorAssetLibrary = _EditorAssetLibrary

    class _Registry(object):
        def scan_paths_synchronous(self, paths, force=False, ignore_errors=False):
            engine.registry_scans.append(list(paths))

    class _AssetRegistryHelpers(object):
        @staticmethod
        def get_asset_registry():
            return _Registry()

    unreal.AssetRegistryHelpers = _AssetRegistryHelpers

    class EditorActorSubsystem(object):
        pass

    class UnrealEditorSubsystem(object):
        pass

    unreal.EditorActorSubsystem = EditorActorSubsystem
    unreal.UnrealEditorSubsystem = UnrealEditorSubsystem

    class _ActorSubsystemInstance(object):
        def spawn_actor_from_object(self, object_to_use, location, rotation=None):  # noqa: A002
            actor = FakeActor(object_to_use, location, rotation or Rotator())
            engine.spawned.append(actor)
            return actor

    actor_subsystem = _ActorSubsystemInstance()

    class _EditorSubsystemInstance(object):
        def get_editor_world(self):
            return engine.world

        def get_level_viewport_camera_info(self):
            return (Vector(engine.viewport_camera.x, engine.viewport_camera.y,
                           engine.viewport_camera.z), Rotator())

    editor_subsystem = _EditorSubsystemInstance()

    def get_editor_subsystem(cls):
        if cls is EditorActorSubsystem:
            return actor_subsystem
        if cls is UnrealEditorSubsystem:
            return editor_subsystem
        return None

    unreal.get_editor_subsystem = get_editor_subsystem

    class _EditorLevelLibrary(object):
        @staticmethod
        def get_editor_world():
            return engine.world

        @staticmethod
        def get_selected_level_actors():
            return list(engine.selected_actors)

        @staticmethod
        def spawn_actor_from_object(object_to_use, location, rotation=None):  # noqa: A002
            return actor_subsystem.spawn_actor_from_object(object_to_use, location, rotation)

    unreal.EditorLevelLibrary = _EditorLevelLibrary

    class _SystemLibrary(object):
        @staticmethod
        def launch_url(url):
            engine.launched_urls.append(url)
            return True

    unreal.SystemLibrary = _SystemLibrary

    class _ToolMenusClass(object):
        @staticmethod
        def get():
            return engine.tool_menus

    unreal.ToolMenus = _ToolMenusClass

    def register_slate_post_tick_callback(callback):
        handle = engine.next_tick_handle
        engine.next_tick_handle += 1
        engine.tick_callbacks[handle] = callback
        return handle

    def unregister_slate_post_tick_callback(handle):
        engine.tick_callbacks.pop(handle, None)

    unreal.register_slate_post_tick_callback = register_slate_post_tick_callback
    unreal.unregister_slate_post_tick_callback = unregister_slate_post_tick_callback

    def log(message):
        engine.logs.append(str(message))

    def log_warning(message):
        engine.warnings.append(str(message))

    unreal.log = log
    unreal.log_warning = log_warning

    sys.modules["unreal"] = unreal
    return unreal, engine


def uninstall():
    sys.modules.pop("unreal", None)
