@tool
extends EditorPlugin
## 3DFreeland Free 3D Assets — Godot 4.x editor plugin entry point.
##
## Adds a dock named "3DFreeland" on the right side of the editor. The dock
## (dock.tscn / dock.gd) searches the 3DFreeland catalog and imports GLB files
## into the currently edited 3D scene.

const DOCK_SCENE := "res://addons/3dfreeland/dock.tscn"
const DOCK_TITLE := "3DFreeland"

var _dock: Control = null


func _enter_tree() -> void:
	var packed: PackedScene = load(DOCK_SCENE) as PackedScene
	if packed == null:
		push_error("[3DFreeland] dock.tscn을 불러오지 못했습니다: %s" % DOCK_SCENE)
		return
	_dock = packed.instantiate() as Control
	if _dock == null:
		push_error("[3DFreeland] dock.tscn 루트가 Control이 아닙니다: %s" % DOCK_SCENE)
		return
	_dock.name = "3DFreelandDock"
	_dock.set("editor_plugin", self)
	add_control_to_dock(DOCK_SLOT_RIGHT_UL, _dock)
	print("[3DFreeland] plugin enabled — dock added: %s" % DOCK_TITLE)


func _exit_tree() -> void:
	if _dock != null and is_instance_valid(_dock):
		remove_control_from_docks(_dock)
		_dock.queue_free()
	_dock = null


## Used by dock.gd so the one-click import can be undone with Ctrl+Z.
## Godot 4.2+: EditorInterface.get_editor_undo_redo(); older 4.x: EditorPlugin.get_undo_redo().
func get_undo_redo_manager() -> Variant:
	if EditorInterface.has_method("get_editor_undo_redo"):
		return EditorInterface.call("get_editor_undo_redo")
	if has_method("get_undo_redo"):
		return call("get_undo_redo")
	return null
