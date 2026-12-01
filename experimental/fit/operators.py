from bpy.types import Context, Object, Operator

from ...armature.attach import existing_spaces
from ...common.utils import ToolError, object_mode, selected_meshes
from ...vertex_groups import remap
from ...vertex_groups.ids import vg_id
from . import fit
from .proportions import make_plan, report_message, run_plan
from .scene import fit_armatures


def _source_bones(
	sources: list[Object], spaces: dict[Object, dict[str, str]]
) -> dict[str, str]:
	"""Per source vertex group name, the game bone its ID stands for."""
	source_bones = {}
	for obj in sources:
		ids = next(
			(
				spaces[mod.object]
				for mod in obj.modifiers
				if mod.type == "ARMATURE" and mod.object in spaces
			),
			None,
		)
		for vg in obj.vertex_groups if ids else ():
			if vg_id(vg.name) in ids:
				source_bones.setdefault(vg.name, ids[vg_id(vg.name)])
	return source_bones


def follow_pairs(context: Context, sources: list[Object]) -> remap.Choose | None:
	"""With bones paired for Fit Proportions and the sources attached to
	that game armature,
	the remap keeps every custom bone to the same part of the body as its pair."""
	settings = context.scene.xxmi_toolbox.fit
	custom, game = settings.custom, settings.game
	if custom is None or game is None or custom == game or not settings.pairs:
		return None

	spaces = {space.armature: space.bones for space in existing_spaces(context, game)}
	source_bones = _source_bones(sources, spaces)
	if not source_bones:
		return None

	custom_bones, game_bones = fit.skeleton(custom), fit.skeleton(game)
	pairs = {item.custom: item.game for item in settings.pairs}
	limbs = {
		item.custom for item in settings.pairs if item.chain.endswith(("arm", "leg"))
	}
	return lambda totals, names: fit.follow_pairs(
		totals, names, source_bones, custom_bones, game_bones, pairs, limbs
	)


class XXMI_TOOLBOX_OT_pair_bones(Operator):
	bl_idname = "xxmi_toolbox.pair_bones"
	bl_label = "Pair Bones"
	bl_description = (
		"Find the matching joints of the custom and the game armature by the shape of their bodies (spine, neck, "
		"arms, legs, fingers), without relying on bone names. Toes stay unpaired, so feet keep their own angle. "
		"Check the list and fix any pair before fitting: clicking a pair selects its bones, to see in Pose Mode"
	)
	bl_options = {"REGISTER", "UNDO"}

	def execute(self, context: Context) -> set[str]:
		settings = context.scene.xxmi_toolbox.fit
		try:
			custom, game = fit_armatures(context)
			pairs = fit.pair_bones(fit.skeleton(custom), fit.skeleton(game))
		except ToolError as e:
			self.report({"ERROR"}, str(e))
			return {"CANCELLED"}
		settings.pairs.clear()
		for chain, custom_bone, game_bone in pairs:
			item = settings.pairs.add()
			item.chain, item.custom, item.game = chain, custom_bone, game_bone
		self.report({"INFO"}, f"Paired {len(pairs)} joints")
		return {"FINISHED"}


class XXMI_TOOLBOX_OT_fit_proportions(Operator):
	bl_idname = "xxmi_toolbox.fit_proportions"
	bl_label = "Fit Proportions"
	bl_description = (
		"Reshape one model to the other's proportions as a Fit shape key, by its own weights, so weights copy over "
		"well. Custom to Dump reshapes the custom armature's visible meshes, Dump to Custom the dumped meshes. Apply "
		"Fit before exporting: exporters take the base shape"
	)
	bl_options = {"REGISTER", "UNDO"}

	def execute(self, context: Context) -> set[str]:
		try:
			plan = make_plan(context)
			count = run_plan(context, plan)
		except ToolError as e:
			self.report({"ERROR"}, str(e))
			return {"CANCELLED"}

		self.report({"INFO"}, report_message(plan, count))
		return {"FINISHED"}


class XXMI_TOOLBOX_OT_apply_fit(Operator):
	bl_idname = "xxmi_toolbox.apply_fit"
	bl_label = "Apply Fit"
	bl_description = (
		"Make the Fit shape key the selected meshes' own shape once weights are copied, as exporters take the base "
		"shape. Other shape keys keep what they add"
	)
	bl_options = {"REGISTER", "UNDO"}

	@classmethod
	def poll(cls, context: Context) -> bool:
		return any(
			obj.data.shape_keys and fit.FIT_KEY in obj.data.shape_keys.key_blocks
			for obj in selected_meshes(context)
		)

	def execute(self, context: Context) -> set[str]:
		with object_mode(context):
			count = sum(fit.apply_fit(obj) for obj in selected_meshes(context))
		self.report({"INFO"}, f"Applied the Fit shape to {count} meshes")
		return {"FINISHED"}


class XXMI_TOOLBOX_OT_bone_pair_add(Operator):
	bl_idname = "xxmi_toolbox.bone_pair_add"
	bl_label = "Add Bone Pair"
	bl_description = "Add a pair to fill in with a custom bone and the game bone its joint should land on"
	bl_options = {"REGISTER", "UNDO"}

	def execute(self, context: Context) -> set[str]:
		settings = context.scene.xxmi_toolbox.fit
		settings.pairs.add().chain = "added"
		settings.pairs_index = len(settings.pairs) - 1
		return {"FINISHED"}


class XXMI_TOOLBOX_OT_bone_pair_remove(Operator):
	bl_idname = "xxmi_toolbox.bone_pair_remove"
	bl_label = "Remove Bone Pair"
	bl_description = "Remove the selected pair: its custom bone then turns with its parent instead of landing on a game joint"
	bl_options = {"REGISTER", "UNDO"}

	@classmethod
	def poll(cls, context: Context) -> bool:
		settings = context.scene.xxmi_toolbox.fit
		return 0 <= settings.pairs_index < len(settings.pairs)

	def execute(self, context: Context) -> set[str]:
		settings = context.scene.xxmi_toolbox.fit
		settings.pairs.remove(settings.pairs_index)
		settings.pairs_index = min(settings.pairs_index, len(settings.pairs) - 1)
		return {"FINISHED"}
