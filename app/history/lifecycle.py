from __future__ import annotations

from datetime import datetime, timedelta
import json
from pathlib import Path
from typing import Any
import uuid

from app.history.items import (
    _history_item_store,
    _locked_history_item,
    generation_metrics_from_result,
    normalize_history_item,
    now_iso,
    sanitize_comfy_cache_reset,
    sanitize_generation_metrics,
    save_generated_image,
    save_history_item,
)
from app.output_organizer import infer_anima_generation_method, organization_metadata
from app.payload_builder import compute_hires_size, official_lora_summary

PENDING_STATUSES = {"queued", "running", "stale", "missing"}
MISSING_AFTER = timedelta(minutes=2)
STALE_AFTER = timedelta(hours=6)


def is_pending_item(item: dict[str, Any]) -> bool:
    return str(item.get("status") or "") in PENDING_STATUSES and bool(item.get("prompt_id"))


def pending_age_is_stale(item: dict[str, Any]) -> bool:
    return pending_age_exceeds(item, STALE_AFTER)


def pending_age_is_missing(item: dict[str, Any]) -> bool:
    return pending_age_exceeds(item, MISSING_AFTER)


def pending_age_exceeds(item: dict[str, Any], age: timedelta) -> bool:
    created_at = str(item.get("created_at") or "")
    try:
        created = datetime.fromisoformat(created_at)
    except ValueError:
        return False
    return datetime.now(created.tzinfo) - created > age


def _prompt_random_collect_summary(request_data: dict[str, Any]) -> dict[str, Any] | None:
    data = request_data.get("prompt_random_collect")
    if not isinstance(data, dict) or not data.get("enabled"):
        return None
    generated_item = data.get("generated_item") if isinstance(data.get("generated_item"), dict) else {}
    generated_tags = str(data.get("generated_tags") or generated_item.get("tags") or "").strip()
    summary: dict[str, Any] = {
        "enabled": True,
        "mode": str(data.get("mode") or "random"),
        "instruction": str(data.get("instruction") or ""),
        "strength": str(data.get("strength") or ""),
        "include_characters": data.get("include_characters", True) is not False,
        "use_character_motifs": bool(
            data.get("include_characters", True) is not False and data.get("use_character_motifs", True)
        ),
        "generated_tags": generated_tags,
    }
    if generated_item:
        summary["generated_item"] = generated_item
    if isinstance(data.get("provider"), dict):
        summary["provider"] = data.get("provider")
    if isinstance(data.get("generation_strategy"), dict):
        summary["generation_strategy"] = data.get("generation_strategy")
    return summary


def enrich_history_item_from_payload(item: dict[str, Any]) -> dict[str, Any]:
    payload_path = Path(str(item.get("payload_path") or ""))
    if not payload_path.exists():
        return item
    try:
        payload = json.loads(payload_path.read_text(encoding="utf-8"))
    except Exception:
        return item
    if not isinstance(payload, dict):
        return item
    request_data = payload.get("request") if isinstance(payload.get("request"), dict) else payload
    raw_positive = str(request_data.get("positive_prompt") or payload.get("positive_prompt") or "").strip()
    if raw_positive and not str(item.get("positive_prompt") or "").strip():
        item["positive_prompt"] = raw_positive
    raw_negative = str(
        request_data.get("negative_prompt_raw")
        or request_data.get("negative_prompt")
        or payload.get("negative_prompt_raw")
        or payload.get("negative_prompt")
        or ""
    ).strip()
    if raw_negative and not str(item.get("negative_prompt_raw") or "").strip():
        item["negative_prompt_raw"] = raw_negative
    prompt_random_collect = _prompt_random_collect_summary(request_data)
    if prompt_random_collect and not isinstance(item.get("prompt_random_collect"), dict):
        item["prompt_random_collect"] = prompt_random_collect
    preset = str(request_data.get("official_lora_preset") or "").strip()
    if preset and not str(item.get("official_lora_preset") or "").strip():
        item["official_lora_preset"] = preset
    return item


