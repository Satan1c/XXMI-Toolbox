import time
from collections.abc import Callable

import blf
from bpy.types import Context, UILayout

from ..preferences import XXMI_TOOLBOX_Preferences, preferences
from . import install, operators, preview, state
from .notes import wrapped
from .releases import RELEASES_PAGE
from .version import installed_version, version_text


def _status(layout: UILayout, development_copy: bool) -> None:
	current = state.STATE
	row = layout.row(align=True)
	row.scale_y = 1.5
	check = operators.XXMI_TOOLBOX_OT_check_for_update.bl_idname
	if current.installed:
		row.alert = True
		row.label(
			text=f"{current.installed} installed: restart Blender", icon="CHECKMARK"
		)
		return
	if current.checking:
		sub = row.row(align=True)
		sub.enabled = False
		sub.operator(check, text="Checking...")
		return
	if development_copy:
		row.operator(check, icon="FILE_REFRESH")
		return
	if state.update_available():
		action = "Update Now to"
		if len(installed_version()) == 4 and len(current.latest.version) == 3:
			action = "Install Stable"
		row.operator(
			operators.XXMI_TOOLBOX_OT_install_update.bl_idname,
			text=f"{action} {version_text(current.latest.version)}",
			icon="IMPORT",
		)
	elif current.checked:
		sub = row.row(align=True)
		sub.enabled = False
		sub.operator(check, text="Up to Date")
	else:
		row.operator(check, icon="URL")
		return
	row.operator(check, text="", icon="FILE_REFRESH")


# In UI units (20 px at scale 1): region and label padding, each box level, an icon.
_BASE_MARGIN = 2
_BOX_MARGIN = 1.2
_ICON_MARGIN = 1.4
_UNIT = 20


def _measure(context: Context) -> Callable[[str], float]:
	prefs = context.preferences

	try:
		points = prefs.ui_styles[0].widget.points
	except (AttributeError, IndexError):
		points = 11

	blf.size(0, points * prefs.system.ui_scale)

	return lambda text: blf.dimensions(0, text)[0]


def _wrapped_lines(
	context: Context, lines: list[str], boxes: int, icon: bool = False
) -> list[str]:
	"""Labels don't wrap by themselves: break lines to the pixels left inside the boxes."""
	scale = context.preferences.system.ui_scale

	margin = _BASE_MARGIN + _BOX_MARGIN * boxes + (_ICON_MARGIN if icon else 0)

	region = context.region
	width = region.width if region else 21 * _UNIT * scale

	available = max(width - margin * _UNIT * scale, 5 * _UNIT * scale)

	return wrapped(lines, available, _measure(context))


def _paragraph(
	layout: UILayout, context: Context, text: str, icon: str, boxes: int
) -> None:
	column = layout.column(align=True)
	for i, line in enumerate(_wrapped_lines(context, [text], boxes, icon=True)):
		column.label(text=line.strip(), icon=icon if i == 0 else "BLANK1")


def _changes(
	layout: UILayout,
	context: Context,
	prefs: XXMI_TOOLBOX_Preferences,
	development_copy: bool,
	boxes: int,
) -> None:
	release = state.STATE.stable
	if release is None or len(release.version) != 3 or not release.changes:
		return
	box = layout.box()
	row = box.row()
	row.alignment = "LEFT"
	current = ""
	if not development_copy and release.version == installed_version():
		current = " (installed)"
	row.prop(
		prefs,
		"show_changes",
		text=f"Changes in {version_text(release.version)}{current}",
		icon="DOWNARROW_HLT" if prefs.show_changes else "RIGHTARROW",
		emboss=False,
	)
	if not prefs.show_changes:
		return
	column = box.column(align=True)
	column.scale_y = 0.8
	for line in _wrapped_lines(context, release.changes, boxes + 1):
		column.label(text=line)


def draw_updater(layout: UILayout, context: Context, boxes: int = 0) -> None:
	"""Draw the updater status; `boxes` is how many boxes deep the caller draws it."""
	column = layout.column()
	development_copy = install.is_development_copy()
	if not state.online_access():
		_paragraph(
			column,
			context,
			"Turn on Allow Online Access in Preferences > System to check GitHub for updates",
			"INTERNET_OFFLINE",
			boxes,
		)
	_status(column, development_copy)
	if state.STATE.error:
		_paragraph(column, context, state.STATE.error, "ERROR", boxes)
	if development_copy:
		_paragraph(column, context, "Git checkout: update it with git", "INFO", boxes)

	prefs = preferences(context)
	column.prop(prefs, "update_channel")
	if (
		not development_copy
		and preview.has_release_backup()
		and not state.STATE.installed
	):
		column.operator(
			operators.XXMI_TOOLBOX_OT_restore_release.bl_idname, icon="LOOP_BACK"
		)
	_changes(column, context, prefs, development_copy, boxes)
	row = column.row()
	row.prop(prefs, "auto_check_update")
	sub = row.row()
	sub.active = prefs.auto_check_update
	sub.prop(prefs, "update_interval_days")

	row = column.row()
	last = state.STATE.last_check
	when = time.strftime("%Y-%m-%d %H:%M", time.localtime(last)) if last else "never"
	row.label(text=f"Last check: {when}")
	row.operator("wm.url_open", text="Releases", icon="URL").url = RELEASES_PAGE


def draw_update_notice(layout: UILayout, context: Context) -> None:
	current = state.STATE
	if (
		install.is_development_copy()
		or not state.update_available()
		or current.installed
		or current.latest.tag == current.ignored
	):
		return
	box = layout.box()
	column = box.column(align=True)
	column.alert = True
	column.label(
		text=f"XXMI Toolbox {version_text(current.latest.version)} is out", icon="ERROR"
	)
	column.alert = False
	row = column.row(align=True)
	row.scale_y = 1.3
	row.operator(operators.XXMI_TOOLBOX_OT_ignore_update.bl_idname, icon="X")
	row.operator(operators.XXMI_TOOLBOX_OT_install_update.bl_idname, icon="IMPORT")
	column.operator("wm.url_open", text="Release Notes", icon="URL").url = (
		current.stable.page if current.stable else RELEASES_PAGE + "/latest"
	)
