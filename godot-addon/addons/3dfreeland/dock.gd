@tool
extends Control
## 3DFreeland dock — search the free 3D asset catalog and import GLB files into
## the currently edited 3D scene with one click.
##
## The whole UI is built in code here; dock.tscn is just a full-rect Control
## with this script attached, so the dock keeps working across Godot 4.x
## versions without depending on a specific scene format.

const ApiClient = preload("res://addons/3dfreeland/api_client.gd")
const Importer = preload("res://addons/3dfreeland/importer.gd")

const SORT_OPTIONS := [
	["relevance", "관련도순"],
	["triangles_asc", "삼각형 적은 순"],
	["triangles_desc", "삼각형 많은 순"],
	["name", "이름순"],
	["quality", "품질 점수순"],
	["newest", "최신순"],
]

var editor_plugin: Variant = null
var client: RefCounted = null

var _search_edit: LineEdit = null
var _category_option: OptionButton = null
var _sort_option: OptionButton = null
var _refresh_button: Button = null
var _offline_check: CheckBox = null
var _status_label: Label = null
var _count_label: Label = null
var _list: ItemList = null
var _thumb: TextureRect = null
var _detail_title: Label = null
var _detail_meta: Label = null
var _detail_license: Label = null
var _page_button: LinkButton = null
var _align_floor_check: CheckBox = null
var _placement_option: OptionButton = null
var _import_button: Button = null
var _import_progress: ProgressBar = null
var _import_status: Label = null

var _category_ids: Array = []
var _results: Array = []
var _selected_asset: Dictionary = {}
var _selected_has_glb: bool = false
var _page_url: String = ""
var _thumb_serial: int = 0
var _importing: bool = false
var _ui_built: bool = false


# ===========================================================================
#  Lifecycle
# ===========================================================================
func _ready() -> void:
	_build_ui()
	client = ApiClient.new()
	client.host = self
	client.catalog_loaded.connect(_on_catalog_loaded)
	client.catalog_failed.connect(_on_catalog_failed)
	client.thumbnail_ready.connect(_on_thumbnail_ready)
	client.download_progress.connect(_on_download_progress)
	var cached: Dictionary = client.load_cached_catalog()
	var cached_count := int(cached.get("count", 0))
	if cached_count > 0:
		_apply_catalog("cache")
		_set_status("오프라인 캐시 %d종 표시 중…" % cached_count)
	else:
		_set_status("카탈로그 대기 중…")
	call_deferred("_auto_refresh")


## Loads the live catalog once when the dock opens (falls back to cache).
func _auto_refresh() -> void:
	if client == null or not is_inside_tree():
		return
	_refresh_button.disabled = true
	if int(client.get_state().get("count", 0)) == 0:
		_set_status("카탈로그 불러오는 중…")
	await client.load_catalog(true, _offline_check.button_pressed)
	if is_instance_valid(self):
		_refresh_button.disabled = false


