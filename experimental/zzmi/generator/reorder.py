from pathlib import Path

import numpy as np

from .ini import IB, RUN, SK_DELTAS, VB, overrides, resource_file


class _Unsupported(Exception):
	"""Raised inside the helpers with the reason borrowing cannot proceed."""


def _section_lines(ini, secs):
	"""The lines of secs and of the command lists they run, each list once."""
	seen, lines = set(), []
	todo = list(secs)
	while todo:
		sec = todo.pop()
		if sec is None or sec[0].lower() in seen:
			continue
		seen.add(sec[0].lower())
		for line in ini.lines[sec[1] + 1 : sec[2]]:
			lines.append(line)
			m = RUN.match(line)
			if m and m.group(1).lower().startswith("commandlist"):
				todo.append(ini.section(m.group(1)))
	return lines


def _resource_path(ini, name):
	sec = ini.section(name)
	fn = sec and ini.get(sec, "filename")
	return (Path(ini.path).parent / fn.replace("\\", "/")).resolve() if fn else None


def _component_lines(ini, sec, entry):
	hashes = {
		(entry.get(k) or "").lower()
		for k in ("blend_vb", "texcoord_vb", "position_vb", "draw_vb", "sk_deltas_vb")
	}
	return _section_lines(
		ini,
		[
			s
			for s in overrides(ini)
			if (ini.get(s, "hash") or "").lower() in hashes - {""}
		]
		+ [sec],
	)


def _vertex_slots(ini, comp):
	"""Per vertex-buffer slot, the files bound to it and their resource names."""
	slots = {}
	for line in comp:
		m = VB.match(line)
		if m and _resource_path(ini, m.group(2)):
			slots.setdefault(m.group(1), {})[_resource_path(ini, m.group(2))] = m.group(
				2
			)
	if any(len(files) > 1 for files in slots.values()):
		raise _Unsupported("switches between meshes")
	return slots


def _blend_weights_indices(blend_path, blend_stride):
	"""Weights and bone indices per vertex; a rigid 4-byte blend is one full-weight index."""
	raw = np.fromfile(blend_path, np.uint8)
	n = len(raw) // blend_stride
	rows = raw.reshape(n, blend_stride)

	if blend_stride == 4:
		w = np.zeros((n, 4), np.float32)
		w[:, 0] = 1
		i = np.zeros((n, 4), np.int64)
		i[:, 0] = rows.copy().view(np.uint32)[:, 0]
		return w, i

	return (
		rows[:, :16].copy().view(np.float32),
		rows[:, 16:32].copy().view(np.uint32).astype(np.int64),
	)


def _borrow_order(ini, sec, first, count):
	"""Return the vertex order with borrowers first, the vertex count and the borrower count."""
	blend_res = ini.get(sec, "vb2")
	blend_path, blend_stride = resource_file(ini, blend_res)
	if blend_stride != 4 and blend_stride < 32:
		raise _Unsupported(
			f"its blend buffer has {blend_stride} bytes per vertex, no weights to read"
		)
	w, i = _blend_weights_indices(blend_path, blend_stride)
	n = len(w)
	borrows = ((w > 0) & ((i < first) | (i >= first + count))).any(1)
	order = np.concatenate([np.flatnonzero(borrows), np.flatnonzero(~borrows)])
	return order, n, int(borrows.sum())


def _vertex_writes(ini, slots, order, n):
	writes = {}
	for files in slots.values():
		for path, res in files.items():
			stride = int(ini.get(ini.section(res), "stride") or 0)
			data = np.fromfile(path, np.uint8)
			if not stride or len(data) != n * stride:
				raise _Unsupported(f"[{res}] does not hold its {n} vertices")
			writes[path] = data.reshape(n, stride)[order]
	return writes


def _delta_writes(ini, comp, writes, inverse, n):
	for line in comp:
		m = SK_DELTAS.match(line)
		path = m and _resource_path(ini, m.group(1))
		if path and path not in writes:
			stride = int(ini.get(ini.section(m.group(1)), "stride") or 0)
			data = np.fromfile(path, np.uint8)
			if stride < 4 or len(data) % stride:
				raise _Unsupported(f"[{m.group(1)}] has no stride matching its size")
			deltas = data.reshape(-1, stride).copy()
			idx = deltas[:, :4].copy().view(np.uint32)[:, 0]
			if len(idx) and idx.max() >= n:
				raise _Unsupported(f"[{m.group(1)}] refers to vertices past its {n}")
			deltas[:, :4] = inverse[idx].astype(np.uint32).reshape(-1, 1).view(np.uint8)
			writes[path] = deltas


def _index_writes(ini, entry, writes, inverse, n):
	ib_hash = (entry.get("ib") or "").lower()
	parts = [
		s
		for s in overrides(ini)
		if ib_hash and (ini.get(s, "hash") or "").lower() == ib_hash
	]
	for line in _section_lines(ini, parts):
		m = IB.match(line)
		path = m and _resource_path(ini, m.group(1))
		if path and path not in writes:
			fmt = (
				(ini.get(ini.section(m.group(1)), "format") or "")
				.upper()
				.removeprefix("DXGI_FORMAT_")
			)
			dtype = {"R32_UINT": "<u4", "R16_UINT": "<u2"}.get(fmt)
			if dtype is None:
				raise _Unsupported(f"[{m.group(1)}] has index format {fmt or 'none'}")
			indices = np.fromfile(path, dtype)
			if len(indices) and indices.max() >= n:
				raise _Unsupported(f"[{m.group(1)}] refers to vertices past its {n}")
			remapped = inverse[indices]
			if len(remapped) and remapped.max() > np.iinfo(dtype).max:
				raise _Unsupported(f"[{m.group(1)}] cannot hold the remapped indices")
			writes[path] = remapped.astype(dtype)


def _store_writes(writes, pending):
	if pending is None:
		for path, data in writes.items():
			data.tofile(path)
		return

	for path, data in writes.items():
		if path in pending and not np.array_equal(
			pending[path].view(np.uint8).ravel(), data.view(np.uint8).ravel()
		):
			raise _Unsupported(
				f"{path.name} is shared by components with different vertex orders"
			)
	pending.update(writes)


def borrowing_first(ini, sec, entry, first, count, *, pending=None):
	"""Move the consumer's vertices weighted to bones outside its own
	first..first + count - 1 to the front of its buffers, keeping their order,
	so MergedSkeleton redoes only those. Returns how many, or None with the reason."""
	try:
		comp = _component_lines(ini, sec, entry)
		slots = _vertex_slots(ini, comp)
		order, n, k = _borrow_order(ini, sec, first, count)
		if (order == np.arange(n)).all():
			return k, None

		writes = _vertex_writes(ini, slots, order, n)
		inverse = np.empty(n, np.int64)
		inverse[order] = np.arange(n)
		_delta_writes(ini, comp, writes, inverse, n)
		_index_writes(ini, entry, writes, inverse, n)
		_store_writes(writes, pending)
	except _Unsupported as e:
		return None, str(e)
	return k, None
