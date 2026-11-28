import os
import shutil

from ..common.addon import ADDON_DIR
from ..common.utils import ToolError
from .install import _swap, install, is_development_copy, remove_leftovers
from .releases import Release

_RELEASE = os.path.join(os.path.dirname(ADDON_DIR), ".xxmi_toolbox-release")


def has_release_backup() -> bool:
	return os.path.isdir(_RELEASE)


def _backup_path() -> str | None:
	return None if has_release_backup() else _RELEASE


def install_published(release: Release) -> None:
	is_preview = len(release.version) == 4
	install(release, backup=_backup_path() if is_preview else None)
	if not is_preview:
		shutil.rmtree(_RELEASE, ignore_errors=True)


def restore_release() -> None:
	if is_development_copy():
		raise ToolError("This is a git checkout: update it with git")
	if not has_release_backup():
		raise ToolError("There is no release backup to restore")

	try:
		remove_leftovers()
		_swap(replacement=_RELEASE)
	except OSError as e:
		raise ToolError(f"Could not restore the release: {e}") from e
	finally:
		remove_leftovers()
