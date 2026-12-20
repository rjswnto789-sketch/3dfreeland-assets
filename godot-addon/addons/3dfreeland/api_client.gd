@tool
extends RefCounted
## 3DFreeland API client for the Godot 4.x editor plugin.
##
## * loads api/v1/assets.json (network) with an offline cache in user://3dfreeland_cache/
## * keyword (Korean/English) + category + sort search
## * thumbnails (cached), GLB download with byte-size / SHA-256 verification
## * stores GLB files in res://assets/3dfreeland/<id>.glb
##
## Networking uses HTTPRequest nodes parented to `host` (a node inside the tree),
## so every method that touches the network is a coroutine (`await`).

const ADDON_VERSION := "1.0.0"
const API_URL := "https://raw.githubusercontent.com/rjswnto789-sketch/3dfreeland-assets/main/api/v1/assets.json"
const SITE_URL := "https://hanpan-free-assets.qlxmwhhihpalvhih.chatgpt.site"
const REPO_URL := "https://github.com/rjswnto789-sketch/3dfreeland-assets"
const LICENSE_URL := "https://creativecommons.org/licenses/by/4.0/"
const CACHE_ROOT := "user://3dfreeland_cache"
const EXPORT_DIR := "res://assets/3dfreeland"
const USER_AGENT := "3DFreeland-Godot-Addon/" + ADDON_VERSION

signal catalog_loaded(source: String, count: int)
signal catalog_failed(message: String)
signal thumbnail_ready(asset_id: String, texture: Texture2D)
signal download_progress(asset_id: String, received: int, total: int)

# --- configuration ---------------------------------------------------------
var host: Node = null
var api_url: String = API_URL
var cache_root: String = CACHE_ROOT
var offline_only: bool = false
var cancel_requested: bool = false

# --- state -----------------------------------------------------------------
var catalog: Dictionary = {}
var catalog_source: String = ""
var catalog_fetched_at: String = ""
var catalog_error: String = ""
var loading_catalog: bool = false


# ===========================================================================
#  Small static helpers
# ===========================================================================
static func _dict_of(value: Variant) -> Dictionary:
	if typeof(value) == TYPE_DICTIONARY:
		return value as Dictionary
	return {}


static func _array_of(value: Variant) -> Array:
	if typeof(value) == TYPE_ARRAY:
		return value as Array
	return []


## Safe string conversion — JSON null is NOT "null" here, it is an empty default.
static func _to_str(value: Variant, default_value: String = "") -> String:
	if value == null:
		return default_value
	if typeof(value) == TYPE_STRING or typeof(value) == TYPE_STRING_NAME:
		var text := str(value)
		return text if text != "" else default_value
	if typeof(value) == TYPE_STRING_NAME:
		return str(value)
	return str(value)


## Safe numeric conversions — catalog fields may be JSON null (e.g. specs.meshes).
static func _to_int(value: Variant, default_value: int = 0) -> int:
	match typeof(value):
		TYPE_INT:
			return int(value)
		TYPE_FLOAT:
			return int(round(float(value)))
		TYPE_BOOL:
			return 1 if bool(value) else 0
		TYPE_STRING, TYPE_STRING_NAME:
			var text := str(value).strip_edges()
			if text.is_valid_int():
				return text.to_int()
			if text.is_valid_float():
				return int(round(text.to_float()))
			return default_value
		_:
			return default_value


static func _to_float(value: Variant, default_value: float = 0.0) -> float:
	match typeof(value):
		TYPE_INT, TYPE_FLOAT:
			return float(value)
		TYPE_BOOL:
			return 1.0 if bool(value) else 0.0
		TYPE_STRING, TYPE_STRING_NAME:
			var text := str(value).strip_edges()
			if text.is_valid_float():
				return text.to_float()
			return default_value
		_:
			return default_value


static func _now_iso() -> String:
	return Time.get_datetime_string_from_system(true) + "Z"


static func safe_name(text: String) -> String:
	var out := ""
	for i in range(text.length()):
		var ch := text.substr(i, 1)
		var code := ch.unicode_at(0)
		var ok := (code >= 48 and code <= 57) or (code >= 65 and code <= 90) or (code >= 97 and code <= 122) or ch == "." or ch == "_" or ch == "-"
		out += ch if ok else "_"
	if out == "":
		out = "asset"
	return out


