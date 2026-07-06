from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.config import ANIMA_MAPPING_PATH
from app.schemas.reference import BACKGROUND_REFERENCE_MODE_DEFAULTS

def _input_choices(info: dict[str, Any], class_name: str, input_name: str) -> list[str]:
    spec = info.get(class_name, {}).get("input", {}).get("required", {}).get(input_name)
    if isinstance(spec, list) and spec and isinstance(spec[0], list):
        return [str(item) for item in spec[0]]
    return []


def _is_lllite_model(name: str) -> bool:
    return "lllite" in str(name or "").lower()


def _controlnet_choices(info: dict[str, Any]) -> list[str]:
    return _input_choices(info, "ControlNetLoader", "control_net_name")


def _regular_controlnet_choices(info: dict[str, Any]) -> list[str]:
    return [model for model in _controlnet_choices(info) if not _is_lllite_model(model)]


def _lllite_choices(info: dict[str, Any]) -> list[str]:
    choices = _input_choices(info, "AnimaLLLiteApply", "lllite_name")
    if choices:
        return [model for model in choices if _is_lllite_model(model)]
    return [model for model in _controlnet_choices(info) if _is_lllite_model(model)]


def _anima_lllite_capability(info: dict[str, Any], *, app_scope: str) -> dict[str, Any]:
    choices = _lllite_choices(info)
    has_node = "AnimaLLLiteApply" in info
    node = info.get("AnimaLLLiteApply") if isinstance(info.get("AnimaLLLiteApply"), dict) else {}
    optional = ((node.get("input") or {}).get("optional") or {}) if isinstance(node, dict) else {}
    inpainting_model = next((model for model in choices if "inpainting-v2" in model.lower()), "")
    regional_model = next((model for model in choices if "regional" in model.lower()), "")
    warnings: list[str] = []
    if app_scope != "anima":
        warnings.append("Anima LLLite is only intended for Luna ANIMA workflows.")
    if not has_node:
        warnings.append("ComfyUI-Anima-LLLite node is not available.")
    if not inpainting_model:
        warnings.append("anima-lllite-inpainting-v2.safetensors is not available.")
    if not regional_model:
        warnings.append("anima-lllite-regional-exp-v3.safetensors is not available.")
    return {
        "implemented": app_scope == "anima",
        "available": app_scope == "anima" and has_node and bool(inpainting_model or regional_model),
        "strategy": "anima_lllite",
        "apply_node": "AnimaLLLiteApply" if has_node else "",
        "models": choices,
        "inpainting_model": inpainting_model,
        "regional_model": regional_model,
        "mask_supported": "mask" in optional,
        "warnings": warnings,
    }


POSE_PREPROCESSOR_NODES = (
    "DWPreprocessor",
    "DWPose_Preprocessor",
    "OpenposePreprocessor",
    "OpenPosePreprocessor",
    "AIO Aux Preprocessor",
)


def _select_pose_controlnet_model(models: list[str]) -> tuple[str, bool]:
    for model in models:
        lower = model.lower()
        if "openpose" in lower or "dwpose" in lower or ("pose" in lower and "tile" not in lower):
            return model, False
    for model in models:
        if "union" in model.lower():
            return model, True
    return "", False


BACKGROUND_PREPROCESSOR_NODES: dict[str, tuple[str, ...]] = {
    "depth": (
        "DepthAnythingV2Preprocessor",
        "DepthAnythingPreprocessor",
        "MiDaS-DepthMapPreprocessor",
        "Zoe-DepthMapPreprocessor",
        "LeReS-DepthMapPreprocessor",
    ),
    "canny": ("CannyEdgePreprocessor", "CannyPreprocessor", "Canny"),
    "lineart": ("LineArtPreprocessor", "LineartPreprocessor", "LineArt_Preprocessor"),
    "softedge": ("HEDPreprocessor", "SoftEdgePreprocessor", "HEDPreprocessor_safe"),
    "mlsd": ("MLSDPreprocessor", "M-LSDPreprocessor", "M-LSDPreprocessor Provider"),
}