# ===========================================================================
#  UI construction
# ===========================================================================
func _build_ui() -> void:
	if _ui_built:
		return
	_ui_built = true

	var margin := MarginContainer.new()
	margin.name = "Margin"
	add_child(margin)
	margin.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	margin.add_theme_constant_override("margin_left", 6)
	margin.add_theme_constant_override("margin_right", 6)
	margin.add_theme_constant_override("margin_top", 6)
	margin.add_theme_constant_override("margin_bottom", 6)

	var vbox := VBoxContainer.new()
	vbox.name = "Main"
	vbox.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	vbox.size_flags_vertical = Control.SIZE_EXPAND_FILL
	vbox.add_theme_constant_override("separation", 4)
	margin.add_child(vbox)

	# --- header ---
	var header := HBoxContainer.new()
	vbox.add_child(header)
	var title := Label.new()
	title.text = "3DFreeland 무료 3D 에셋"
	title.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	title.add_theme_font_size_override("font_size", 14)
	header.add_child(title)
	_refresh_button = Button.new()
	_refresh_button.text = "새로고침"
	_refresh_button.tooltip_text = "api/v1/assets.json 최신 카탈로그를 내려받습니다 (실패 시 오프라인 캐시 사용)"
	_refresh_button.pressed.connect(_on_refresh_pressed)
	header.add_child(_refresh_button)

	# --- search ---
	_search_edit = LineEdit.new()
	_search_edit.placeholder_text = "검색 (한/영): 소파, sofa, CNC …"
	_search_edit.clear_button_enabled = true
	_search_edit.tooltip_text = "여러 단어는 모두 포함(AND)으로 검색합니다"
	_search_edit.text_changed.connect(_on_search_changed)
	vbox.add_child(_search_edit)

	# --- category + sort ---
	var filters := HBoxContainer.new()
	vbox.add_child(filters)
	_category_option = OptionButton.new()
	_category_option.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_category_option.tooltip_text = "카테고리 필터"
	_category_option.item_selected.connect(_on_filter_changed)
	filters.add_child(_category_option)
	_sort_option = OptionButton.new()
	_sort_option.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_sort_option.tooltip_text = "정렬 기준"
	for opt in SORT_OPTIONS:
		_sort_option.add_item(str(opt[1]))
	_sort_option.select(0)
	_sort_option.item_selected.connect(_on_filter_changed)
	filters.add_child(_sort_option)

	# --- offline / status ---
	var status_row := HBoxContainer.new()
	vbox.add_child(status_row)
	_offline_check = CheckBox.new()
	_offline_check.text = "오프라인 캐시만"
	_offline_check.tooltip_text = "네트워크 조회 없이 user://3dfreeland_cache/ 캐시만 사용합니다"
	_offline_check.toggled.connect(_on_offline_toggled)
	status_row.add_child(_offline_check)
	_status_label = Label.new()
	_status_label.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_status_label.clip_text = true
	_status_label.add_theme_font_size_override("font_size", 11)
	status_row.add_child(_status_label)

	_count_label = Label.new()
	_count_label.add_theme_font_size_override("font_size", 11)
	vbox.add_child(_count_label)

	# --- results ---
	_list = ItemList.new()
	_list.name = "Results"
	_list.custom_minimum_size = Vector2(0, 130)
	_list.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_list.size_flags_vertical = Control.SIZE_EXPAND_FILL
	_list.size_flags_stretch_ratio = 1.0
	_list.select_mode = ItemList.SELECT_SINGLE
	_list.allow_reselect = true
	_list.item_selected.connect(_on_item_selected)
	vbox.add_child(_list)

	vbox.add_child(HSeparator.new())

	# --- detail ---
	var scroll := ScrollContainer.new()
	scroll.name = "DetailScroll"
	scroll.custom_minimum_size = Vector2(0, 240)
	scroll.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
	scroll.size_flags_stretch_ratio = 1.6
	scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	vbox.add_child(scroll)

	var detail := VBoxContainer.new()
	detail.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	detail.add_theme_constant_override("separation", 4)
	scroll.add_child(detail)

	_thumb = TextureRect.new()
	_thumb.custom_minimum_size = Vector2(0, 150)
	_thumb.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_thumb.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	_thumb.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
	detail.add_child(_thumb)

	_detail_title = Label.new()
	_detail_title.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_detail_title.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_detail_title.add_theme_font_size_override("font_size", 13)
	detail.add_child(_detail_title)

	_detail_meta = Label.new()
	_detail_meta.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_detail_meta.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_detail_meta.add_theme_font_size_override("font_size", 11)
	detail.add_child(_detail_meta)

	_detail_license = Label.new()
	_detail_license.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_detail_license.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_detail_license.add_theme_font_size_override("font_size", 11)
	detail.add_child(_detail_license)

	_page_button = LinkButton.new()
	_page_button.text = "3DFreeland 에셋 페이지 열기 ↗"
	_page_button.disabled = true
	_page_button.pressed.connect(_on_open_page_pressed)
	detail.add_child(_page_button)

	var options_row := HBoxContainer.new()
	detail.add_child(options_row)
	_align_floor_check = CheckBox.new()
	_align_floor_check.text = "바닥 y=0 정렬"
	_align_floor_check.button_pressed = true
	_align_floor_check.tooltip_text = "에셋 바닥을 y=0에 맞추고 가로·세로 중심을 노드 원점에 맞춥니다"
	options_row.add_child(_align_floor_check)
	_placement_option = OptionButton.new()
	_placement_option.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_placement_option.tooltip_text = "에셋을 배치할 위치"
	_placement_option.add_item("씬 원점에 배치")
	_placement_option.add_item("선택한 노드 위치에 배치")
	_placement_option.select(0)
	options_row.add_child(_placement_option)

	_import_button = Button.new()
	_import_button.text = "원클릭 임포트 (GLB → 씬 배치)"
	_import_button.disabled = true
	_import_button.pressed.connect(_on_import_pressed)
	detail.add_child(_import_button)

	_import_progress = ProgressBar.new()
	_import_progress.max_value = 1.0
	_import_progress.step = 0.001
	_import_progress.value = 0.0
	_import_progress.show_percentage = false
	_import_progress.custom_minimum_size = Vector2(0, 6)
	detail.add_child(_import_progress)

	_import_status = Label.new()
	_import_status.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_import_status.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_import_status.add_theme_font_size_override("font_size", 11)
	detail.add_child(_import_status)

	_refresh_categories()