static func file_size(path: String) -> int:
	var f := FileAccess.open(path, FileAccess.READ)
	if f == null:
		return 0
	var n := f.get_length()
	f.close()
	return int(n)


static func format_bytes(n: int) -> String:
	if n >= 1048576:
		return "%.1f MiB" % (float(n) / 1048576.0)
	if n >= 1024:
		return "%.0f KiB" % (float(n) / 1024.0)
	return "%d B" % n


static func _join_lower(values: Array) -> String:
	var parts := PackedStringArray()
	for v in values:
		parts.append(str(v).to_lower())
	return " ".join(parts)


# ===========================================================================
#  Catalog parsing / caching
# ===========================================================================
## Parse assets.json text. Returns {} when the text is not a valid catalog.
static func parse_catalog(text: String) -> Dictionary:
	if text.strip_edges() == "":
		return {}
	var parsed: Variant = JSON.parse_string(text)
	if typeof(parsed) != TYPE_DICTIONARY:
		return {}
	var data: Dictionary = parsed
	if typeof(data.get("assets")) != TYPE_ARRAY:
		return {}
	return data


func _cache_dir(path_suffix: String = "") -> String:
	var base := cache_root.rstrip("/")
	if path_suffix == "":
		return base
	return base.path_join(path_suffix)


func _ensure_dir(dir_path: String) -> bool:
	var abs_path := ProjectSettings.globalize_path(dir_path)
	var err := DirAccess.make_dir_recursive_absolute(abs_path)
	return err == OK or err == ERR_ALREADY_EXISTS


func cache_stats() -> Dictionary:
	var cat_path := _cache_dir("assets.json")
	var meta_path := _cache_dir("assets.meta.json")
	var fetched := ""
	if FileAccess.file_exists(meta_path):
		var meta: Variant = JSON.parse_string(FileAccess.get_file_as_string(meta_path))
		if typeof(meta) == TYPE_DICTIONARY:
			fetched = str((meta as Dictionary).get("fetched_at", ""))
	var count := 0
	if FileAccess.file_exists(cat_path):
		var cached := parse_catalog(FileAccess.get_file_as_string(cat_path))
		count = _array_of(cached.get("assets")).size()
	return {
		"exists": FileAccess.file_exists(cat_path),
		"path": cat_path,
		"count": count,
		"fetched_at": fetched,
		"bytes": file_size(cat_path),
	}


func _set_catalog(data: Dictionary, source: String, fetched_at: String) -> void:
	catalog = data
	catalog_source = source
	catalog_fetched_at = fetched_at
	catalog_error = ""


func _load_catalog_cache() -> Dictionary:
	var cat_path := _cache_dir("assets.json")
	if not FileAccess.file_exists(cat_path):
		return {}
	var data := parse_catalog(FileAccess.get_file_as_string(cat_path))
	if data.is_empty():
		return {}
	var fetched := ""
	var meta_path := _cache_dir("assets.meta.json")
	if FileAccess.file_exists(meta_path):
		var meta: Variant = JSON.parse_string(FileAccess.get_file_as_string(meta_path))
		if typeof(meta) == TYPE_DICTIONARY:
			fetched = str((meta as Dictionary).get("fetched_at", ""))
	if fetched == "":
		fetched = Time.get_datetime_string_from_unix_time(FileAccess.get_modified_time(cat_path), true) + "Z"
	_set_catalog(data, "cache", fetched)
	return data


func _save_catalog_cache(text: String, count: int) -> void:
	if not _ensure_dir(cache_root):
		return
	var f := FileAccess.open(_cache_dir("assets.json"), FileAccess.WRITE)
	if f != null:
		f.store_string(text)
		f.close()
	var m := FileAccess.open(_cache_dir("assets.meta.json"), FileAccess.WRITE)
	if m != null:
		m.store_string(JSON.stringify({
			"api_url": api_url,
			"fetched_at": _now_iso(),
			"count": count,
			"addon_version": ADDON_VERSION,
		}))
		m.close()


## Synchronous cache read (no network). Returns the state dictionary.
func load_cached_catalog() -> Dictionary:
	if catalog.is_empty():
		_load_catalog_cache()
	return get_state()


func get_state() -> Dictionary:
	var assets := _array_of(catalog.get("assets"))
	return {
		"catalog": catalog,
		"source": catalog_source,
		"fetched_at": catalog_fetched_at,
		"error": catalog_error,
		"count": assets.size(),
		"loading": loading_catalog,
	}