def create_history_item(
    *,
    request_data: dict[str, Any],
    prompts: dict[str, Any],
    result: Any,
    payload_path: Path,
    workflow_mode: str,
) -> dict[str, Any] | None:
    if not getattr(result, "image_data_url", None):
        return None
    history_id = f"anima_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:8]}"
    image_path, thumb_path = save_generated_image(result.image_data_url, history_id)
    hires_fix = dict(request_data.get("hires_fix") or {"enabled": False})
    size = compute_hires_size(request_data)
    if hires_fix.get("enabled"):
        hires_fix.update(
            {
                "factor": size["factor"],
                "final_width": size["final_width"],
                "final_height": size["final_height"],
            }
        )
    output_method = infer_anima_generation_method(request_data)
    prompt_random_collect = _prompt_random_collect_summary(request_data)
    generation_metrics = generation_metrics_from_result(result)
    comfy_cache_reset = sanitize_comfy_cache_reset(request_data.get("comfy_cache_reset"))
    item = {
        "id": history_id,
        "created_at": now_iso(),
        "source": "anima_mobile",
        "image_path": str(image_path),
        "thumbnail_path": str(thumb_path),
        "filename": image_path.name,
        "model": request_data.get("model", "Default"),
        "text_encoder": request_data.get("text_encoder"),
        "vae": request_data.get("vae"),
        "width": request_data.get("width"),
        "height": request_data.get("height"),
        "output_width": size["final_width"],
        "output_height": size["final_height"],
        "seed": prompts.get("seed", request_data.get("seed")),
        "steps": request_data.get("steps"),
        "cfg": request_data.get("cfg"),
        "shift": request_data.get("shift"),
        "model_sampling": request_data.get("model_sampling", {}),
        "sampler": request_data.get("sampler"),
        "scheduler": request_data.get("scheduler"),
        "characters": prompts.get("character_metadata") or prompts.get("characters", []),
        "character_names": prompts.get("characters", []),
        "original_character": request_data.get("original_character") if request_data.get("original_character") != "None" else None,
        "positive": prompts.get("positive", ""),
        "positive_prompt": request_data.get("positive_prompt", ""),
        "negative": prompts.get("negative", request_data.get("negative_prompt", "")),
        "negative_prompt_raw": request_data.get("negative_prompt_raw", request_data.get("negative_prompt", "")),
        **({"dynamic_prompt": prompts.get("dynamic_prompt")} if prompts.get("dynamic_prompt") else {}),
        "negative_mode": prompts.get("negative_mode", request_data.get("negative_prompt_mode", "append")),
        "negative_preset": prompts.get("negative_preset", request_data.get("negative_preset", "")),
        "common": request_data.get("common_prompt", ""),
        "rating": prompts.get("rating", request_data.get("rating", "safe")),
        "rating_prompt_overrides": request_data.get("rating_prompt_overrides", {}),
        "quality_preset": request_data.get("quality_preset", "standard"),
        "quality_prompt_overrides": request_data.get("quality_prompt_overrides", {}),
        "natural_description": prompts.get("natural_description", request_data.get("natural_description", "")),
        "natural_description_enabled": request_data.get("natural_description_enabled", True) is not False,
        "loras": request_data.get("loras", []),
        "workflow_mode": workflow_mode,
        "payload_path": str(payload_path),
        "prompt_id": getattr(result, "prompt_id", None),
        "hires_fix": hires_fix,
        "official_loras": official_lora_summary(request_data),
        "official_lora_preset": request_data.get("official_lora_preset", "off"),
        **({"prompt_random_collect": prompt_random_collect} if prompt_random_collect else {}),
        "reference_assist": request_data.get("reference_assist", {"enabled": False}),
        **({"reference_modules": request_data.get("reference_modules")} if isinstance(request_data.get("reference_modules"), dict) and any(isinstance(value, dict) and value.get("enabled") for value in (request_data.get("reference_modules") or {}).values()) else {}),
        **({"image_to_image": request_data.get("image_to_image")} if isinstance(request_data.get("image_to_image"), dict) and (request_data.get("image_to_image") or {}).get("enabled") else {}),
        **({"face_detailer": request_data.get("face_detailer")} if isinstance(request_data.get("face_detailer"), dict) and (request_data.get("face_detailer") or {}).get("enabled") else {}),
        **({"hand_detailer": request_data.get("hand_detailer")} if isinstance(request_data.get("hand_detailer"), dict) and (request_data.get("hand_detailer") or {}).get("enabled") else {}),
        **({"operation": request_data.get("operation")} if request_data.get("operation") else {}),
        **({"parent_history_id": request_data.get("parent_history_id")} if request_data.get("parent_history_id") else {}),
        **({"source_image": request_data.get("source_image")} if isinstance(request_data.get("source_image"), dict) else {}),
        "output_organization": organization_metadata(
            panel_id="anima",
            generation_method=output_method,
            original_prefix="Anima",
        ),
        "watermark": {"applied": False},
        "public_save": {"saved": False},
        **({"generation_metrics": generation_metrics} if generation_metrics else {}),
        **({"comfy_cache_reset": comfy_cache_reset} if comfy_cache_reset else {}),
    }
    save_history_item(item)
    return item


