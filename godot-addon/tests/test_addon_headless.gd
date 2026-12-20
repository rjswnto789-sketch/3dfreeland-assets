extends SceneTree
## Headless functional test for the 3DFreeland Godot add-on.
##
## Run inside a Godot project that has addons/3dfreeland/ installed:
##   godot --headless --path <project> --script res://tests/test_addon_headless.gd -- --report=<file>
##
## Covers: JSON catalog parsing, live api/v1/assets.json load, user:// cache
## fallback, search (ko/en/category/sort), asset summary, thumbnail download +
## cache, GLB download with byte-size/SHA-256 verification (GitHub Release and
## web GLB), res://assets/3dfreeland/<id>.glb saving, GLB → scene placement
## (floor y=0, centre x/z=0) and CC BY 4.0 metadata.

const ApiClient = preload("res://addons/3dfreeland/api_client.gd")
const Importer = preload("res://addons/3dfreeland/importer.gd")

const CACHE_ROOT := "user://3dfreeland_test_cache"
const EXPORT_DIR := "res://assets/3dfreeland"

var _passed := 0
var _failed := 0
var _lines := PackedStringArray()
var _report_path := ""


func _initialize() -> void:
	for arg in OS.get_cmdline_user_args():
		if arg.begins_with("--report="):
			_report_path = arg.substr(9)
	_run.call_deferred()


func _check(name: String, cond: bool, detail: String = "") -> void:
	var suffix := (" — " + detail) if detail != "" else ""
	if cond:
		_passed += 1
		print("[PASS] " + name + suffix)
		_lines.append("PASS | " + name + " | " + detail)
	else:
		_failed += 1
		print("[FAIL] " + name + suffix)
		_lines.append("FAIL | " + name + " | " + detail)


func _dir_remove(abs_path: String) -> void:
	if not DirAccess.dir_exists_absolute(abs_path):
		return
	for d in DirAccess.get_directories_at(abs_path):
		_dir_remove(abs_path.path_join(d))
	for f in DirAccess.get_files_at(abs_path):
		DirAccess.remove_absolute(abs_path.path_join(f))
	DirAccess.remove_absolute(abs_path)


func _write_report() -> void:
	var path := _report_path
	if path == "":
		path = "user://godot_addon_test_report.txt"
	var f := FileAccess.open(path, FileAccess.WRITE)
	if f != null:
		f.store_string("passed=%d failed=%d\n" % [_passed, _failed])
		f.store_string("\n".join(_lines) + "\n")
		f.close()
	print("REPORT: %s (passed=%d failed=%d)" % [path, _passed, _failed])