# ===========================================================================
#  Catalog handling
# ===========================================================================
func _on_catalog_loaded(source: String, count: int) -> void:
	print("[3DFreeland] catalog loaded: %d assets (source: %s)" % [count, source])
	_apply_catalog(source)


func _on_catalog_failed(message: String) -> void:
	print("[3DFreeland] catalog load failed: %s" % message)
	_set_status("불러오기 실패: %s" % message)


func _apply_catalog(source: String) -> void:
	if client == null:
		return
	_refresh_categories()
	_run_search()
	var count := int(client.get_state().get("count", 0))
	if source == "network":
		_set_status("실시간 API · %s" % _short_time(str(client.catalog_fetched_at)))
	elif source == "cache":
		var fetched := str(client.catalog_fetched_at)
		_set_status("오프라인 캐시 · %s" % (_short_time(fetched) if fetched != "" else "저장됨"))
	_count_label.text = "카탈로그 %s종" % _fmt_int(count)


func _short_time(iso: String) -> String:
	if iso.length() >= 16:
		return iso.substr(0, 16).replace("T", " ")
	return iso


func _refresh_categories() -> void:
	var prev_id := ""
	var prev_idx := _category_option.selected
	if prev_idx >= 0 and prev_idx < _category_ids.size():
		prev_id = str(_category_ids[prev_idx])
	_category_option.clear()
	_category_ids.clear()
	_category_option.add_item("전체 분류")
	_category_ids.append("")
	if client != null:
		for item in client.categories_of():
			if typeof(item) != TYPE_DICTIONARY:
				continue
			var d: Dictionary = item
			var ko := str(d.get("ko", d.get("en", "")))
			var en := str(d.get("en", ""))
			var label := "%s (%s)" % [ko, _fmt_int(int(d.get("count", 0)))]
			if en != "" and en != ko:
				label = "%s · %s (%s)" % [ko, en, _fmt_int(int(d.get("count", 0)))]
			_category_option.add_item(label)
			_category_ids.append(str(d.get("id", "")))
	var new_idx := 0
	if prev_id != "":
		for i in range(_category_ids.size()):
			if str(_category_ids[i]) == prev_id:
				new_idx = i
				break
	_category_option.select(new_idx)


# ===========================================================================
#  Search + result list
# ===========================================================================
func _on_refresh_pressed() -> void:
	if client == null:
		return
	_refresh_button.disabled = true
	_set_status("카탈로그 불러오는 중…")
	await client.load_catalog(true, _offline_check.button_pressed)
	if is_instance_valid(self):
		_refresh_button.disabled = false


