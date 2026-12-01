from collections.abc import Callable

import bpy
from bpy.types import Context, Panel, UILayout

from .armature.ui import draw_armature
from .mesh.ui import draw_mesh
from .model_swap.ui import draw_model_swap
from .updater.ui import draw_update_notice, draw_updater
from .vertex_groups.ui import draw_vertex_groups

# (sidebar tab, panel that proves the host add-on is enabled)
HOSTS = (
	("XXMI Tools", "XXMI_PT_Sidebar"),
	("WWMI Tools", "WWMI_TOOLS_PT_SIDEBAR"),
	("EFMI Tools", "EFMI_TOOLS_PT_SIDEBAR"),
)

# (key, label, draw, poll or None)
SECTIONS = (
	("vertex_groups", "Vertex Groups", draw_vertex_groups, None),
	("mesh", "Mesh", draw_mesh, None),
	("model_swap", "Model Swap", draw_model_swap, None),
	("armature", "Armature", draw_armature, None),
	("updater", "Updater", draw_updater, None),
)


def _main_idname(host_panel: str) -> str:
	return f"XXMI_TOOLBOX_PT_{host_panel.lower()}"


def section_panel(
	category: str,
	host_panel: str,
	key: str,
	label: str,
	draw: Callable[[UILayout, Context], None],
	section_poll: Callable[[type[Panel], Context], bool] | None = None,
) -> type[Panel]:
	main_idname = _main_idname(host_panel)
	idname = f"{main_idname}_{key}"
	attributes = {
		"bl_idname": idname,
		"bl_label": label,
		"bl_space_type": "VIEW_3D",
		"bl_region_type": "UI",
		"bl_category": category,
		"bl_parent_id": main_idname,
		"bl_options": {"DEFAULT_CLOSED"},
		"draw": lambda self, context: draw(self.layout, context),
	}
	if section_poll:
		attributes["poll"] = classmethod(section_poll)
	return type(idname, (Panel,), attributes)


def _make_panels(category: str, host_panel: str) -> list[type[Panel]]:
	# One copy per host tab: a panel can only live in one sidebar category.
	main_idname = _main_idname(host_panel)
	panels = [
		type(
			main_idname,
			(Panel,),
			{
				"bl_idname": main_idname,
				"bl_label": "Toolbox",
				"bl_space_type": "VIEW_3D",
				"bl_region_type": "UI",
				"bl_category": category,
				"bl_order": 90,
				"bl_options": {"DEFAULT_CLOSED"},
				"draw": lambda self, context: draw_update_notice(self.layout, context),
			},
		)
	]
	panels += [section_panel(category, host_panel, *section) for section in SECTIONS]
	return panels


_panels_by_host = {
	host: _make_panels(category, host)
	for category, host in HOSTS
}


def add_section(host_panel: str, panel: type[Panel]) -> None:
	_panels_by_host[host_panel].append(panel)


def remove_section(host_panel: str, panel: type[Panel]) -> None:
	_unregister_panels([panel])
	_panels_by_host[host_panel].remove(panel)


def _unregister_panels(panels: list[type[Panel]]):
	for panel in reversed(panels):
		if panel.is_registered:
			bpy.utils.unregister_class(panel)


def _sync_panels() -> float:
	for host, panels in _panels_by_host.items():
		if hasattr(bpy.types, host):
			for panel in panels:
				if not panel.is_registered:
					bpy.utils.register_class(panel)
		else:
			_unregister_panels(panels)

	return 1.0


def register():
	_sync_panels()
	# Hosts can load later at startup or be toggled in Preferences.
	bpy.app.timers.register(_sync_panels, persistent=True)


def unregister():
	if bpy.app.timers.is_registered(_sync_panels):
		bpy.app.timers.unregister(_sync_panels)
	for panels in reversed(_panels_by_host.values()):
		_unregister_panels(panels)
