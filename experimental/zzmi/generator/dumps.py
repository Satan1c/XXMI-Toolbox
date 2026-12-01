import json
import os
import re
from pathlib import Path

import numpy as np

from .errors import SetupError

# Bones reserved in the merged palette for a rigid component
# whose bone index cannot be read from its dump.
RIGID_BONES = 8


def _read_txt(path):
	pos, wts, idx = {}, {}, {}
	pat = re.compile(r"vb0\[(\d+)\]\+\d+ (POSITION|BLENDWEIGHTS|BLENDINDICES): (.*)")
	with open(path) as f:
		for line in f:
			m = pat.match(line)
			if not m:
				continue
			i, sem, val = int(m.group(1)), m.group(2), m.group(3)
			if sem == "POSITION":
				pos[i] = [float(x) for x in val.split(",")[:3]]
			elif sem == "BLENDWEIGHTS":
				wts[i] = [float(x) for x in val.split(",")]
			else:
				idx[i] = [int(x) for x in val.split(",")]
	return pos, wts, idx


def load_dump_txt(path):
	"""Read POSITION / BLENDWEIGHTS / BLENDINDICES from a vb0 frame-dump .txt,
	or None for a rigid component without skin weights."""
	pos, wts, idx = _read_txt(path)
	n = max(pos, default=-1) + 1
	if not n or len(wts) < n or len(idx) < n:
		return None
	return (
		np.array([pos[i] for i in range(n)], np.float32),
		np.array([wts[i] for i in range(n)], np.float64),
		np.array([idx[i] for i in range(n)], np.int64),
	)


def decode_element(raw, stride, offset, fmt, n):
	"""Decode one vertex element of a DXGI format into an (n, channels) array."""
	m = re.fullmatch(
		r"((?:[RGBA]\d+)+)_(FLOAT|UINT|SINT|UNORM|SNORM)",
		fmt.removeprefix("DXGI_FORMAT_"),
	)
	if not m:
		raise SetupError(f"unsupported element format {fmt}")
	bits = [int(b) for b in re.findall(r"\d+", m.group(1))]
	if len(set(bits)) != 1 or bits[0] not in (8, 16, 32):
		raise SetupError(f"unsupported element format {fmt}")
	size, kind = bits[0] // 8, m.group(2)
	dtype = {
		("FLOAT", 4): "<f4",
		("FLOAT", 2): "<f2",
		("UINT", 4): "<u4",
		("UINT", 2): "<u2",
		("UINT", 1): "u1",
		("SINT", 4): "<i4",
		("SINT", 2): "<i2",
		("SINT", 1): "i1",
		("UNORM", 2): "<u2",
		("UNORM", 1): "u1",
		("SNORM", 2): "<i2",
		("SNORM", 1): "i1",
	}.get((kind, size))
	if dtype is None:
		raise SetupError(f"unsupported element format {fmt}")
	width = size * len(bits)
	rows = (
		np.frombuffer(raw, np.uint8)[: n * stride]
		.reshape(n, stride)[:, offset : offset + width]
		.copy()
	)
	vals = rows.view(dtype).reshape(n, len(bits))
	if kind == "UNORM":
		return vals / float(2 ** (8 * size) - 1)
	if kind == "SNORM":
		return np.maximum(vals / float(2 ** (8 * size - 1) - 1), -1.0)
	return vals


def _read_fmt(fmt_path):
	"""(stride, {semantic: (offset, format)}) of a .fmt dump description."""
	stride, elements, current = None, {}, {}
	with open(fmt_path) as f:
		for line in f:
			key, _, val = line.strip().partition(": ")
			if key == "stride":
				stride = int(val)
			elif key.startswith("element["):
				current = {}
			elif key in ("SemanticName", "SemanticIndex", "Format", "AlignedByteOffset"):
				current[key] = val
				if len(current) == 4 and current["SemanticIndex"] == "0":
					elements[current["SemanticName"]] = (
						int(current["AlignedByteOffset"]),
						current["Format"],
					)
	if stride is None or "POSITION" not in elements:
		raise SetupError(f"{fmt_path}: no stride or POSITION")
	return stride, elements


def load_dump_fmt(fmt_path, vb_path):
	"""Read POSITION / BLENDWEIGHTS / BLENDINDICES from a .fmt + -vb.buf dump."""
	stride, elements = _read_fmt(fmt_path)
	if "BLENDWEIGHTS" not in elements or "BLENDINDICES" not in elements:
		return None
	with open(vb_path, "rb") as f:
		raw = f.read()
	n = len(raw) // stride
	pos = decode_element(raw, stride, *elements["POSITION"], n)[:, :3].astype(
		np.float32
	)
	wts = decode_element(raw, stride, *elements["BLENDWEIGHTS"], n).astype(np.float64)
	idx = decode_element(raw, stride, *elements["BLENDINDICES"], n).astype(np.int64)
	return pos, wts, idx


