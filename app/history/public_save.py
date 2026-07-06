from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
from typing import Any

from PIL import Image, ImageDraw, ImageFont

from app.config import PUBLIC_DIR
from app.history.items import (
    _history_item_store,
    _locked_history_item,
    _validate_history_item_json,
    normalize_history_item,
    now_iso,
    public_image_url_for,
)
from app.public_save_finish import (
    apply_public_save_finish,
    public_save_finish_hash_part,
    public_save_finish_will_apply,
    sanitize_public_save_finish_settings,
)
from app.signature_store import get_signature, signature_image_path


def _public_save_watermark_payload(apply_watermark: bool, watermark: dict[str, Any] | None) -> dict[str, Any]:
    if not apply_watermark:
        return {}
    raw = watermark or {}
    mode = str(raw.get("mode") or "text").strip().lower()
    if mode not in {"text", "signature_image"}:
        mode = "text"
    payload = {
        "mode": mode,
        "position": str(raw.get("position", "bottom_right")),
        "opacity": float(raw.get("opacity", 0.72)),
        "margin": int(raw.get("margin", 28)),
    }
    if mode == "signature_image":
        payload.update(
            {
                "signature_image_id": str(raw.get("signature_image_id") or ""),
                "signature_scale": float(raw.get("signature_scale", 0.18)),
            }
        )
    else:
        payload.update(
            {
                "text": str(raw.get("text", "")),
                "size": int(raw.get("size", 36)),
            }
        )
    return payload


def public_save_settings_hash(
    source: Path,
    apply_watermark: bool,
    watermark: dict[str, Any] | None,
    finish: dict[str, Any] | None = None,
) -> str:
    source_stat = source.stat()
    payload = {
        "source_mtime_ns": source_stat.st_mtime_ns,
        "source_size_bytes": source_stat.st_size,
        "apply_watermark": apply_watermark,
        "watermark": _public_save_watermark_payload(apply_watermark, watermark),
        "finish": public_save_finish_hash_part(finish),
    }
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def public_image_dimensions(path: Path) -> dict[str, int]:
    try:
        with Image.open(path) as image:
            width, height = image.size
    except Exception:
        return {}
    return {"width": int(width), "height": int(height)}


def _public_save_output_path(history_id: str, source: Path, apply_watermark: bool) -> Path:
    suffix = "_wm" if apply_watermark else "_public"
    output = (PUBLIC_DIR / f"{history_id}{suffix}{source.suffix or '.png'}").resolve()
    public_root = PUBLIC_DIR.resolve()
    if not output.is_relative_to(public_root):
        raise ValueError("public save output path must stay under PUBLIC_DIR")
    return output