BACKGROUND_MODEL_KEYWORDS: dict[str, tuple[str, ...]] = {
    "depth": ("depth", "zoe", "midas"),
    "canny": ("canny",),
    "lineart": ("lineart", "line"),
    "softedge": ("softedge", "hed", "scribble"),
    "mlsd": ("mlsd", "m-lsd"),
}

IPADAPTER_APPLY_NODE_CANDIDATES = (
    "easy ipadapterApply",
    "IPAdapter Advanced",
    "IPAdapterAdvanced",
    "IPAdapterApply",
    "IPAdapterApplyAdvanced",
    "IPAdapter Unified Loader",
    "IPAdapterUnifiedLoader",
)

IPADAPTER_MODEL_NODE_CANDIDATES = (
    "IPAdapterModelLoader",
    "IPAdapter Unified Loader",
    "IPAdapterUnifiedLoader",
    "IPAdapter Advanced",
    "IPAdapterAdvanced",
)

CLIP_VISION_NODE_CANDIDATES = (
    "CLIPVisionLoader",
    "CLIPVisionLoaderLTX",
    "Load CLIP Vision",
)

CONTROLNET_AUX_PREPROCESSOR_NODES = tuple(
    sorted({*POSE_PREPROCESSOR_NODES, *(node for nodes in BACKGROUND_PREPROCESSOR_NODES.values() for node in nodes)})
)


def _background_reference_mapping() -> dict[str, Any]:
    try:
        mapping = json.loads(ANIMA_MAPPING_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}
    background = mapping.get("background_reference") if isinstance(mapping, dict) else {}
    return background if isinstance(background, dict) else {}


def _background_mode_mapping(mapping: dict[str, Any], mode: str) -> dict[str, Any]:
    modes = mapping.get("modes") if isinstance(mapping.get("modes"), dict) else {}
    value = modes.get(mode) if isinstance(modes.get(mode), dict) else {}
    return value


def _node_input_sections(info: dict[str, Any], class_name: str) -> tuple[dict[str, Any], dict[str, Any]]:
    node = info.get(class_name) if isinstance(info.get(class_name), dict) else {}
    inputs = node.get("input") if isinstance(node.get("input"), dict) else {}
    required = inputs.get("required") if isinstance(inputs.get("required"), dict) else {}
    optional = inputs.get("optional") if isinstance(inputs.get("optional"), dict) else {}
    return required, optional


def _default_preprocessor_value(name: str, mode: str) -> Any:
    if name == "image":
        return "__image__"
    if name in {"resolution", "detect_resolution", "image_resolution"}:
        return 1024
    if name == "safe":
        return "enable"
    if name == "low_threshold":
        return 100
    if name == "high_threshold":
        return 200
    if name in {"score_threshold", "thr_v"}:
        return 0.1
    if name in {"dist_threshold", "thr_d"}:
        return 0.1
    if name in {"mode", "preprocessor"}:
        return mode
    return None


def _preprocessor_input_defaults(info: dict[str, Any], class_name: str, mode: str, configured: dict[str, Any] | None = None) -> tuple[dict[str, Any], list[str]]:
    required, optional = _node_input_sections(info, class_name)
    names = [*required.keys(), *optional.keys()]
    defaults = dict(configured or {})
    for name in names:
        if name in defaults:
            continue
        default = _default_preprocessor_value(name, mode)
        if default is not None:
            defaults[name] = default
    missing_required = [name for name in required if name not in defaults]
    return defaults, missing_required


def _select_background_model(models: list[str], mode: str, configured: str) -> tuple[str, list[str]]:
    configured = str(configured or "").strip()
    if configured and configured.lower() != "auto":
        missing = [] if configured in models else [f"background_controlnet_model:{configured}"]
        return configured, missing
    keywords = BACKGROUND_MODEL_KEYWORDS.get(mode, ())
    for model in models:
        lower = model.lower()
        if any(keyword in lower for keyword in keywords):
            return model, []
    return "", ["compatible_background_controlnet_model"]


