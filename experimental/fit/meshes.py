import numpy as np
from bpy.types import Object


def world(obj: Object) -> np.ndarray:
	co = np.empty(len(obj.data.vertices) * 3)
	obj.data.vertices.foreach_get("co", co)
	matrix = np.array(obj.matrix_world)
	return co.reshape(-1, 3) @ matrix[:3, :3].T + matrix[:3, 3]


def polygons(obj: Object, start: int) -> list[list[int]]:
	"""The mesh's polygons, not triangulated, as vertex index lists offset by start."""
	mesh = obj.data
	loops = np.empty(len(mesh.loops), np.int32)
	mesh.loops.foreach_get("vertex_index", loops)
	offsets = np.empty(len(mesh.polygons) + 1, np.int32)
	mesh.polygons.foreach_get("loop_start", offsets[:-1])
	offsets[-1] = len(loops)
	flat = (loops + start).tolist()
	return [flat[a:b] for a, b in zip(offsets[:-1].tolist(), offsets[1:].tolist())]


def by_group(verts: np.ndarray, groups: np.ndarray, weights: np.ndarray):
	"""(group, its vertices, their weights) per group, rows in their original order."""
	order = np.argsort(groups, kind="stable")
	verts, groups, weights = verts[order], groups[order], weights[order]
	ids, starts = np.unique(groups, return_index=True)
	ends = np.append(starts[1:], len(groups))
	for group, start, end in zip(ids, starts, ends):
		yield group, verts[start:end], weights[start:end]
