import os
import re
import shutil
import tempfile
import zipfile
from pathlib import PurePosixPath

import bpy

from ..common.addon import ADDON_DIR, IS_EXTENSION
from ..common.log import log
from ..common.utils import ToolError
from .releases import Release, download
from .version import (
	PREVIEW_VERSION_FILE,
	asset_name,
	package_version,
	parse_version,
)

_NEW = ADDON_DIR + ".new"
_OLD = ADDON_DIR + ".old"
_UNPACK = ADDON_DIR + ".unpack"
# Handed out separately rather than released, so an update carries them over.
_KEPT = ("experimental",)


def is_development_copy() -> bool:
	# Installing over a git checkout would delete it, history and local-only files included.
	return os.path.exists(os.path.join(ADDON_DIR, ".git"))


def remove_leftovers() -> None:
	"""A folder an earlier update could not delete, e.g. while Windows still held a file in it."""
	for folder in (_UNPACK, _NEW):
		shutil.rmtree(folder, ignore_errors=True)
	# Keep the old copy if the swap could not put an installation back in place.
	if os.path.isdir(ADDON_DIR):
		shutil.rmtree(_OLD, ignore_errors=True)


def _validate_preview(manifest: str, archive: zipfile.ZipFile, inner: str) -> None:
	if f"{inner}updater/preview.py" not in archive.namelist():
		raise ToolError("This prerelease does not support preview rollback")
	if not IS_EXTENSION:
		return

	for bound, description in (("min", "at least"), ("max", "older than")):
		match = re.search(
			rf'^blender_version_{bound}\s*=\s*"([^"]+)"', manifest, re.MULTILINE
		)
		if match is None:
			continue
		version = parse_version(match.group(1))
		if version is None:
			raise ToolError("The preview ZIP has an invalid Blender version")
		if (bound == "min") == (bpy.app.version < version):
			raise ToolError(f"This preview requires Blender {description} {match.group(1)}")


def _read_manifest(archive: zipfile.ZipFile, inner: str, name: str) -> str:
	try:
		manifest = archive.read(f"{inner}blender_manifest.toml").decode("utf-8")
		archive.getinfo(f"{inner}__init__.py")
	except KeyError as e:
		build = "extension" if IS_EXTENSION else "legacy add-on"
		raise ToolError(f"{name} is not an XXMI Toolbox {build} ZIP") from e
	return manifest


def _read_preview(archive: zipfile.ZipFile, inner: str) -> str:
	try:
		return archive.read(f"{inner}{PREVIEW_VERSION_FILE}").decode("utf-8")
	except KeyError:
		return ""


def _validate_release(
	archive: zipfile.ZipFile, inner: str, name: str, release: Release
) -> None:
	manifest = _read_manifest(archive, inner, name)
	version = package_version(manifest, _read_preview(archive, inner))
	if version is None or not re.search(
		r'^id\s*=\s*"xxmi_toolbox"\s*$', manifest, re.MULTILINE
	):
		raise ToolError(f"{name} does not have a valid XXMI Toolbox manifest")
	if version != release.version:
		raise ToolError(f"{name} does not hold {release.tag}")
	if len(version) == 4:
		_validate_preview(manifest, archive, inner)


def _validate_member_paths(archive: zipfile.ZipFile, name: str) -> None:
	for member in archive.namelist():
		entry = PurePosixPath(member)
		if (
			entry.is_absolute()
			or ".." in entry.parts
			or "\\" in member
			or ":" in member
			or ".git" in (part.lower() for part in entry.parts)
		):
			raise ToolError(f"{name} contains an invalid archive path")


def _unpack(path: str, release: Release) -> None:
	# The extension zip holds the add-on's files, the legacy one its folder.
	inner = "" if IS_EXTENSION else "xxmi_toolbox/"
	name = os.path.basename(path)
	with zipfile.ZipFile(path) as archive:
		_validate_release(archive, inner, name, release)
		_validate_member_paths(archive, name)

		remove_leftovers()
		archive.extractall(_UNPACK)
	os.replace(os.path.join(_UNPACK, inner.rstrip("/")) if inner else _UNPACK, _NEW)
	shutil.rmtree(_UNPACK, ignore_errors=True)


def swap(*, backup: str | None = None, replacement: str = _NEW) -> None:
	# Renames first, so a folder that can't be moved (a file still open on Windows) leaves the add-on as it was.
	previous = backup or _OLD
	if backup is None:
		shutil.rmtree(_OLD, ignore_errors=True)
	try:
		os.replace(ADDON_DIR, previous)
	except OSError as e:
		shutil.rmtree(_NEW, ignore_errors=True)
		raise ToolError(f"Could not replace the add-on folder: {e}") from e
	try:
		for name in _KEPT:
			kept = os.path.join(previous, name)
			destination = os.path.join(replacement, name)
			if os.path.isdir(kept) and not os.path.exists(destination):
				shutil.copytree(kept, destination)
		os.replace(replacement, ADDON_DIR)
	except OSError as e:
		shutil.rmtree(_NEW, ignore_errors=True)
		os.replace(previous, ADDON_DIR)
		raise ToolError(f"Could not replace the add-on folder: {e}") from e
	if backup is None:
		shutil.rmtree(_OLD, ignore_errors=True)


def install(release: Release, *, backup: str | None = None) -> None:
	"""Replace the add-on's files with the release; Blender picks them up on restart."""
	if is_development_copy():
		raise ToolError("This is a git checkout: update it with git")
	if release.download_url is None:
		raise ToolError(
			f"{release.tag} has no {asset_name(release.version)} to install"
		)
	folder = tempfile.mkdtemp(prefix="xxmi_toolbox_update_")
	try:
		path = os.path.join(folder, asset_name(release.version))
		log.info("downloading %s", release.download_url)
		try:
			download(release.download_url, path)
		except OSError as e:
			raise ToolError(f"Download failed: {getattr(e, 'reason', e)}") from e
		try:
			_unpack(path, release)
		except zipfile.BadZipFile as e:
			raise ToolError(f"{asset_name(release.version)} is damaged") from e
		swap(backup=backup)
		log.info("installed %s into %s", release.tag, ADDON_DIR)
	finally:
		shutil.rmtree(folder, ignore_errors=True)
