import os

from ...common.utils import ToolError
from ...vertex_groups import cleanup, ids
from ...vertex_groups.ids import sort_vertex_groups
from ...vertex_groups.weights import read_weights
from .generator import SetupError, load_character, merged_offsets
from .xxmi_scene import dump_folder, xxmi_settings

MERGED_OFFSET_KEY = "XXMI_Toolbox:MergedOffset"

# (dump, dump mtime, hash.json path, its mtime, table, error): the last lookup only.
_cached = None


def _mtime(path):
	if path is None:
		return None
	try:
		return os.stat(path).st_mtime_ns
	except OSError:
		return None


def _is_current(cached):
	# Without a hash.json there is nothing to compare: a new one can appear anywhere in the dump.
	return cached[2] is not None and cached[3] == _mtime(cached[2])


def _build_table(dump):
	"""(hash.json path, table, error message): errors are cached like results."""
	found = load_character(str(dump))
	if found is None:
		return None, None, f"no hash.json found under {dump}"
	char_dir, entries = found
	hash_path = os.path.join(char_dir, "hash.json")
	try:
		table, _ = merged_offsets(char_dir, entries)
	except SetupError as e:
		return hash_path, None, str(e)
	components = [
		(e["component_name"],) + table[e["blend_vb"].lower()]
		for e in entries
		if (e.get("blend_vb") or "").lower() in table
	]
	return hash_path, (os.path.basename(char_dir), components), None


def merged_table(context):
	"""(character, [(component, first merged index, bone count)]) for XXMI Tools' dump, in merged order."""
	xxmi = xxmi_settings(context)
	if xxmi is None:
		raise ToolError("Needs XXMI Tools")
	dump = dump_folder(xxmi)
	# Walking the dump and reading every component's dump is too slow to repeat on each redraw.
	global _cached
	dump_mtime = _mtime(dump)
	if _cached and _cached[:2] == (dump, dump_mtime) and _is_current(_cached):
		table, error = _cached[4:]
	else:
		hash_path, table, error = _build_table(dump)
		_cached = (dump, dump_mtime, hash_path, _mtime(hash_path), table, error)
	if error:
		raise ToolError(error)
	return table


def component_of(obj, character, components):
	"""The component XXMI Tools exports obj with: its name starts with the character and component names."""
	name = obj.name.lower()
	hits = [c for c in components if name.startswith((character + c[0]).lower())]
	return max(hits, key=lambda c: len(c[0]), default=None)


def to_merged(obj, first, count):
	if MERGED_OFFSET_KEY in obj:
		raise ToolError(
			f"{obj.name} already uses merged indices (offset {obj[MERGED_OFFSET_KEY]})"
		)
	# Catches copies of a shifted mesh too, which keep its names but not always its tag.
	_, groups, weights = read_weights(obj.data)
	used = set(groups[weights > 0.0].tolist())
	beyond = [
		vg.name
		for vg in obj.vertex_groups
		if vg.index in used and _outside(vg.name, 0, count)
	]
	if beyond:
		raise ToolError(
			f"{obj.name} is weighted past its component's {count} bones ({beyond[0]}): "
			"already on merged indices?"
		)
	ids.shift_ids(obj, first)
	# XXMI Tools exports a group's position in the list as its blend index, not its name.
	cleanup.fill_gaps(obj)
	sort_vertex_groups(obj)
	obj[MERGED_OFFSET_KEY] = first


def shift_imported(context):
	"""To merged indices: every mesh in the scene named after a component. Returns (shifted, errors)."""
	character, components = merged_table(context)
	shifted, errors = 0, []
	for obj in context.scene.objects:
		found = component_of(obj, character, components) if obj.type == "MESH" else None
		if found is None or MERGED_OFFSET_KEY in obj:
			continue
		try:
			to_merged(obj, found[1], found[2])
			shifted += 1
		except ToolError as e:
			errors.append(str(e))
	return shifted, errors


def to_own(obj, count=None):
	if MERGED_OFFSET_KEY not in obj:
		raise ToolError(f"{obj.name} doesn't use merged indices")
	first = obj[MERGED_OFFSET_KEY]
	_, groups, weights = read_weights(obj.data)
	used = set(groups[weights > 0.0].tolist())
	end = first + count if count is not None else None
	borrowed = [
		vg.name
		for vg in obj.vertex_groups
		if vg.index in used and _outside(vg.name, first, end)
	]
	if borrowed:
		raise ToolError(
			f"{obj.name} is weighted to other components' bones: "
			+ ", ".join(borrowed[:8])
			+ (" ..." if len(borrowed) > 8 else "")
		)
	for vg in reversed(list(obj.vertex_groups)):
		if vg.index not in used and _outside(vg.name, first, end):
			obj.vertex_groups.remove(vg)
	ids.shift_ids(obj, -first)
	cleanup.fill_gaps(obj)
	sort_vertex_groups(obj)
	del obj[MERGED_OFFSET_KEY]


def _outside(name, first, end):
	group_id = ids.vg_id(name)
	return group_id is not None and (
		group_id < first or (end is not None and group_id >= end)
	)