## Load api/v1/assets.json. Tries the network first (unless offline_only) and
## falls back to user://3dfreeland_cache/assets.json.
func load_catalog(force: bool = false, offline: bool = false, timeout_sec: float = 20.0) -> Dictionary:
	if loading_catalog:
		return get_state()
	if not force and not catalog.is_empty() and catalog_source == "network":
		return get_state()
	loading_catalog = true
	var error_text := ""
	var use_offline := offline or offline_only
	if not use_offline:
		var res: Dictionary = await _http_get_bytes(api_url, timeout_sec)
		if bool(res.get("ok", false)):
			var body: PackedByteArray = res.get("body", PackedByteArray())
			var text := body.get_string_from_utf8()
			var data := parse_catalog(text)
			if not data.is_empty():
				_set_catalog(data, "network", _now_iso())
				_save_catalog_cache(text, _array_of(data.get("assets")).size())
				loading_catalog = false
				var count := _array_of(data.get("assets")).size()
				catalog_loaded.emit("network", count)
				return get_state()
			error_text = "카탈로그 JSON 형식이 올바르지 않습니다"
		else:
			error_text = str(res.get("error", "network error"))
	var cached := _load_catalog_cache()
	loading_catalog = false
	if not cached.is_empty():
		var reason := "캐시"
		if error_text != "":
			reason = "캐시(네트워크 실패: %s)" % error_text
		catalog_error = "" if error_text == "" else error_text
		var ccount := _array_of(cached.get("assets")).size()
		print("[3DFreeland] catalog from %s — %d assets" % [reason, ccount])
		catalog_loaded.emit("cache", ccount)
		return get_state()
	catalog_error = error_text if error_text != "" else "캐시가 없습니다. 새로고침을 눌러 주세요."
	catalog_failed.emit(catalog_error)
	return get_state()


func categories_of(data: Dictionary = {}) -> Array:
	var src := catalog if data.is_empty() else data
	var out: Array = []
	var assets := _array_of(src.get("assets"))
	var counts: Dictionary = {}
	var derived: Dictionary = {}
	for item in assets:
		if typeof(item) != TYPE_DICTIONARY:
			continue
		var cat := _dict_of((item as Dictionary).get("category"))
		var cid := _to_str(cat.get("id"))
		if cid == "":
			continue
		counts[cid] = int(counts.get(cid, 0)) + 1
		if not derived.has(cid):
			derived[cid] = {"id": cid, "ko": _to_str(cat.get("ko"), cid), "en": _to_str(cat.get("en"), cid), "count": 0}
	var raw := _array_of(src.get("categories"))
	if raw.size() > 0:
		for item in raw:
			if typeof(item) != TYPE_DICTIONARY:
				continue
			var d: Dictionary = (item as Dictionary).duplicate()
			var cid2 := _to_str(d.get("id"))
			d["count"] = int(counts.get(cid2, int(d.get("count", 0))))
			out.append(d)
		return out
	for cid3 in derived.keys():
		var e: Dictionary = derived[cid3]
		e["count"] = int(counts.get(cid3, 0))
		out.append(e)
	return out


# ===========================================================================
#  Asset summary / search
# ===========================================================================
static func pick_glb(asset: Dictionary) -> Dictionary:
	var dl := _dict_of(asset.get("download"))
	var asset_id := _to_str(asset.get("id"), "model")
	var files := _array_of(dl.get("github_files"))
	for item in files:
		if typeof(item) != TYPE_DICTIONARY:
			continue
		var f: Dictionary = item
		if _to_str(f.get("format")).to_upper() == "GLB" and _to_str(f.get("url")) != "":
			return {
				"url": _to_str(f.get("url")),
				"filename": _to_str(f.get("filename"), asset_id + ".glb"),
				"bytes": _to_int(f.get("bytes", 0)),
				"sha256": _to_str(f.get("sha256")).to_lower(),
				"source": "github_release",
			}
	var web := _to_str(dl.get("web_glb_url")).strip_edges()
	if web != "":
		var sp := _dict_of(asset.get("specs"))
		return {
			"url": web,
			"filename": asset_id + ".glb",
			"bytes": _to_int(sp.get("web_glb_bytes", 0)),
			"sha256": "",
			"source": "web_glb",
		}
	return {}


static func pick_preview_url(asset: Dictionary) -> String:
	return _to_str(_dict_of(asset.get("preview")).get("image_url"))


