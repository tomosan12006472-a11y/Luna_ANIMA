from __future__ import annotations

from typing import Any

from app.schemas.reference import ReferenceModulesSettings

DEFAULT_REFERENCE_MODULES: dict[str, Any] = {
    "enabled": True,
    "preset": "off",
    "outfit": {
        "enabled": False,
        "image_id": "",
        "image_name": "",
        "strength": 0.45,
        "mode": "image_prompt",
        "strategy": "ip_adapter",
        "crop_mode": "user_prepared",
        "start_at": 0.0,
        "end_at": 0.75,
        "preset": "REGULAR - FLUX and SD3.5 only (high strength)",
        "provider": "CUDA",
    },
    "pose": {
        "enabled": False,
        "image_id": "",
        "image_name": "",
        "mode": "pose_image",
        "strength": 0.75,
        "start_at": 0.0,
        "end_at": 0.85,
        "strategy": "controlnet_openpose",
        "controlnet_model": "",
        "union_type": "openpose",
        "comfyui_image": {"name": None, "subfolder": "", "type": "input"},
    },
    "background": {
        "enabled": False,
        "image_id": "",
        "image_name": "",
        "mode": "depth",
        "strength": 0.45,
        "start_at": 0.0,
        "end_at": 0.75,
        "resize_mode": "crop",
        "strategy": "controlnet_background",
        "controlnet_model": "auto",
        "preprocessor_node_class": "",
        "apply_node_class": "ControlNetApplyAdvanced",
        "loader_node_class": "ControlNetLoader",
        "image_resize_node_class": "ImageScale",
        "comfyui_image": {"name": None, "subfolder": "", "type": "input"},
    },
}

REFERENCE_MODULE_NAMES = {"outfit", "pose", "background"}


def clamp_float(value: Any, default: float, minimum: float = 0.0, maximum: float = 1.0) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        number = default
    return max(minimum, min(maximum, number))


def sanitize_reference_modules(value: Any, *, app_scope: str = "anima") -> dict[str, Any]:
    raw = value.model_dump() if hasattr(value, "model_dump") else value if isinstance(value, dict) else {}
    data = ReferenceModulesSettings.model_validate(raw).model_dump()
    if app_scope != "anima":
        outfit = data.get("outfit") if isinstance(data.get("outfit"), dict) else {}
        if outfit.get("preset") == "REGULAR - FLUX and SD3.5 only (high strength)":
            outfit["preset"] = "PLUS (high strength)"
            data["outfit"] = outfit
    return data
