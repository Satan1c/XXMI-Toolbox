import numpy as np
from bpy.types import Mesh, Object
from mathutils.kdtree import KDTree

from ..common.utils import positions
from .blend_layout import DX11_MAX_INFLUENCES, max_influences  # noqa: F401

# Vertex index, group index and weight of every assignment.
Weights = tuple[np.ndarray, np.ndarray, np.ndarray]


def read_weights(mesh: Mesh) -> Weights:
	"""Every (vertex, group, weight) of the mesh, as three arrays. Blender has no bulk read for these, so it's
	slow on big meshes: read once and pass the arrays on."""
	counts, groups, weights = [], [], []
	add_count, add_group, add_weight = counts.append, groups.append, weights.append
	for vert in mesh.vertices:
		elements = vert.groups
		add_count(len(elements))
		for element in elements:
			add_group(element.group)
			add_weight(element.weight)
	return (
		np.repeat(np.arange(len(counts), dtype=np.int64), counts),
		np.array(groups, dtype=np.int64),
		np.array(weights, dtype=np.float64),
	)


def is_weighted(obj: Object, *, surface_only: bool = False) -> bool:
	"""Whether any vertex (on a face when requested) has a positive weight."""
	mesh = obj.data
	vertices = mesh.vertices
	if surface_only:
		loop_verts = np.empty(len(mesh.loops), dtype=np.int32)
		mesh.loops.foreach_get("vertex_index", loop_verts)
		vertices = (mesh.vertices[int(index)] for index in np.unique(loop_verts))
	return any(
		element.weight > 0.0 for vert in vertices for element in vert.groups
	)


def unweighted_vertex_count(obj: Object) -> int:
	verts, _, weights = read_weights(obj.data)
	weighted = np.zeros(len(obj.data.vertices), dtype=bool)
	weighted[verts[weights > 0.0]] = True
	return int((~weighted).sum())


def _nearest_of(co: np.ndarray, sources: np.ndarray) -> KDTree:
	tree = KDTree(len(sources))
	for i in sources:
		tree.insert(co[i], int(i))
	tree.balance()
	return tree


def fill_missing(obj: Object) -> int:
	"""Give each vertex without any weight the weights of the nearest weighted vertex of the mesh;
	returns how many were filled. Unweighted vertices don't follow the skeleton in game."""
	mesh = obj.data
	count = len(mesh.vertices)
	verts, groups, weights = read_weights(mesh)
	keep = weights > 0.0
	verts, groups, weights = verts[keep], groups[keep], weights[keep]
	weighted = np.zeros(count, dtype=bool)
	weighted[verts] = True
	missing = np.flatnonzero(~weighted)
	if not len(missing) or not weighted.any():
		return 0

	co = positions(mesh)
	tree = _nearest_of(co, np.flatnonzero(weighted))
	# Each vertex's weights as one run of the sorted lists.
	order = np.argsort(verts, kind="stable")
	verts, groups, weights = verts[order], groups[order], weights[order]
	start = np.searchsorted(verts, np.arange(count))
	end = np.searchsorted(verts, np.arange(count), side="right")

	vertex_groups = obj.vertex_groups
	for i in missing:
		_, nearest, _ = tree.find(co[i])
		for k in range(start[nearest], end[nearest]):
			vertex_groups[int(groups[k])].add([int(i)], float(weights[k]), "REPLACE")
	return len(missing)


def _normalize_weights(
	obj: Object, verts: np.ndarray, groups: np.ndarray, weights: np.ndarray
) -> None:
	sums = np.bincount(verts, weights=weights)
	changed = ~np.isclose(sums[verts], 1.0, rtol=0, atol=1e-7)
	updates = {}
	for vert, group, value in zip(
		verts[changed], groups[changed], weights[changed] / sums[verts[changed]]
	):
		updates.setdefault((int(group), float(value)), []).append(int(vert))
	for (group, value), indices in updates.items():
		obj.vertex_groups[group].add(indices, value, "REPLACE")


def limit_and_normalize(obj: Object, limit: int | None = None) -> None:
	"""Keeps the strongest `limit` weights per vertex, by default what the object's dump layout holds."""
	if limit is None:
		limit = max_influences(obj)
	# Model Swap uses explicit lists, so weight cleanup must ignore selection and paint masks.
	verts, groups, weights = read_weights(obj.data)
	positive = weights > 0
	verts, groups, weights = verts[positive], groups[positive], weights[positive]
	if not len(verts):
		return

	order = np.lexsort((groups, -weights, verts))
	verts, groups, weights = verts[order], groups[order], weights[order]
	counts = np.bincount(verts, minlength=len(obj.data.vertices))
	starts = np.cumsum(counts) - counts
	keep = np.arange(len(verts)) - starts[verts] < limit
	for group in np.unique(groups[~keep]):
		removed = verts[(groups == group) & ~keep].tolist()
		obj.vertex_groups[int(group)].remove(removed)

	_normalize_weights(obj, verts[keep], groups[keep], weights[keep])