def _hires_fix_summary(request_data: dict[str, Any]) -> dict[str, Any]:
    hires_fix = dict(request_data.get("hires_fix") or {"enabled": False})
    size = compute_hires_size(request_data)
    if hires_fix.get("enabled"):
        hires_fix.update(
            {
                "factor": size["factor"],
                "final_width": size["final_width"],
                "final_height": size["final_height"],
            }
        )
    return hires_fix


def create_pending_history_item(
    *,
    request_data: dict[str, Any],
    prompts: dict[str, Any],
    prompt_id: str,
    payload_path: Path,
    workflow_mode: str,
    index: int,
    generation_metrics: dict[str, Any] | None = None,
) -> dict[str, Any]:
    history_id = f"anima_pending_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:8]}"
    now = now_iso()
    size = compute_hires_size(request_data)
    output_method = infer_anima_generation_method(request_data)
    prompt_random_collect = _prompt_random_collect_summary(request_data)
    initial_generation_metrics = sanitize_generation_metrics(generation_metrics)
    comfy_cache_reset = sanitize_comfy_cache_reset(request_data.get("comfy_cache_reset"))
    item = {
        "id": history_id,
        "status": "queued",
        "created_at": now,
        "updated_at": now,
        "source": "anima_mobile",
        "image_path": None,
        "thumbnail_path": None,
        "filename": None,
        "model": request_data.get("model", "Default"),
        "text_encoder": request_data.get("text_encoder"),
        "vae": request_data.get("vae"),
        "width": request_data.get("width"),
        "height": request_data.get("height"),
        "output_width": size["final_width"],
        "output_height": size["final_height"],
        "seed": prompts.get("seed", request_data.get("seed")),
        "index": index,
        "steps": request_data.get("steps"),
        "cfg": request_data.get("cfg"),
        "shift": request_data.get("shift"),
        "model_sampling": request_data.get("model_sampling", {}),
        "sampler": request_data.get("sampler"),
        "scheduler": request_data.get("scheduler"),
        "characters": prompts.get("character_metadata") or prompts.get("characters", []),
        "character_names": prompts.get("characters", []),
        "original_character": request_data.get("original_character") if request_data.get("original_character") != "None" else None,
        "positive": prompts.get("positive", ""),
        "positive_prompt": request_data.get("positive_prompt", ""),
        "negative": prompts.get("negative", request_data.get("negative_prompt", "")),
        "negative_prompt_raw": request_data.get("negative_prompt_raw", request_data.get("negative_prompt", "")),
        **({"dynamic_prompt": prompts.get("dynamic_prompt")} if prompts.get("dynamic_prompt") else {}),
        "negative_mode": prompts.get("negative_mode", request_data.get("negative_prompt_mode", "append")),
        "negative_preset": prompts.get("negative_preset", request_data.get("negative_preset", "")),
        "common": request_data.get("common_prompt", ""),
        "rating": prompts.get("rating", request_data.get("rating", "safe")),
        "rating_prompt_overrides": request_data.get("rating_prompt_overrides", {}),
        "quality_preset": request_data.get("quality_preset", "standard"),
        "quality_prompt_overrides": request_data.get("quality_prompt_overrides", {}),
        "natural_description": prompts.get("natural_description", request_data.get("natural_description", "")),
        "natural_description_enabled": request_data.get("natural_description_enabled", True) is not False,
        "loras": request_data.get("loras", []),
        "workflow_mode": workflow_mode,
        "payload_path": str(payload_path),
        "prompt_id": prompt_id,
        "hires_fix": _hires_fix_summary(request_data),
        "official_loras": official_lora_summary(request_data),
        "official_lora_preset": request_data.get("official_lora_preset", "off"),
        **({"prompt_random_collect": prompt_random_collect} if prompt_random_collect else {}),
        "reference_assist": request_data.get("reference_assist", {"enabled": False}),
        **({"reference_modules": request_data.get("reference_modules")} if isinstance(request_data.get("reference_modules"), dict) and any(isinstance(value, dict) and value.get("enabled") for value in (request_data.get("reference_modules") or {}).values()) else {}),
        **({"image_to_image": request_data.get("image_to_image")} if isinstance(request_data.get("image_to_image"), dict) and (request_data.get("image_to_image") or {}).get("enabled") else {}),
        **({"face_detailer": request_data.get("face_detailer")} if isinstance(request_data.get("face_detailer"), dict) and (request_data.get("face_detailer") or {}).get("enabled") else {}),
        **({"hand_detailer": request_data.get("hand_detailer")} if isinstance(request_data.get("hand_detailer"), dict) and (request_data.get("hand_detailer") or {}).get("enabled") else {}),
        **({"operation": request_data.get("operation")} if request_data.get("operation") else {}),
        **({"parent_history_id": request_data.get("parent_history_id")} if request_data.get("parent_history_id") else {}),
        **({"source_image": request_data.get("source_image")} if isinstance(request_data.get("source_image"), dict) else {}),
        "output_organization": organization_metadata(
            panel_id="anima",
            generation_method=output_method,
            original_prefix="Anima",
        ),
        "watermark": {"applied": False},
        "public_save": {"saved": False},
        **({"generation_metrics": initial_generation_metrics} if initial_generation_metrics else {}),
        **({"comfy_cache_reset": comfy_cache_reset} if comfy_cache_reset else {}),
        "queue": {
            "status": "queued",
            "prompt_id": prompt_id,
            "submitted_at": now,
            "last_checked_at": None,
            "completed_at": None,
            "error": None,
        },
    }
    save_history_item(item)
    return normalize_history_item(item)