func _on_search_changed(_new_text: String) -> void:
	_run_search()


func _on_filter_changed(_index: int) -> void:
	_run_search()


func _on_offline_toggled(_pressed: bool) -> void:
	if client != null:
		client.offline_only = _offline_check.button_pressed


func _run_search() -> void:
	if client == null or _list == null:
		return
	var keep_id := str(_selected_asset.get("id", ""))
	var cat_id := ""
	if _category_option.selected >= 0 and _category_option.selected < _category_ids.size():
		cat_id = str(_category_ids[_category_option.selected])
	var sort_mode := "relevance"
	if _sort_option.selected >= 0 and _sort_option.selected < SORT_OPTIONS.size():
		sort_mode = str(SORT_OPTIONS[_sort_option.selected][0])
	_results = client.search_assets(client.catalog, _search_edit.text, cat_id, sort_mode, 300)
	_list.clear()
	var selected_index := -1
	for i in range(_results.size()):
		var asset: Dictionary = _results[i]
		var s: Dictionary = ApiClient.asset_summary(asset)
		var ko := str(s.get("title_ko", ""))
		var en := str(s.get("title_en", ""))
		var label := ko if ko != "" else en
		if ko != "" and en != "":
			label = "%s — %s" % [ko, en]
		var idx := _list.add_item(label)
		var tip := "%s\n%d tris · %s" % [str(s.get("id", "")), int(s.get("triangles", 0)), str(s.get("category_ko", ""))]
		_list.set_item_tooltip(idx, tip)
		if keep_id != "" and str(s.get("id", "")) == keep_id:
			selected_index = idx
	if _results.is_empty():
		_selected_asset = {}
		_selected_has_glb = false
		_clear_detail("검색 결과가 없습니다. 다른 키워드나 분류를 선택해 보세요.")
		_count_label.text = "검색 결과 0종 · 카탈로그 %s종" % _fmt_int(int(client.get_state().get("count", 0)))
		return
	_count_label.text = "검색 결과 %s종 · 카탈로그 %s종" % [_fmt_int(_results.size()), _fmt_int(int(client.get_state().get("count", 0)))]
	if selected_index < 0:
		selected_index = 0
	_list.select(selected_index)
	_on_item_selected(selected_index)


func _on_item_selected(index: int) -> void:
	if index < 0 or index >= _results.size():
		return
	var asset: Dictionary = _results[index]
	_selected_asset = asset
	_show_asset(asset)


func _clear_detail(message: String) -> void:
	_thumb.texture = null
	_detail_title.text = message
	_detail_meta.text = ""
	_detail_license.text = ""
	_page_button.disabled = true
	_page_url = ""
	_import_button.disabled = true