static func asset_summary(asset: Dictionary) -> Dictionary:
	var t := _dict_of(asset.get("titles"))
	var cat := _dict_of(asset.get("category"))
	var sp := _dict_of(asset.get("specs"))
	var lic := _dict_of(asset.get("license"))
	var dm := _dict_of(sp.get("dimensions_m"))
	var dl := _dict_of(asset.get("download"))
	var fmts: Array = []
	for f in _array_of(_dict_of(asset.get("formats")).get("list")):
		fmts.append(str(f))
	for f2 in _array_of(_dict_of(asset.get("formats")).get("extras")):
		if str(f2) != "COMPLETE":
			fmts.append(str(f2))
	var page_url := _to_str(dl.get("page_url"))
	var asset_id := _to_str(asset.get("id"))
	if page_url == "":
		page_url = SITE_URL + "/model/" + asset_id
	var glb := pick_glb(asset)
	var quality: Variant = null
	var qobj := _dict_of(asset.get("quality"))
	if qobj.has("score"):
		quality = _to_int(qobj.get("score", 0))
	return {
		"id": asset_id,
		"title_ko": _to_str(t.get("ko")),
		"title_en": _to_str(t.get("en")),
		"category_id": _to_str(cat.get("id")),
		"category_ko": _to_str(cat.get("ko")),
		"category_en": _to_str(cat.get("en")),
		"triangles": _to_int(sp.get("triangles", 0)),
		"meshes": _to_int(sp.get("meshes", sp.get("objects", 0))),
		"materials": _to_int(sp.get("materials", 0)),
		"dimensions": Vector3(_to_float(dm.get("x", 0.0)), _to_float(dm.get("y", 0.0)), _to_float(dm.get("z", 0.0))),
		"dimensions_m": {"x": _to_float(dm.get("x", 0.0)), "y": _to_float(dm.get("y", 0.0)), "z": _to_float(dm.get("z", 0.0))},
		"texture_resolution": _to_str(sp.get("texture_resolution"), "-"),
		"texture_sets_count": _to_int(sp.get("texture_sets_count", 0)),
		"formats": fmts,
		"license_id": _to_str(lic.get("id"), "CC BY 4.0"),
		"license_url": _to_str(lic.get("url"), LICENSE_URL),
		"license_attribution": _to_str(lic.get("attribution"), "3DFreeland"),
		"author": _to_str(asset.get("author"), "최건주 (3DFreeland)"),
		"page_url": page_url,
		"preview_url": pick_preview_url(asset),
		"glb": glb,
		"has_glb": not glb.is_empty(),
		"quality": quality,
		"updated_at": _to_str(asset.get("updated_at")),
		"description_ko": _to_str(_dict_of(asset.get("descriptions")).get("ko")),
		"description_en": _to_str(_dict_of(asset.get("descriptions")).get("en")),
	}


static func find_by_id(data: Dictionary, asset_id: String) -> Dictionary:
	for item in _array_of(data.get("assets")):
		if typeof(item) == TYPE_DICTIONARY and str((item as Dictionary).get("id", "")) == asset_id:
			return item as Dictionary
	return {}


