from math import isfinite

from .errors import SetupError
from .ini import DRAW, DRAW_BRANCH, HASH, SKIN_BRANCH, branch_end, indent_of
from .signatures import find_setup_lines

# Comments older versions wrapped around their lines.
LEGACY_BEGIN = "; XXMI export setup begin"
LEGACY_END = "; XXMI export setup end"


def remove_previous_setup(ini):
	legacy = _remove_legacy_blocks(ini)
	setup_lines = find_setup_lines(ini)
	ini.lines = [line for n, line in enumerate(ini.lines) if n not in setup_lines]
	return legacy or bool(setup_lines)


def _remove_legacy_blocks(ini):
	lines, inside, found = [], False, False
	for line in ini.lines:
		if line.strip() == LEGACY_BEGIN:
			if inside:
				raise SetupError(
					"Nested XXMI setup blocks. Export a fresh mod before setup."
				)
			inside, found = True, True
		elif line.strip() == LEGACY_END:
			if not inside:
				raise SetupError(
					"Incomplete XXMI setup block. Export a fresh mod before setup."
				)
			inside = False
		elif not inside:
			lines.append(line)
	if inside:
		raise SetupError(
			"Incomplete XXMI setup block. Restore the original INI or export again."
		)
	ini.lines = lines
	return found


def _insert(ini, at, indent, lines):
	ini.insert(at, [indent + line for line in lines])


def _insert_after_hash(ini, name, line):
	sec = ini.section(name)
	hash_at = next(
		(n for n in range(sec[1] + 1, sec[2]) if HASH.match(ini.lines[n])), None
	)
	at = sec[1] + 1 if hash_at is None else hash_at + 1
	indent = indent_of(ini.lines[at]) if at < sec[2] else ""
	_insert(ini, at, indent, [line])


def _skin_pass(ini, sec):
	for at in range(sec[1] + 1, sec[2]):
		if SKIN_BRANCH.match(ini.lines[at]):
			end = branch_end(ini, at, sec[2])
			draw = next(
				(n for n in range(at + 1, end or sec[2]) if DRAW.match(ini.lines[n])),
				None,
			)
			if draw is not None:
				return at, draw
	raise SetupError(f"[{sec[0]}] has no XXMI Tools skinning draw")


def _merged_call(first, count, borrowed=0):
	lines = [
		f"$\\MergedSkeleton\\offset = {first}",
		f"$\\MergedSkeleton\\count = {count}",
	]
	if borrowed:
		lines.append(f"$\\MergedSkeleton\\borrow_count = {borrowed}")
	return [*lines, "run = CommandList\\MergedSkeleton\\Apply"]


def _hook_replacement(ini, name, link, bone_range, consumer, borrowed, offset_call):
	sec = ini.section(name)
	skin, draw = _skin_pass(ini, sec)
	indent = indent_of(ini.lines[draw])

	lines = list(offset_call)
	if consumer:
		lines.extend(_merged_call(*bone_range, borrowed))

	if lines:
		_insert(ini, draw, indent, lines)

	if bone_range and not consumer:
		# Gather with the original vb2 so the library registers this part as a lender.
		_insert(ini, skin + 1, indent, _merged_call(*bone_range))

	if offset_call:
		at = next(
			(n for n in range(sec[1] + 1, skin) if DRAW_BRANCH.match(ini.lines[n])),
			None,
		)

		if at is None:
			raise SetupError(f"[{name}] has no XXMI Tools draw branch for Offset")

		_insert(ini, at + 1, indent, ["run = CommandList\\Offset\\Apply"])

	if lines or bone_range:
		_insert_after_hash(ini, name, link)


def _hook_lender(ini, name, hash_, link, bone_range, offset_call, hide):
	indent = ini.indent
	lines = ["handling = skip"] if hide else []

	linked = bone_range or offset_call
	if linked:
		skin = list(offset_call)
		if bone_range:
			skin.extend(_merged_call(*bone_range))
		lines.extend(["if DRAW_TYPE == 1", *(indent + line for line in skin)])
		if offset_call:
			lines.extend(["else", indent + "run = CommandList\\Offset\\Apply"])
		lines.append("endif")

	if lines:
		_insert(
			ini,
			len(ini.lines),
			"",
			[
				"",
				f"[{name}]",
				f"hash = {hash_}",
				*([link] if linked else []),
				*lines,
			],
		)


def offset_commands(scale, vertical_offset, hips):
	lines = []
	for key, value in (("scale", scale), ("offset", vertical_offset), ("hips", hips)):
		if value is not None:
			if not isfinite(value) or (
				(key == "scale" and value <= 0)
				or (key == "hips" and value < 0)
				or (key == "offset" and value <= -1000)
			):
				raise SetupError(f"Invalid Offset {key}: {value}")
			lines.append(f"$\\Offset\\{key} = {value:.8g}")
	return [*lines, "run = CommandList\\Offset\\Apply"]


def hook_components(
	ini,
	entries,
	table,
	sections,
	replaced,
	consumers,
	borrowed,
	offset_call,
	hide,
	character,
):
	names = {(e.get("blend_vb") or "").lower(): e["component_name"] for e in entries}
	anchor = next(
		(h for h in replaced if names[h].casefold() == "body"),
		next(
			h for e in entries if (h := (e.get("blend_vb") or "").lower()) in replaced
		),
	)
	link = f"Resource\\Character\\Of = ref {replaced[anchor][1]}"
	for entry in entries:
		h = (entry.get("blend_vb") or "").lower()
		if not h:
			continue
		bone_range = table.get(h)
		name = entry["component_name"]
		if h in replaced:
			_hook_replacement(
				ini,
				replaced[h][0],
				link,
				bone_range,
				h in consumers,
				borrowed.get(h, 0),
				offset_call,
			)
		elif bone_range or offset_call or name in hide:
			if h in sections:
				raise SetupError(
					f"[{sections[h][0][0]}] already overrides the Blend hash for {name}"
				)
			_hook_lender(
				ini,
				f"TextureOverride{character}{name}Libraries",
				h,
				link,
				bone_range,
				offset_call,
				name in hide,
			)
