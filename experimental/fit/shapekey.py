import numpy as np
from bpy.types import Object

FIT_KEY = "Fit"


def write_key(obj: Object, world: np.ndarray) -> None:
	inverse = np.array(obj.matrix_world.inverted())
	local = world @ inverse[:3, :3].T + inverse[:3, 3]
	mesh = obj.data
	if mesh.shape_keys is None:
		obj.shape_key_add(name="Basis", from_mix=False)
	key = mesh.shape_keys.key_blocks.get(FIT_KEY) or obj.shape_key_add(
		name=FIT_KEY, from_mix=False
	)
	key.data.foreach_set("co", local.ravel())
	key.value = 1.0
	mesh.update()


def apply_fit(obj: Object) -> bool:
	"""Make the Fit shape the mesh's own, keeping what its other shape keys add: exporters take the base shape."""
	keys = obj.data.shape_keys
	fit_key = keys.key_blocks.get(FIT_KEY) if keys else None
	if fit_key is None:
		return False

	count = len(obj.data.vertices)
	basis, fitted = np.empty(count * 3), np.empty(count * 3)
	keys.reference_key.data.foreach_get("co", basis)
	fit_key.data.foreach_get("co", fitted)
	offset = fitted - basis

	co = np.empty(count * 3)
	for block in keys.key_blocks:
		if block != fit_key:
			block.data.foreach_get("co", co)
			block.data.foreach_set("co", co + offset)

	obj.shape_key_remove(fit_key)
	obj.data.vertices.foreach_set("co", fitted)
	if len(obj.data.shape_keys.key_blocks) == 1:
		obj.shape_key_clear()
	obj.data.update()
	return True
