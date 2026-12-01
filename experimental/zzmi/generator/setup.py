import os
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from .dumps import load_hash_entries, merged_offsets
from .errors import SetupError
from .hooks import hide_empty_parts
from .ini import Ini, overrides, resource_file
from .library_hooks import (
	hook_components,
	offset_commands,
	remove_previous_setup,
)
from .reorder import borrowing_first
from .signatures import LIBRARY_LINE


def _sections_by_hash(ini):
	sections = {}
	for sec in overrides(ini):
		hash_ = (ini.get(sec, "hash") or "").lower()
		sections.setdefault(hash_, []).append(sec)
	return sections


def _replacements(ini, hashes, sections):
	replaced = {}
	for hash_ in hashes.keys() & sections.keys():
		for sec in sections[hash_]:
			blend = ini.get(sec, "vb2")
			resource = blend and ini.section(blend)
			if resource and ini.get(resource, "filename"):
				if hash_ in replaced:
					raise SetupError(
						f"Multiple replacement Blend overrides for {hash_}"
					)
				replaced[hash_] = (sec[0], blend)
	return replaced


def _used_bones(ini, resource):
	path, stride = resource_file(ini, resource)
	if stride != 4 and (stride < 32 or stride % 4):
		raise SetupError(
			f"{path.name}: expected a uint32 rigid index or float weights and uint32 blend indices"
		)
	data = np.fromfile(path, np.uint8)
	if len(data) % stride:
		raise SetupError(f"{path.name}: size does not match its blend stride")
	# Rigid components store one full-weight bone index per vertex.
	if stride == 4:
		return data.view("<u4")

	rows = data.reshape(-1, stride)
	weights = rows[:, :16].copy().view("<f4")
	indices = rows[:, 16:32].copy().view("<u4")
	return indices[weights > 0]


def _prepare_merged(ini, entries, table, replaced, used, consumers):
	pending, borrowed = {}, {}
	total = sum(count for _, count in table.values())
	if total > 1024 or len(table) > 16:
		raise SetupError("MergedSkeleton supports up to 1024 bones and 16 components")
	for entry in entries:
		hash_ = (entry.get("blend_vb") or "").lower()
		if hash_ not in consumers:
			continue
		name, _ = replaced[hash_]
		if hash_ not in table or np.any(used[hash_] >= total):
			raise SetupError(f"[{name}] uses bones outside the dump's merged palette")
		first, count = table[hash_]
		n, reason = borrowing_first(
			ini, ini.section(name), entry, first, count, pending=pending
		)
		if n is None:
			raise SetupError(f"[{name}] cannot prepare borrowed vertices: {reason}")
		borrowed[hash_] = n
	return pending, borrowed


def _write_export(ini_path, lines, pending):
	"""Stage every file before replacing any, and restore completed replacements on error."""
	with TemporaryDirectory(prefix=".xxmi-setup-", dir=ini_path.parent) as temp:
		temp = Path(temp)
		staged = []
		for n, (path, data) in enumerate([*pending.items(), (ini_path, None)]):
			if not path.resolve().is_relative_to(ini_path.parent.resolve()):
				raise SetupError(f"{path} is outside the export folder")
			backup = temp / f"{n}.original"
			shutil.copy2(path, backup)
			new = temp / f"{n}.new"
			if data is None:
				with new.open("w", newline="") as out:
					out.writelines(lines)
			else:
				data.tofile(new)
			shutil.copymode(path, new)
			staged.append((path, new, backup))

		replaced = []
		try:
			for path, new, backup in staged:
				os.replace(new, path)
				replaced.append((path, backup))
		except OSError:
			for path, backup in reversed(replaced):
				os.replace(backup, path)
			raise


def _reject_library_hooks(ini):
	if any(LIBRARY_LINE.match(line) for line in ini.lines):
		raise SetupError(
			"This INI has existing library hooks. Export a fresh mod before setup."
		)


def _find_replaced(ini, ini_path, dump_path):
	hashes = load_hash_entries(dump_path)
	sections = _sections_by_hash(ini)
	replaced = _replacements(ini, hashes, sections)
	if not replaced:
		raise SetupError(
			f"No override in {ini_path.name} replaces a mesh listed in the dump"
		)
	return hashes, sections, replaced


def _single_character(hashes, replaced):
	folders = {hashes[h][0] for h in replaced}
	if len(folders) != 1:
		raise SetupError("Set up one exported character at a time")
	folder, _, entries = hashes[next(iter(replaced))]
	return folder, entries


def _merged_consumers(hashes, replaced, table, used, merged_components):
	explicit = set(merged_components)
	return {
		h
		for h in replaced
		if hashes[h][1]["component_name"] in explicit
		or (h in table and np.any(used[h] >= table[h][1]))
	}


def _require_work(merged, offset, hide, missing):
	if not (merged or offset or hide):
		raise SetupError(
			"Nothing to set up. Enable MergedSkeleton or Offset, or choose parts to hide."
		)
	if merged and missing:
		raise SetupError(
			"Missing dumps needed for merged bone ranges: " + ", ".join(missing)
		)


def _report(ini_path, hashes, offset, merged, borrowed):
	return [
		*(["Enabled Offset"] if offset else []),
		*(["Enabled MergedSkeleton"] if merged else []),
		*(
			f"{hashes[h][1]['component_name']}: {n} vertices borrow bones"
			for h, n in borrowed.items()
		),
		f"Updated {ini_path.name}",
	]


def setup_export(
	ini_path,
	dump_path,
	*,
	merged=False,
	offset=False,
	hide=(),
	merged_components=(),
	scale=None,
	vertical_offset=None,
	hips=None,
):
	"""Prepare one ordinary XXMI Tools ZZZ export. Offset requires the Delayed bundle.

	Call after writing the INI and buffers.
	Pass explicitly shifted component names in merged_components
	when their weighted indices also fit the original palette.
	Return report lines. Validation errors raise SetupError.
	"""
	ini_path = Path(ini_path)
	ini = Ini(ini_path)
	original = list(ini.lines)
	previous = remove_previous_setup(ini)
	_reject_library_hooks(ini)

	hashes, sections, replaced = _find_replaced(ini, ini_path, dump_path)
	folder, entries = _single_character(hashes, replaced)
	table, missing = merged_offsets(folder, entries)
	used = {h: _used_bones(ini, resource) for h, (_, resource) in replaced.items()}
	consumers = _merged_consumers(hashes, replaced, table, used, merged_components)
	merged = merged or bool(consumers)
	_require_work(merged, offset, hide, missing)

	pending, borrowed = (
		_prepare_merged(ini, entries, table, replaced, used, consumers)
		if merged
		else ({}, {})
	)
	offset_call = offset_commands(scale, vertical_offset, hips) if offset else []
	hook_components(
		ini,
		entries,
		table if merged else {},
		sections,
		replaced,
		consumers,
		borrowed,
		offset_call,
		set(hide),
		Path(folder).name,
	)
	hide_empty_parts(ini, entries, replaced)

	if ini.lines == original and not pending:
		return [f"{ini_path.name} is already set up"]
	if not previous:
		shutil.copy2(ini_path, str(ini_path) + ".offset-backup")
	_write_export(ini_path, ini.lines, pending)
	return _report(ini_path, hashes, offset, merged, borrowed)
