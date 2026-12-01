from dataclasses import dataclass, field

from bpy.types import Object
from mathutils import Vector


@dataclass
class Bone:
	head: Vector
	tail: Vector
	parent: str | None
	children: list[str] = field(default_factory=list)
	# The child that carries on this bone's chain, whose head is where the bone ends.
	chain: str | None = None


Skeleton = dict[str, Bone]


def skeleton(rig: Object) -> Skeleton:
	matrix = rig.matrix_world
	bones = {
		b.name: Bone(
			matrix @ b.head_local,
			matrix @ b.tail_local,
			b.parent.name if b.parent else None,
			[c.name for c in b.children],
		)
		for b in rig.data.bones
	}
	_mark_chains(bones)
	return bones


def _mark_chains(bones: Skeleton) -> None:
	for bone in bones.values():
		children = sorted(
			bone.children, key=lambda c: -(bones[c].head - bone.head).length
		)
		gaps = [(bones[c].head - bone.head).length for c in children]
		if children and gaps[0] > 1e-5 and (len(gaps) == 1 or gaps[0] >= gaps[1] * 1.5):
			bone.chain = children[0]


def path_to(bones: Skeleton, name: str) -> list[str]:
	path = [name]
	while bones[path[-1]].parent is not None:
		path.append(bones[path[-1]].parent)
	return path[::-1]


def descendants(bones: Skeleton, name: str) -> list[str]:
	found, stack = [], list(bones[name].children)
	while stack:
		child = stack.pop()
		found.append(child)
		stack.extend(bones[child].children)
	return found


def skeleton_height(bones: Skeleton) -> float:
	heights = [bone.head.z for bone in bones.values()]
	return (max(heights) - min(heights)) or 1.0
