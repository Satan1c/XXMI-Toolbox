# Register experimental tools after the rest of the Toolbox.
from bpy.props import PointerProperty

from .. import panels
from ..model_swap import operators as model_swap_operators
from ..settings import XXMI_TOOLBOX_Settings
from . import fit, zzmi
from .fit.operators import follow_pairs
from .fit.settings import XXMI_TOOLBOX_FitSettings
from .fit.ui import draw_fit, show_fit
from .zzmi.settings import XXMI_TOOLBOX_ZZMISettings
from .zzmi.ui import draw_zzmi_libraries, show_zzmi_libraries

# Offset library and MergedSkeleton (ZZMI), not accepted into the model importer yet.
_panels = [
	(
		"XXMI_PT_Sidebar",
		panels.section_panel(
			"XXMI Tools",
			"XXMI_PT_Sidebar",
			"zzmi_libraries",
			"ZZMI Libraries (Experimental)",
			draw_zzmi_libraries,
			show_zzmi_libraries,
		),
	)
] + [
	# Fitting a custom model to the dump's proportions, and remapping by its paired bones.
	(
		host_panel,
		panels.section_panel(
			category,
			host_panel,
			"fit",
			"Fit Proportions (Experimental)",
			draw_fit,
			show_fit,
		),
	)
	for category, host_panel in panels.HOSTS
]


def register():
	zzmi.register()
	fit.register()
	XXMI_TOOLBOX_Settings.zzmi = PointerProperty(type=XXMI_TOOLBOX_ZZMISettings)
	XXMI_TOOLBOX_Settings.fit = PointerProperty(type=XXMI_TOOLBOX_FitSettings)
	model_swap_operators.remap_choosers.append(follow_pairs)
	for host_panel, panel in _panels:
		panels.add_section(host_panel, panel)


def unregister():
	for host_panel, panel in reversed(_panels):
		panels.remove_section(host_panel, panel)
	model_swap_operators.remap_choosers.remove(follow_pairs)
	del XXMI_TOOLBOX_Settings.fit
	del XXMI_TOOLBOX_Settings.zzmi
	fit.unregister()
	zzmi.unregister()
