from pathlib import Path

import numpy as np

from .errors import SetupError

# One uint32 bone index per vertex, at full weight.
RIGID_STRIDE = 4
# Float weights followed by as many uint32 bone indices.
TWO_INFLUENCES_STRIDE = 16
FOUR_INFLUENCES_STRIDE = 32

VALUE_SIZE = 4


def _weights_size(path, stride):
	"""Bytes of weights at the start of each vertex."""
	if stride == RIGID_STRIDE:
		return 0
	if stride == TWO_INFLUENCES_STRIDE:
		return 2 * VALUE_SIZE
	# Wider vertices start with the same four influences.
	if stride >= FOUR_INFLUENCES_STRIDE and stride % VALUE_SIZE == 0:
		return 4 * VALUE_SIZE
	raise SetupError(
		f"{path.name}: expected a uint32 rigid index or float weights and uint32 blend indices"
	)


def read_blend(path, stride):
	"""Weights and bone indices of a blend buffer, both shaped (vertices, influences)."""
	path = Path(path)
	split = _weights_size(path, stride)

	data = np.fromfile(path, np.uint8)
	if len(data) % stride:
		raise SetupError(f"{path.name}: size does not match its blend stride")
	rows = data.reshape(-1, stride)

	if stride == RIGID_STRIDE:
		indices = rows.copy().view("<u4").astype(np.int64)
		return np.ones(indices.shape, np.float32), indices

	weights = rows[:, :split].copy().view("<f4")
	indices = rows[:, split : 2 * split].copy().view("<u4").astype(np.int64)
	return weights, indices
