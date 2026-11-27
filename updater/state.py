import json
import os
import threading
import time
from dataclasses import asdict, dataclass

import bpy

from ..common.addon import ADDON, IS_EXTENSION
from ..common.log import log
from .releases import Release, latest_release
from .version import installed_version


@dataclass
class UpdateState:
	channel: str = "MAIN"
	checking: bool = False
	checked: bool = False
	latest: Release | None = None
	error: str = ""
	last_check: float = 0.0
	ignored: str = ""
	installed: str = ""


STATE = UpdateState()
_thread: threading.Thread | None = None
_result: tuple[str, Release | None, str] | None = None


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
	# The last answer, so the notice and the changes outlast a restart between checks.
	latest = data.get("latest")
	if isinstance(latest, dict):
		try:
			latest["version"] = tuple(latest["version"])
			STATE.latest = Release(**latest)
			STATE.checked = True
		except (KeyError, TypeError):
			pass


def save_state() -> None:
	try:
		with open(_state_file(), "w", encoding="utf-8") as file:
			json.dump(
				{
					"channel": STATE.channel,
					"last_check": STATE.last_check,
					"ignored": STATE.ignored,
					"latest": asdict(STATE.latest) if STATE.latest else None,
				},
				file,
			)
	except OSError:
		pass


def update_available() -> bool:
	release = STATE.latest
	return bool(
		release
		and release.download_url
		and (STATE.channel == "PREVIEW" or len(release.version) == 3)
		and release.version > installed_version()
	)


def _check(channel: str) -> None:
	global _result
	try:
		_result = (channel, latest_release(include_previews=channel == "PREVIEW"), "")
	except (OSError, ValueError, KeyError) as e:
		error = f"Update check failed: {getattr(e, 'reason', e)}"
		_result = (channel, None, error)
		log.warning(error)
	except Exception as e:
		_result = (channel, None, f"Update check failed: {e}")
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
		channel, release, error = _result
		_result = None
		if channel == STATE.channel:
			STATE.error = error
			if not error:
				STATE.latest = release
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