def public_save_cached_info(
    item: dict[str, Any],
    watermark: dict[str, Any] | None = None,
    finish: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    current = normalize_history_item(dict(item))
    history_id = str(current.get("id") or "")
    if not history_id:
        return None
    source = Path(str(current.get("image_path") or ""))
    if not source.exists():
        return None
    apply_watermark = bool(watermark and watermark.get("enabled", False))
    finish_settings = sanitize_public_save_finish_settings(finish)
    processed = apply_watermark or public_save_finish_will_apply(finish_settings)
    output = _public_save_output_path(history_id, source, processed)
    existing = current.get("public_save") if isinstance(current.get("public_save"), dict) else {}
    if not (
        output.exists()
        and bool(existing.get("saved"))
        and existing.get("settings_hash") == public_save_settings_hash(source, apply_watermark, watermark, finish_settings)
        and existing.get("path") == str(output)
    ):
        return None
    cached = dict(existing)
    cached["cached"] = True
    cached.setdefault("url", public_image_url_for(history_id, cached))
    cached.setdefault("filename", output.name)
    return cached


def _public_path_candidate(value: Any) -> Path | None:
    raw = str(value or "").strip()
    if not raw:
        return None
    path = Path(raw)
    if path.is_absolute():
        return path
    candidate = (PUBLIC_DIR / path.name).resolve()
    public_root = PUBLIC_DIR.resolve()
    if not candidate.is_relative_to(public_root):
        return None
    return candidate


def resolve_public_image_path(item: dict[str, Any]) -> Path | None:
    current = normalize_history_item(dict(item))
    history_id = str(current.get("id") or "")
    if not history_id:
        return None
    public_save = current.get("public_save") if isinstance(current.get("public_save"), dict) else {}
    if not public_save.get("saved"):
        return None
    candidates: list[Path] = []
    for value in (public_save.get("path"), public_save.get("filename")):
        candidate = _public_path_candidate(value)
        if candidate:
            candidates.append(candidate)
    source = Path(str(current.get("image_path") or ""))
    suffix = source.suffix or ".png"
    watermark = current.get("watermark") if isinstance(current.get("watermark"), dict) else {}
    preferred_suffix = "_wm" if watermark.get("applied") else "_public"
    for marker in (preferred_suffix, "_wm", "_public"):
        candidates.append((PUBLIC_DIR / f"{history_id}{marker}{suffix}").resolve())
    public_root = PUBLIC_DIR.resolve()
    for candidate in candidates:
        try:
            resolved = candidate.resolve()
        except OSError:
            continue
        if not resolved.is_relative_to(public_root):
            continue
        if resolved.exists():
            return resolved
    return None


def copy_public_image(
    item: dict[str, Any],
    watermark: dict[str, Any] | None = None,
    finish: dict[str, Any] | None = None,
) -> dict[str, Any]:
    history_id = str(item.get("id") or "")
    store = _history_item_store(history_id)
    public_save: dict[str, Any] = {}

    def apply_public_save(current: dict[str, Any], *, normalize_current: bool = True) -> dict[str, Any]:
        nonlocal public_save
        if normalize_current:
            current = normalize_history_item(current)
        source = Path(current["image_path"])
        if not source.exists():
            raise FileNotFoundError("source image is missing")
        apply_watermark = bool(watermark and watermark.get("enabled", False))
        finish_settings = sanitize_public_save_finish_settings(finish)
        finish_enabled = bool(finish_settings.get("finish_enabled"))
        finish_will_apply = public_save_finish_will_apply(finish_settings)
        processed = apply_watermark or finish_will_apply
        output = _public_save_output_path(history_id, source, processed)
        source_stat = source.stat()
        settings_hash = public_save_settings_hash(source, apply_watermark, watermark, finish_settings)
        existing = current.get("public_save") if isinstance(current.get("public_save"), dict) else {}
        cached = (
            output.exists()
            and bool(existing.get("saved"))
            and existing.get("settings_hash") == settings_hash
            and existing.get("path") == str(output)
        )
        finish_metadata = {
            "applied": False,
            "preset": finish_settings.get("finish_preset"),
            "configured": False,
            "available": False,
            "content_hash": "",
            "warnings": [],
        }
        watermark_metadata: dict[str, Any] = {"applied": False}
        if not cached:
            if processed:
                with Image.open(source) as raw_image:
                    image = raw_image.convert("RGBA")
                    finished, finish_metadata = apply_public_save_finish(image, finish_settings)
                    if apply_watermark:
                        watermarked, watermark_metadata = apply_watermark_image(finished, watermark or {})
                        save_public_output(watermarked, output)
                    else:
                        save_public_output(finished, output)
            else:
                shutil.copy2(source, output)
        else:
            finish_metadata = current.get("public_save_finish") if isinstance(current.get("public_save_finish"), dict) else finish_metadata
            watermark_metadata = current.get("watermark") if isinstance(current.get("watermark"), dict) else watermark_metadata
        output_stat = output.stat()
        public_url = public_image_url_for(history_id, {"settings_hash": settings_hash})
        public_save = {
            "saved": True,
            "path": str(output),
            "url": public_url,
            "filename": output.name,
            "created_at": existing.get("created_at") if cached else now_iso(),
            "updated_at": now_iso(),
            "cached": cached,
            "settings_hash": settings_hash,
            "source_mtime_ns": source_stat.st_mtime_ns,
            "source_size_bytes": source_stat.st_size,
            "size_bytes": output_stat.st_size,
            "watermark_text": (watermark or {}).get("text", ""),
            "watermark_position": (watermark or {}).get("position", "bottom_right"),
            "watermark_mode": (watermark or {}).get("mode", "text"),
            "signature_image_id": (watermark or {}).get("signature_image_id", ""),
            "signature_scale": (watermark or {}).get("signature_scale", 0.18),
            "finish_enabled": finish_enabled,
            "finish_preset": finish_settings.get("finish_preset"),
            "finish_applied": bool(finish_metadata.get("applied")),
            "finish_configured": bool(finish_metadata.get("configured")),
            "finish_available": bool(finish_metadata.get("available")),
            "finish_content_hash": finish_metadata.get("content_hash", ""),
            "finish_operation_count": finish_metadata.get("operation_count", 0),
            "finish_effective_operation_count": finish_metadata.get("effective_operation_count", 0),
            "finish_warnings": finish_metadata.get("warnings", []),
        }
        public_save.update(public_image_dimensions(output))
        current["public_save"] = public_save
        current["watermark"] = watermark_metadata if apply_watermark else {"applied": False}
        current["public_save_finish"] = finish_metadata if finish_enabled else {"applied": False, "preset": finish_settings.get("finish_preset")}
        return current

    with _locked_history_item(history_id):
        if store.path.exists():
            current = store.update(apply_public_save, strict=True)
        else:
            current = apply_public_save(dict(item), normalize_current=False)
            store.write(_validate_history_item_json(current))
        item.update(current)
        return public_save


def apply_watermark_image(image: Image.Image, watermark: dict[str, Any]) -> tuple[Image.Image, dict[str, Any]]:
    mode = str(watermark.get("mode") or "text").strip().lower()
    if mode == "signature_image":
        return apply_signature_watermark(image, watermark)
    output = apply_text_watermark(image, watermark)
    return output, {
        "applied": True,
        "mode": "text",
        "text": watermark.get("text", ""),
        "position": watermark.get("position", "bottom_right"),
        "opacity": watermark.get("opacity", 0.72),
        "size": watermark.get("size", 36),
        "margin": watermark.get("margin", 28),
    }


def save_public_output(image: Image.Image, output: Path) -> None:
    suffix = output.suffix.lower()
    if suffix in {".jpg", ".jpeg"}:
        image.convert("RGB").save(output)
        return
    image.save(output)


def apply_text_watermark(image: Image.Image, watermark: dict[str, Any]) -> Image.Image:
    text = str(watermark.get("text") or "@Luna_AIart_")
    opacity = max(0.0, min(float(watermark.get("opacity", 0.72)), 1.0))
    size = max(10, int(watermark.get("size", 36)))
    margin = max(0, int(watermark.get("margin", 28)))
    position = str(watermark.get("position", "bottom_right"))
    overlay = Image.new("RGBA", image.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    try:
        font = ImageFont.truetype("C:/Windows/Fonts/seguisb.ttf", size)
    except Exception:
        font = ImageFont.load_default()
    bbox = draw.textbbox((0, 0), text, font=font, stroke_width=max(1, size // 18))
    text_w = bbox[2] - bbox[0]
    text_h = bbox[3] - bbox[1]
    positions = {
        "bottom_right": (image.width - text_w - margin, image.height - text_h - margin),
        "bottom_left": (margin, image.height - text_h - margin),
        "bottom_center": ((image.width - text_w) // 2, image.height - text_h - margin),
        "top_right": (image.width - text_w - margin, margin),
        "top_left": (margin, margin),
    }
    x, y = positions.get(position, positions["bottom_right"])
    alpha = int(255 * opacity)
    stroke = (0, 0, 0, min(220, alpha))
    fill = (255, 255, 255, alpha)
    draw.text((x, y), text, font=font, fill=fill, stroke_width=max(1, size // 18), stroke_fill=stroke)
    return Image.alpha_composite(image, overlay)


def apply_signature_watermark(image: Image.Image, watermark: dict[str, Any]) -> tuple[Image.Image, dict[str, Any]]:
    signature_id = str(watermark.get("signature_image_id") or "").strip()
    opacity = max(0.0, min(float(watermark.get("opacity", 0.72)), 1.0))
    margin = max(0, int(watermark.get("margin", 28)))
    scale = max(0.02, min(float(watermark.get("signature_scale", 0.18)), 0.6))
    position = str(watermark.get("position", "bottom_right"))
    metadata = {
        "applied": False,
        "mode": "signature_image",
        "signature_image_id": signature_id,
        "position": position,
        "opacity": opacity,
        "margin": margin,
        "signature_scale": scale,
        "warning": "",
    }
    path = signature_image_path(signature_id)
    item = get_signature(signature_id) if signature_id else None
    if not signature_id or not path or not path.exists() or not item:
        metadata["warning"] = "signature image missing"
        return image, metadata
    base = image.convert("RGBA")
    with Image.open(path) as raw_signature:
        signature = raw_signature.convert("RGBA")
    target_width = max(1, int(min(base.size) * scale))
    signature.thumbnail((target_width, target_width), Image.Resampling.LANCZOS)
    if opacity < 1.0:
        alpha = signature.getchannel("A").point(lambda value: int(value * opacity))
        signature.putalpha(alpha)
    positions = {
        "bottom_right": (base.width - signature.width - margin, base.height - signature.height - margin),
        "bottom_left": (margin, base.height - signature.height - margin),
        "bottom_center": ((base.width - signature.width) // 2, base.height - signature.height - margin),
        "top_right": (base.width - signature.width - margin, margin),
        "top_left": (margin, margin),
    }
    x, y = positions.get(position, positions["bottom_right"])
    overlay = Image.new("RGBA", base.size, (0, 0, 0, 0))
    overlay.alpha_composite(signature, (max(0, x), max(0, y)))
    metadata.update(
        {
            "applied": True,
            "filename": item.get("filename", ""),
            "width": signature.width,
            "height": signature.height,
        }
    )
    return Image.alpha_composite(base, overlay), metadata