def _background_capability(info: dict[str, Any], *, app_scope: str) -> dict[str, Any]:
    node_names = set(info.keys())
    mapping = _background_reference_mapping()
    mapping_enabled = bool(mapping.get("enabled"))
    loader_node = str(mapping.get("loader_node_class") or "ControlNetLoader")
    apply_node = str(mapping.get("apply_node_class") or "ControlNetApplyAdvanced")
    resize_node = str(mapping.get("image_resize_node_class") or "")
    models = _regular_controlnet_choices(info)
    warnings: list[str] = []
    if not mapping_enabled:
        warnings.append("background_reference mapping is not configured or disabled.")
    required = ["LoadImage", loader_node, apply_node]
    if resize_node:
        required.append(resize_node)
    missing_base = [name for name in required if name and name not in node_names]
    modes: dict[str, Any] = {}
    for mode in BACKGROUND_REFERENCE_MODE_DEFAULTS:
        mode_mapping = _background_mode_mapping(mapping, mode)
        configured_preprocessor = str(mode_mapping.get("preprocessor_node_class") or "").strip()
        preprocessor = ""
        if configured_preprocessor and configured_preprocessor in node_names:
            preprocessor = configured_preprocessor
        elif configured_preprocessor:
            preprocessor = configured_preprocessor
        else:
            preprocessor = next((name for name in BACKGROUND_PREPROCESSOR_NODES.get(mode, ()) if name in node_names), "")
        configured_inputs = mode_mapping.get("preprocessor_inputs") if isinstance(mode_mapping.get("preprocessor_inputs"), dict) else {}
        preprocessor_inputs, missing_inputs = _preprocessor_input_defaults(info, preprocessor, mode, configured_inputs) if preprocessor in node_names else ({}, [])
        model, missing_model = _select_background_model(models, mode, str(mode_mapping.get("controlnet_model") or "auto"))
        missing = [*missing_base]
        if not preprocessor or preprocessor not in node_names:
            missing.append("background_preprocessor")
        missing.extend(missing_inputs)
        missing.extend(missing_model)
        modes[mode] = {
            "available": bool(mapping_enabled and not missing),
            "preprocessor_node_class": preprocessor,
            "preprocessor_inputs": preprocessor_inputs,
            "controlnet_model": model,
            "missing_nodes": missing,
            "defaults": BACKGROUND_REFERENCE_MODE_DEFAULTS[mode],
        }
    available_modes = [mode for mode, data in modes.items() if data.get("available")]
    if app_scope != "anima":
        warnings.append("Background Reference v1 is tuned for Luna ANIMA workflows.")
    if not models:
        warnings.append("No regular ControlNet models were found.")
    return {
        "implemented": True,
        "available": bool(available_modes),
        "strategy": "controlnet_background",
        "modes": modes,
        "supported_modes": available_modes,
        "apply_node": apply_node if apply_node in node_names else "",
        "loader_node": loader_node if loader_node in node_names else "",
        "image_resize_node": resize_node if resize_node in node_names else "",
        "controlnet_models": models,
        "required_nodes": required,
        "missing_nodes": sorted({item for mode in modes.values() for item in mode.get("missing_nodes", [])}),
        "warnings": warnings,
    }


