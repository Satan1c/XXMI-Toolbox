from collections.abc import Callable

import bpy
from bpy.props import BoolProperty, EnumProperty, IntProperty
from bpy.types import AddonPreferences, Context, UILayout

from .common.addon import ADDON
from .common.log import start_logging

# Extra sections drawn under the updater, added by optional parts of the add-on.
DRAW_EXTRAS: list[Callable[[UILayout, Context], None]] = []


def _update_channel(self, context: Context) -> None:
	from .updater.state import set_channel

	set_channel(self.update_channel)


class XXMI_TOOLBOX_Preferences(AddonPreferences):
	bl_idname = ADDON

	auto_check_update: BoolProperty(
		name="Check Automatically",
		default=True,
		description="Look for a new release on GitHub when Blender starts, at most once per interval",
	)  # type: ignore
	update_interval_days: IntProperty(
		name="Every (Days)",
		default=1,
		min=1,
		max=30,
		description="Days between automatic update checks",
	)  # type: ignore
	update_channel: EnumProperty(
		name="Update Channel",
		items=[
			("MAIN", "Main", "Check for stable releases"),
			("PREVIEW", "Experimental", "Check for stable releases and prereleases"),
		],
		default="MAIN",
		update=_update_channel,
	)  # type: ignore
	show_changes: BoolProperty(
		name="Changes",
		default=True,
		description="Show what the latest release changed",
	)  # type: ignore
	show_experimental: BoolProperty(
		name="Experimental Tools",
		default=False,
		description="Show experimental toolbox panels",
	)  # type: ignore
	detailed_log: BoolProperty(
		name="Detailed Console Log",
		default=False,
		description="Write each step of the tools to the system console (Window > Toggle System Console on Windows), "
		"to send along with a bug report",
		update=lambda self, context: start_logging(self.detailed_log),
	)  # type: ignore

	def draw(self, context: Context) -> None:
		from .updater.ui import draw_updater

		draw_updater(self.layout.box(), context, boxes=1)
		self.layout.prop(self, "show_experimental")
		self.layout.prop(self, "detailed_log")
		for draw in DRAW_EXTRAS:
			draw(self.layout, context)


def preferences(context: Context) -> XXMI_TOOLBOX_Preferences:
	return context.preferences.addons[ADDON].preferences


register, unregister = bpy.utils.register_classes_factory((XXMI_TOOLBOX_Preferences,))
