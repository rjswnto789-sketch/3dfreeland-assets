@tool
extends RefCounted
## Scene placement helpers for the 3DFreeland Godot editor plugin.
##
## Builds the Node3D holder that is added to the edited scene, aligns the
## imported GLB so its floor sits at y = 0 and its footprint centre at x = 0,
## z = 0 (Godot is Y-up), and records CC BY 4.0 attribution metadata.

const META_KEYS := [
	"df_asset_id", "df_title", "df_title_en", "df_category", "df_triangles",
	"df_dimensions_m", "df_license", "df_license_url", "df_author",
	"df_attribution", "df_source", "df_source_url", "df_glb_path",
	"df_glb_sha256", "df_glb_bytes", "df_glb_source", "df_imported_at",
	"df_addon_version",
]
const ADDON_VERSION := "1.0.0"


static func node_safe_name(text: String) -> String:
	var out := ""
	for i in range(text.length()):
		var ch := text.substr(i, 1)
		var code := ch.unicode_at(0)
		var ok := (code >= 48 and code <= 57) or (code >= 65 and code <= 90) or (code >= 97 and code <= 122) or ch == "_" or ch == "-"
		out += ch if ok else "_"
	if out == "":
		out = "asset"
	return out


## Computes the bounding box of all MeshInstance3D descendants of `root`
## (including `root`'s own transform) in the coordinate space of root's parent.
## Works outside the scene tree because it only uses local transforms.
static func collect_aabb(root: Node) -> Dictionary:
	var state: Array = [false, AABB()]
	_collect(root, Transform3D.IDENTITY, state)
	return {"valid": bool(state[0]), "aabb": state[1]}


static func _collect(node: Node, parent_xf: Transform3D, state: Array) -> void:
	var local_xf: Transform3D = parent_xf
	if node is Node3D:
		local_xf = parent_xf * (node as Node3D).transform
	if node is MeshInstance3D:
		var mi := node as MeshInstance3D
		if mi.mesh != null:
			var t_aabb: AABB = local_xf * mi.mesh.get_aabb()
			if bool(state[0]):
				state[1] = (state[1] as AABB).merge(t_aabb)
			else:
				state[1] = t_aabb
				state[0] = true
	for child in node.get_children():
		_collect(child, local_xf, state)


## Offset that has to be subtracted from the asset so that (when align_floor)
## its lowest point sits at y = 0 and (when center_xz) its footprint centre
## sits at x = 0, z = 0.
static func floor_offset(aabb: AABB, align_floor: bool = true, center_xz: bool = true) -> Vector3:
	if not align_floor and not center_xz:
		return Vector3.ZERO
	var off := Vector3.ZERO
	if center_xz:
		off.x = aabb.position.x + aabb.size.x * 0.5
		off.z = aabb.position.z + aabb.size.z * 0.5
	if align_floor:
		off.y = aabb.position.y
	return off


static func build_metadata(asset: Dictionary, summary: Dictionary, glb_result: Dictionary, glb_path: String) -> Dictionary:
	var dims: Vector3 = summary.get("dimensions", Vector3.ZERO) if typeof(summary.get("dimensions")) == TYPE_VECTOR3 else Vector3.ZERO
	var title_ko := str(summary.get("title_ko", ""))
	var title_en := str(summary.get("title_en", ""))
	var title := title_ko if title_ko != "" else title_en
	var category := str(summary.get("category_ko", ""))
	var license_id := str(summary.get("license_id", "CC BY 4.0"))
	var license_url := str(summary.get("license_url", "https://creativecommons.org/licenses/by/4.0/"))
	var author := str(summary.get("author", "최건주 (3DFreeland)"))
	return {
		"df_asset_id": str(asset.get("id", "")),
		"df_title": title,
		"df_title_en": title_en,
		"df_category": category,
		"df_triangles": int(summary.get("triangles", 0)),
		"df_dimensions_m": dims,
		"df_license": license_id,
		"df_license_url": license_url,
		"df_author": author,
		"df_attribution": "3DFreeland — https://hanpan-rest-arcade.blogspot.com/",
		"df_source": "3DFreeland",
		"df_source_url": str(summary.get("page_url", "")),
		"df_glb_path": glb_path,
		"df_glb_sha256": str(glb_result.get("sha256", "")),
		"df_glb_bytes": int(glb_result.get("bytes", 0)),
		"df_glb_source": str(glb_result.get("source", "")),
		"df_imported_at": Time.get_datetime_string_from_system(true) + "Z",
		"df_addon_version": ADDON_VERSION,
	}


static func apply_metadata(node: Object, meta: Dictionary) -> void:
	for key in META_KEYS:
		if meta.has(key):
			node.set_meta(key, meta[key])


## Instantiates `packed` inside a fresh Node3D holder, aligns the floor to y = 0
## and the footprint centre to x = 0 / z = 0, and records metadata on the
## holder. The holder is NOT yet in the scene tree; the caller adds it (with
## undo/redo) and sets holder.owner = edited_scene_root.
static func build_holder(asset: Dictionary, summary: Dictionary, glb_result: Dictionary, glb_path: String, packed: PackedScene, align_floor: bool = true, center_xz: bool = true) -> Node3D:
	if packed == null:
		return null
	var inst: Node = packed.instantiate()
	if inst == null:
		return null
	var holder := Node3D.new()
	holder.name = "3DFreeland_" + node_safe_name(str(asset.get("id", "asset")))
	holder.add_child(inst)
	var aabb_info := collect_aabb(inst)
	var offset := Vector3.ZERO
	if bool(aabb_info.get("valid", false)):
		offset = floor_offset(aabb_info["aabb"] as AABB, align_floor, center_xz)
	if inst is Node3D:
		(inst as Node3D).position -= offset
	var meta := build_metadata(asset, summary, glb_result, glb_path)
	meta["df_floor_offset"] = offset
	apply_metadata(holder, meta)
	return holder
