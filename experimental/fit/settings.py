import bpy
from bpy.props import (
	BoolProperty,
	CollectionProperty,
	EnumProperty,
	IntProperty,
	PointerProperty,
	StringProperty,
)
from bpy.types import PropertyGroup

from ...common.library import GAME_ARMATURE_KEY


def _is_armature(self, obj):
	return obj.type == "ARMATURE" and not obj.get(GAME_ARMATURE_KEY)


def _select_bone(rig, name):
	for pose_bone in rig.pose.bones:
		# Blender 5 keeps the pose selection on the pose bone, earlier versions on the bone.
		holder = pose_bone if hasattr(pose_bone, "select") else pose_bone.bone
		holder.select = pose_bone.name == name
	bone = rig.data.bones.get(name)
	if bone is not None:
		rig.data.bones.active = bone


def _show_pair(self, context):
	"""Select the active pair's bones in both armatures, to see them in Pose Mode."""
	if not 0 <= self.pairs_index < len(self.pairs):
		return
	pair = self.pairs[self.pairs_index]
	for rig, name in ((self.custom, pair.custom), (self.game, pair.game)):
		if rig is not None:
			_select_bone(rig, name)


class XXMI_TOOLBOX_BonePair(PropertyGroup):
	chain: StringProperty(name="Chain")  # type: ignore
	custom: StringProperty(name="Custom Bone")  # type: ignore
	game: StringProperty(name="Game Bone")  # type: ignore


class XXMI_TOOLBOX_FitSettings(PropertyGroup):
	custom: PointerProperty(
		name="Custom",
		type=bpy.types.Object,
		poll=_is_armature,
		description="The custom model's armature (a clean one from Save Clean Model works best)",
	)  # type: ignore
	game: PointerProperty(
		name="Game",
		type=bpy.types.Object,
		poll=_is_armature,
		description="The game armature the dumped meshes are attached to",
	)  # type: ignore
	mode: EnumProperty(
		name="Fit",
		items=[
			(
				"JOINTS",
				"Joints",
				"Move each body's joints onto the other's: for a different character swapped in",
			),
			(
				"SURFACE",
				"Surface",
				"Pull the surfaces onto the other's, bones only shaping them: for a remake of the same character",
			),
		],
		default="JOINTS",
	)  # type: ignore
	direction: EnumProperty(
		name="Proportions",
		items=[
			(
				"TO_DUMP",
				"Custom to Dump",
				"Reshape the custom meshes to the dump's proportions",
			),
			(
				"TO_CUSTOM",
				"Dump to Custom",
				"Reshape the dumped meshes to the custom model's proportions, after putting the custom model where the "
				"dump stands",
			),
		],
		default="TO_DUMP",
	)  # type: ignore
	arms: BoolProperty(
		name="Arms to Game",
		description="In game the arms bend at the game's elbows and wrists, scaled to the body: reshape the custom "
		"arms from the elbow down, as a Fit shape key, so the mesh bends there too. Shoulders and the rest of the "
		"body keep their proportions",
		default=False,
	)  # type: ignore
	pairs: CollectionProperty(type=XXMI_TOOLBOX_BonePair)  # type: ignore
	pairs_index: IntProperty(update=_show_pair)  # type: ignore
