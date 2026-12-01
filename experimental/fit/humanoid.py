from mathutils import Vector

from ...common.utils import ToolError
from .skeleton import Skeleton, descendants, path_to

# Joints this close, relative to the skeleton's height, start a finger rather than a limb.
FINGER = 0.08


def _shared(a: list[str], b: list[str]) -> int:
	i = 0
	while i < min(len(a), len(b)) and a[i] == b[i]:
		i += 1
	return i


def _finger_chain(bones: Skeleton, name: str) -> list[str]:
	chain = [name]
	while bones[chain[-1]].children:
		chain.append(
			max(
				bones[chain[-1]].children,
				key=lambda c: (bones[c].head - bones[chain[-1]].head).length,
			)
		)
	return chain


def _fingers(
	bones: Skeleton, heads: dict[str, Vector], short: float, name: str
) -> list[str]:
	return [
		child
		for child in bones[name].children
		if (heads[child] - heads[name]).length < short
		and all(
			(heads[d] - heads[child]).length < short * 1.5
			for d in descendants(bones, child)
		)
	]


def _side(
	bones: Skeleton,
	heads: dict[str, Vector],
	side: float,
	label: str,
	low: float,
	height: float,
) -> tuple[list[str], list[str], dict[str, list[str]]]:
	"""One side's leg path, arm path (down to the hand) and finger chains."""
	short = height * FINGER
	lateral = [n for n in bones if heads[n].x * side > height * 0.02]
	if not lateral:
		raise ToolError("The armature isn't a body: nothing on both sides")
	leg = path_to(bones, min(lateral, key=lambda n: heads[n].z))

	hands = [
		n
		for n in lateral
		if len(_fingers(bones, heads, short, n)) >= 3
		and heads[n].x * side > height * 0.05
		and heads[n].z - low > height * 0.25
	]
	if not hands:
		raise ToolError("The armature has no hands: no joint fans out into fingers")
	hand = max(hands, key=lambda n: heads[n].x * side)

	fingers = {
		f"{label} finger {i}": _finger_chain(bones, finger)
		for i, finger in enumerate(_fingers(bones, heads, short, hand))
	}
	return leg, path_to(bones, hand), fingers


def _neck(
	bones: Skeleton,
	heads: dict[str, Vector],
	chest_bone: str,
	limbs: set[str],
) -> list[str] | None:
	above = [n for n in descendants(bones, chest_bone) if n not in limbs]
	if not above:
		return None
	up = path_to(bones, max(above, key=lambda n: heads[n].z))
	up = up[up.index(chest_bone) + 1 :]
	head = max(up, key=lambda n: len(bones[n].children))
	# A head without face or hair bones doesn't branch: then it's the top.
	if len(bones[head].children) < 2:
		head = up[-1]
	return up[: up.index(head) + 1]


def humanoid(bones: Skeleton) -> dict[str, list[str]]:
	"""The body's chains, found by shape alone:
	feet are each side's lowest joints,
	hands the joints fanning out into short finger chains, hips and chest where the legs
	and the arms part, the head the busiest joint above the chest (or the top one)."""
	heads = {name: bone.head for name, bone in bones.items()}
	low = min(h.z for h in heads.values())
	height = (max(h.z for h in heads.values()) - low) or 1.0

	chains = {}
	legs, arms = {}, {}
	for side, label in ((1.0, "L"), (-1.0, "R")):
		legs[label], arms[label], fingers = _side(
			bones, heads, side, label, low, height
		)
		chains.update(fingers)

	hip = _shared(legs["L"], legs["R"])
	chest = _shared(arms["L"], arms["R"])
	if not hip or not chest:
		raise ToolError("The armature's legs or arms don't meet in one body")
	for label in ("L", "R"):
		chains[f"{label} leg"] = legs[label][hip:]
		chains[f"{label} arm"] = arms[label][chest:]

	chest_bone = arms["L"][chest - 1]
	limbs = set(sum(arms.values(), [])) | set(sum(legs.values(), []))
	neck = _neck(bones, heads, chest_bone, limbs)
	if neck is not None:
		chains["neck"] = neck

	spine = path_to(bones, chest_bone)
	hips = legs["L"][hip - 1]
	chains["spine"] = spine[spine.index(hips) :] if hips in spine else spine
	return chains
