from ...common.utils import ToolError
from ..fit.fit import GAME_SCALE_KEY
from .generator import SetupError, setup_export
from .merged_indices import MERGED_OFFSET_KEY, component_of, merged_table
from .xxmi_scene import dump_folder, mod_folder, xxmi_settings

ZZZ = "ZenlessZoneZero"


def exported_mod(xxmi):
	"""The ini XXMI Tools writes and the dump it reads, named the way its exporter does."""
	dump = dump_folder(xxmi)
	folder = mod_folder(xxmi)
	if not folder.is_dir():
		hint = "" if xxmi.destination_path else " or set XXMI Tools' Output Folder"
		raise ToolError(f"{folder} not found: export the mod first{hint}")
	ini = folder / (dump.stem + ".ini")
	if not ini.is_file():
		raise ToolError(f"{ini} not found: export the mod first")
	return ini, dump


def set_up_mod(context, offset=False, merged=False, hide=(), *, scale=None):
	xxmi = xxmi_settings(context)
	if xxmi is None:
		raise ToolError("Needs XXMI Tools")
	ini, dump = exported_mod(xxmi)
	custom = context.scene.xxmi_toolbox.fit.custom
	if offset and scale is None and custom is not None:
		scale = custom.get(GAME_SCALE_KEY)

	try:
		character, components = merged_table(context)
		shifted = {
			component[0]
			for obj in context.scene.objects
			if obj.type == "MESH"
			and MERGED_OFFSET_KEY in obj
			and (component := component_of(obj, character, components))
			and obj[MERGED_OFFSET_KEY] == component[1]
		}
		return setup_export(
			ini,
			dump,
			offset=offset,
			merged=merged,
			hide=hide,
			merged_components=shifted,
			scale=scale,
		)
	except SetupError as e:
		raise ToolError(str(e)) from e
