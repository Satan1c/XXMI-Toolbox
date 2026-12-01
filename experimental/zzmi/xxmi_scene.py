from pathlib import Path

import bpy

from ...common.utils import ToolError


def xxmi_settings(context):
	"""XXMI Tools' export settings, or None without XXMI Tools."""
	return getattr(context.scene, "xxmi", None)


def dump_folder(xxmi):
	if not xxmi.dump_path:
		raise ToolError("Set XXMI Tools' Dump Folder")
	dump = Path(bpy.path.abspath(xxmi.dump_path))
	if not dump.is_dir() or dump.suffix:
		dump = dump.parent
	return dump


def mod_folder(xxmi):
	"""Where XXMI Tools' exporter writes the mod: the Output Folder, else `<dump parent>/<dump stem>Mod`."""
	if not xxmi.destination_path:
		dump = dump_folder(xxmi)
		return dump.parent / f"{dump.stem}Mod"
	destination = Path(bpy.path.abspath(xxmi.destination_path))
	return destination.parent if destination.is_file() else destination
