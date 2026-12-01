import numpy as np
from mathutils import Matrix, Vector

from .humanoid import humanoid
from .skeleton import Skeleton

# Joint pairing: what skipping a joint costs, against the gap in position along the chain plus the turn between them.
SKIP = 0.3
TURN = 0.5
# Fingers differing more than this, in direction from the hand (radians) plus reach (log of the ratio), aren't the same.
FINGER_COST = 0.8

Profile = list[tuple[float, Vector]]


def _reach(bones: Skeleton, chain: list[str]) -> float:
	return sum((bones[b].head - bones[a].head).length for a, b in zip(chain, chain[1:]))


def _profile(
	bones: Skeleton, chain: list[str], unit: float | None = None
) -> Profile:
	"""Each joint's position along the chain (0 to 1, or in the given unit) and the way the chain goes on from it."""
	heads = [bones[n].head for n in chain]
	steps = [(b - a).length for a, b in zip(heads, heads[1:])]
	along = np.concatenate([[0.0], np.cumsum(steps)]) / (unit or sum(steps) or 1.0)
	ways = [(b - a).normalized() for a, b in zip(heads, heads[1:])]
	ends = bones[chain[-1]]
	ways.append((ends.tail - ends.head).normalized() if len(chain) < 2 else ways[-1])
	return list(zip(along.tolist(), ways))


def _best_moves(a: Profile, b: Profile, turn: Matrix) -> np.ndarray:
	"""Per cell, the cheapest way in: 0 pairs the two joints, 1 skips one of a, 2 one of b."""
	n, m = len(a), len(b)
	cost = np.zeros((n + 1, m + 1))
	cost[:, 0] = np.arange(n + 1) * SKIP
	cost[0, :] = np.arange(m + 1) * SKIP
	move = np.zeros((n + 1, m + 1), dtype=np.int8)
	move[1:, 0], move[0, 1:] = 1, 2

	for i in range(1, n + 1):
		for j in range(1, m + 1):
			ta, wa = a[i - 1]
			tb, wb = b[j - 1]
			pair = abs(ta - tb) + TURN * (1.0 - (turn @ wa).dot(wb))
			options = (
				cost[i - 1, j - 1] + pair,
				cost[i - 1, j] + SKIP,
				cost[i, j - 1] + SKIP,
			)
			move[i, j] = int(np.argmin(options))
			cost[i, j] = options[move[i, j]]
	return move


def _align(a: Profile, b: Profile, turn: Matrix) -> list[tuple[int, int]]:
	"""Order-keeping joint pairs between two chains, skipping joints either side has no match for."""
	move = _best_moves(a, b, turn)
	pairs, i, j = [], len(a), len(b)
	while i and j:
		if move[i, j] == 0:
			pairs.append((i - 1, j - 1))
			i, j = i - 1, j - 1
		elif move[i, j] == 1:
			i -= 1
		else:
			j -= 1
	return pairs[::-1]


def _chain_pairs(
	source: Skeleton,
	target: Skeleton,
	a: dict[str, list[str]],
	b: dict[str, list[str]],
) -> list[tuple[str, str, str]]:
	pairs = []
	for label in ("spine", "neck", "L leg", "R leg", "L arm", "R arm"):
		if label in a and label in b:
			for i, j in _align(
				_profile(source, a[label]), _profile(target, b[label]), Matrix()
			):
				# A toe after the foot stays unpaired, so feet keep their own angle:
				# pointing them at the game's toes would tilt flat shoes into its heels.
				# Add the pair back for heels onto heels.
				if (
					label.endswith("leg")
					and len(b[label]) >= 4
					and j == len(b[label]) - 1
				):
					continue
				# Where riggers put the joints between hips and neck is habit
				# (one rig's upper chest sits at 59% of the way, another's at 74%):
				# only the hips are paired, the rest land in proportion.
				if label == "spine" and j > 0:
					continue
				pairs.append((label, a[label][i], b[label][j]))
	return pairs


def _match_fingers(
	source: Skeleton,
	target: Skeleton,
	fingers_a: list[list[str]],
	fingers_b: list[list[str]],
	turn: Matrix,
	scale: float,
) -> list[tuple[int, int]]:
	"""Finger index pairs, cheapest first, each finger used once; every chain starts at its hand."""
	options = []
	for ia, fa in enumerate(fingers_a):
		for ib, fb in enumerate(fingers_b):
			hand_a, hand_b = fa[0], fb[0]
			# Towards the fingertip, as a palm bone at the root would point sideways;
			# and as far, scaled to the arms,
			# so a sleeve hanging past the fingers isn't one.
			way = (turn @ (source[fa[-1]].head - source[hand_a].head)).angle(
				target[fb[-1]].head - target[hand_b].head, np.pi
			)
			reach = _reach(source, fa) * scale / (_reach(target, fb) or 1.0)
			options.append((way + abs(np.log(max(reach, 1e-6))), ia, ib))

	matched = []
	used_a, used_b = set(), set()
	for cost, ia, ib in sorted(options):
		if cost > FINGER_COST or ia in used_a or ib in used_b:
			continue
		used_a.add(ia)
		used_b.add(ib)
		matched.append((ia, ib))
	return matched


def _finger_pairs(
	source: Skeleton,
	target: Skeleton,
	a: dict[str, list[str]],
	b: dict[str, list[str]],
	side: str,
) -> list[tuple[str, str, str]]:
	# Fingers go by their way out of the hand, once the arms point the same way.
	arm_a, arm_b = a[f"{side} arm"], b[f"{side} arm"]
	way_a = source[arm_a[-1]].head - source[arm_a[0]].head
	way_b = target[arm_b[-1]].head - target[arm_b[0]].head
	turn = way_a.rotation_difference(way_b).to_matrix()
	scale = way_b.length / (way_a.length or 1.0)

	hand_a, hand_b = arm_a[-1], arm_b[-1]
	fingers_a = [[hand_a, *a[k]] for k in a if k.startswith(f"{side} finger")]
	fingers_b = [[hand_b, *b[k]] for k in b if k.startswith(f"{side} finger")]

	pairs = []
	for ia, ib in _match_fingers(source, target, fingers_a, fingers_b, turn, scale):
		fa, fb = fingers_a[ia], fingers_b[ib]
		# Distances from the hand in one unit, so the knuckles meet however each rig splits the palm.
		unit = _reach(target, fb) or 1.0
		for i, j in _align(
			_profile(source, fa, unit / scale), _profile(target, fb, unit), turn
		):
			if i and j:
				pairs.append((f"{side} finger", fa[i], fb[j]))
	return pairs


def pair_bones(source: Skeleton, target: Skeleton) -> list[tuple[str, str, str]]:
	"""(chain, source bone, target bone) for the joints of the two bodies that match."""
	a, b = humanoid(source), humanoid(target)
	pairs = _chain_pairs(source, target, a, b)
	for side in ("L", "R"):
		pairs += _finger_pairs(source, target, a, b, side)
	return pairs
