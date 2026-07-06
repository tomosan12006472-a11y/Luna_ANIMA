from __future__ import annotations

from pathlib import Path
from typing import Any


def _first_text(*values: Any) -> str:
    for value in values:
        if value is None:
            continue
        text = str(value).strip()
        if text:
            return text
    return ""


def _model_short(value: Any) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    return Path(text.replace("\\", "/")).stem or text


def _prompt_excerpt(item: dict[str, Any], limit: int = 120) -> str:
    text = _first_text(
        item.get("positive"),
        item.get("prompt"),
        item.get("natural_description"),
        item.get("common"),
        item.get("negative"),
        item.get("prompt_excerpt"),
    )
    text = " ".join(text.split())
    if len(text) <= limit:
        return text
    return text[: max(0, limit - 1)].rstrip() + "…"


def _character_summary(item: dict[str, Any]) -> str:
    names = item.get("character_names")
    if isinstance(names, list):
        joined = ", ".join(str(name).strip() for name in names if str(name).strip())
        if joined:
            return joined
    chars = item.get("characters")
    if isinstance(chars, list):
        parts: list[str] = []
        for char in chars:
            if isinstance(char, dict):
                text = _first_text(char.get("display_name"), char.get("name"), char.get("id"), char.get("slot"))
            else:
                text = str(char or "").strip()
            if text:
                parts.append(text)
        if parts:
            return ", ".join(parts)
    return _first_text(item.get("original_character"), item.get("character_summary"))


def lite_history_item(item: dict[str, Any]) -> dict[str, Any]:
    """Return only fields needed by the history grid."""
    history_id = str(item.get("id") or "")
    flags = dict(item.get("flags") or {})
    thumbnail_small_url = item.get("thumbnail_small_url") or (f"/api/history/{history_id}/thumbnail-small" if history_id and item.get("thumbnail_url") else None)
    thumbnail_url = thumbnail_small_url or item.get("thumbnail_url")
    model_sampling = dict(item.get("model_sampling") or {})
    shift = item.get("shift", model_sampling.get("shift"))
    return {
        "id": history_id,
        "created_at": item.get("created_at"),
        "status": item.get("status"),
        "thumbnail_url": thumbnail_url,
        "thumbnail_small_url": thumbnail_small_url,
        "width": item.get("width"),
        "height": item.get("height"),
        "output_width": item.get("output_width"),
        "output_height": item.get("output_height"),
        "seed": item.get("seed"),
        "model": item.get("model"),
        "text_encoder": item.get("text_encoder"),
        "vae": item.get("vae"),
        "model_short": item.get("model_short") or _model_short(item.get("model")),
        "sampler": item.get("sampler"),
        "scheduler": item.get("scheduler"),
        "rating": item.get("rating"),
        "shift": shift,
        "flags": flags,
        "prompt_excerpt": _prompt_excerpt(item),
        "character_summary": _character_summary(item),
        "filename": item.get("filename"),
        "prompt_id": item.get("prompt_id"),
        "hires_fix": {
            "enabled": bool((item.get("hires_fix") or {}).get("enabled")),
            "mode": (item.get("hires_fix") or {}).get("mode"),
        },
        "face_detailer": {
            "enabled": bool((item.get("face_detailer") or {}).get("enabled")),
            "mode": (item.get("face_detailer") or {}).get("mode"),
        },
        "hand_detailer": {
            "enabled": bool((item.get("hand_detailer") or {}).get("enabled")),
            "mode": (item.get("hand_detailer") or {}).get("mode"),
        },
        "operation": item.get("operation"),
        "parent_history_id": item.get("parent_history_id"),
    }
