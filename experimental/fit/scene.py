from bpy.types import Context, Object

from ...common.library import GAME_ARMATURE_KEY
from ...common.utils import ToolError


def fit_armatures(context: Context) -> tuple[Object, Object]:
	settings = context.scene.xxmi_toolbox.fit
	custom, game = settings.custom, settings.game
	if custom is None or game is None:
		raise ToolError("Pick the custom armature and the game armature")
	if custom == game:
		raise ToolError("The custom and the game armature must differ")
	return custom, game


def no_dump_message(context: Context, game: Object, has_ids: bool) -> str:
	# Name the game armature the dumped meshes do follow, if it isn't the picked one.
	followed = {
		mod.object.get(GAME_ARMATURE_KEY)
		for obj in context.view_layer.objects
		if obj.type == "MESH"
		for mod in obj.modifiers
		if mod.type == "ARMATURE" and mod.object and mod.object.get(GAME_ARMATURE_KEY)
	}
	followed.discard(game)
	if followed:
		names = ", ".join(sorted(rig.name for rig in followed if rig))
		return f"The dumped meshes follow {names}, not {game.name}: pick that as the game armature"
	if not has_ids:
		return (
			f"Nothing is attached to {game.name}: attach the dumped meshes to it first"
		)
	return f"No visible dumped meshes follow {game.name}'s ID armatures"


def deformed_by(context: Context, armatures: set[Object]) -> list[Object]:
	return [
		obj
		for obj in context.view_layer.objects
		if obj.type == "MESH"
		and obj.visible_get()
		and any(
			mod.type == "ARMATURE" and mod.object in armatures for mod in obj.modifiers
		)
	]