## Search assets by keyword(s) (Korean or English, AND across tokens),
## category (id / Korean / English name) and sort mode.
## sort_mode: relevance | triangles_asc | triangles_desc | name | quality | newest
static func search_assets(data: Dictionary, query: String, category_id: String = "", sort_mode: String = "relevance", limit: int = 200) -> Array:
	var assets := _array_of(data.get("assets"))
	var q := query.strip_edges().to_lower()
	var tokens: Array = []
	for part in q.split(" ", false):
		var tk := str(part).strip_edges().trim_prefix(",").trim_suffix(",")
		if tk != "":
			tokens.append(tk)
	var cat_filter := category_id.strip_edges().to_lower()
	if cat_filter == "all" or cat_filter == "전체" or cat_filter == "*":
		cat_filter = ""
	var ranked: Array = []
	for item in assets:
		if typeof(item) != TYPE_DICTIONARY:
			continue
		var a: Dictionary = item
		var cat := _dict_of(a.get("category"))
		if cat_filter != "":
			var matched_cat := false
			for key in ["id", "ko", "en"]:
				if str(cat.get(key, "")).to_lower() == cat_filter:
					matched_cat = true
					break
			if not matched_cat:
				continue
		var specs := _dict_of(a.get("specs"))
		var tri := _to_int(specs.get("triangles", 0))
		var titles := _dict_of(a.get("titles"))
		var ko := _to_str(titles.get("ko"))
		var en := _to_str(titles.get("en"))
		var desc := _dict_of(a.get("descriptions"))
		var dko := _to_str(desc.get("ko"))
		var den := _to_str(desc.get("en"))
		var tags := _array_of(a.get("tags"))
		var hay_title := ("%s %s %s" % [ko, en, _to_str(a.get("id"))]).to_lower()
		var hay_tags := _join_lower(tags)
		var hay_cat := ("%s %s %s" % [_to_str(cat.get("id")), _to_str(cat.get("ko")), _to_str(cat.get("en"))]).to_lower()
		var hay_desc := ("%s %s" % [dko, den]).to_lower()
		var score := 0
		if tokens.size() > 0:
			var tok_ok := true
			for t in tokens:
				var ts := str(t)
				if hay_title.find(ts) >= 0:
					score += 10
				elif hay_tags.find(ts) >= 0:
					score += 6
				elif hay_cat.find(ts) >= 0:
					score += 5
				elif hay_desc.find(ts) >= 0:
					score += 2
				else:
					tok_ok = false
					break
			if not tok_ok:
				continue
			if hay_title.find(q) >= 0:
				score += 8
			if q == ko.to_lower() or q == en.to_lower():
				score += 10
			for tg in tags:
				if str(tg).to_lower() == q:
					score += 4
					break
		else:
			score = 1
		ranked.append({
			"score": score,
			"tri": tri,
			"quality": _to_int(_dict_of(a.get("quality")).get("score", 0)),
			"name": ko if ko != "" else en,
			"updated": _to_str(a.get("updated_at")),
			"id": _to_str(a.get("id")),
			"asset": a,
		})
	if sort_mode == "triangles_asc":
		ranked.sort_custom(func(x, y):
			if x["tri"] != y["tri"]:
				return x["tri"] < y["tri"]
			if x["score"] != y["score"]:
				return x["score"] > y["score"]
			return x["id"] < y["id"])
	elif sort_mode == "triangles_desc":
		ranked.sort_custom(func(x, y):
			if x["tri"] != y["tri"]:
				return x["tri"] > y["tri"]
			if x["score"] != y["score"]:
				return x["score"] > y["score"]
			return x["id"] < y["id"])
	elif sort_mode == "name":
		ranked.sort_custom(func(x, y):
			if x["name"] != y["name"]:
				return x["name"] < y["name"]
			return x["id"] < y["id"])
	elif sort_mode == "quality":
		ranked.sort_custom(func(x, y):
			if x["quality"] != y["quality"]:
				return x["quality"] > y["quality"]
			if x["tri"] != y["tri"]:
				return x["tri"] > y["tri"]
			return x["id"] < y["id"])
	elif sort_mode == "newest":
		ranked.sort_custom(func(x, y):
			if x["updated"] != y["updated"]:
				return x["updated"] > y["updated"]
			if x["score"] != y["score"]:
				return x["score"] > y["score"]
			return x["id"] < y["id"])
	else:
		ranked.sort_custom(func(x, y):
			if x["score"] != y["score"]:
				return x["score"] > y["score"]
			if x["quality"] != y["quality"]:
				return x["quality"] > y["quality"]
			if x["tri"] != y["tri"]:
				return x["tri"] > y["tri"]
			return x["id"] < y["id"])
	var out: Array = []
	var cap := ranked.size() if limit <= 0 else mini(limit, ranked.size())
	for i in range(cap):
		out.append(ranked[i]["asset"])
	return out


# ===========================================================================
#  HTTP helpers
# ===========================================================================
func _host_ready() -> bool:
	return host != null and is_instance_valid(host) and host.is_inside_tree()


static func _result_text(result: int) -> String:
	match result:
		0: return "성공"
		2: return "연결할 수 없음"
		3: return "호스트를 찾을 수 없음 (DNS)"
		4: return "연결 오류"
		5: return "TLS 핸드셰이크 오류"
		6: return "응답 없음"
		7: return "본문 크기 제한 초과"
		9: return "요청 실패"
		10: return "다운로드 파일을 열 수 없음"
		11: return "다운로드 파일 쓰기 오류"
		12: return "리다이렉트 제한 초과"
		13: return "시간 초과"
		_: return "네트워크 오류 (%d)" % result


