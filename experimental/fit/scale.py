import numpy as np
from mathutils import Vector

from .skeleton import Skeleton, path_to

# Where the custom armature keeps the scale its arms were fitted at, for the mod to be told.
GAME_SCALE_KEY = "XXMI_Toolbox:GameScale"


def arm_targets(
	custom: Skeleton, game: Skeleton, pairs: list[tuple[str, str, str]]
) -> tuple[float, dict[str, Vector]]:
	"""The scale the game gives the custom body (through the rest space's origin,
	as Offset measures it) and where the custom arms' joints have to be for the game
	to bend them where the mesh does: elbows, wrists and fingers on the game's
	scaled joints, shoulders where they are, for the upper arm to stretch between."""
	pairs = [(c, g, chain) for c, g, chain in pairs if c in custom and g in game]
	body = [(c, g) for c, g, chain in pairs if not chain.endswith("finger")]
	den = sum(game[g].head.length_squared for _, g in body)
	scale = sum(game[g].head.dot(custom[c].head) for c, g in body) / den if den else 1.0

	targets = {}
	for side in ("L arm", "R arm"):
		chain = sorted(
			((c, g) for c, g, label in pairs if label == side),
			key=lambda pair: len(path_to(game, pair[1])),
		)
		if len(chain) < 3:
			continue
		# The first pair is the collarbone, the second the shoulder.
		targets[chain[1][0]] = custom[chain[1][0]].head.copy()
		for c, g in chain[2:]:
			targets[c] = game[g].head * scale

	for c, g, label in pairs:
		if label.endswith("finger"):
			targets[c] = game[g].head * scale
	return scale, targets


def game_scale(
	custom: Skeleton,
	game_heads: dict[str, Vector],
	pairs: list[tuple[str, str]],
	floor: float,
) -> tuple[float, Vector]:
	"""The scale the game gives the custom body,
	about the floor as the Offset library does,
	and the custom body's horizontal offset from the game's,
	both fitted to the paired joints."""
	rows, values = [], []
	for c, g in pairs:
		game_head = game_heads[g] - Vector((0.0, 0.0, floor))
		custom_head = custom[c].head - Vector((0.0, 0.0, floor))
		for axis in range(3):
			rows.append([game_head[axis], float(axis == 0), float(axis == 1)])
			values.append(custom_head[axis])
	(scale, x, y), *_ = np.linalg.lstsq(np.array(rows), np.array(values), rcond=None)
	return float(scale), Vector((x, y, 0.0))