def complete_pending_history_item(history_id: str, result: Any) -> dict[str, Any] | None:
    if not getattr(result, "image_data_url", None):
        return None
    image_path, thumb_path = save_generated_image(result.image_data_url, history_id)
    store = _history_item_store(history_id)
    with _locked_history_item(history_id):
        if not store.path.exists():
            return None

        def complete(item: dict[str, Any]) -> dict[str, Any]:
            item = normalize_history_item(item)
            now = now_iso()
            item.update(
                {
                    "status": "completed",
                    "updated_at": now,
                    "image_path": str(image_path),
                    "thumbnail_path": str(thumb_path),
                    "filename": image_path.name,
                    "prompt_id": getattr(result, "prompt_id", item.get("prompt_id")),
                }
            )
            existing_metrics = sanitize_generation_metrics(item.get("generation_metrics"))
            generation_metrics = {**existing_metrics, **generation_metrics_from_result(result)}
            if "submit_seconds" in existing_metrics and (
                "queue_wait_seconds" in generation_metrics or "image_fetch_seconds" in generation_metrics
            ):
                generation_metrics["total_seconds"] = (
                    existing_metrics.get("submit_seconds", 0.0)
                    + generation_metrics.get("queue_wait_seconds", 0.0)
                    + generation_metrics.get("image_fetch_seconds", 0.0)
                )
            if generation_metrics:
                item["generation_metrics"] = generation_metrics
            queue = item.get("queue") if isinstance(item.get("queue"), dict) else {}
            queue.update({"status": "completed", "completed_at": now, "last_checked_at": now, "error": None})
            item["queue"] = queue
            return item

        return normalize_history_item(store.update(complete, strict=True))


def update_pending_history_status(history_id: str, status: str, error: str | None = None) -> dict[str, Any] | None:
    store = _history_item_store(history_id)
    with _locked_history_item(history_id):
        if not store.path.exists():
            return None

        def update_status(item: dict[str, Any]) -> dict[str, Any]:
            item = normalize_history_item(item)
            now = now_iso()
            item["status"] = status
            item["updated_at"] = now
            queue = item.get("queue") if isinstance(item.get("queue"), dict) else {}
            queue.update({"status": status, "last_checked_at": now})
            if error is not None:
                queue["error"] = error
            item["queue"] = queue
            return item

        return normalize_history_item(store.update(update_status, strict=True))
