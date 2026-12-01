from .ini import (
	KEYVAL,
	overrides,
)
from .log import log
from .signatures import draws_nothing


def hide_empty_parts(ini, entries, replaced_hashes):
	"""XXMI Tools writes a part left without geometry as an override
	with no ib and no draws,
	so the game draws its own indices over the replaced component's new vertices;
	skip that draw instead."""
	ibs = {
		e["ib"].lower()
		for e in entries
		if e.get("ib") and (e.get("blend_vb") or "").lower() in replaced_hashes
	}
	# Bottom-up: an insert shifts the line numbers of every later section.
	for sec in reversed(overrides(ini)):
		if (ini.get(sec, "hash") or "").lower() not in ibs or ini.get(
			sec, "match_first_index"
		) is None:
			continue
		if not draws_nothing(ini, sec) or ini.get(sec, "handling") is not None:
			continue
		at = next(
			n
			for n in range(sec[1] + 1, sec[2])
			if KEYVAL.match(ini.lines[n])
			and KEYVAL.match(ini.lines[n]).group(1).lower() == "hash"
		)
		ini.insert(at + 1, ["handling = skip"])
		log(f"  hid empty part [{sec[0]}]")
