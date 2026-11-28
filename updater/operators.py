from bpy.types import Context, Operator

from ..common.log import report
from . import install, preview, state
from .version import installed_version, version_text


class XXMI_TOOLBOX_OT_check_for_update(Operator):
	bl_idname = "xxmi_toolbox.check_for_update"
	bl_label = "Check for Update"
	bl_description = "Check GitHub for releases on the selected update channel"

	@classmethod
	def poll(cls, context: Context) -> bool:
		if not state.online_access():
			cls.poll_message_set("Allow Online Access in Preferences > System")
			return False
		return not state.STATE.checking

	def execute(self, context: Context) -> set[str]:
		state.start_check()
		return {"FINISHED"}


class XXMI_TOOLBOX_OT_install_update(Operator):
	bl_idname = "xxmi_toolbox.install_update"
	bl_label = "Update Now"
	bl_description = (
		"Download the latest release from GitHub and install it over this one"
	)

	@classmethod
	def poll(cls, context: Context) -> bool:
		if install.is_development_copy():
			cls.poll_message_set("This is a git checkout: update it with git")
			return False
		return (
			not state.STATE.installed
			and state.online_access()
			and state.update_available()
		)

	def execute(self, context: Context) -> set[str]:
		release = state.STATE.latest
		preview.install_published(release)
		state.STATE.installed = version_text(release.version)
		report(
			self,
			"INFO",
			f"XXMI Toolbox {state.STATE.installed} installed: restart Blender",
		)
		return {"FINISHED"}


class XXMI_TOOLBOX_OT_restore_release(Operator):
	bl_idname = "xxmi_toolbox.restore_release"
	bl_label = "Restore Saved Release"
	bl_description = "Restore the local installation saved before the first preview"

	@classmethod
	def poll(cls, context: Context) -> bool:
		return (
			not install.is_development_copy()
			and not state.STATE.installed
			and preview.has_release_backup()
		)

	def execute(self, context: Context) -> set[str]:
		preview.restore_release()
		state.STATE.installed = f"Release {version_text(installed_version())}"
		report(self, "INFO", f"{state.STATE.installed} restored: restart Blender")
		return {"FINISHED"}


class XXMI_TOOLBOX_OT_ignore_update(Operator):
	bl_idname = "xxmi_toolbox.ignore_update"
	bl_label = "Ignore"
	bl_description = (
		"Stop showing this release in the sidebar; it stays in the add-on preferences"
	)

	def execute(self, context: Context) -> set[str]:
		if state.STATE.latest is not None:
			state.STATE.ignored = state.STATE.latest.tag
			state.save_state()
		return {"FINISHED"}