def _find_fmt_dump(char_dir, entry):
	"""(.fmt, -vb.buf) of a component's new-style dump, or None."""
	comp = entry["component_name"]
	fmts = sorted(
		Path(char_dir).glob(f"*{comp}.fmt"),
		key=lambda f: f.stem != Path(char_dir).name + comp,
	)
	for fmt in fmts:
		vb = fmt.with_name(fmt.stem + "-vb.buf")
		if vb.exists():
			return fmt, vb
	return None


def load_target(char_dir, entry):
	"""The original component mesh: an old vb0 .txt dump, or a new .fmt + -vb.buf one.
	The mesh is None for a rigid component, which has no skin weights."""
	hits = sorted(Path(char_dir).glob(f"*-vb0={entry['position_vb']}.txt"))
	if hits:
		return hits[0].name, load_dump_txt(hits[0])
	found = _find_fmt_dump(char_dir, entry)
	if found:
		fmt, vb = found
		return f"{fmt.name} + {vb.name}", load_dump_fmt(fmt, vb)
	return None, None


def _rigid_bone_count(char_dir, entry):
	"""One more than the highest bone index of a rigid component's dump,
	or None when the dump has no readable BLENDINDICES."""
	hits = sorted(Path(char_dir).glob(f"*-vb0={entry['position_vb']}.txt"))
	if hits:
		idx = np.array(list(_read_txt(hits[0])[2].values()), np.int64)
	else:
		found = _find_fmt_dump(char_dir, entry)
		if not found:
			return None
		stride, elements = _read_fmt(found[0])
		if "BLENDINDICES" not in elements:
			return None
		raw = found[1].read_bytes()
		idx = decode_element(raw, stride, *elements["BLENDINDICES"], len(raw) // stride)
	return int(idx.max()) + 1 if idx.size else None


def load_mod_bufs(position, blend, pos_stride, blend_stride):
	p = (
		np.fromfile(position, np.uint8)
		.reshape(-1, pos_stride)[:, :12]
		.copy()
		.view(np.float32)
	)
	b = np.fromfile(blend, np.uint8).reshape(-1, blend_stride)
	w = b[:, :16].copy().view(np.float32)
	i = b[:, 16:32].copy().view(np.uint32)
	if len(p) != len(b):
		raise SetupError(
			f"vertex count mismatch: {position} has {len(p)}, {blend} has {len(b)}"
		)
	return p, w.astype(np.float64), i.astype(np.int64)


def _well_formed(entries):
	return isinstance(entries, list) and all(
		isinstance(e, dict)
		and (
			not e.get("blend_vb")
			or (
				isinstance(e["blend_vb"], str)
				and isinstance(e.get("component_name"), str)
			)
		)
		for e in entries
	)


def _hash_files(assets):
	"""(dir, entries) of each readable, well-formed hash.json under assets."""
	for root, _, files in os.walk(assets):
		if "hash.json" not in files:
			continue
		try:
			with open(os.path.join(root, "hash.json")) as f:
				entries = json.load(f)
		except (OSError, ValueError):
			continue
		if _well_formed(entries):
			yield root, entries


def load_hash_entries(assets):
	"""{blend hash: (character dir, component entry, all entries of that dir)}"""
	out = {}
	for root, entries in _hash_files(assets):
		for e in entries:
			if e.get("blend_vb"):
				out[e["blend_vb"].lower()] = (root, e, entries)
	return out


def load_character(assets):
	"""(character dir, hash.json entries) of the first character dump under assets, or None."""
	for root, _, entries in load_hash_entries(assets).values():
		return root, entries
	return None


def merged_offsets(char_dir, entries):
	"""MergedSkeleton's fixed merged index per bone:
	the component's offset (in hash.json order) plus its own index,
	each component reserving as many bones as its original mesh uses.
	Returns {blend hash: (first, count)}
	and the names of the components left out for want of a dump."""
	table, missing = {}, []
	first = 0
	for e in entries:
		if not e.get("blend_vb"):
			continue
		source, mesh = load_target(char_dir, e)
		if mesh is not None:
			used = mesh[2][mesh[1] > 0]
			count = int(used.max()) + 1 if used.size else RIGID_BONES
		elif source:
			count = _rigid_bone_count(char_dir, e) or RIGID_BONES
		else:
			missing.append(e["component_name"])
			continue
		table[e["blend_vb"].lower()] = (first, count)
		first += count
	return table, missing