func _run() -> void:
	print("=== 3DFreeland Godot add-on headless test (Godot %s) ===" % Engine.get_version_info().get("string", "?"))

	# clean test cache + export dir
	_dir_remove(ProjectSettings.globalize_path(CACHE_ROOT))
	_dir_remove(ProjectSettings.globalize_path(EXPORT_DIR))

	# ---------------------------------------------------------------- T1 parse
	_check("T1 parse_catalog rejects empty text", ApiClient.parse_catalog("").is_empty())
	_check("T1 parse_catalog rejects non-JSON", ApiClient.parse_catalog("<html>404</html>").is_empty())
	_check("T1 parse_catalog rejects JSON array", ApiClient.parse_catalog("[1,2,3]").is_empty())
	_check("T1 parse_catalog rejects missing assets[]", ApiClient.parse_catalog("{\"name\":\"x\"}").is_empty())
	var sample_ok := ApiClient.parse_catalog("{\"name\":\"x\",\"assets\":[{\"id\":\"a\",\"titles\":{\"ko\":\"가\",\"en\":\"A\"}}]}")
	_check("T1 parse_catalog accepts minimal catalog", not sample_ok.is_empty() and (sample_ok.get("assets") as Array).size() == 1)

	# ------------------------------------------------------- T2 live API load
	var client: RefCounted = ApiClient.new()
	client.host = root
	client.cache_root = CACHE_ROOT
	var t0 := Time.get_ticks_msec()
	var state: Dictionary = await client.load_catalog(true, false, 40.0)
	var load_ms := Time.get_ticks_msec() - t0
	var count := int(state.get("count", 0))
	_check("T2 live catalog load (api/v1/assets.json)", str(state.get("source", "")) == "network" and count >= 250,
		"source=%s count=%d in %d ms" % [str(state.get("source", "")), count, load_ms])
	if str(state.get("source", "")) != "network":
		print("catalog error: ", state.get("error", ""))
		_write_report()
		quit(1)
		return
	var catalog: Dictionary = client.catalog
	var cats: Array = client.categories_of()
	_check("T2 categories parsed", cats.size() >= 5, "categories=%d" % cats.size())

	var cat_path := ProjectSettings.globalize_path(CACHE_ROOT).path_join("assets.json")
	var meta_path := ProjectSettings.globalize_path(CACHE_ROOT).path_join("assets.meta.json")
	_check("T3 catalog cache written to user://3dfreeland_cache/assets.json",
		FileAccess.file_exists(cat_path) and FileAccess.file_exists(meta_path) and FileAccess.get_file_as_string(cat_path).length() > 100000,
		"bytes=%d" % ApiClient.file_size(cat_path))
	var stats: Dictionary = client.cache_stats()
	_check("T3 cache_stats reports cached count", int(stats.get("count", 0)) == count, "count=%d" % int(stats.get("count", 0)))

	# ---------------------------------------------- T4 offline / failure cache
	var client_off: RefCounted = ApiClient.new()
	client_off.host = root
	client_off.cache_root = CACHE_ROOT
	var off_state: Dictionary = await client_off.load_catalog(true, true, 5.0)
	_check("T4 offline_only load falls back to cache", str(off_state.get("source", "")) == "cache" and int(off_state.get("count", 0)) == count,
		"source=%s count=%d" % [str(off_state.get("source", "")), int(off_state.get("count", 0))])
	var client_bad: RefCounted = ApiClient.new()
	client_bad.host = root
	client_bad.cache_root = CACHE_ROOT
	client_bad.api_url = "https://127.0.0.1:443/no-such-catalog.json"
	var bad_state: Dictionary = await client_bad.load_catalog(true, false, 5.0)
	_check("T4 network failure falls back to cache", str(bad_state.get("source", "")) == "cache" and int(bad_state.get("count", 0)) == count,
		"source=%s error=%s" % [str(bad_state.get("source", "")), str(bad_state.get("error", ""))])
	var client_sync: RefCounted = ApiClient.new()
	client_sync.host = root
	client_sync.cache_root = CACHE_ROOT
	var sync_state: Dictionary = client_sync.load_cached_catalog()
	_check("T4 synchronous cache-only read", int(sync_state.get("count", 0)) == count and str(sync_state.get("source", "")) == "cache")

	# ------------------------------------------------------------- T5 search
	var r_ko: Array = ApiClient.search_assets(catalog, "소파", "", "relevance", 100)
	var r_en: Array = ApiClient.search_assets(catalog, "sofa", "", "relevance", 100)
	_check("T5 Korean keyword search '소파'", r_ko.size() > 0, "hits=%d top=%s" % [r_ko.size(), str((r_ko[0] as Dictionary).get("id", "")) if r_ko.size() > 0 else "-"])
	_check("T5 English keyword search 'sofa'", r_en.size() > 0, "hits=%d top=%s" % [r_en.size(), str((r_en[0] as Dictionary).get("id", "")) if r_en.size() > 0 else "-"])
	var r_cnc: Array = ApiClient.search_assets(catalog, "CNC", "", "relevance", 100)
	_check("T5 keyword search 'CNC'", r_cnc.size() > 0, "hits=%d" % r_cnc.size())
	var r_multi: Array = ApiClient.search_assets(catalog, "원목 의자", "", "relevance", 100)
	var r_one: Array = ApiClient.search_assets(catalog, "원목", "", "relevance", 100)
	_check("T5 multi-token AND search narrows results", r_multi.size() > 0 and r_multi.size() <= r_one.size(),
		"'원목 의자'=%d <= '원목'=%d" % [r_multi.size(), r_one.size()])
	var r_none: Array = ApiClient.search_assets(catalog, "zzzz-no-such-asset-9999", "", "relevance", 100)
	_check("T5 unmatched keyword returns empty", r_none.size() == 0)
	var r_cat: Array = ApiClient.search_assets(catalog, "", "furniture", "relevance", 500)
	var cat_ok := r_cat.size() > 0
	for a in r_cat:
		if str(ApiClient._dict_of((a as Dictionary).get("category")).get("id", "")) != "furniture":
			cat_ok = false
	_check("T5 category filter 'furniture'", cat_ok, "count=%d" % r_cat.size())
	var r_cat_ko: Array = ApiClient.search_assets(catalog, "", "가구", "relevance", 500)
	_check("T5 category filter accepts Korean name '가구'", r_cat_ko.size() == r_cat.size(), "count=%d" % r_cat_ko.size())

	var r_asc: Array = ApiClient.search_assets(catalog, "", "", "triangles_asc", 0)
	var asc_ok := r_asc.size() == count
	for i in range(1, r_asc.size()):
		var t_prev := int(ApiClient._dict_of((r_asc[i - 1] as Dictionary).get("specs")).get("triangles", 0))
		var t_cur := int(ApiClient._dict_of((r_asc[i] as Dictionary).get("specs")).get("triangles", 0))
		if t_cur < t_prev:
			asc_ok = false
			break
	_check("T5 sort triangles_asc is monotonic", asc_ok, "n=%d min=%d max=%d" % [r_asc.size(), int(ApiClient._dict_of((r_asc[0] as Dictionary).get("specs")).get("triangles", 0)) if r_asc.size() > 0 else 0, int(ApiClient._dict_of((r_asc[r_asc.size() - 1] as Dictionary).get("specs")).get("triangles", 0)) if r_asc.size() > 0 else 0])
	var r_desc: Array = ApiClient.search_assets(catalog, "", "", "triangles_desc", 0)
	var desc_ok := r_desc.size() == count
	for i in range(1, r_desc.size()):
		var t_prev2 := int(ApiClient._dict_of((r_desc[i - 1] as Dictionary).get("specs")).get("triangles", 0))
		var t_cur2 := int(ApiClient._dict_of((r_desc[i] as Dictionary).get("specs")).get("triangles", 0))
		if t_cur2 > t_prev2:
			desc_ok = false
			break
	_check("T5 sort triangles_desc is monotonic", desc_ok)
	var r_lim: Array = ApiClient.search_assets(catalog, "", "", "relevance", 5)
	_check("T5 limit honoured", r_lim.size() == 5 and int(ApiClient._dict_of((r_lim[0] as Dictionary).get("specs")).get("triangles", 0)) >= int(ApiClient._dict_of((r_lim[4] as Dictionary).get("specs")).get("triangles", 0)))
	var r_new: Array = ApiClient.search_assets(catalog, "", "", "newest", 10)
	var newest_ok := r_new.size() == 10
	for i in range(1, r_new.size()):
		if str((r_new[i - 1] as Dictionary).get("updated_at", "")) < str((r_new[i] as Dictionary).get("updated_at", "")):
			newest_ok = false
	_check("T5 sort newest", newest_ok, "top=%s" % str((r_new[0] as Dictionary).get("updated_at", "")) if r_new.size() > 0 else "-")

	# ------------------------------------------ T6 summary + GLB candidates
	var release_assets: Array = []
	var web_only_assets: Array = []
	for a in ApiClient._array_of(catalog.get("assets")):
		if typeof(a) != TYPE_DICTIONARY:
			continue
		var d: Dictionary = a
		var g: Dictionary = ApiClient.pick_glb(d)
		if g.is_empty():
			continue
		if str(g.get("source", "")) == "github_release" and str(g.get("sha256", "")) != "" and int(g.get("bytes", 0)) > 0:
			release_assets.append(d)
		elif str(g.get("source", "")) == "web_glb":
			web_only_assets.append(d)
	release_assets.sort_custom(func(x, y): return int(ApiClient.pick_glb(x).get("bytes", 0)) < int(ApiClient.pick_glb(y).get("bytes", 0)))
	web_only_assets.sort_custom(func(x, y): return int(ApiClient.pick_glb(x).get("bytes", 0)) < int(ApiClient.pick_glb(y).get("bytes", 0)))
	_check("T6 GLB sources available", release_assets.size() > 0 and web_only_assets.size() > 0,
		"github_release=%d web_glb_only=%d" % [release_assets.size(), web_only_assets.size()])
	if release_assets.is_empty():
		_write_report()
		quit(1)
		return

	# prefer an asset with the CC BY 4.0 license for the import test
	var test_asset: Dictionary = release_assets[0]
	for a2 in release_assets:
		var lic := ApiClient._dict_of((a2 as Dictionary).get("license"))
		if str(lic.get("id", "")) == "CC BY 4.0":
			test_asset = a2
			break
	var test_id := str(test_asset.get("id", ""))
	var test_glb: Dictionary = ApiClient.pick_glb(test_asset)
	var summary: Dictionary = ApiClient.asset_summary(test_asset)
	_check("T6 asset_summary fields", int(summary.get("triangles", 0)) > 0 and (summary.get("dimensions", Vector3.ZERO) as Vector3) != Vector3.ZERO and str(summary.get("license_id", "")) != "" and str(summary.get("page_url", "")).begins_with("http") and bool(summary.get("has_glb", false)),
		"%s tris=%d dims=%s license=%s seq=%s" % [test_id, int(summary.get("triangles", 0)), str(summary.get("dimensions", Vector3.ZERO)), str(summary.get("license_id", "")), str(summary.get("category_ko", ""))])
	_check("T6 formats list includes GLB", (summary.get("formats", []) as Array).has("GLB"))
	_check("T6 pick_glb picks GitHub Release original with sha256+bytes",
		str(test_glb.get("source", "")) == "github_release" and str(test_glb.get("sha256", "")).length() == 64 and str(test_glb.get("url", "")).find("github.com") >= 0,
		"bytes=%d sha=%s" % [int(test_glb.get("bytes", 0)), str(test_glb.get("sha256", "")).substr(0, 12)])
	var web_asset: Dictionary = web_only_assets[0]
	var web_glb: Dictionary = ApiClient.pick_glb(web_asset)
	_check("T6 pick_glb falls back to web_glb_url with size from specs.web_glb_bytes",
		str(web_glb.get("source", "")) == "web_glb" and int(web_glb.get("bytes", 0)) > 0 and str(web_glb.get("sha256", "")) == "",
		"%s bytes=%d" % [str(web_asset.get("id", "")), int(web_glb.get("bytes", 0))])

	# --------------------------------------------------------- T7 thumbnails
	var thumb_tex: Texture2D = await client.fetch_thumbnail(test_asset, 30.0)
	var thumb_path := ProjectSettings.globalize_path(CACHE_ROOT).path_join("thumbnails").path_join(ApiClient.safe_name(test_id) + ".img")
	_check("T7 thumbnail downloaded as Texture2D", thumb_tex != null and thumb_tex.get_width() > 0,
		"%dx%d" % [thumb_tex.get_width() if thumb_tex != null else 0, thumb_tex.get_height() if thumb_tex != null else 0])
	_check("T7 thumbnail cached in user:// cache", FileAccess.file_exists(thumb_path) and ApiClient.file_size(thumb_path) > 1000,
		"bytes=%d" % ApiClient.file_size(thumb_path))
	var t_thumb0 := Time.get_ticks_msec()
	var thumb_tex2: Texture2D = await client.fetch_thumbnail(test_asset, 30.0)
	_check("T7 thumbnail second call served from cache", thumb_tex2 != null and (Time.get_ticks_msec() - t_thumb0) < 500,
		"%d ms" % (Time.get_ticks_msec() - t_thumb0))

	# ------------------------------------------------- T8 GLB download (release)
	var t_dl0 := Time.get_ticks_msec()
	var dl: Dictionary = await client.download_glb(test_asset, EXPORT_DIR, 300.0)
	var dl_ms := Time.get_ticks_msec() - t_dl0
	var res_path := str(dl.get("path", ""))
	var abs_glb := ProjectSettings.globalize_path(res_path)
	_check("T8 download_glb ok (GitHub Release original)", bool(dl.get("ok", false)) and res_path == "res://assets/3dfreeland/%s.glb" % test_id and FileAccess.file_exists(res_path),
		"path=%s %d B in %d ms" % [res_path, int(dl.get("bytes", 0)), dl_ms])
	_check("T8 downloaded size matches catalog", ApiClient.file_size(res_path) == int(test_glb.get("bytes", 0)) and int(dl.get("bytes", 0)) == int(test_glb.get("bytes", 0)),
		"%d == %d" % [ApiClient.file_size(res_path), int(test_glb.get("bytes", 0))])
	var actual_sha := FileAccess.get_sha256(res_path)
	_check("T8 downloaded SHA-256 matches catalog", actual_sha.to_lower() == str(test_glb.get("sha256", "")).to_lower() and str(dl.get("sha256", "")) == actual_sha,
		"sha256=%s" % actual_sha.substr(0, 16))
	var verify_meta := ProjectSettings.globalize_path(CACHE_ROOT).path_join("glb_verify").path_join(ApiClient.safe_name(test_id) + ".json")
	_check("T8 verification record saved (user:// cache)", FileAccess.file_exists(verify_meta))
	var dl2: Dictionary = await client.download_glb(test_asset, EXPORT_DIR, 300.0)
	_check("T8 second download reuses verified file (no re-download)", bool(dl2.get("ok", false)) and bool(dl2.get("cached", false)) and str(dl2.get("sha256", "")) == actual_sha)
	_check("T8 verify_glb_file rejects wrong size", not client.verify_glb_file(res_path, int(test_glb.get("bytes", 0)) + 1, str(test_glb.get("sha256", ""))))
	_check("T8 verify_glb_file rejects wrong SHA-256", not client.verify_glb_file(res_path, int(test_glb.get("bytes", 0)), "0".repeat(64)))

	# ------------------------------------------------- T9 GLB download (web_glb)
	var web_id := str(web_asset.get("id", ""))
	var web_dl: Dictionary = await client.download_glb(web_asset, EXPORT_DIR, 300.0)
	var web_path := str(web_dl.get("path", ""))
	var web_sha := FileAccess.get_sha256(web_path) if FileAccess.file_exists(web_path) else ""
	_check("T9 download_glb ok (web GLB, size-verified, SHA-256 recorded)", bool(web_dl.get("ok", false)) and web_path == "res://assets/3dfreeland/%s.glb" % web_id and ApiClient.file_size(web_path) == int(web_glb.get("bytes", 0)),
		"%s %d B sha=%s" % [web_path, int(web_dl.get("bytes", 0)), web_sha.substr(0, 12)])
	_check("T9 web GLB SHA-256 recorded and re-verified on cache hit", str(web_dl.get("sha256", "")) == web_sha and web_sha.length() == 64 and client.verify_glb_file(web_path, int(web_glb.get("bytes", 0)), "", web_id))
	var web_dl2: Dictionary = await client.download_glb(web_asset, EXPORT_DIR, 300.0)
	_check("T9 web GLB second call served from verified cache", bool(web_dl2.get("ok", false)) and bool(web_dl2.get("cached", false)))

	# ------------------------------------ T10 GLB → scene → holder placement
	var doc := GLTFDocument.new()
	var gltf_state := GLTFState.new()
	var err_load := doc.append_from_file(abs_glb, gltf_state)
	var generated: Node = null
	if err_load == OK:
		generated = doc.generate_scene(gltf_state)
	_check("T10 GLTFDocument parses downloaded GLB into a scene", err_load == OK and generated != null and generated is Node3D,
		"err=%d root=%s" % [err_load, str(generated.get_class()) if generated != null else "null"])
	if generated != null:
		_set_owner_recursive(generated, generated)
		var packed := PackedScene.new()
		var err_pack := packed.pack(generated)
		_check("T10 PackedScene rebuilt from imported GLB", err_pack == OK)
		var holder: Node3D = Importer.build_holder(test_asset, summary, dl, res_path, packed, true, true)
		_check("T10 build_holder creates Node3D holder with mesh child", holder != null and holder is Node3D and holder.get_child_count() == 1 and _count_meshes(holder) > 0,
			"holder=%s meshes=%d" % [str(holder.name) if holder != null else "null", _count_meshes(holder) if holder != null else 0])
		if holder != null:
			var aabb_after := Importer.collect_aabb(holder)
			var valid := bool(aabb_after.get("valid", false))
			var ab: AABB = aabb_after["aabb"] if valid else AABB()
			var min_y := ab.position.y
			var cx := ab.position.x + ab.size.x * 0.5
			var cz := ab.position.z + ab.size.z * 0.5
			_check("T10 floor aligned to y=0 (Godot Y-up)", valid and absf(min_y) < 0.01, "min_y=%.5f" % min_y)
			_check("T10 footprint centred on x=0 / z=0", valid and absf(cx) < 0.01 and absf(cz) < 0.01, "center_x=%.5f center_z=%.5f" % [cx, cz])
			_check("T10 AABB size is non-zero (dims %.2f x %.2f x %.2f m)" % [ab.size.x, ab.size.z, ab.size.y], ab.size.x > 0.0 and ab.size.y > 0.0 and ab.size.z > 0.0)
			_check("T10 metadata df_asset_id recorded", str(holder.get_meta("df_asset_id", "")) == test_id)
			_check("T10 metadata df_license / df_attribution / df_source_url recorded",
				str(holder.get_meta("df_license", "")) == str(summary.get("license_id", "")) and str(holder.get_meta("df_attribution", "")).find("3DFreeland") >= 0 and str(holder.get_meta("df_source_url", "")).begins_with("http"),
				"license=%s attr=%s" % [str(holder.get_meta("df_license", "")), str(holder.get_meta("df_attribution", ""))])
			_check("T10 metadata df_glb_path / df_glb_sha256 / df_triangles recorded",
				str(holder.get_meta("df_glb_path", "")) == res_path and str(holder.get_meta("df_glb_sha256", "")) == actual_sha and int(holder.get_meta("df_triangles", 0)) > 0,
				"tris=%d sha=%s" % [int(holder.get_meta("df_triangles", 0)), str(holder.get_meta("df_glb_sha256", "")).substr(0, 12)])
			var meta_keys_ok := true
			for k in Importer.META_KEYS:
				if not holder.has_meta(k):
					meta_keys_ok = false
			_check("T10 all %d metadata keys present" % Importer.META_KEYS.size(), meta_keys_ok)
			# align_floor = false keeps original origin offset
			var holder2: Node3D = Importer.build_holder(test_asset, summary, dl, res_path, packed, false, false)
			var aabb2: Dictionary = Importer.collect_aabb(holder2)
			_check("T10 align_floor=false leaves asset at its original origin", bool(aabb2.get("valid", false)) and (holder2.get_child(0) as Node3D).position == Vector3.ZERO)
			holder.free()
			holder2.free()
		generated.free()

	# web GLB (Draco) runtime load check — informational
	var web_doc := GLTFDocument.new()
	var web_state := GLTFState.new()
	var web_err := web_doc.append_from_file(ProjectSettings.globalize_path(web_path), web_state)
	var web_node: Node = null
	if web_err == OK:
		web_node = web_doc.generate_scene(web_state)
	_check("T10 web GLB (Draco) parses via GLTFDocument", web_err == OK and web_node != null,
		"web asset=%s err=%d" % [web_id, web_err])
	if web_node != null:
		web_node.free()

	# ----------------------------------------------------------------- summary
	print("=== RESULT: %d passed, %d failed ===" % [_passed, _failed])
	_write_report()
	quit(0 if _failed == 0 else 1)


func _set_owner_recursive(node: Node, owner_node: Node) -> void:
	for c in node.get_children():
		c.owner = owner_node
		_set_owner_recursive(c, owner_node)


func _count_meshes(node: Node) -> int:
	var n := 0
	if node is MeshInstance3D:
		n += 1
	for c in node.get_children():
		n += _count_meshes(c)
	return n
