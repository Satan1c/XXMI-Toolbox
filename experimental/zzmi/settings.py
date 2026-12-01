from bpy.props import BoolProperty, EnumProperty, FloatProperty
from bpy.types import PropertyGroup

from ...common.utils import ToolError
from . import merged_indices

_component_items = []
_hide_items = []


def _merged_components(context):
	try:
		return merged_indices.merged_table(context)[1]
	except (ToolError, OSError):
		return []


def _merged_component_items(self, context):
	# Blender keeps only pointers to these strings, so they must outlive the call.
	_component_items[:] = [
		(
			name,
			f"{name}  {first}-{first + count - 1}",
			f"Merged indices {first}-{first + count - 1}",
		)
		for name, first, count in _merged_components(context)
	] or [("NONE", "No dump", "Set XXMI Tools' Dump Folder")]
	return _component_items


def _hide_component_items(self, context):
	_hide_items[:] = [
		(
			name,
			name,
			f"Hide the game's own {name} when setting up the mod (handling = skip), for a mod that draws "
			"it as part of another component",
			"HIDE_ON",
			1 << i,
		)
		for i, (name, _, _) in enumerate(_merged_components(context)[:31])
	]
	return _hide_items


class XXMI_TOOLBOX_ZZMISettings(PropertyGroup):
	lib_offset: BoolProperty(
		name="Offset",
		default=False,
		description="Rescale the character after skinning. Requires the Delayed library bundle",
	)  # type: ignore
	offset_manual_scale: BoolProperty(
		name="Manual Scale",
		description="Enter a scale instead of using the fitted custom model's scale or the library's runtime fit",
	)  # type: ignore
	offset_scale: FloatProperty(
		name="Scale",
		default=1.0,
		min=0.0001,
		precision=4,
	)  # type: ignore
	lib_merged: BoolProperty(
		name="MergedSkeleton",
		default=False,
		description="Gather component palettes so meshes with merged indices can use other components' bones",
	)  # type: ignore
	merged_component: EnumProperty(name="Component", items=_merged_component_items)  # type: ignore
	hide_components: EnumProperty(
		name="Hide", items=_hide_component_items, options={"ENUM_FLAG"}
	)  # type: ignore
