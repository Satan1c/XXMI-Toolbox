from collections.abc import Callable

import numpy as np
from bpy.types import Object
from mathutils import Matrix, Quaternion, Vector

from ...common.utils import ToolError
from ...vertex_groups.weights import read_weights
from .humanoid import humanoid
from .meshes import by_group, world
from .shapekey import write_key
from .skeleton import Bone, Skeleton


def _toward(
	bones: Skeleton,
	name: str,
	targets: dict[str, Vector],
	link: Callable[[Bone], str | None],
) -> tuple[str | None, float]:
	"""The first bone with a target along the links from name, and how far its head is."""
	found, length, current = None, 0.0, name
	while link(bones[current]) is not None:
		nxt = link(bones[current])
		length += (bones[nxt].head - bones[current].head).length
		current = nxt
		if current in targets:
			found = current
			break
	return found, length


def _moves(bones: Skeleton, targets: dict[str, Vector]) -> dict[str, Vector]:
	"""Per bone, how far its head moves:
	paired joints land on their partners,
	joints between paired ones along a chain in proportion."""
	moved = {name: targets[name] - bones[name].head for name in targets}
	for name in bones:
		if name in moved:
			continue
		up, up_length = _toward(bones, name, targets, lambda b: b.parent)
		down, down_length = _toward(bones, name, targets, lambda b: b.chain)
		if up and down:
			share = up_length / ((up_length + down_length) or 1.0)
			moved[name] = moved[up].lerp(moved[down], share)
	return moved


def _carried(bone: Bone, parent_turn: Quaternion, parent_move: Matrix) -> Matrix:
	# Carried by the parent, turning with it but keeping its own size:
	# taking on the parent's stretch would warp an extra toe along the foot.
	head = bone.head
	return (
		Matrix.Translation(parent_move @ head)
		@ parent_turn.to_matrix().to_4x4()
		@ Matrix.Translation(-head)
	)


def _placed(
	bones: Skeleton,
	name: str,
	moved: dict[str, Vector],
	parent_turn: Quaternion,
	upright: bool,
) -> tuple[Quaternion, Matrix]:
	bone = bones[name]
	head = bone.head
	new_head = head + moved[name]
	end = bones[bone.chain].head if bone.chain else None
	if end is not None and bone.chain in moved:
		new_end = end + moved[bone.chain]
		old_way, new_way = end - head, new_end - new_head
		# The spine's curve and the neck's lean are each rigger's habit more than the
		# body's: following them would bend the torso and tip the head,
		# so those bones keep their parent's turn.
		turn = parent_turn if upright else old_way.rotation_difference(new_way)
		stretch = new_way.length / (old_way.length or 1.0)
		axis = old_way.normalized()
		# Stretch along the bone only: limbs get longer or shorter, not thicker.
		scale = Matrix.Identity(3) + (stretch - 1.0) * Matrix(
			[[axis[r] * axis[c] for c in range(3)] for r in range(3)]
		)
		linear = turn.to_matrix() @ scale
	else:
		turn = parent_turn
		linear = turn.to_matrix()
	return turn, Matrix.Translation(new_head) @ linear.to_4x4() @ Matrix.Translation(-head)


def _solve(
	bones: Skeleton,
	moved: dict[str, Vector],
	upright: set[str],
	name: str,
	turns: dict[str, Quaternion],
	result: dict[str, Matrix],
) -> None:
	"""Fill in the bone's turn and transform, its parent's first."""
	bone = bones[name]
	parent = bone.parent
	if parent is not None and parent not in result:
		_solve(bones, moved, upright, parent, turns, result)
	parent_turn = turns.get(parent, Quaternion())

	if name not in moved:
		turns[name] = parent_turn
		result[name] = _carried(bone, parent_turn, result.get(parent, Matrix()))
		return
	turns[name], result[name] = _placed(
		bones, name, moved, parent_turn, name in upright
	)


def _transforms(
	bones: Skeleton, targets: dict[str, Vector], upright: set[str] = frozenset()
) -> dict[str, Matrix]:
	"""Per bone, the move carrying it onto the paired body:
	paired joints land on their partners,
	joints between paired ones along a chain land in proportion,
	and the rest follow their parent."""
	moved = _moves(bones, targets)
	turns, result = {}, {}
	for name in bones:
		if name not in result:
			_solve(bones, moved, upright, name, turns, result)
	return result


def _link_trunk(bones: Skeleton) -> set[str]:
	"""Chain the spine on into the neck and return the bones that keep their parent's turn."""
	try:
		body = humanoid(bones)
		upright = {*body["spine"], *body.get("neck", [])}
		# The spine goes on into the neck, whatever else branches off the chest:
		# unpaired spine joints land in proportion between the hips and the neck.
		trunk = [*body["spine"], *body.get("neck", [])]
		for lower, upper in zip(trunk, trunk[1:]):
			bones[lower].chain = upper
	except ToolError:
		return set()
	return upright


def _moved_vertices(
	obj: Object, bone_of: dict[Object, dict[str, str]], transforms: dict[str, Matrix]
) -> np.ndarray:
	"""The mesh's vertices in world space with each bone's transform blended in by weight."""
	vertices = world(obj)
	count = len(vertices)
	verts, groups, weights = read_weights(obj.data)
	total = np.zeros(count)
	moved = np.zeros((count, 3))
	names = {vg.index: vg.name for vg in obj.vertex_groups}

	for group, v, w in by_group(verts, groups, weights):
		bone = bone_of[obj].get(names[int(group)])
		if bone not in transforms:
			continue
		m = np.array(transforms[bone])
		moved[v] += w[:, None] * (vertices[v] @ m[:3, :3].T + m[:3, 3])
		total[v] += w

	weighted = total > 0.0
	vertices[weighted] = moved[weighted] / total[weighted, None]
	return vertices


def fit(
	meshes: list[Object],
	bones: Skeleton,
	targets: dict[str, Vector],
	bone_of: dict[Object, dict[str, str]],
) -> int:
	"""Shape the meshes by their own weights so their bones' joints land on the targets, as a shape key."""
	upright = _link_trunk(bones)
	transforms = _transforms(bones, targets, upright)
	for obj in meshes:
		write_key(obj, _moved_vertices(obj, bone_of, transforms))
	return len(meshes)