func _show_asset(asset: Dictionary) -> void:
	var s: Dictionary = ApiClient.asset_summary(asset)
	var ko := str(s.get("title_ko", ""))
	var en := str(s.get("title_en", ""))
	if ko != "" and en != "" and ko != en:
		_detail_title.text = "%s\n%s" % [ko, en]
	elif ko != "":
		_detail_title.text = ko
	else:
		_detail_title.text = en

	var lines := PackedStringArray()
	lines.append("분류: %s (%s)" % [str(s.get("category_ko", "")), str(s.get("category_en", ""))])
	var mesh_part := ""
	var meshes := int(s.get("meshes", 0))
	var materials := int(s.get("materials", 0))
	if meshes > 0:
		mesh_part += " · 메시 %s" % _fmt_int(meshes)
	if materials > 0:
		mesh_part += " · 재질 %s" % _fmt_int(materials)
	lines.append("삼각형: %s%s" % [_fmt_int(int(s.get("triangles", 0))), mesh_part])
	var dims: Vector3 = s.get("dimensions", Vector3.ZERO)
	if dims != Vector3.ZERO:
		lines.append("크기: %.2f × %.2f × %.2f m (가로 × 깊이 × 높이)" % [dims.x, dims.y, dims.z])
	var tex := str(s.get("texture_resolution", "-"))
	var tex_sets := int(s.get("texture_sets_count", 0))
	if tex_sets > 0:
		tex += " · %d세트" % tex_sets
	lines.append("텍스처: %s" % tex)
	var fmts: Array = s.get("formats", [])
	if fmts.size() > 0:
		lines.append("포맷: %s" % " · ".join(PackedStringArray(fmts)))
	if s.get("quality", null) != null:
		lines.append("품질 점수: %d/100" % int(s.get("quality", 0)))
	lines.append("갱신일: %s" % str(s.get("updated_at", "")))
	_detail_meta.text = "\n".join(lines)

	var lic_id := str(s.get("license_id", "CC BY 4.0"))
	var author := str(s.get("author", "최건주 (3DFreeland)"))
	if lic_id == "CC BY 4.0":
		_detail_license.text = "라이선스: CC BY 4.0 — 상업 이용·개작·재배포 가능, 출처 표시 필요\n제작: %s · 출처: 3DFreeland (hanpan-rest-arcade.blogspot.com)" % author
	else:
		_detail_license.text = "라이선스: %s — 사용 전 원 라이선스 조건을 확인하세요\n제작: %s · 출처: 3DFreeland" % [lic_id, author]

	_page_url = str(s.get("page_url", ""))
	_page_button.disabled = _page_url == ""
	_selected_has_glb = bool(s.get("has_glb", false))
	_import_button.disabled = _importing or not _selected_has_glb
	if not _selected_has_glb:
		_import_status.text = "이 에셋은 다운로드 가능한 GLB가 없습니다."
	_request_thumbnail(asset)


func _request_thumbnail(asset: Dictionary) -> void:
	_thumb_serial += 1
	var serial := _thumb_serial
	_thumb.texture = null
	var tex: Texture2D = await client.fetch_thumbnail(asset)
	if not is_instance_valid(self) or serial != _thumb_serial:
		return
	if tex != null:
		_thumb.texture = tex


func _on_thumbnail_ready(asset_id: String, texture: Texture2D) -> void:
	if texture != null and not _selected_asset.is_empty() and asset_id == str(_selected_asset.get("id", "")):
		if _thumb != null and _thumb.texture == null:
			_thumb.texture = texture


func _on_open_page_pressed() -> void:
	if _page_url != "":
		OS.shell_open(_page_url)


# ===========================================================================
#  One-click import
# ===========================================================================
func _get_edited_scene() -> Node:
	if not Engine.is_editor_hint():
		return null
	return EditorInterface.get_edited_scene_root()


