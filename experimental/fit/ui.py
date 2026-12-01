from bpy.types import UIList

from ...preferences import preferences
from . import operators


class XXMI_TOOLBOX_UL_bone_pairs(UIList):
	def draw_item(
		self, context, layout, data, item, icon, active_data, active_property, index
	):
		settings = context.scene.xxmi_toolbox.fit
		row = layout.row(align=True)
		for armature, prop in ((settings.custom, "custom"), (settings.game, "game")):
			if armature is not None:
				row.prop_search(item, prop, armature.data, "bones", text="")
			else:
				row.prop(item, prop, text="")


def draw_fit(layout, context):
	settings = context.scene.xxmi_toolbox.fit
	column = layout.column(align=True)
	column.prop(settings, "custom", icon="ARMATURE_DATA")
	column.prop(settings, "game", icon="ARMATURE_DATA")
	layout.row(align=True).prop(settings, "mode", expand=True)
	layout.row(align=True).prop(settings, "direction", expand=True)
	if settings.mode == "JOINTS" and settings.direction == "TO_CUSTOM":
		layout.prop(settings, "arms")
	if settings.mode == "JOINTS":
		layout.operator(operators.XXMI_TOOLBOX_OT_pair_bones.bl_idname, icon="LINKED")
		if settings.pairs:
			row = layout.row()
			row.template_list(
				"XXMI_TOOLBOX_UL_bone_pairs",
				"",
				settings,
				"pairs",
				settings,
				"pairs_index",
				rows=4,
			)
			column = row.column(align=True)
			column.operator(
				operators.XXMI_TOOLBOX_OT_bone_pair_add.bl_idname, text="", icon="ADD"
			)
			column.operator(
				operators.XXMI_TOOLBOX_OT_bone_pair_remove.bl_idname,
				text="",
				icon="REMOVE",
			)
	row = layout.row(align=True)
	row.scale_y = 1.3
	row.operator(
		operators.XXMI_TOOLBOX_OT_fit_proportions.bl_idname, icon="MOD_LATTICE"
	)
	row.operator(operators.XXMI_TOOLBOX_OT_apply_fit.bl_idname, icon="CHECKMARK")


def show_fit(cls, context):
	return preferences(context).show_experimental
