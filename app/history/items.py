from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime
import base64
import math
from pathlib import Path
from threading import Lock, RLock
from typing import Any
from urllib.parse import quote

from PIL import Image

from app.anima_adapter import catalog
from app.config import HISTORY_DIR, IMAGE_DIR, THUMBNAIL_DIR
from app.storage.json_store import JsonStore

SMALL_THUMBNAIL_DIR = THUMBNAIL_DIR.parent / "thumbnails_small"
SMALL_THUMBNAIL_SIZE = (320, 320)
SMALL_THUMBNAIL_QUALITY = 76
_HISTORY_ITEM_LOCKS_LOCK = Lock()
_HISTORY_ITEM_LOCKS: dict[str, RLock] = {}

SMALL_THUMBNAIL_DIR.mkdir(parents=True, exist_ok=True)


def now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def sanitize_generation_metrics(raw: Any) -> dict[str, float]:
    if not isinstance(raw, dict):
        return {}
    metrics: dict[str, float] = {}
    for key, value in raw.items():
        try:
            number = float(value)
        except (TypeError, ValueError):
            continue
        if math.isfinite(number) and number >= 0:
            metrics[str(key)] = number
    return metrics


def generation_metrics_from_result(result: Any) -> dict[str, float]:
    return sanitize_generation_metrics(getattr(result, "metrics", None))


def sanitize_comfy_cache_reset(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict):
        return {}
    payload = {
        "requested": bool(raw.get("requested")),
        "eligible": bool(raw.get("eligible")),
        "applied": bool(raw.get("applied")),
        "skipped": bool(raw.get("skipped")),
        "reason": str(raw.get("reason") or "").strip(),
        "status": None,
        "error": str(raw.get("error") or "").strip(),
    }
    try:
        status = int(raw.get("status"))
    except (TypeError, ValueError):
        status = None
    if status is not None and status >= 0:
        payload["status"] = status
    if not (
        payload["requested"]
        or payload["eligible"]
        or payload["applied"]
        or payload["skipped"]
        or payload["reason"]
        or payload["error"]
    ):
        return {}
    return payload


def history_path(history_id: str) -> Path:
    return HISTORY_DIR / f"{history_id}.json"


def small_thumbnail_path(history_id: str) -> Path:
    return SMALL_THUMBNAIL_DIR / f"{history_id}.jpg"


def _history_item_lock(history_id: Any) -> RLock:
    key = str(history_id or "")
    with _HISTORY_ITEM_LOCKS_LOCK:
        lock = _HISTORY_ITEM_LOCKS.get(key)
        if lock is None:
            lock = RLock()
            _HISTORY_ITEM_LOCKS[key] = lock
        return lock


@contextmanager
def _locked_history_item(history_id: Any):
    lock = _history_item_lock(history_id)
    with lock:
        yield


def _validate_history_item_json(data: Any) -> dict[str, Any]:
    if not isinstance(data, dict):
        raise ValueError("history item must be a JSON object")
    return data


def _history_item_store_for_path(path: Path) -> JsonStore:
    return JsonStore(
        path,
        default_factory=lambda: None,
        label=f"history item {path.stem}",
        lock=_history_item_lock(path.stem),
        validator=_validate_history_item_json,
    )


def _history_item_store(history_id: str) -> JsonStore:
    return _history_item_store_for_path(history_path(history_id))


def load_history_item(history_id: str, *, strict: bool = False) -> dict[str, Any] | None:
    store = _history_item_store(history_id)
    if not store.path.exists():
        return None
    item = store.read(strict=strict)
    if item is None:
        return None
    return normalize_history_item(item)


def _history_character_catalog_entry(char: dict[str, Any]) -> Any:
    prompt_tag = str(char.get("prompt_tag") or "").strip()
    source = str(char.get("source") or "")
    role = str(char.get("role") or "")
    kind = str(char.get("kind") or "")
    value = str(char.get("id") or char.get("display_name") or char.get("name") or "").strip()
    is_original = source == "original_character" or role == "original" or kind == "original"
    if is_original:
        entry = catalog.original_by_id.get(value) or catalog.original_by_display.get(value)
        if not entry and prompt_tag:
            entry = next((candidate for candidate in catalog.original if candidate.prompt_tag == prompt_tag), None)
        return entry
    if prompt_tag:
        entry = catalog.by_prompt.get(prompt_tag)
        if entry:
            return entry
    return catalog.by_display.get(value) or catalog.by_prompt.get(value)