def _pose_capability(info: dict[str, Any], *, app_scope: str) -> dict[str, Any]:
    node_names = set(info.keys())
    models = _regular_controlnet_choices(info)
    selected_model, needs_union_type = _select_pose_controlnet_model(models)
    apply_node = "ControlNetApplyAdvanced" if "ControlNetApplyAdvanced" in node_names else ""
    preprocessor = next((name for name in POSE_PREPROCESSOR_NODES if name in node_names), "")
    required = ["LoadImage", "ControlNetLoader", "ControlNetApplyAdvanced"]
    missing = [name for name in required if name not in node_names]
    if not selected_model:
        missing.append("compatible_openpose_controlnet_model")
    if needs_union_type and "SetUnionControlNetType" not in node_names:
        missing.append("SetUnionControlNetType")
    pose_image_available = app_scope == "saa" and not missing
    auto_available = pose_image_available and bool(preprocessor)
    warnings: list[str] = []
    if app_scope == "anima":
        warnings.append("ANIMA Pose reference is disabled until a compatible image-model ControlNet route is confirmed.")
    if not preprocessor:
        warnings.append("DWPose/OpenPose preprocessor is not available; use a prepared OpenPose-style pose image.")
    if not selected_model:
        warnings.append("No compatible OpenPose/Union ControlNet model was found.")
    return {
        "implemented": True,
        "available": bool(pose_image_available or auto_available),
        "strategy": "controlnet_openpose",
        "apply_node": apply_node,
        "controlnet_model": selected_model,
        "controlnet_models": models,
        "requires_union_type": bool(needs_union_type),
        "union_type": "openpose" if needs_union_type else "",
        "preprocessor": preprocessor,
        "modes": {
            "pose_image": {"available": bool(pose_image_available), "missing_nodes": missing},
            "auto_dwpose": {"available": bool(auto_available), "missing_nodes": missing + ([] if preprocessor else ["dwpose_or_openpose_preprocessor"])},
        },
        "required_nodes": required,
        "missing_nodes": missing,
        "available_nodes": [name for name in [*required, "SetUnionControlNetType", *POSE_PREPROCESSOR_NODES] if name in node_names],
        "warnings": warnings,
    }


def reference_module_capabilities(info: dict[str, Any] | None, *, cache: dict[str, Any] | None = None, app_scope: str = "anima") -> dict[str, Any]:
    info = info or {}
    node_names = set(info.keys())
    node = "easy ipadapterApply" if "easy ipadapterApply" in node_names else ""
    required = ["LoadImage"]
    if not node:
        required.append("easy ipadapterApply")
    presets = _input_choices(info, node, "preset") if node else []
    providers = _input_choices(info, node, "provider") if node else []
    default_preset = "REGULAR - FLUX and SD3.5 only (high strength)" if app_scope == "anima" else "PLUS (high strength)"
    warnings: list[str] = []
    if not node:
        warnings.append("Outfit reference module requires an IP-Adapter apply node such as easy ipadapterApply.")
    if "LoadImage" not in node_names:
        warnings.append("Outfit reference module requires LoadImage.")
    if presets and default_preset not in presets:
        warnings.append(f"Preferred IP-Adapter preset is not available: {default_preset}")
    if app_scope == "anima":
        warnings.append("ANIMA outfit reference uses a generic IP-Adapter node; image-model compatibility depends on the local ComfyUI setup.")
    pose_capability = _pose_capability(info, app_scope=app_scope)
    background_capability = _background_capability(info, app_scope=app_scope)
    return {
        "reference_modules": {
            "outfit": {
                "implemented": True,
                "available": bool(node and "LoadImage" in node_names),
                "strategy": "ip_adapter",
                "apply_node": node,
                "required_nodes": required,
                "missing_nodes": [name for name in required if name not in node_names],
                "presets": presets,
                "providers": providers,
                "default_preset": default_preset,
                "warnings": warnings,
                "cache": cache or {},
            },
            "pose": pose_capability,
            "background": background_capability,
            "anima_lllite": _anima_lllite_capability(info, app_scope=app_scope),
            "character": {"implemented": False, "available": False, "strategy": "future", "warnings": ["Character module is not implemented in this MVP."]},
            "composition": {"implemented": False, "available": False, "strategy": "future", "warnings": ["Composition module is not implemented in this MVP."]},
        }
    }


def _scan_model_dir(path: Path, suffixes: tuple[str, ...] = (".safetensors", ".bin", ".pt", ".pth", ".onnx")) -> dict[str, Any]:
    if not path.exists():
        return {"path": str(path), "exists": False, "found": []}
    found: list[str] = []
    for child in sorted(path.iterdir(), key=lambda item: item.name.lower()):
        if child.is_file() and child.suffix.lower() in suffixes:
            found.append(child.name)
    return {"path": str(path), "exists": True, "found": found[:100]}


