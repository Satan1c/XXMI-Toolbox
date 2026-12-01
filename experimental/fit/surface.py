import numpy as np
from bpy.types import Object
from mathutils.bvhtree import BVHTree

from ...common.utils import ToolError
from ...vertex_groups.weights import read_weights
from .meshes import polygons, world
from .shapekey import write_key
from .skeleton import Skeleton

# Surface fit: rounds of matching, how far
# (relative to the model's height) a match may be,
# how much bones keep to their parent's move, and how many vertices are sampled at most.
ROUNDS = 6
REACH = 0.06
STIFFNESS = 1.0
SAMPLES = 20000
NO_SURFACE = "Nothing to fit onto: the other model has no visible meshes"


def check_surface(reference: list[Object]) -> None:
	if not any(len(obj.data.polygons) for obj in reference):
		raise ToolError(NO_SURFACE)


def _reference_tree(reference: list[Object]) -> tuple[BVHTree, float]:
	"""The reference surfaces as one tree, and their height."""
	points, faces = [], []
	for obj in reference:
		start = sum(len(p) for p in points)
		points.append(world(obj))
		faces += polygons(obj, start)
	if not faces:
		raise ToolError(NO_SURFACE)

	points = np.concatenate(points)
	tree = BVHTree.FromPolygons(points.tolist(), faces)
	return tree, float(points[:, 2].max() - points[:, 2].min()) or 1.0


def _normals(obj: Object, count: int) -> np.ndarray:
	"""Unit vertex normals in world space."""
	normal = np.empty(count * 3)
	obj.data.vertices.foreach_get("normal", normal)
	normal = normal.reshape(-1, 3) @ np.array(obj.matrix_world.to_3x3().inverted()).T
	return normal / np.maximum(np.linalg.norm(normal, axis=1), 1e-12)[:, None]


def _bone_weights(
	obj: Object,
	index: dict[str, int],
	bone_of: dict[Object, dict[str, str]],
	count: int,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
	"""(vertex, bone index, share of the vertex's weight) per weight on a bone of the skeleton."""
	verts, groups, weights = read_weights(obj.data)
	names = {vg.index: vg.name for vg in obj.vertex_groups}
	group_bone = np.full(max(names, default=-1) + 1, -1)
	for g, name in names.items():
		group_bone[g] = index.get(bone_of[obj].get(name), -1)

	bone = group_bone[groups]
	keep = (bone >= 0) & (weights > 0.0)
	verts, bone, weights = verts[keep], bone[keep], weights[keep]
	total = np.bincount(verts, weights, minlength=count)
	return verts, bone, weights / total[verts]


def _gather(
	meshes: list[Object],
	bones: Skeleton,
	bone_of: dict[Object, dict[str, str]],
) -> tuple[np.ndarray, ...]:
	"""All meshes' weights as (rows, cols, vals) over one vertex numbering, with their rest positions, normals and
	where each mesh's vertices start."""
	index = {name: i for i, name in enumerate(bones)}
	rows, cols, vals, rest, normals, owners = [], [], [], [], [], []
	for obj in meshes:
		vertices = world(obj)
		count = len(vertices)
		offset = sum(len(r) for r in rest)
		verts, bone, shares = _bone_weights(obj, index, bone_of, count)
		rows.append(verts + offset)
		cols.append(bone)
		vals.append(shares)
		rest.append(vertices)
		normals.append(_normals(obj, count))
		owners.append((obj, offset, count))
	return (
		np.concatenate(rows),
		np.concatenate(cols),
		np.concatenate(vals),
		np.concatenate(rest),
		np.concatenate(normals),
		owners,
	)


def _sample_weights(
	rows: np.ndarray, cols: np.ndarray, vals: np.ndarray, n: int
) -> tuple[np.ndarray, np.ndarray]:
	"""The sampled vertices and their weight matrix over the n bones."""
	weighted = np.unique(rows)
	sample = weighted[:: max(1, len(weighted) // SAMPLES)]
	picked = np.isin(rows, sample)
	a = np.zeros((len(sample), n))
	np.add.at(a, (np.searchsorted(sample, rows[picked]), cols[picked]), vals[picked])
	return sample, a


def _smoothness(bones: Skeleton) -> np.ndarray:
	"""Bones keep to their parent's move; those no vertex reaches still follow it."""
	index = {name: i for i, name in enumerate(bones)}
	n = len(bones)
	smooth = np.zeros((n, n))
	for name, bone in bones.items():
		if bone.parent in index:
			i, j = index[name], index[bone.parent]
			smooth[i, i] += 1.0
			smooth[j, j] += 1.0
			smooth[i, j] -= 1.0
			smooth[j, i] -= 1.0
	return smooth


def _nearest_goals(
	tree: BVHTree,
	reach: float,
	current: np.ndarray,
	sample_normals: np.ndarray,
) -> np.ndarray:
	"""Per point, the nearest reference surface point facing the same way, NaN where there is none."""
	goal = np.full_like(current, np.nan)
	for k, point in enumerate(current):
		found, normal, _, _ = tree.find_nearest(point, reach)
		if found is not None and sample_normals[k].dot(normal) > 0.3:
			goal[k] = found
	return goal


def _solve_moves(
	tree: BVHTree,
	height: float,
	rest: np.ndarray,
	normals: np.ndarray,
	sample: np.ndarray,
	a: np.ndarray,
	smooth: np.ndarray,
) -> np.ndarray:
	"""Per bone, the move that lands its sampled vertices on the reference over a few rounds of matching."""
	n = len(smooth)
	stiffness = STIFFNESS * len(sample) / n
	moves = np.zeros((n, 3))
	for _ in range(ROUNDS):
		current = rest[sample] + a @ moves
		goal = _nearest_goals(tree, REACH * height, current, normals[sample])
		hit = ~np.isnan(goal[:, 0])
		if not hit.any():
			break
		system = a[hit].T @ a[hit] + stiffness * smooth + 1e-6 * np.eye(n)
		moves = np.linalg.solve(system, a[hit].T @ (goal[hit] - rest[sample][hit]))
	return moves


def fit_surface(
	meshes: list[Object],
	bones: Skeleton,
	bone_of: dict[Object, dict[str, str]],
	reference: list[Object],
) -> int:
	"""Shape the meshes by their own weights onto the reference surfaces,
	as a shape key: each bone is moved
	so its vertices land on the nearest reference surface facing the same way,
	keeping close to its parent's move."""
	tree, height = _reference_tree(reference)
	rows, cols, vals, rest, normals, owners = _gather(meshes, bones, bone_of)
	sample, a = _sample_weights(rows, cols, vals, len(bones))
	moves = _solve_moves(
		tree, height, rest, normals, sample, a, _smoothness(bones)
	)

	shift = np.zeros_like(rest)
	np.add.at(shift, rows, vals[:, None] * moves[cols])
	for obj, offset, count in owners:
		write_key(obj, rest[offset : offset + count] + shift[offset : offset + count])
	return len(meshes)
