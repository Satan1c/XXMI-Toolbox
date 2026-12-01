import re

from .ini import DRAWS, overrides

NUMBER = r"-?\d+(?:\.\d+)?(?:e[-+]?\d+)?"

# Broad on purpose: refuses an INI whose library lines setup would not recognise as its own.
LIBRARY_LINE = re.compile(
	r"^\s*(?:resource\\(?:offset|mergedskeleton|character)\\|"
	r"\$\\(?:offset|mergedskeleton)\\|run\s*=\s*commandlist\\(?:offset|mergedskeleton)\\)",
	re.I,
)

# Exactly the lines setup splices into sections and into appended sections.
SETUP_LINE = re.compile(
	r"^\s*(?:"
	r"Resource\\Character\\Of\s*=\s*ref\s+\S+|"
	rf"\$\\Offset\\(?:scale|offset|hips)\s*=\s*{NUMBER}|"
	r"\$\\MergedSkeleton\\(?:offset|count|borrow_count)\s*=\s*\d+|"
	r"run\s*=\s*CommandList\\(?:Offset|MergedSkeleton)\\Apply"
	r")\s*$",
	re.I,
)

LENDER_NAME = re.compile(r"^TextureOverride.+Libraries$", re.I)

LENDER_LINE = re.compile(
	r"^\s*(?:hash\s*=\s*[0-9a-f]+|handling\s*=\s*skip|if\s+DRAW_TYPE\s*==\s*1|else|endif)\s*$",
	re.I,
)

SKIP_LINE = re.compile(r"^\s*handling\s*=\s*skip\s*$", re.I)


def draws_nothing(ini, sec):
	"""Whether this override has no ib and no draws,
	i.e. XXMI Tools wrote it for an empty part."""
	return ini.get(sec, "ib") is None and not any(
		DRAWS.match(line) for line in ini.lines[sec[1] + 1 : sec[2]]
	)


def _is_lender(ini, sec):
	body = [line for line in ini.lines[sec[1] + 1 : sec[2]] if line.strip()]
	return bool(LENDER_NAME.match(sec[0])) and all(
		LENDER_LINE.match(line) or SETUP_LINE.match(line) for line in body
	)


def _lender_lines(ini, sec):
	"""The whole appended section and the blank line that precedes it."""
	blank = sec[1] > 0 and not ini.lines[sec[1] - 1].strip()
	return range(sec[1] - blank, sec[2])


def _spliced_lines(ini, sec):
	empty = draws_nothing(ini, sec)

	return [
		n
		for n in range(sec[1] + 1, sec[2])
		if SETUP_LINE.match(ini.lines[n]) or (empty and SKIP_LINE.match(ini.lines[n]))
	]


def find_setup_lines(ini):
	"""Indexes of every line a previous setup wrote, recognised by content."""
	found = set()
	for sec in overrides(ini):
		if _is_lender(ini, sec):
			found.update(_lender_lines(ini, sec))
		else:
			found.update(_spliced_lines(ini, sec))
	return found
