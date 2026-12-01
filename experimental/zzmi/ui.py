from ...common.utils import ToolError
from ...preferences import preferences
from . import merged_indices, mod_setup, operators


def draw_zzmi_libraries(layout, context):
	settings = context.scene.xxmi_toolbox.zzmi

	box = layout.box()
	box.label(text="Merged Indices", icon="GROUP_BONE")
	try:
		character, components = merged_indices.merged_table(context)
	except (ToolError, OSError) as e:
		box.label(text=str(e), icon="ERROR")
	else:
		column = box.column(align=True)
		column.scale_y = 0.8
		for name, first, count in components:
			row = column.row()
			row.label(text=name)
			row.label(text=f"{first}-{first + count - 1}")
			if len(components) <= 32:
				row.prop_enum(
					settings, "hide_components", name, text="", icon="HIDE_ON"
				)
		row = box.row()
		row.scale_y = 1.3
		row.operator(
			operators.XXMI_TOOLBOX_OT_shift_imported_meshes.bl_idname,
			icon="GROUP_VERTEX",
		)
		row = box.row(align=True)
		row.prop(settings, "merged_component", text="")
		row.operator(
			operators.XXMI_TOOLBOX_OT_to_merged_indices.bl_idname, text="To Merged"
		).component = settings.merged_component
		box.operator(operators.XXMI_TOOLBOX_OT_to_own_indices.bl_idname, text="To Own")

	row = layout.row(align=True)
	row.prop(settings, "lib_offset", toggle=True)
	row.prop(settings, "lib_merged", toggle=True)
	if settings.lib_offset:
		row = layout.row(align=True)
		row.prop(settings, "offset_manual_scale")
		if settings.offset_manual_scale:
			row.prop(settings, "offset_scale")
		row.operator(
			operators.XXMI_TOOLBOX_OT_use_object_offset_scale.bl_idname,
			text="",
			icon="EYEDROPPER",
		)
	row = layout.row()
	row.scale_y = 1.5
	op = row.operator(
		operators.XXMI_TOOLBOX_OT_set_up_zzmi_mod.bl_idname, icon="BONE_DATA"
	)
	op.offset = settings.lib_offset
	op.merged = settings.lib_merged
	op.manual_scale = settings.offset_manual_scale
	op.scale = settings.offset_scale
	op.hide = ",".join(sorted(settings.hide_components))


def show_zzmi_libraries(cls, context):
	xxmi = mod_setup.xxmi_settings(context)
	return (
		preferences(context).show_experimental
		and xxmi is not None
		and xxmi.game == mod_setup.ZZZ
	)
