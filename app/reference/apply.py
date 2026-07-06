from __future__ import annotations

from typing import Any, Callable

from app.reference.sanitize import clamp_float

def apply_outfit_reference_to_workflow(
    workflow: dict[str, Any],
    modules: dict[str, Any],
    *,
    sampler_ids: list[str],
    next_node_id: Callable[[dict[str, Any], int], str],
) -> None:
    outfit = modules.get("outfit") if isinstance(modules.get("outfit"), dict) else {}
    if not outfit.get("apply_to_payload"):
        return
    image_name = str((outfit.get("comfyui_image") or {}).get("name") or outfit.get("image_name") or "")
    apply_node = str(outfit.get("apply_node") or "easy ipadapterApply")
    if not image_name:
        return
    load_id = next_node_id(workflow, 9300)
    workflow[load_id] = {
        "class_type": "LoadImage",
        "inputs": {"image": image_name},
        "_meta": {"title": "Outfit Reference Image"},
    }
    strength = clamp_float(outfit.get("strength"), 0.45)
    start_at = clamp_float(outfit.get("start_at"), 0.0)
    end_at = clamp_float(outfit.get("end_at"), 0.75)
    preset = str(outfit.get("preset") or "REGULAR - FLUX and SD3.5 only (high strength)")
    provider = str(outfit.get("provider") or "CUDA")
    wrapped: dict[str, list[Any]] = {}
    for sampler_id in sampler_ids:
        sampler = workflow.get(str(sampler_id))
        inputs = sampler.get("inputs") if isinstance(sampler, dict) else None
        if not isinstance(inputs, dict) or "model" not in inputs:
            continue
        model_key = repr(inputs.get("model"))
        if model_key not in wrapped:
            node_id = next_node_id(workflow, int(load_id) + len(wrapped) + 1)
            workflow[node_id] = {
                "class_type": apply_node,
                "inputs": {
                    "model": inputs.get("model"),
                    "image": [load_id, 0],
                    "preset": preset,
                    "lora_strength": 0.0,
                    "provider": provider,
                    "weight": strength,
                    "weight_faceidv2": 0.0,
                    "start_at": start_at,
                    "end_at": end_at,
                    "cache_mode": "all",
                    "use_tiled": False,
                },
                "_meta": {"title": "Outfit Reference IP-Adapter"},
            }
            wrapped[model_key] = [node_id, 0]
        inputs["model"] = wrapped[model_key]
    outfit.update(
        {
            "applied": bool(wrapped),
            "apply_node": apply_node,
            "image_name": image_name,
            "strength": strength,
            "start_at": start_at,
            "end_at": end_at,
        }
    )
    modules["outfit"] = outfit


def apply_pose_reference_to_workflow(
    workflow: dict[str, Any],
    modules: dict[str, Any],
    *,
    sampler_ids: list[str],
    next_node_id: Callable[[dict[str, Any], int], str],
) -> None:
    pose = modules.get("pose") if isinstance(modules.get("pose"), dict) else {}
    if not pose.get("apply_to_payload"):
        return
    image_name = str((pose.get("comfyui_image") or {}).get("name") or pose.get("image_name") or "")
    controlnet_model = str(pose.get("controlnet_model") or "")
    if not image_name or not controlnet_model:
        return
    load_id = next_node_id(workflow, 9400)
    control_id = next_node_id(workflow, int(load_id) + 1)
    workflow[load_id] = {
        "class_type": "LoadImage",
        "inputs": {"image": image_name},
        "_meta": {"title": "Pose Reference Image"},
    }
    workflow[control_id] = {
        "class_type": "ControlNetLoader",
        "inputs": {"control_net_name": controlnet_model},
        "_meta": {"title": "Pose Reference ControlNet"},
    }
    control_output: list[Any] = [control_id, 0]
    if pose.get("requires_union_type") or pose.get("union_type"):
        union_id = next_node_id(workflow, int(control_id) + 1)
        workflow[union_id] = {
            "class_type": "SetUnionControlNetType",
            "inputs": {"control_net": [control_id, 0], "type": str(pose.get("union_type") or "openpose")},
            "_meta": {"title": "Pose Reference Union Type"},
        }
        control_output = [union_id, 0]
    strength = clamp_float(pose.get("strength"), 0.75)
    start_at = clamp_float(pose.get("start_at"), 0.0)
    end_at = clamp_float(pose.get("end_at"), 0.85)
    wrapped: dict[str, tuple[list[Any], list[Any]]] = {}
    for sampler_id in sampler_ids:
        sampler = workflow.get(str(sampler_id))
        inputs = sampler.get("inputs") if isinstance(sampler, dict) else None
        if not isinstance(inputs, dict) or "positive" not in inputs or "negative" not in inputs:
            continue
        key = repr((inputs.get("positive"), inputs.get("negative")))
        if key not in wrapped:
            apply_id = next_node_id(workflow, int(control_output[0]) + len(wrapped) + 1)
            workflow[apply_id] = {
                "class_type": "ControlNetApplyAdvanced",
                "inputs": {
                    "positive": inputs.get("positive"),
                    "negative": inputs.get("negative"),
                    "control_net": control_output,
                    "image": [load_id, 0],
                    "strength": strength,
                    "start_percent": start_at,
                    "end_percent": end_at,
                },
                "_meta": {"title": "Pose Reference Apply"},
            }
            wrapped[key] = ([apply_id, 0], [apply_id, 1])
        inputs["positive"], inputs["negative"] = wrapped[key]
    pose.update(
        {
            "applied": bool(wrapped),
            "image_name": image_name,
            "controlnet_model": controlnet_model,
            "strength": strength,
            "start_at": start_at,
            "end_at": end_at,
        }
    )
    modules["pose"] = pose