func _request_headers() -> PackedStringArray:
	return PackedStringArray(["User-Agent: " + USER_AGENT, "Accept: */*"])


func _http_get_bytes(url: String, timeout_sec: float = 20.0) -> Dictionary:
	if not _host_ready():
		return {"ok": false, "error": "HTTPRequest 호스트가 트리에 없습니다", "code": 0, "body": PackedByteArray()}
	var http := HTTPRequest.new()
	http.name = "DFHttpRequest"
	http.timeout = timeout_sec
	http.use_threads = true
	http.body_size_limit = 32 * 1024 * 1024
	host.add_child(http)
	var err := http.request(url, _request_headers(), HTTPClient.METHOD_GET)
	if err != OK:
		http.queue_free()
		return {"ok": false, "error": "요청 시작 실패 (%d)" % err, "code": 0, "body": PackedByteArray()}
	var res: Array = await http.request_completed
	if not is_instance_valid(http):
		return {"ok": false, "error": "요청이 중단되었습니다", "code": 0, "body": PackedByteArray()}
	http.queue_free()
	var result := int(res[0])
	var code := int(res[1])
	var body: PackedByteArray = res[3]
	if result != HTTPRequest.RESULT_SUCCESS:
		return {"ok": false, "error": _result_text(result), "code": code, "body": PackedByteArray()}
	if code < 200 or code >= 300:
		return {"ok": false, "error": "HTTP %d" % code, "code": code, "body": body}
	return {"ok": true, "error": "", "code": code, "body": body}


# ===========================================================================
#  Thumbnails
# ===========================================================================
static func bytes_to_texture(data: PackedByteArray) -> Texture2D:
	if data.size() == 0:
		return null
	var img := Image.new()
	var err := img.load_webp_from_buffer(data)
	if err != OK:
		err = img.load_jpg_from_buffer(data)
	if err != OK:
		err = img.load_png_from_buffer(data)
	if err != OK:
		return null
	return ImageTexture.create_from_image(img)


func _thumb_path(asset_id: String) -> String:
	return _cache_dir("thumbnails").path_join(safe_name(asset_id) + ".img")


## Returns a cached or freshly downloaded preview texture for `asset`.
func fetch_thumbnail(asset: Dictionary, timeout_sec: float = 20.0) -> Texture2D:
	var asset_id := _to_str(asset.get("id"))
	if asset_id == "":
		return null
	var path := _thumb_path(asset_id)
	if FileAccess.file_exists(path):
		var cached_tex := bytes_to_texture(FileAccess.get_file_as_bytes(path))
		if cached_tex != null:
			thumbnail_ready.emit(asset_id, cached_tex)
			return cached_tex
	var url := pick_preview_url(asset)
	if url == "":
		return null
	var res: Dictionary = await _http_get_bytes(url, timeout_sec)
	if not bool(res.get("ok", false)):
		return null
	var body: PackedByteArray = res.get("body", PackedByteArray())
	var tex := bytes_to_texture(body)
	if tex == null:
		return null
	if _ensure_dir(_cache_dir("thumbnails")):
		var f := FileAccess.open(path, FileAccess.WRITE)
		if f != null:
			f.store_buffer(body)
			f.close()
	thumbnail_ready.emit(asset_id, tex)
	return tex


# ===========================================================================
#  GLB download + verification + save to res://assets/3dfreeland/
# ===========================================================================
func _verify_meta_path(asset_id: String) -> String:
	return _cache_dir("glb_verify").path_join(safe_name(asset_id) + ".json")


func _recorded_verification(asset_id: String) -> Dictionary:
	var p := _verify_meta_path(asset_id)
	if not FileAccess.file_exists(p):
		return {}
	var parsed: Variant = JSON.parse_string(FileAccess.get_file_as_string(p))
	var d := _dict_of(parsed)
	if d.is_empty():
		return {}
	return d


func _write_verification(asset_id: String, sha256: String, bytes: int, source: String, url: String) -> void:
	if not _ensure_dir(_cache_dir("glb_verify")):
		return
	var f := FileAccess.open(_verify_meta_path(asset_id), FileAccess.WRITE)
	if f != null:
		f.store_string(JSON.stringify({
			"asset_id": asset_id,
			"sha256": sha256,
			"bytes": bytes,
			"source": source,
			"url": url,
			"verified_at": _now_iso(),
		}))
		f.close()


