import json
import os
import threading
import time
from dataclasses import asdict, dataclass

import bpy

from ..common.addon import ADDON, IS_EXTENSION
from ..common.log import log
from .releases import Release, latest_releases
from .version import installed_version


@dataclass
class UpdateState:
	channel: str = "MAIN"
	checking: bool = False
	checked: bool = False
	latest: Release | None = None
	stable: Release | None = None
	error: str = ""
	last_check: float = 0.0
	ignored: str = ""
	installed: str = ""


STATE = UpdateState()
_thread: threading.Thread | None = None
_result: tuple[str, Release | None, Release | None, str] | None = None


def online_access() -> bool:
	# Blender 4.2+ lets users forbid add-ons from going online; earlier versions have no such setting.
	return getattr(bpy.app, "online_access", True)


def _state_file() -> str:
	if IS_EXTENSION:
		folder = bpy.utils.extension_path_user(ADDON, create=True)
	else:
		folder = bpy.utils.user_resource("CONFIG", path="xxmi_toolbox", create=True)
	return os.path.join(folder, "updater.json")


def set_channel(channel: str) -> None:
	if STATE.channel != channel:
		STATE.channel = channel
		STATE.checked = False
		STATE.latest = None
		STATE.stable = None
		STATE.error = ""
		STATE.last_check = 0.0


def load_state(channel: str = "MAIN") -> None:
	set_channel(channel)
	try:
		with open(_state_file(), encoding="utf-8") as file:
			data = json.load(file)
	except (OSError, ValueError):
		return
	STATE.ignored = str(data.get("ignored", ""))
	if data.get("channel", "MAIN") != channel:
		return
	STATE.last_check = float(data.get("last_check", 0.0))
	STATE.latest = _cached_release(data.get("latest"))
	STATE.stable = _cached_release(data.get("stable"))
	if (
		STATE.stable is None
		and STATE.latest is not None
		and len(STATE.latest.version) == 3
	):
		STATE.stable = STATE.latest
	STATE.checked = STATE.latest is not None


def _cached_release(data: object) -> Release | None:
	if not isinstance(data, dict):
		return None
	try:
		return Release(**{**data, "version": tuple(data["version"])})
	except (KeyError, TypeError):
		return None


def save_state() -> None:
	try:
		with open(_state_file(), "w", encoding="utf-8") as file:
			json.dump(
				{
					"channel": STATE.channel,
					"last_check": STATE.last_check,
					"ignored": STATE.ignored,
					"latest": asdict(STATE.latest) if STATE.latest else None,
					"stable": asdict(STATE.stable) if STATE.stable else None,
				},
				file,
			)
	except OSError:
		pass


def update_available() -> bool:
	release = STATE.latest
	if release is None or not release.download_url:
		return False
	current = installed_version()
	if STATE.channel == "MAIN":
		# Returning to Main replaces any prerelease with the current stable release.
		return len(release.version) == 3 and (
			len(current) == 4 or release.version > current
		)
	return release.version > current


def _check(channel: str) -> None:
	global _result
	try:
		release, stable = latest_releases(include_previews=channel == "PREVIEW")
		_result = (channel, release, stable, "")
	except (OSError, ValueError, KeyError) as e:
		error = f"Update check failed: {getattr(e, 'reason', e)}"
		_result = (channel, None, None, error)
		log.warning(error)
	except Exception as e:
		_result = (channel, None, None, f"Update check failed: {e}")
		log.exception("update check failed")


def _redraw() -> None:
	for window in bpy.context.window_manager.windows:
		for area in window.screen.areas:
			area.tag_redraw()


def _poll_check() -> float | None:
	global _result
	if _thread is not None and _thread.is_alive():
		return 0.5
	if _result is not None:
		channel, release, stable, error = _result
		_result = None
		if channel == STATE.channel:
			STATE.error = error
			if not error:
				STATE.latest = release
				STATE.stable = stable
				STATE.checked = True
				if release is not None:
					log.info("latest release on GitHub: %s", release.tag)
			STATE.last_check = time.time()
			save_state()
	STATE.checking = False
	_redraw()
	return None


def start_check() -> None:
	"""Ask GitHub for the latest release on a background thread; the UI redraws when it answers."""
	global _thread
	if STATE.checking or not online_access():
		return
	STATE.checking = True
	_thread = threading.Thread(target=_check, args=(STATE.channel,), daemon=True)
	_thread.start()
	bpy.app.timers.register(_poll_check, first_interval=0.5)
