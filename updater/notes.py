import re
from collections.abc import Callable

_LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")
_EMPHASIS = re.compile(r"(\*\*|__|\*|_|`)(.+?)\1")
_BULLET = re.compile(r"^(\s*)[-*+]\s+")


def _plain(line: str) -> str:
	line = _LINK.sub(r"\1", line)
	line = _EMPHASIS.sub(r"\2", line)
	return _BULLET.sub(lambda m: m.group(1) + "• ", line)


def changes_of(notes: str) -> list[str]:
	"""The lines of the release notes' Changes section, as plain text."""
	lines, inside = [], False
	for line in notes.replace("\r", "").splitlines():
		if line.startswith("#"):
			inside = line.lstrip("#").strip().lower() == "changes"
		elif inside and line.strip():
			lines.append(_plain(line.rstrip()))
	return lines


def _wrap_line(line: str, fits: Callable[[str], bool]) -> list[str]:
	indent = len(line) - len(line.lstrip())
	bullet = line.lstrip().startswith("• ")
	continuation = " " * (indent + (2 if bullet else 0))
	out, current, filled = [], line[:indent], False

	for word in line.split():
		joined = current + (" " if filled else "") + word
		if fits(joined):
			current, filled = joined, True
			continue
		if filled:
			out.append(current)
			current, filled = continuation, False

		for char in word:
			# A word wider than the line is split: an empty line takes one character regardless.
			if filled and not fits(current + char):
				out.append(current)
				current, filled = continuation, False
			current, filled = current + char, True

	if filled or not out:
		out.append(current if filled else "")
	return out


def wrapped(
	lines: list[str], max_width: float, measure: Callable[[str], float]
) -> list[str]:
	"""Lines broken to measure at most max_width, continuing under a bullet's text."""
	out = []
	for line in lines:
		out += _wrap_line(line, lambda text: measure(text) <= max_width)
	return out
