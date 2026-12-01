from ...common.operators import register_classes_factory
from . import operators, settings

classes = (
	settings.XXMI_TOOLBOX_ZZMISettings,
	operators.XXMI_TOOLBOX_OT_shift_imported_meshes,
	operators.XXMI_TOOLBOX_OT_to_merged_indices,
	operators.XXMI_TOOLBOX_OT_to_own_indices,
	operators.XXMI_TOOLBOX_OT_set_up_zzmi_mod,
	operators.XXMI_TOOLBOX_OT_use_object_offset_scale,
)

register, unregister = register_classes_factory(classes)
