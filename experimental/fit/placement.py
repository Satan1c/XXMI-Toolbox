import numpy as np
from bpy.types import Object
from mathutils import Matrix, Vector

from .meshes import world


def lowest(objects: list[Object]) -> float | None:
	"""The lowest point of the meshes' faces, world space."""
	heights = []
	for obj in objects:
		if not obj.data.polygons:
			continue
		# Dumped meshes keep the whole vertex buffer, stray vertices outside every face included.
		used = np.empty(len(obj.data.loops), dtype=np.int32)
		obj.data.loops.foreach_get("vertex_index", used)
		heights.append(world(obj)[np.unique(used), 2].min())
	return float(min(heights)) if heights else None


def move(rig: Object, objects: list[Object], offset: Vector) -> None:
	"""Move the rig and the objects in world space, each once however they're parented."""
	moved = {rig, *objects}
	shift = Matrix.Translation(offset)
	for obj in moved:
		parent = obj.parent
		while parent is not None and parent not in moved:
			parent = parent.parent
		if parent is None:
			obj.matrix_world = shift @ obj.matrix_world


def stand_on_floor(
	rig: Object, objects: list[Object], meshes: list[Object], floor: list[Object]
) -> float:
	"""Move the rig and the objects so the meshes' lowest point meets the floor meshes'; returns how far up."""
	own, ground = lowest(meshes), lowest(floor)
	if own is None or ground is None or abs(ground - own) < 1e-4:
		return 0.0
	move(rig, objects, Vector((0.0, 0.0, ground - own)))
	return ground - own