## Checks a GLB file against the catalog's expected byte size / SHA-256, or,
## when the catalog has no hash (web GLB), against the SHA-256 recorded at the
## first verified download.
func verify_glb_file(path: String, expected_bytes: int = 0, expected_sha256: String = "", asset_id: String = "") -> bool:
	if not FileAccess.file_exists(path):
		return false
	var size := file_size(path)
	if size <= 0:
		return false
	if expected_bytes > 0 and size != expected_bytes:
		return false
	if expected_sha256 != "":
		return FileAccess.get_sha256(path).to_lower() == expected_sha256.to_lower()
	if asset_id != "":
		var rec := _recorded_verification(asset_id)
		var rec_sha := str(rec.get("sha256", "")).to_lower()
		var rec_bytes := _to_int(rec.get("bytes", 0))
		if rec_bytes > 0 and size != rec_bytes:
			return false
		if rec_sha != "":
			return FileAccess.get_sha256(path).to_lower() == rec_sha
	return true


func cancel_download() -> void:
	cancel_requested = true


## Downloads the asset's GLB (GitHub Release original when available, otherwise
## the web GLB), verifies its size and SHA-256, and stores it as
## <out_dir>/<asset_id>.glb. Returns {ok, path, sha256, bytes, source, cached, error}.
func download_glb(asset: Dictionary, out_dir: String = EXPORT_DIR, timeout_sec: float = 300.0) -> Dictionary:
	cancel_requested = false
	var fail := {"ok": false, "path": "", "sha256": "", "bytes": 0, "source": "", "cached": false}
	var asset_id := _to_str(asset.get("id")).strip_edges()
	if asset_id == "":
		fail["error"] = "에셋 id가 없습니다"
		return fail
	var glb := pick_glb(asset)
	if glb.is_empty():
		fail["error"] = "이 에셋은 다운로드할 GLB 파일이 없습니다"
		return fail
	var dir := out_dir if out_dir != "" else EXPORT_DIR
	if not _ensure_dir(dir):
		fail["error"] = "저장 폴더를 만들 수 없습니다: %s" % dir
		return fail
	var res_path := dir.path_join(safe_name(asset_id) + ".glb")
	var expected_bytes := _to_int(glb.get("bytes", 0))
	var expected_sha := _to_str(glb.get("sha256")).to_lower()
	var source := _to_str(glb.get("source"))
	var url := _to_str(glb.get("url"))

	# Reuse an already saved GLB when it verifies.
	if FileAccess.file_exists(res_path) and verify_glb_file(res_path, expected_bytes, expected_sha, asset_id):
		var existing_sha := FileAccess.get_sha256(res_path)
		print("[3DFreeland] GLB already saved & verified: %s (%d B, sha256 %s)" % [res_path, file_size(res_path), existing_sha.substr(0, 12)])
		return {"ok": true, "path": res_path, "sha256": existing_sha, "bytes": file_size(res_path), "source": source, "cached": true, "error": ""}

	if not _host_ready():
		fail["error"] = "HTTPRequest 호스트가 트리에 없습니다"
		return fail

	var tmp_dir := _cache_dir("tmp")
	_ensure_dir(tmp_dir)
	var tmp_path := tmp_dir.path_join(safe_name(asset_id) + ".glb.part")
	if FileAccess.file_exists(tmp_path):
		DirAccess.remove_absolute(ProjectSettings.globalize_path(tmp_path))

	var http := HTTPRequest.new()
	http.name = "DFDownload"
	http.timeout = timeout_sec
	http.use_threads = true
	http.download_file = tmp_path
	http.download_chunk_size = 262144
	http.max_redirects = 10
	host.add_child(http)
	var done: Array = [false]
	var result_box: Array = [0, 0]
	http.request_completed.connect(func(result, response_code, _headers, _body):
		result_box[0] = result
		result_box[1] = response_code
		done[0] = true)
	var err := http.request(url, _request_headers() if url.find("github") >= 0 else PackedStringArray(["User-Agent: " + USER_AGENT]), HTTPClient.METHOD_GET)
	if err != OK:
		http.queue_free()
		fail["error"] = "다운로드 시작 실패 (%d)" % err
		return fail
	var tree := host.get_tree()
	while not done[0]:
		if not is_instance_valid(http) or not _host_ready():
			break
		if cancel_requested:
			http.cancel_request()
		if is_instance_valid(http):
			download_progress.emit(asset_id, int(http.get_downloaded_bytes()), expected_bytes)
		await tree.process_frame
	if cancel_requested:
		if is_instance_valid(http):
			http.queue_free()
		fail["error"] = "다운로드가 취소되었습니다"
		return fail
	if not is_instance_valid(http):
		fail["error"] = "다운로드가 중단되었습니다"
		return fail
	http.queue_free()
	var result := int(result_box[0])
	var code := int(result_box[1])
	if result != HTTPRequest.RESULT_SUCCESS:
		if FileAccess.file_exists(tmp_path):
			DirAccess.remove_absolute(ProjectSettings.globalize_path(tmp_path))
		fail["error"] = _result_text(result)
		return fail
	if code < 200 or code >= 300:
		if FileAccess.file_exists(tmp_path):
			DirAccess.remove_absolute(ProjectSettings.globalize_path(tmp_path))
		fail["error"] = "HTTP %d" % code
		return fail
	if not FileAccess.file_exists(tmp_path):
		fail["error"] = "다운로드 파일이 저장되지 않았습니다"
		return fail

	# --- size / SHA-256 verification ---
	var size := file_size(tmp_path)
	if size <= 0:
		DirAccess.remove_absolute(ProjectSettings.globalize_path(tmp_path))
		fail["error"] = "다운로드한 파일이 비어 있습니다"
		return fail
	if expected_bytes > 0 and size != expected_bytes:
		DirAccess.remove_absolute(ProjectSettings.globalize_path(tmp_path))
		fail["error"] = "크기 불일치: 받은 %d B, 카탈로그 %d B" % [size, expected_bytes]
		return fail
	var actual_sha := FileAccess.get_sha256(tmp_path).to_lower()
	if expected_sha != "" and actual_sha != expected_sha:
		DirAccess.remove_absolute(ProjectSettings.globalize_path(tmp_path))
		fail["error"] = "SHA-256 불일치: 받은 %s…, 카탈로그 %s…" % [actual_sha.substr(0, 12), expected_sha.substr(0, 12)]
		return fail
	if expected_sha == "":
		var rec := _recorded_verification(asset_id)
		var rec_sha := str(rec.get("sha256", "")).to_lower()
		if rec_sha != "" and actual_sha != rec_sha:
			DirAccess.remove_absolute(ProjectSettings.globalize_path(tmp_path))
			fail["error"] = "SHA-256 불일치(첫 다운로드 기록과 다름): 받은 %s…, 기록 %s…" % [actual_sha.substr(0, 12), rec_sha.substr(0, 12)]
			return fail

	# --- move into res://assets/3dfreeland/<id>.glb ---
	var abs_dest := ProjectSettings.globalize_path(res_path)
	if FileAccess.file_exists(res_path):
		DirAccess.remove_absolute(abs_dest)
	var mv := DirAccess.rename_absolute(ProjectSettings.globalize_path(tmp_path), abs_dest)
	if mv != OK:
		var cp := DirAccess.copy_absolute(ProjectSettings.globalize_path(tmp_path), abs_dest)
		if cp != OK:
			fail["error"] = "파일 저장 실패 (%d): %s" % [cp, res_path]
			return fail
		DirAccess.remove_absolute(ProjectSettings.globalize_path(tmp_path))
	_write_verification(asset_id, actual_sha, size, source, url)
	print("[3DFreeland] GLB saved & verified: %s (%d B, sha256 %s, source %s)" % [res_path, size, actual_sha.substr(0, 12), source])
	return {"ok": true, "path": res_path, "sha256": actual_sha, "bytes": size, "source": source, "cached": false, "error": ""}


## Removes cached catalog, thumbnails and verification records (not res:// GLBs).
func clear_cache() -> void:
	for sub in ["thumbnails", "tmp", "glb_verify"]:
		var dpath := _cache_dir(sub)
		var abs_d := ProjectSettings.globalize_path(dpath)
		if DirAccess.dir_exists_absolute(abs_d):
			for fn in DirAccess.get_files_at(abs_d):
				DirAccess.remove_absolute(abs_d.path_join(fn))
	for fn2 in ["assets.json", "assets.meta.json"]:
		var p := _cache_dir(fn2)
		if FileAccess.file_exists(p):
			DirAccess.remove_absolute(ProjectSettings.globalize_path(p))
	catalog = {}
	catalog_source = ""
	catalog_fetched_at = ""
