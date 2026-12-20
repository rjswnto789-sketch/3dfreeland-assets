@tool
extends EditorPlugin
## Test-only probe (not part of the shipped add-on).
##
## Runs inside the real Godot editor (--headless --editor) and exercises the
## exact pipeline dock.gd uses for one-click import:
##   new GLB in res://assets/3dfreeland/ -> EditorFileSystem.scan() ->
##   ResourceLoader.load(PackedScene) -> Importer.build_holder (floor y=0,
##   centre x/z=0, metadata) -> add to the edited scene -> save scene -> reload.

const Importer = preload("res://addons/3dfreeland/importer.gd")
const ApiClient = preload("res://addons/3dfreeland/api_client.gd")

const SRC_GLB := "res://probe_data/sample.glb.bin"
const ASSET_JSON := "res://probe_data/asset.json"
const RES_PATH := "res://assets/3dfreeland/probe-sample.glb"
const SCENE_PATH := "res://probe_scene.tscn"

var _started := false
var _passed := 0
var _failed := 0


func _enter_tree() -> void:
	call_deferred("_run")


func _check(name: String, cond: bool, detail: String = "") -> void:
	if cond:
		_passed += 1
		print("[EDPROBE-PASS] %s — %s" % [name, detail])
	else:
		_failed += 1
		print("[EDPROBE-FAIL] %s — %s" % [name, detail])


func _run() -> void:
	if _started:
		return
	_started = true
	for i in range(15):
		await get_tree().process_frame
	await get_tree().create_timer(0.3).timeout

	# --- 1) simulate the dock saving a freshly downloaded GLB into res:// ---
	DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path("res://assets/3dfreeland"))
	var bytes := FileAccess.get_file_as_bytes(SRC_GLB)
	var out := FileAccess.open(RES_PATH, FileAccess.WRITE)
	if out == null or bytes.size() == 0:
		print("[EDPROBE-RESULT] FAIL cannot write probe GLB")
		get_tree().quit(1)
		return
	out.store_buffer(bytes)
	out.close()
	var fs := EditorInterface.get_resource_filesystem()
	_check("EditorFileSystem available", fs != null)
	if fs != null:
		fs.scan()
	var t0 := Time.get_ticks_msec()
	var deadline := Time.get_ticks_msec() + 30000
	var packed: PackedScene = null
	var did_update := false
	while Time.get_ticks_msec() < deadline:
		if ResourceLoader.exists(RES_PATH):
			var loaded: Resource = ResourceLoader.load(RES_PATH, "PackedScene", ResourceLoader.CACHE_MODE_REPLACE)
			if loaded is PackedScene:
				packed = loaded as PackedScene
				break
		if not did_update and Time.get_ticks_msec() - t0 > 2500 and fs != null and fs.has_method("update_file"):
			did_update = true
			fs.update_file(RES_PATH)
		await get_tree().process_frame
		await get_tree().create_timer(0.1).timeout
	_check("new GLB auto-imported to PackedScene by EditorFileSystem", packed != null, "%d ms" % (Time.get_ticks_msec() - t0))
	if packed == null:
		print("[EDPROBE-RESULT] FAIL import timeout")
		get_tree().quit(1)
		return

	# --- 2) create + open a 3D scene ---
	var scene_root := Node3D.new()
	scene_root.name = "ProbeScene"
	var scene_ps := PackedScene.new()
	scene_ps.pack(scene_root)
	ResourceSaver.save(scene_ps, SCENE_PATH)
	scene_root.free()
	EditorInterface.open_scene_from_path(SCENE_PATH)
	for i in range(10):
		await get_tree().process_frame
	var edited_root: Node = EditorInterface.get_edited_scene_root()
	_check("3D scene opened in editor", edited_root != null and edited_root is Node3D, str(edited_root.name) if edited_root != null else "null")
	if edited_root == null:
		print("[EDPROBE-RESULT] FAIL no edited scene")
		get_tree().quit(1)
		return

	# --- 3) build holder from the imported PackedScene (same call dock.gd makes) ---
	var asset_parsed: Variant = JSON.parse_string(FileAccess.get_file_as_string(ASSET_JSON))
	var asset: Dictionary = asset_parsed if typeof(asset_parsed) == TYPE_DICTIONARY else {}
	var asset_id := str(asset.get("id", ""))
	var summary: Dictionary = ApiClient.asset_summary(asset)
	var sha := FileAccess.get_sha256(RES_PATH)
	var glb_result := {"sha256": sha, "bytes": bytes.size(), "source": "github_release"}
	var holder: Node3D = Importer.build_holder(asset, summary, glb_result, RES_PATH, packed, true, true)
	_check("build_holder from editor-imported PackedScene", holder != null and holder.get_child_count() == 1, str(holder.name) if holder != null else "null")
	if holder == null:
		print("[EDPROBE-RESULT] FAIL build_holder")
		get_tree().quit(1)
		return
	edited_root.add_child(holder)
	holder.owner = edited_root
	_check("holder added to edited scene", holder.is_inside_tree() and holder.owner == edited_root)
	var aabb_info := Importer.collect_aabb(holder)
	var ab: AABB = aabb_info.get("aabb", AABB()) if bool(aabb_info.get("valid", false)) else AABB()
	_check("floor y=0 / centre x=z=0 in edited scene",
		bool(aabb_info.get("valid", false)) and absf(ab.position.y) < 0.01 and absf(ab.position.x + ab.size.x * 0.5) < 0.01 and absf(ab.position.z + ab.size.z * 0.5) < 0.01,
		"min_y=%.5f cx=%.5f cz=%.5f" % [ab.position.y, ab.position.x + ab.size.x * 0.5, ab.position.z + ab.size.z * 0.5])
	_check("metadata recorded on holder", str(holder.get_meta("df_asset_id", "")) == asset_id and str(holder.get_meta("df_glb_sha256", "")) == sha and str(holder.get_meta("df_license", "")) != "")

	# --- 4) save the scene and reload it from disk ---
	var save_err := EditorInterface.save_scene()
	_check("edited scene saved", save_err == OK, "err=%d" % save_err)
	var reloaded: Resource = ResourceLoader.load(SCENE_PATH, "PackedScene", ResourceLoader.CACHE_MODE_REPLACE)
	var reloaded_inst: Node = (reloaded as PackedScene).instantiate() if reloaded is PackedScene else null
	var found := false
	var meta_ok := false
	if reloaded_inst != null:
		for c in reloaded_inst.get_children():
			if c is Node3D and str(c.get_meta("df_asset_id", "")) == asset_id:
				found = true
				meta_ok = str(c.get_meta("df_glb_path", "")) == RES_PATH and str(c.get_meta("df_attribution", "")).find("3DFreeland") >= 0
	_check("saved scene contains holder with metadata after reload", found and meta_ok, "asset=%s" % asset_id)
	if reloaded_inst != null:
		reloaded_inst.free()

	var ok := _failed == 0
	print("[EDPROBE-RESULT] %s passed=%d failed=%d" % ["PASS" if ok else "FAIL", _passed, _failed])
	get_tree().quit(0 if ok else 1)
