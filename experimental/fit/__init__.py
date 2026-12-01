from ...common.operators import register_classes_factory
from . import operators, settings, ui

classes = (
	settings.XXMI_TOOLBOX_BonePair,
	settings.XXMI_TOOLBOX_FitSettings,
	operators.XXMI_TOOLBOX_OT_pair_bones,
	operators.XXMI_TOOLBOX_OT_fit_proportions,
	operators.XXMI_TOOLBOX_OT_apply_fit,
	operators.XXMI_TOOLBOX_OT_bone_pair_add,
	operators.XXMI_TOOLBOX_OT_bone_pair_remove,
	ui.XXMI_TOOLBOX_UL_bone_pairs,
)

register, unregister = register_classes_factory(classes)
