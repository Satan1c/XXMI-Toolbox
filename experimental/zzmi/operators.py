from math import isclose

from bpy.props import BoolProperty, FloatProperty, StringProperty
from bpy.types import Operator

from ...common.operators import PerMeshOperator, report_results
from ...common.utils import ToolError, object_mode
from . import merged_indices, mod_setup


class XXMI_TOOLBOX_OT_shift_imported_meshes(Operator):
	bl_idname = "xxmi_toolbox.shift_imported_meshes"
	bl_label = "Shift Imported Meshes"
	bl_description = (
		"Shift every mesh in the scene named after a component of XXMI Tools' dump to MergedSkeleton's merged "
		"indices, then fill gaps and sort so XXMI Tools exports them as such. Meshes already shifted are skipped"
	)
	bl_options = {"REGISTER", "UNDO"}

	def execute(self, context):
		try:
			with object_mode(context):
				shifted, errors = merged_indices.shift_imported(context)
		except (ToolError, OSError) as e:
			self.report({"ERROR"}, str(e))
			return {"CANCELLED"}
		report_results(self, f"Shifted {shifted} meshes to merged indices", errors)
		return {"FINISHED"}


class XXMI_TOOLBOX_OT_to_merged_indices(PerMeshOperator, Operator):
	bl_idname = "xxmi_toolbox.to_merged_indices"
	bl_label = "To Merged Indices"
	bl_description = (
		"Shift the selected meshes' vertex group IDs to the merged indices of the picked component, "
		"for meshes not named after one"
	)

	component: StringProperty(name="Component")  # type: ignore

	def execute(self, context):
		try:
			_, components = merged_indices.merged_table(context)
		except (ToolError, OSError) as e:
			self.report({"ERROR"}, str(e))
			return {"CANCELLED"}
		self.found = next((c for c in components if c[0] == self.component), None)
		if self.found is None:
			self.report({"ERROR"}, f"No component {self.component!r} in the dump")
			return {"CANCELLED"}
		return super().execute(context)

	def process(self, context, obj):
		merged_indices.to_merged(obj, self.found[1], self.found[2])


class XXMI_TOOLBOX_OT_to_own_indices(PerMeshOperator, Operator):
	bl_idname = "xxmi_toolbox.to_own_indices"
	bl_label = "To Own Indices"
	bl_description = "Shift vertex groups from merged indices back to the component's own, for meshes not weighted to other components' bones"

	def execute(self, context):
		try:
			_, self.components = merged_indices.merged_table(context)
		except (ToolError, OSError):
			self.components = []
		return super().execute(context)

	def process(self, context, obj):
		first = obj.get(merged_indices.MERGED_OFFSET_KEY)
		count = next((c[2] for c in self.components if c[1] == first), None)
		merged_indices.to_own(obj, count)


class XXMI_TOOLBOX_OT_use_object_offset_scale(Operator):
	bl_idname = "xxmi_toolbox.use_object_offset_scale"
	bl_label = "Use Active Object Scale"
	bl_description = "Copy the active object's uniform Scale into the Offset field"

	@classmethod
	def poll(cls, context):
		return context.active_object is not None

	def execute(self, context):
		x, y, z = context.active_object.scale
		if x <= 0 or not (isclose(x, y, rel_tol=1e-5) and isclose(x, z, rel_tol=1e-5)):
			self.report(
				{"ERROR"}, "The active object must have positive, uniform Scale"
			)
			return {"CANCELLED"}
		settings = context.scene.xxmi_toolbox.zzmi
		settings.offset_manual_scale = True
		settings.offset_scale = x
		return {"FINISHED"}


class XXMI_TOOLBOX_OT_set_up_zzmi_mod(Operator):
	bl_idname = "xxmi_toolbox.set_up_zzmi_mod"
	bl_label = "Set Up Exported Mod"
	bl_description = (
		"Set up MergedSkeleton or Offset for the exported mod and hide the picked parts. "
		"The original INI is kept as <ini>.offset-backup"
	)

	offset: BoolProperty(name="Offset", default=False)  # type: ignore
	merged: BoolProperty(name="MergedSkeleton", default=False)  # type: ignore
	manual_scale: BoolProperty(name="Manual Scale")  # type: ignore
	scale: FloatProperty(name="Scale", default=1.0, min=0.0001)  # type: ignore
	hide: StringProperty(name="Hide", description="Comma-separated components to hide")  # type: ignore

	def execute(self, context):
		try:
			lines = mod_setup.set_up_mod(
				context,
				self.offset,
				self.merged,
				[n for n in self.hide.split(",") if n],
				scale=round(self.scale, 4) if self.manual_scale else None,
			)
		except (ToolError, OSError) as e:
			for line in str(e).splitlines():
				self.report({"ERROR"}, line)
			return {"CANCELLED"}
		for line in lines:
			self.report({"WARNING"} if "WARNING" in line else {"INFO"}, line)
		return {"FINISHED"}
