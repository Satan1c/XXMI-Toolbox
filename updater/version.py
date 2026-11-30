import os
import re

from ..common.addon import ADDON_DIR, IS_EXTENSION

Version = tuple[int, ...]
PREVIEW_VERSION_FILE = "preview-version.txt"


def parse_version(text: str) -> Version | None:
	match = re.fullmatch(r"v?(\d+(?:\.\d+)*)", text.strip())
	return tuple(int(part) for part in match.group(1).split(".")) if match else None


def version_text(version: Version) -> str:
	return ".".join(str(part) for part in version)


def package_version(manifest: str, preview: str = "") -> Version | None:
	match = re.search(r'^version\s*=\s*"([^"]+)"', manifest, re.MULTILINE)
	base = parse_version(match.group(1)) if match else None
	if not preview:
		return base
	version = parse_version(preview)
	if version and len(version) == 4 and version[:3] == base and version[3] > 0:
		return version
	return None


def installed_version() -> Version:
	# The manifest is the one version both builds ship;
	# bl_info is checked against it when releasing.
	try:
		with open(
			os.path.join(ADDON_DIR, PREVIEW_VERSION_FILE), encoding="utf-8"
		) as file:
			preview = file.read()
	except FileNotFoundError:
		preview = ""
	with open(
		os.path.join(ADDON_DIR, "blender_manifest.toml"), encoding="utf-8"
	) as file:
		return package_version(file.read(), preview) or (0,)


def asset_name(version: Version) -> str:
	suffix = "" if IS_EXTENSION else "-legacy"
	return f"xxmi_toolbox-{version_text(version)}{suffix}.zip"
