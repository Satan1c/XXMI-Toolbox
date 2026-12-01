from collections.abc import Callable

import numpy as np
from mathutils import Vector

from .skeleton import Skeleton, skeleton_height

# Remap by pairs: joints this close (relative to the skeleton's height) are one;
# bones this near the middle are central;
# a bone takes a group only if it holds this share of its overlap.
SAME_JOINT = 0.02
CENTRE = 0.015
FOLLOW = 0.1
# A bone partway along a limb segment, this near its line (relative to the segment's length), is one of its bands:
# twist bones sit on it, physics bones hanging off the surface don't.
BAND = 0.05


def _anchors(bones: Skeleton, paired: set[str]) -> dict[str, tuple[str | None, int]]:
	"""Per bone, the nearest paired bone up its hierarchy and how many steps up it is.
	A paired child at the bone's own head counts as the bone itself:
	a rig's head bone with a game head bone grafted on at the same joint."""
	near = SAME_JOINT * skeleton_height(bones)
	anchors = {}
	for name in bones:
		current, steps = name, 0
		while current is not None and current not in paired:
			bone = bones[current]
			at_head = next(
				(
					child
					for child in bone.children
					if child in paired and (bones[child].head - bone.head).length < near
				),
				None,
			)
			if at_head is not None:
				current = at_head
				break
			current, steps = bone.parent, steps + 1
		anchors[name] = (current, steps)
	return anchors


def _sides(bones: Skeleton, paired: set[str]) -> dict[str, int]:
	# Pairs come left and right alike, so their mean is the middle.
	middle = float(np.mean([bones[name].head.x for name in paired]))
	centre = CENTRE * skeleton_height(bones)
	return {
		name: 0
		if abs(bone.head.x - middle) < centre
		else (1 if bone.head.x > middle else -1)
		for name, bone in bones.items()
	}


def _along(start: Vector, end: Vector, point: Vector) -> float | None:
	"""How far along start→end the point is (0 at start, 1 at end), or None if it's off the segment's line."""
	way = end - start
	if way.length < 1e-6:
		return None
	share = (point - start).dot(way) / way.length_squared
	if (point - (start + way * share)).length > BAND * way.length:
		return None
	return share


def _segment_end(bones: Skeleton, start: str, paired: set[str]) -> str | None:
	"""The nearest paired bone below:
	where the segment from start ends, whatever else hangs off on the way
	(a cuff's strands beside the hand)."""
	level = list(bones[start].children)
	while level:
		found = [name for name in level if name in paired]
		if found:
			return min(
				found, key=lambda name: (bones[name].head - bones[start].head).length
			)
		level = [child for name in level for child in bones[name].children]
	return None


def _depth(bones: Skeleton, name: str) -> int:
	count = 0
	while bones[name].parent is not None:
		name, count = bones[name].parent, count + 1
	return count