def normalize_history_characters(item: dict[str, Any]) -> None:
    characters = item.get("characters")
    if not isinstance(characters, list):
        return
    normalized: list[Any] = []
    names: list[str] = []
    for char in characters:
        if not isinstance(char, dict):
            normalized.append(char)
            text = str(char or "").strip()
            if text:
                names.append(text)
            continue
        data = dict(char)
        original_display = str(data.get("display_name_original") or data.get("display_name") or data.get("name") or data.get("id") or "").strip()
        entry = _history_character_catalog_entry(data)
        if entry:
            data.setdefault("display_name_original", original_display)
            data["display_name"] = entry.display_name
            data["name"] = entry.display_name
            data["display_name_ja"] = entry.display_name
            data["prompt_tag"] = data.get("prompt_tag") or entry.prompt_tag
            data.setdefault("prompt_safe_name", "")
        normalized.append(data)
        display = str(data.get("display_name_ja") or data.get("display_name") or data.get("name") or "").strip()
        if display:
            names.append(display)
    item["characters"] = normalized
    if names:
        item["character_names"] = names


def normalize_history_item(item: dict[str, Any]) -> dict[str, Any]:
    history_id = str(item.get("id") or "")
    image_path = Path(str(item.get("image_path") or ""))
    thumb_path = Path(str(item.get("thumbnail_path") or ""))
    has_images = bool(item.get("image_path") and item.get("thumbnail_path") and image_path.exists() and thumb_path.exists())
    item["status"] = str(item.get("status") or ("completed" if has_images else "queued"))
    normalize_history_characters(item)
    if history_id:
        item["image_url"] = f"/api/history/{history_id}/image" if has_images else None
        item["thumbnail_url"] = f"/api/history/{history_id}/thumbnail" if has_images else None
        item["thumbnail_small_url"] = f"/api/history/{history_id}/thumbnail-small" if has_images else None
        public_save = item.get("public_save") if isinstance(item.get("public_save"), dict) else {}
        if public_save.get("saved"):
            public_url = public_image_url_for(history_id, public_save)
            public_save["url"] = public_url
            item["public_save"] = public_save
            item["public_image_url"] = public_url
    return item


def public_image_url_for(history_id: str, public_save: dict[str, Any] | None = None) -> str:
    base = f"/api/history/{history_id}/public-image"
    payload = public_save if isinstance(public_save, dict) else {}
    version = str(payload.get("settings_hash") or payload.get("updated_at") or "").strip()
    if not version:
        return base
    return f"{base}?v={quote(version, safe='')}"


def save_history_item(item: dict[str, Any]) -> None:
    history_id = str(item["id"])
    _history_item_store(history_id).write(_validate_history_item_json(item))


def _extension_from_data_url(data_url: str) -> str:
    header = data_url.split(",", 1)[0].lower()
    if "jpeg" in header or "jpg" in header:
        return ".jpg"
    if "webp" in header:
        return ".webp"
    return ".png"


def image_bytes_from_data_url(data_url: str) -> bytes:
    if "," not in data_url:
        raise ValueError("invalid data URL")
    return base64.b64decode(data_url.split(",", 1)[1])


def save_generated_image(data_url: str, history_id: str) -> tuple[Path, Path]:
    ext = _extension_from_data_url(data_url)
    image_path = IMAGE_DIR / f"{history_id}{ext}"
    image_path.write_bytes(image_bytes_from_data_url(data_url))
    thumb_path = THUMBNAIL_DIR / f"{history_id}.jpg"
    small_path = small_thumbnail_path(history_id)
    with Image.open(image_path) as image:
        thumbnail = image.copy()
        thumbnail.thumbnail((512, 512))
        thumbnail.convert("RGB").save(thumb_path, "JPEG", quality=86)
        small = image.copy()
        small.thumbnail(SMALL_THUMBNAIL_SIZE)
        small.convert("RGB").save(small_path, "JPEG", quality=SMALL_THUMBNAIL_QUALITY, optimize=True)
    return image_path, thumb_path


def ensure_small_thumbnail(item: dict[str, Any]) -> Path | None:
    history_id = str(item.get("id") or "")
    image_path = Path(str(item.get("image_path") or ""))
    if not history_id or not image_path.exists():
        return None
    path = small_thumbnail_path(history_id)
    if path.exists():
        return path
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    try:
        with Image.open(image_path) as image:
            image.thumbnail(SMALL_THUMBNAIL_SIZE)
            image.convert("RGB").save(tmp_path, "JPEG", quality=SMALL_THUMBNAIL_QUALITY, optimize=True)
        tmp_path.replace(path)
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        return None
    return path if path.exists() else None
