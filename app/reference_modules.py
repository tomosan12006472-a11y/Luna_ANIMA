from __future__ import annotations

from app.reference.apply import (
    apply_background_reference_to_workflow,
    apply_outfit_reference_to_workflow,
    apply_pose_reference_to_workflow,
)
from app.reference.capabilities import (
    _background_reference_mapping,
    reference_module_capabilities,
    reference_module_model_status,
    reference_setup_diagnostics,
)
from app.reference.sanitize import (
    DEFAULT_REFERENCE_MODULES,
    REFERENCE_MODULE_NAMES,
    clamp_float,
    sanitize_reference_modules,
)