func _on_import_pressed() -> void:
	if _importing or client == null:
		return
	if _selected_asset.is_empty():
		_set_import_status("먼저 목록에서 에셋을 선택하세요.")
		return
	if not _selected_has_glb:
		_set_import_status("이 에셋은 다운로드 가능한 GLB가 없습니다.")
		return
	var edited_root: Node = _get_edited_scene()
	if edited_root == null:
		_set_import_status("열린 씬이 없습니다. 먼저 3D 씬을 연 뒤 다시 시도하세요.")
		return

	_importing = true
	_import_button.disabled = true
	_import_progress.value = 0.0
	var asset: Dictionary = _selected_asset.duplicate()
	var summary: Dictionary = ApiClient.asset_summary(asset)
	var title := str(summary.get("title_ko", ""))
	if title == "":
		title = str(summary.get("title_en", ""))
	_set_import_status("다운로드 중: %s" % title)

	# 1) download + verify + save to res://assets/3dfreeland/<id>.glb
	var glb_result: Dictionary = await client.download_glb(asset, ApiClient.EXPORT_DIR, 300.0)
	if not bool(glb_result.get("ok", false)):
		_set_import_status("다운로드 실패: %s" % str(glb_result.get("error", "알 수 없는 오류")))
		_finish_import()
		return
	var res_path := str(glb_result.get("path", ""))
	var sha := str(glb_result.get("sha256", ""))
	_import_progress.value = 1.0
	_set_import_status("GLB 저장·검증 완료 (%s · SHA-256 %s…) · 씬 임포트 대기 중…" % [ApiClient.format_bytes(int(glb_result.get("bytes", 0))), sha.substr(0, 12)])

	# 2) make the editor import the new GLB, then wait for the PackedScene
	var fs: EditorFileSystem = null
	if Engine.is_editor_hint():
		fs = EditorInterface.get_resource_filesystem()
	if fs != null:
		if fs.has_method("scan"):
			fs.scan()
		elif fs.has_method("update_file"):
			fs.update_file(res_path)
	var packed: PackedScene = await _wait_for_packed_scene(res_path, fs)
	if packed == null:
		_set_import_status("파일은 저장됐지만 에디터 임포트 대기 시간이 초과됐습니다.\n경로: %s\n잠시 뒤 다시 임포트를 누르면 바로 배치됩니다." % res_path)
		_finish_import()
		return

	# 3) build the holder (floor y=0, centre x/z=0, metadata) and add to the scene
	edited_root = _get_edited_scene()
	if edited_root == null:
		_set_import_status("씬이 닫혀 배치하지 못했습니다. 파일: %s" % res_path)
		_finish_import()
		return
	var align_floor := _align_floor_check.button_pressed
	var holder: Node3D = Importer.build_holder(asset, summary, glb_result, res_path, packed, align_floor, true)
	if holder == null:
		_set_import_status("GLB 장면을 만들지 못했습니다: %s" % res_path)
		_finish_import()
		return
	holder.name = _unique_child_name(edited_root, holder.name)
	var anchor_info := _compute_anchor(edited_root)
	holder.position = anchor_info["position"] as Vector3

	var added := _add_node_with_undo(edited_root, holder)
	if not added:
		holder.free()
		_set_import_status("씬에 노드를 추가하지 못했습니다.")
		_finish_import()
		return
	if Engine.is_editor_hint():
		var sel: EditorSelection = EditorInterface.get_selection()
		if sel != null:
			sel.clear()
			sel.add_node(holder)
	print("[3DFreeland] imported '%s' → %s (holder '%s', anchor %s, floor_y_zero=%s)" % [str(asset.get("id", "")), res_path, holder.name, str(anchor_info["label"]), str(align_floor)])
	_set_import_status("임포트 완료: %s → %s (%s)" % [title, str(anchor_info["label"]), res_path])
	_finish_import()


func _finish_import() -> void:
	_importing = false
	if is_instance_valid(self) and _import_button != null:
		_import_button.disabled = _selected_asset.is_empty() or not _selected_has_glb


func _wait_for_packed_scene(res_path: String, fs: EditorFileSystem) -> PackedScene:
	var deadline_ms := Time.get_ticks_msec() + 20000
	var retry_ms := Time.get_ticks_msec() + 2000
	var did_update := false
	var tree := get_tree()
	while Time.get_ticks_msec() < deadline_ms:
		if ResourceLoader.exists(res_path):
			var loaded: Resource = ResourceLoader.load(res_path, "PackedScene", ResourceLoader.CACHE_MODE_REPLACE)
			if loaded is PackedScene:
				return loaded as PackedScene
		if not did_update and Time.get_ticks_msec() >= retry_ms and fs != null:
			did_update = true
			if fs.has_method("update_file"):
				fs.update_file(res_path)
		await tree.process_frame
		if tree == null:
			break
		await tree.create_timer(0.1).timeout
	return null


func _unique_child_name(parent: Node, base_name: String) -> String:
	var name_str := base_name if base_name != "" else "3DFreeland_asset"
	if not parent.has_node(NodePath(name_str)):
		return name_str
	var n := 2
	while parent.has_node(NodePath("%s_%d" % [name_str, n])):
		n += 1
	return "%s_%d" % [name_str, n]