def reference_module_model_status(info: dict[str, Any] | None, *, comfyui_roots: list[Path], app_scope: str = "anima") -> dict[str, Any]:
    info = info or {}
    caps = reference_module_capabilities(info, app_scope=app_scope).get("reference_modules", {})
    model_roots: list[Path] = []
    for root in comfyui_roots:
        if not root:
            continue
        model_roots.extend([root / "models", root / "ComfyUI" / "models"])
    existing_models_root = next((path for path in model_roots if path.exists()), model_roots[0] if model_roots else Path("models"))
    controlnet_choices = _regular_controlnet_choices(info)
    return {
        "ok": True,
        "modules": {
            "outfit": {
                **(caps.get("outfit") or {}),
                "models": {
                    "clip_vision": _scan_model_dir(existing_models_root / "clip_vision"),
                    "ipadapter": _scan_model_dir(existing_models_root / "ipadapter"),
                    "ipadapter_flux": _scan_model_dir(existing_models_root / "ipadapter-flux"),
                },
            },
            "pose": {
                **(caps.get("pose") or {}),
                "models": {
                    "controlnet": {**_scan_model_dir(existing_models_root / "controlnet"), "object_info_choices": controlnet_choices, "lllite_choices": _lllite_choices(info)},
                    "controlnet_aux_ckpts": _scan_model_dir(next((root / "custom_nodes" / "comfyui_controlnet_aux" / "ckpts" for root in comfyui_roots if (root / "custom_nodes").exists()), comfyui_roots[0] / "custom_nodes" / "comfyui_controlnet_aux" / "ckpts" if comfyui_roots else Path("custom_nodes/comfyui_controlnet_aux/ckpts"))),
                },
            },
            "background": {
                **(caps.get("background") or {}),
                "models": {
                    "controlnet": {**_scan_model_dir(existing_models_root / "controlnet"), "object_info_choices": controlnet_choices},
                },
            },
            "anima_lllite": caps.get("anima_lllite") or _anima_lllite_capability(info, app_scope=app_scope),
        },
    }


def _matching_nodes(info: dict[str, Any], candidates: tuple[str, ...], *, contains: str = "") -> list[str]:
    node_names = set(info.keys())
    found = [name for name in candidates if name in node_names]
    if contains:
        needle = contains.lower()
        found.extend(sorted(name for name in node_names if needle in name.lower() and name not in found))
    return found


def _choices_from_nodes(info: dict[str, Any], class_names: list[str], input_names: tuple[str, ...]) -> list[str]:
    values: list[str] = []
    seen: set[str] = set()
    for class_name in class_names:
        for input_name in input_names:
            for choice in _input_choices(info, class_name, input_name):
                if choice in seen:
                    continue
                seen.add(choice)
                values.append(choice)
    return values


def _split_missing_setup_items(items: list[str]) -> tuple[list[str], list[str]]:
    missing_nodes: list[str] = []
    missing_models: list[str] = []
    for item in items:
        name = str(item or "")
        if not name:
            continue
        if "model" in name.lower():
            missing_models.append(name)
        else:
            missing_nodes.append(name)
    return missing_nodes, missing_models


def _setup_summary_state(available: bool, missing_nodes: list[str], missing_models: list[str], warnings: list[str]) -> str:
    if available:
        return "available"
    if missing_nodes or missing_models:
        return "missing"
    return "warning" if warnings else "unknown"