class _Follower:
	"""The state follow_pairs decides each custom bone's group from."""

	def __init__(
		self,
		totals: dict[str, np.ndarray],
		source_names: list[str],
		source_bones: dict[str, str],
		custom: Skeleton,
		game: Skeleton,
		pairs: dict[str, str],
		limbs: set[str],
	) -> None:
		self.totals = totals
		self.source_names = source_names
		self.source_bones = source_bones
		self.custom = custom
		self.game = game
		self.pairs = pairs
		self.limbs = limbs
		self.paired = set(pairs)

		self.group_of = {}
		for i, name in enumerate(source_names):
			if source_bones.get(name) in game:
				self.group_of.setdefault(source_bones[name], i)

		self.custom_anchors = _anchors(custom, self.paired)
		game_anchors = _anchors(game, set(pairs.values()))
		self.custom_sides = _sides(custom, self.paired)
		game_sides = _sides(game, set(pairs.values()))
		self.of_group = [
			(game_anchors[bone], game_sides[bone])
			if (bone := source_bones.get(name)) in game
			else ((None, 0), 0)
			for name in source_names
		]

		self.overall = sum(totals.values(), np.zeros(len(source_names)))
		self._stand_in_groups()

	def _stand_in_groups(self) -> None:
		# A paired game bone without a group of its own (a forearm covered by twist
		# and sleeve bones) stands in by the nearest weighted bone hanging off it,
		# the most overlapped of those.
		for bone in set(self.pairs.values()) - set(self.group_of):
			under = [
				(group_steps, -self.overall[i], i)
				for i, ((group_anchor, group_steps), _) in enumerate(self.of_group)
				if group_anchor == bone
			]
			if under:
				self.group_of[bone] = min(under)[2]

	def _nearest_band(self, game_start: str, game_end: str, share: float) -> int | None:
		bands = []
		for i, ((group_anchor, _), _) in enumerate(self.of_group):
			if group_anchor != game_start:
				continue
			at = _along(
				self.game[game_start].head,
				self.game[game_end].head,
				self.game[self.source_bones[self.source_names[i]]].head,
			)
			if at is not None and -0.05 <= at < 1.0:
				bands.append((round(abs(at - share), 2), -self.overall[i], i))
		return min(bands)[2] if bands else None

	def band(self, name: str, anchor: str | None) -> int | None:
		end = (
			_segment_end(self.custom, anchor, self.paired)
			if anchor in self.limbs
			else None
		)
		if end not in self.limbs or end not in self.pairs:
			return None

		share = _along(
			self.custom[anchor].head, self.custom[end].head, self.custom[name].head
		)
		if share is None or not 0.05 < share < 0.95:
			return None
		return self._nearest_band(self.pairs[anchor], self.pairs[end], share)

	def _limb_finish(self, anchor: str, end: str | None) -> Vector | None:
		# A limb's last paired bone (the foot) runs on along the game's chain (to the toe).
		onward = self.game[self.pairs[anchor]].chain
		if end in self.pairs:
			return self.game[self.pairs[end]].head
		return self.game[onward].head if onward is not None else None

	def limb_line(self, anchor: str) -> Callable[[int], bool] | None:
		"""For a custom bone hanging off an arm or leg:
		whether a source group's bone lies on that limb's line (the limb bone,
		its twist bands, its joint's helpers).
		Physics chains hanging beside it (a wide sleeve's) swing on their own,
		and what hangs off a custom limb (a cuff, a sleeve's claw)
		has to move with it."""
		if anchor not in self.limbs:
			return None
		start = self.game[self.pairs[anchor]].head
		finish = self._limb_finish(
			anchor, _segment_end(self.custom, anchor, self.paired)
		)

		def on(i: int) -> bool:
			head = self.game[self.source_bones[self.source_names[i]]].head
			if finish is None:
				bone = self.game[self.pairs[anchor]]
				return (head - start).length <= BAND * (bone.tail - bone.head).length
			at = _along(start, finish, head)
			return at is not None and -0.05 <= at <= 1.05

		return on

	def inherited(self, name: str, parent: int, anchor: str | None) -> int:
		"""A bone with nothing of its own to go by follows its parent, unless its parent's bone is on the other side
		(a ribbon crossing behind the legs from one hip's skirt bone): then its nearest paired ancestor's."""
		side = self.custom_sides[name]
		body = self.group_of.get(self.pairs[anchor]) if anchor is not None else None
		if body is not None and side != 0 and self.of_group[parent][1] == -side:
			return body
		return parent

	def _allowed(self, name: str, anchor: str, steps: int) -> np.ndarray:
		side = self.custom_sides[name]
		on_limb = self.limb_line(anchor)
		return np.array(
			[
				group_anchor == self.pairs[anchor]
				and group_steps <= steps + 1
				and (group_side == 0 if side == 0 else group_side != -side)
				and (on_limb is None or on_limb(i))
				for i, ((group_anchor, group_steps), group_side) in enumerate(
					self.of_group
				)
			]
		)

	def _by_overlap(
		self, name: str, row: np.ndarray, parent: int | None, anchor: str, steps: int
	) -> tuple[int, bool]:
		kept = np.where(self._allowed(name, anchor, steps), row, 0.0)
		if kept.max() >= FOLLOW * row.sum():
			return int(kept.argmax()), False

		group = (
			self.inherited(name, parent, anchor)
			if parent is not None
			else self.group_of.get(self.pairs[anchor])
		)
		if group is None:
			return int(row.argmax()), False
		return group, True

	def _pick(
		self, name: str, row: np.ndarray | None, parent: int | None
	) -> tuple[int | None, bool]:
		"""The group chosen for a bone (None for none) and whether the skeletons settled it rather than overlap."""
		anchor, steps = self.custom_anchors[name]
		if self.pairs.get(name) in self.group_of:
			return self.group_of[self.pairs[name]], True

		matched = self.band(name, anchor)
		if matched is not None:
			return matched, True

		if row is None or not row.any():
			if parent is None:
				return None, False
			return self.inherited(name, parent, anchor), True
		if anchor is None:
			return int(row.argmax()), False
		return self._by_overlap(name, row, parent, anchor, steps)

	def choose(self) -> dict[str, tuple[str, float]]:
		chosen = {}
		# Paired bones and bones following their parent are settled by the skeletons, not by overlap.
		settled = set()
		for name in sorted(self.custom, key=lambda n: _depth(self.custom, n)):
			row = self.totals.get(name)
			parent = chosen.get(self.custom[name].parent)
			group, fixed = self._pick(name, row, parent)
			if group is not None:
				chosen[name] = group
				if fixed:
					settled.add(name)

		return {
			name: (
				self.source_names[i],
				1.0 if name in settled else float(row[i] / row.sum()),
			)
			for name, i in chosen.items()
			if (row := self.totals.get(name)) is not None and row.any()
		}


def follow_pairs(
	totals: dict[str, np.ndarray],
	source_names: list[str],
	source_bones: dict[str, str],
	custom: Skeleton,
	game: Skeleton,
	pairs: dict[str, str],
	limbs: set[str] = frozenset(),
) -> dict[str, tuple[str, float]]:
	"""Per custom bone group, the source group to rename it after
	and its share of the overlap. Paired bones take their game bone's group.
	A bone partway along a paired limb segment (a twist bone,
	of the custom bones in limbs) takes the game bone at the nearest point along the
	matching segment: rigs split a forearm into different twist bands.
	Others take the most overlapped group of a game bone hanging off the one their
	nearest paired ancestor is paired with, at most one step deeper,
	never on the other side: a sleeve hanging over the fingers stays on the hand,
	a coat hem over the legs on the hips.
	With too little overlap there, a bone follows its parent, or that ancestor's bone
	when its parent's is on the other side."""
	pairs = {c: g for c, g in pairs.items() if c in custom and g in game}
	if not pairs:
		return {}
	return _Follower(
		totals, source_names, source_bones, custom, game, pairs, limbs
	).choose()