## Scene origin, or the position of the selected Node3D when the user chose it.
func _compute_anchor(edited_root: Node) -> Dictionary:
	if _placement_option.selected == 1 and Engine.is_editor_hint():
		var sel: EditorSelection = EditorInterface.get_selection()
		if sel != null:
			for n in sel.get_selected_nodes():
				if n is Node3D and (n == edited_root or edited_root.is_ancestor_of(n)):
					var target := n as Node3D
					var gp := target.global_position
					var local_pos := gp
					if edited_root is Node3D:
						local_pos = (edited_root as Node3D).to_local(gp)
					return {"position": local_pos, "label": "선택 노드 '%s'" % str(target.name)}
	return {"position": Vector3.ZERO, "label": "씬 원점"}


func _add_node_with_undo(edited_root: Node, holder: Node3D) -> bool:
	var ur: Variant = null
	if editor_plugin != null and is_instance_valid(editor_plugin) and editor_plugin.has_method("get_undo_redo_manager"):
		ur = editor_plugin.call("get_undo_redo_manager")
	var action_name := "3DFreeland 에셋 임포트: %s" % holder.name
	# Godot 4.2+: EditorUndoRedoManager (Object + method name, vararg).
	if ur != null and ur is Object and (ur as Object).has_method("get_history_undo_redo") and (ur as Object).has_method("add_do_method"):
		ur.callv("create_action", [action_name])
		ur.callv("add_do_method", [edited_root, "add_child", holder, true])
		ur.callv("add_do_method", [holder, "set_owner", edited_root])
		ur.callv("add_do_reference", [holder])
		ur.callv("add_undo_method", [edited_root, "remove_child", holder])
		ur.callv("commit_action", [])
		return holder.is_inside_tree()
	# Older Godot 4.x: EditorPlugin.get_undo_redo() returns UndoRedo.
	# 4.4+ takes Callable; 4.0–4.3 takes (object, method, ...args).
	if ur != null and ur is UndoRedo:
		var undo_redo := ur as UndoRedo
		var vr := Engine.get_version_info()
		var ver := int(vr.get("major", 4)) * 100 + int(vr.get("minor", 0))
		undo_redo.create_action(action_name)
		if ver >= 404:
			undo_redo.add_do_method(edited_root.add_child.bind(holder, true))
			undo_redo.add_do_method(holder.set_owner.bind(edited_root))
			undo_redo.add_do_reference(holder)
			undo_redo.add_undo_method(edited_root.remove_child.bind(holder))
		else:
			undo_redo.callv("add_do_method", [edited_root, "add_child", holder, true])
			undo_redo.callv("add_do_method", [holder, "set_owner", edited_root])
			undo_redo.add_do_reference(holder)
			undo_redo.callv("add_undo_method", [edited_root, "remove_child", holder])
		undo_redo.commit_action()
		return holder.is_inside_tree()
	edited_root.add_child(holder)
	holder.owner = edited_root
	return holder.is_inside_tree()


# ===========================================================================
#  Import progress + small formatting helpers
# ===========================================================================
func _on_download_progress(_asset_id: String, received: int, total: int) -> void:
	if not _importing:
		return
	if total > 0:
		var ratio := clampf(float(received) / float(total), 0.0, 1.0)
		_import_progress.value = ratio
		_import_status.text = "다운로드 중… %d%% (%s / %s)" % [int(ratio * 100.0), ApiClient.format_bytes(received), ApiClient.format_bytes(total)]
	else:
		_import_status.text = "다운로드 중… %s" % ApiClient.format_bytes(received)


func _set_status(text: String) -> void:
	if _status_label != null:
		_status_label.text = text


func _set_import_status(text: String) -> void:
	if _import_status != null:
		_import_status.text = text


func _fmt_int(n: int) -> String:
	var s := str(absi(n))
	var out := ""
	while s.length() > 3:
		out = "," + s.substr(s.length() - 3) + out
		s = s.substr(0, s.length() - 3)
	out = s + out
	return ("-" if n < 0 else "") + out