def _workflow_input_value(value: Any, image_output: list[Any]) -> Any:
    return image_output if value == "__image__" else value


def _int_dimension(value: Any, default: int) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        number = default
    return max(8, number)


def _background_resize_crop(resize_mode: Any) -> str:
    mode = str(resize_mode or "crop").lower()
    return "center" if mode == "crop" else "disabled"


def apply_background_reference_to_workflow(
    workflow: dict[str, Any],
    modules: dict[str, Any],
    *,
    request: dict[str, Any],
    sampler_ids: list[str],
    next_node_id: Callable[[dict[str, Any], int], str],
) -> None:
    background = modules.get("background") if isinstance(modules.get("background"), dict) else {}
    if not background.get("apply_to_payload"):
        return
    image_name = str((background.get("comfyui_image") or {}).get("name") or background.get("image_name") or "")
    controlnet_model = str(background.get("controlnet_model") or "")
    preprocessor = str(background.get("preprocessor_node_class") or "")
    if not image_name or not controlnet_model or not preprocessor:
        return
    load_id = next_node_id(workflow, 9500)
    next_seed = int(load_id) + 1
    workflow[load_id] = {
        "class_type": "LoadImage",
        "inputs": {"image": image_name},
        "_meta": {"title": "Background Reference Image"},
    }
    image_output: list[Any] = [load_id, 0]
    resize_node = str(background.get("image_resize_node_class") or "")
    if resize_node:
        resize_id = next_node_id(workflow, next_seed)
        next_seed = int(resize_id) + 1
        workflow[resize_id] = {
            "class_type": resize_node,
            "inputs": {
                "image": image_output,
                "width": _int_dimension(request.get("width"), 1024),
                "height": _int_dimension(request.get("height"), 1536),
                "upscale_method": "lanczos",
                "crop": _background_resize_crop(background.get("resize_mode")),
            },
            "_meta": {"title": "Background Reference Resize"},
        }
        image_output = [resize_id, 0]
    preprocessor_id = next_node_id(workflow, next_seed)
    control_id = next_node_id(workflow, int(preprocessor_id) + 1)
    configured_inputs = background.get("preprocessor_inputs") if isinstance(background.get("preprocessor_inputs"), dict) else {}
    preprocessor_inputs = {
        key: _workflow_input_value(value, image_output)
        for key, value in configured_inputs.items()
    }
    preprocessor_inputs.setdefault("image", image_output)
    workflow[preprocessor_id] = {
        "class_type": preprocessor,
        "inputs": preprocessor_inputs,
        "_meta": {"title": "Background Reference Preprocessor"},
    }
    loader_node = str(background.get("loader_node_class") or "ControlNetLoader")
    workflow[control_id] = {
        "class_type": loader_node,
        "inputs": {"control_net_name": controlnet_model},
        "_meta": {"title": "Background Reference ControlNet"},
    }
    strength = clamp_float(background.get("strength"), 0.45, 0.0, 1.5)
    start_at = clamp_float(background.get("start_at"), 0.0)
    end_at = clamp_float(background.get("end_at"), 0.75)
    if end_at < start_at:
        end_at = start_at
    apply_node = str(background.get("apply_node_class") or "ControlNetApplyAdvanced")
    wrapped: dict[str, tuple[list[Any], list[Any]]] = {}
    for sampler_id in sampler_ids:
        sampler = workflow.get(str(sampler_id))
        inputs = sampler.get("inputs") if isinstance(sampler, dict) else None
        if not isinstance(inputs, dict) or "positive" not in inputs or "negative" not in inputs:
            continue
        key = repr((inputs.get("positive"), inputs.get("negative")))
        if key not in wrapped:
            apply_id = next_node_id(workflow, int(control_id) + len(wrapped) + 1)
            workflow[apply_id] = {
                "class_type": apply_node,
                "inputs": {
                    "positive": inputs.get("positive"),
                    "negative": inputs.get("negative"),
                    "control_net": [control_id, 0],
                    "image": [preprocessor_id, 0],
                    "strength": strength,
                    "start_percent": start_at,
                    "end_percent": end_at,
                },
                "_meta": {"title": "Background Reference Apply"},
            }
            wrapped[key] = ([apply_id, 0], [apply_id, 1])
        inputs["positive"], inputs["negative"] = wrapped[key]
    background.update(
        {
            "applied": bool(wrapped),
            "image_name": image_name,
            "controlnet_model": controlnet_model,
            "preprocessor_node_class": preprocessor,
            "image_resize_node_class": resize_node,
            "resize_mode": str(background.get("resize_mode") or "crop").lower(),
            "strength": strength,
            "start_at": start_at,
            "end_at": end_at,
        }
    )
    modules["background"] = background
