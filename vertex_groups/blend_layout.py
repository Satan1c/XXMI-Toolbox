import re

from bpy.types import Object

DX11_MAX_INFLUENCES = 4
# XXMI Tools stores the dump's input layout here when it imports a .fmt.
LAYOUT_KEY = "3DMigoto:VBLayout"
_CHANNEL = re.compile(r"[RGBA]\d+")


def _channel_count(dxgi_format: str) -> int:
	"""Channels in the leading R..G..B..A.. part of a DXGI format name, like 2 for R32G32_UINT."""
	head = dxgi_format.partition("_")[0]
	if not re.fullmatch(f"(?:{_CHANNEL.pattern})+", head):
		return 0
	return len(_CHANNEL.findall(head))


def layout_influences(obj: Object) -> int | None:
	"""The BLENDINDICES width of the dump layout the object was imported with, if it has one."""
	layout = obj.get(LAYOUT_KEY)
	# A custom property of that name can hold anything, so only trust element dicts.
	if isinstance(layout, str) or not hasattr(layout, "__iter__"):
		return None
	for element in layout:
		if hasattr(element, "get") and element.get("SemanticName") == "BLENDINDICES":
			return _channel_count(str(element.get("Format", ""))) or None
	return None


def max_influences(obj: Object) -> int:
	"""How many weights per vertex the object's game layout can hold; 4 when it isn't known."""
	return layout_influences(obj) or DX11_MAX_INFLUENCES