def reference_setup_diagnostics(info: dict[str, Any] | None, *, comfyui_roots: list[Path], app_scope: str = "anima") -> dict[str, Any]:
    info = info or {}
    node_names = set(info.keys())
    caps = reference_module_capabilities(info, app_scope=app_scope).get("reference_modules", {})
    model_status = reference_module_model_status(info, comfyui_roots=comfyui_roots, app_scope=app_scope).get("modules", {})
    mapping = _background_reference_mapping()
    mapping_enabled = bool(mapping.get("enabled"))

    ipadapter_apply_nodes = [name for name in IPADAPTER_APPLY_NODE_CANDIDATES if name in node_names]
    ipadapter_nodes = _matching_nodes(info, IPADAPTER_APPLY_NODE_CANDIDATES, contains="ipadapter")
    clip_vision_nodes = _matching_nodes(info, CLIP_VISION_NODE_CANDIDATES, contains="clipvision")
    controlnet_nodes = _matching_nodes(
        info,
        ("ControlNetLoader", "ControlNetApplyAdvanced", "ControlNetApply", "SetUnionControlNetType"),
        contains="controlnet",
    )
    aux_nodes = [name for name in CONTROLNET_AUX_PREPROCESSOR_NODES if name in node_names]

    outfit_models = ((model_status.get("outfit") or {}).get("models") or {}) if isinstance(model_status.get("outfit"), dict) else {}
    clip_vision_scan = outfit_models.get("clip_vision") if isinstance(outfit_models.get("clip_vision"), dict) else {}
    ipadapter_scan = outfit_models.get("ipadapter") if isinstance(outfit_models.get("ipadapter"), dict) else {}
    ipadapter_flux_scan = outfit_models.get("ipadapter_flux") if isinstance(outfit_models.get("ipadapter_flux"), dict) else {}
    clip_vision_choices = _choices_from_nodes(info, clip_vision_nodes, ("clip_name", "clip_vision_name", "model_name"))
    ipadapter_model_choices = _choices_from_nodes(
        info,
        _matching_nodes(info, IPADAPTER_MODEL_NODE_CANDIDATES, contains="ipadapter"),
        ("ipadapter_file", "ipadapter_name", "model_name", "lora_name"),
    )

    outfit_caps = caps.get("outfit") if isinstance(caps.get("outfit"), dict) else {}
    workflow_outfit_available = bool(outfit_caps.get("available"))
    outfit_missing_nodes = [name for name in list(outfit_caps.get("missing_nodes") or []) if name != "easy ipadapterApply" or not ipadapter_nodes]
    if "LoadImage" not in node_names and "LoadImage" not in outfit_missing_nodes:
        outfit_missing_nodes.append("LoadImage")
    if not ipadapter_apply_nodes and "IPAdapter apply node" not in outfit_missing_nodes:
        outfit_missing_nodes.append("IPAdapter apply node")
    outfit_missing_models: list[str] = []
    if not clip_vision_choices and not clip_vision_scan.get("found"):
        outfit_missing_models.append("clip_vision model")
    if not ipadapter_model_choices and not ipadapter_scan.get("found") and not ipadapter_flux_scan.get("found"):
        outfit_missing_models.append("ipadapter model")
    setup_outfit_available = bool("LoadImage" in node_names and ipadapter_apply_nodes and not outfit_missing_models)
    outfit_warnings = list(outfit_caps.get("warnings") or [])
    if ipadapter_nodes and not workflow_outfit_available:
        outfit_warnings.append("IPAdapter nodes are installed, but Luna ANIMA workflow application currently uses easy ipadapterApply.")

    pose_caps = caps.get("pose") if isinstance(caps.get("pose"), dict) else {}
    pose_raw_missing = list(pose_caps.get("missing_nodes") or [])
    pose_missing_nodes, pose_missing_models = _split_missing_setup_items(pose_raw_missing)
    if "ControlNetLoader" not in node_names and "ControlNetLoader" not in pose_missing_nodes:
        pose_missing_nodes.append("ControlNetLoader")
    if "ControlNetApplyAdvanced" not in node_names and "ControlNetApply" not in node_names and "ControlNetApplyAdvanced" not in pose_missing_nodes:
        pose_missing_nodes.append("ControlNetApplyAdvanced")

    background_caps = caps.get("background") if isinstance(caps.get("background"), dict) else {}
    background_modes: dict[str, Any] = {}
    background_missing_nodes: list[str] = []
    background_missing_models: list[str] = []
    for mode, data in (background_caps.get("modes") or {}).items():
        mode_missing_nodes, mode_missing_models = _split_missing_setup_items(list(data.get("missing_nodes") or []))
        background_missing_nodes.extend(mode_missing_nodes)
        background_missing_models.extend(mode_missing_models)
        background_modes[mode] = {
            "available": bool(data.get("available")),
            "preprocessor_node_class": data.get("preprocessor_node_class") or "",
            "controlnet_model": data.get("controlnet_model") or "",
            "missing_nodes": sorted(set(mode_missing_nodes)),
            "missing_models": sorted(set(mode_missing_models)),
        }
    if not mapping_enabled:
        background_missing_nodes.append("background_reference mapping")

    controlnet_scan = (((model_status.get("background") or {}).get("models") or {}).get("controlnet") or {}) if isinstance(model_status.get("background"), dict) else {}
    aux_scan = (((model_status.get("pose") or {}).get("models") or {}).get("controlnet_aux_ckpts") or {}) if isinstance(model_status.get("pose"), dict) else {}
    missing_nodes = sorted(set(outfit_missing_nodes + pose_missing_nodes + background_missing_nodes))
    missing_models = sorted(set(outfit_missing_models + pose_missing_models + background_missing_models))
    warnings = sorted(
        set(
            [
                *(outfit_caps.get("warnings") or []),
                *(pose_caps.get("warnings") or []),
                *(background_caps.get("warnings") or []),
            ]
        )
    )

    outfit_state = _setup_summary_state(setup_outfit_available, outfit_missing_nodes, outfit_missing_models, outfit_warnings)
    pose_state = _setup_summary_state(bool(pose_caps.get("available")), pose_missing_nodes, pose_missing_models, list(pose_caps.get("warnings") or []))
    background_state = _setup_summary_state(bool(background_caps.get("available")), background_missing_nodes, background_missing_models, list(background_caps.get("warnings") or []))
    return {
        "ok": True,
        "docs": "docs/reference_setup.md",
        "object_info_node_count": len(node_names),
        "comfyui_roots": [{"path": str(root), "exists": root.exists()} for root in comfyui_roots],
        "summary": {
            "outfit": outfit_state,
            "pose": pose_state,
            "background": background_state,
            "controlnet_aux": "available" if aux_nodes else "missing",
        },
        "outfit": {
            "available": setup_outfit_available,
            "workflow_apply_available": workflow_outfit_available,
            "workflow_apply_node": outfit_caps.get("apply_node") or "",
            "ipadapter_apply_nodes": ipadapter_apply_nodes,
            "ipadapter_nodes": ipadapter_nodes,
            "clip_vision_nodes": clip_vision_nodes,
            "clip_vision_models": {"object_info_choices": clip_vision_choices, **clip_vision_scan},
            "ipadapter_models": {
                "object_info_choices": ipadapter_model_choices,
                "ipadapter_dir": ipadapter_scan,
                "ipadapter_flux_dir": ipadapter_flux_scan,
            },
            "missing_nodes": sorted(set(outfit_missing_nodes)),
            "missing_models": sorted(set(outfit_missing_models)),
            "warnings": outfit_warnings,
        },
        "pose": {
            "available": bool(pose_caps.get("available")),
            "controlnet_nodes": controlnet_nodes,
            "preprocessor_nodes": [name for name in POSE_PREPROCESSOR_NODES if name in node_names],
            "controlnet_models": controlnet_scan,
            "missing_nodes": sorted(set(pose_missing_nodes)),
            "missing_models": sorted(set(pose_missing_models)),
            "warnings": pose_caps.get("warnings") or [],
        },
        "background": {
            "available": bool(background_caps.get("available")),
            "mapping": {"enabled": mapping_enabled, "path": str(ANIMA_MAPPING_PATH)},
            "controlnet_nodes": controlnet_nodes,
            "controlnet_aux_nodes": aux_nodes,
            "controlnet_models": controlnet_scan,
            "controlnet_aux_ckpts": aux_scan,
            "modes": background_modes,
            "missing_nodes": sorted(set(background_missing_nodes)),
            "missing_models": sorted(set(background_missing_models)),
            "warnings": background_caps.get("warnings") or [],
        },
        "missing_nodes": missing_nodes,
        "missing_models": missing_models,
        "warnings": warnings,
    }


