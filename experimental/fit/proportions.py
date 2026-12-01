from dataclasses import dataclass, field

import bpy
from bpy.types import Context, Object
from mathutils import Vector

from ...armature.attach import existing_spaces
from ...common.utils import ToolError, object_mode
from ...vertex_groups.ids import vg_id
from . import fit
from .scene import deformed_by, fit_armatures, no_dump_message
from .settings import XXMI_TOOLBOX_FitSettings
from .skeleton import Skeleton


@dataclass
class Inputs:
	context: Context
	settings: XXMI_TOOLBOX_FitSettings
	custom: Object
	game: Object
	custom_bones: Skeleton
	game_bones: Skeleton
	pairs: list[tuple[str, str]]
	joints: bool


@dataclass
class Plan:
	custom: Object
	joints: bool
	meshes: list[Object]
	bones: Skeleton
	targets: dict[str, Vector]
	bone_of: dict[Object, dict[str, str]]
	reference: list[Object] | None = None
	custom_meshes: list[Object] = field(default_factory=list)
	moved: Vector = field(default_factory=Vector)
	scale: float = 0.0
	arm_targets: dict[str, Vector] = field(default_factory=dict)


def _inputs(context: Context) -> Inputs:
	settings = context.scene.xxmi_toolbox.fit
	custom, game = fit_armatures(context)
	joints = settings.mode == "JOINTS"
	if joints and not settings.pairs:
		bpy.ops.xxmi_toolbox.pair_bones()

	custom_bones, game_bones = fit.skeleton(custom), fit.skeleton(game)
	pairs = [
		(item.custom, item.game)
		for item in settings.pairs
		if item.custom in custom_bones and item.game in game_bones
	]
	if joints and not pairs:
		raise ToolError("No bone pairs: run Pair Bones")
	return Inputs(context, settings, custom, game, custom_bones, game_bones, pairs, joints)


def _surface_reference(inp: Inputs) -> list[Object]:
	context, game = inp.context, inp.game
	reference = deformed_by(
		context,
		{game, *[s.armature for s in existing_spaces(context, game)]}
		if inp.settings.direction == "TO_DUMP"
		else {inp.custom},
	)
	# Checked before the rig is moved below, so a failure leaves the scene unchanged.
	fit.check_surface(reference)
	return reference


def _own_bone_of(meshes: list[Object]) -> dict[Object, dict[str, str]]:
	return {obj: {vg.name: vg.name for vg in obj.vertex_groups} for obj in meshes}


def _dump_bone_of(
	meshes: list[Object], spaces: dict[Object, dict[str, str]]
) -> dict[Object, dict[str, str]]:
	bone_of = {}
	for obj in meshes:
		ids = next(
			spaces[mod.object]
			for mod in obj.modifiers
			if mod.type == "ARMATURE" and mod.object in spaces
		)
		bone_of[obj] = {
			vg.name: ids[vg_id(vg.name)]
			for vg in obj.vertex_groups
			if vg_id(vg.name) in ids
		}
	return bone_of


def _plan_to_dump(inp: Inputs) -> Plan:
	meshes = deformed_by(inp.context, {inp.custom})
	targets = {c: inp.game_bones[g].head for c, g in inp.pairs}
	return Plan(
		inp.custom, inp.joints, meshes, inp.custom_bones, targets, _own_bone_of(meshes)
	)


def _stand_on_dump(
	inp: Inputs,
	following: list[Object],
	custom_meshes: list[Object],
	meshes: list[Object],
) -> Vector:
	"""Put the custom model on the dump's floor, and over it by the paired joints; returns how far it moved."""
	context, custom = inp.context, inp.custom
	moved = Vector()
	moved.z = fit.stand_on_floor(custom, following, custom_meshes, meshes)
	floor = fit.lowest(meshes)
	heads = {name: bone.head for name, bone in inp.game_bones.items()}
	body = [
		(item.custom, item.game)
		for item in inp.settings.pairs
		if not item.chain.endswith("finger")
		and item.custom in inp.custom_bones
		and item.game in heads
	]

	if inp.joints and len(body) >= 3 and floor is not None:
		context.view_layer.update()
		_, offset = fit.game_scale(fit.skeleton(custom), heads, body, floor)
		fit.move(custom, following, -offset)
		moved -= offset
	return moved


def _fit_arms(
	inp: Inputs, custom_bones: Skeleton
) -> tuple[float, dict[str, Vector]]:
	"""The scale the arms are fitted at and their targets, noted on the custom armature for the mod."""
	if fit.GAME_SCALE_KEY in inp.custom:
		del inp.custom[fit.GAME_SCALE_KEY]
	if not (inp.joints and inp.settings.arms):
		return 0.0, {}

	scale, targets = fit.arm_targets(
		custom_bones,
		inp.game_bones,
		[(i.custom, i.game, i.chain) for i in inp.settings.pairs],
	)
	inp.custom[fit.GAME_SCALE_KEY] = scale
	return scale, targets


def _plan_to_custom(inp: Inputs) -> Plan:
	context, custom = inp.context, inp.custom
	spaces = {
		space.armature: space.bones for space in existing_spaces(context, inp.game)
	}
	meshes = deformed_by(context, set(spaces))
	if not meshes:
		raise ToolError(no_dump_message(context, inp.game, bool(spaces)))

	following = [
		obj
		for obj in context.scene.objects
		if any(
			mod.type == "ARMATURE" and mod.object == custom for mod in obj.modifiers
		)
	]
	custom_meshes = deformed_by(context, {custom})
	moved = _stand_on_dump(inp, following, custom_meshes, meshes)

	context.view_layer.update()
	custom_bones = fit.skeleton(custom)
	scale, arm_targets = _fit_arms(inp, custom_bones)
	targets = {
		g: arm_targets.get(c, custom_bones[c].head) for c, g in inp.pairs
	}
	return Plan(
		custom,
		inp.joints,
		meshes,
		inp.game_bones,
		targets,
		_dump_bone_of(meshes, spaces),
		custom_meshes=custom_meshes,
		moved=moved,
		scale=scale,
		arm_targets=arm_targets,
	)


def make_plan(context: Context) -> Plan:
	"""What to fit and onto what; everything that can fail is checked before the scene is changed."""
	inp = _inputs(context)
	reference = None if inp.joints else _surface_reference(inp)

	plan = (
		_plan_to_dump(inp)
		if inp.settings.direction == "TO_DUMP"
		else _plan_to_custom(inp)
	)
	if not plan.meshes:
		raise ToolError("No visible meshes to reshape")
	plan.reference = reference
	return plan


def run_plan(context: Context, plan: Plan) -> int:
	with object_mode(context):
		if not plan.joints:
			return fit.fit_surface(plan.meshes, plan.bones, plan.bone_of, plan.reference)

		count = fit.fit(plan.meshes, plan.bones, plan.targets, plan.bone_of)
		if plan.arm_targets:
			count += fit.fit(
				plan.custom_meshes,
				fit.skeleton(plan.custom),
				plan.arm_targets,
				_own_bone_of(plan.custom_meshes),
			)
		return count


def report_message(plan: Plan, count: int) -> str:
	message = f"Added a {fit.FIT_KEY} shape key to {count} meshes"
	if plan.moved.length > 1e-4:
		message += f"; moved the custom model {plan.moved.length * 100:.1f} cm onto the dump's place"
	if plan.arm_targets:
		message += f"; its arms fitted to the game's joints at {plan.scale:.3f} times the game's size: apply the Fit key on its meshes too"
	return message
