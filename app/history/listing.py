from __future__ import annotations

import hashlib
import json
from pathlib import Path
from threading import Lock
import time
from typing import Any

from app.config import HISTORY_DIR
from app.history.items import normalize_history_item

ACTIVE_STATUSES = {"queued", "running", "stale", "missing"}
VISIBLE_WITHOUT_IMAGE_STATUSES = ACTIVE_STATUSES | {"failed"}
_HISTORY_LIST_CACHE_LOCK = Lock()
_HISTORY_LIST_CACHE_SIGNATURE: str | None = None
_HISTORY_LIST_CACHE_ITEMS: list[dict[str, Any]] = []
_HISTORY_LIST_CACHE_WARNINGS: list[str] = []


def _history_directory_signature() -> tuple[str, list[Path]]:
    entries: list[tuple[str, int, int, Path]] = []
    for path in HISTORY_DIR.glob("*.json"):
        try:
            stat = path.stat()
        except OSError:
            continue
        entries.append((path.name, int(stat.st_mtime_ns), int(stat.st_size), path))
    entries.sort(key=lambda entry: entry[0])
    signature_payload = [(name, mtime_ns, size) for name, mtime_ns, size, _path in entries]
    signature = hashlib.sha256(json.dumps(signature_payload, separators=(",", ":")).encode("utf-8")).hexdigest()
    return signature, [path for _name, _mtime_ns, _size, path in entries]


def history_collection_revision() -> str:
    signature, _ = _history_directory_signature()
    return signature


def _load_visible_history_from_paths(paths: list[Path]) -> tuple[list[dict[str, Any]], list[str]]:
    items: list[dict[str, Any]] = []
    warnings: list[str] = []
    for path in paths:
        try:
            item = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            time.sleep(0.05)
            try:
                item = json.loads(path.read_text(encoding="utf-8"))
            except Exception:
                warnings.append(f"Skipped broken history entry: {path.name}")
                continue
        if not isinstance(item, dict):
            warnings.append(f"Skipped invalid history entry: {path.name}")
            continue
        status = str(item.get("status") or "").lower()
        image_path = Path(str(item.get("image_path") or ""))
        thumb_path = Path(str(item.get("thumbnail_path") or ""))
        has_images = bool(item.get("image_path") and item.get("thumbnail_path") and image_path.exists() and thumb_path.exists())
        if not has_images and status not in VISIBLE_WITHOUT_IMAGE_STATUSES:
            warnings.append(f"Skipped missing image history entry: {path.name}")
            continue
        items.append(normalize_history_item(item))
    items.sort(key=lambda item: item.get("created_at", ""), reverse=True)
    return items, warnings


def _cached_visible_history_with_warnings() -> tuple[list[dict[str, Any]], list[str]]:
    global _HISTORY_LIST_CACHE_ITEMS, _HISTORY_LIST_CACHE_SIGNATURE, _HISTORY_LIST_CACHE_WARNINGS
    signature, paths = _history_directory_signature()
    with _HISTORY_LIST_CACHE_LOCK:
        if _HISTORY_LIST_CACHE_SIGNATURE == signature:
            return [dict(item) for item in _HISTORY_LIST_CACHE_ITEMS], list(_HISTORY_LIST_CACHE_WARNINGS)
        items, warnings = _load_visible_history_from_paths(paths)
        _HISTORY_LIST_CACHE_SIGNATURE = signature
        _HISTORY_LIST_CACHE_ITEMS = [dict(item) for item in items]
        _HISTORY_LIST_CACHE_WARNINGS = list(warnings)
        return [dict(item) for item in _HISTORY_LIST_CACHE_ITEMS], list(_HISTORY_LIST_CACHE_WARNINGS)


def _reset_history_cache_for_tests() -> None:
    global _HISTORY_LIST_CACHE_ITEMS, _HISTORY_LIST_CACHE_SIGNATURE, _HISTORY_LIST_CACHE_WARNINGS
    with _HISTORY_LIST_CACHE_LOCK:
        _HISTORY_LIST_CACHE_SIGNATURE = None
        _HISTORY_LIST_CACHE_ITEMS = []
        _HISTORY_LIST_CACHE_WARNINGS = []


def list_history(limit: int = 100) -> list[dict[str, Any]]:
    return list_history_with_warnings(limit)[0]


def _all_visible_history_with_warnings() -> tuple[list[dict[str, Any]], list[str]]:
    items, warnings = _cached_visible_history_with_warnings()
    return items, warnings


def list_history_with_warnings(limit: int = 100) -> tuple[list[dict[str, Any]], list[str]]:
    items, warnings = _all_visible_history_with_warnings()
    return items[: max(1, min(limit, 500))], warnings


def list_all_history_with_warnings() -> tuple[list[dict[str, Any]], list[str]]:
    return _all_visible_history_with_warnings()


def list_history_page(limit: int = 20, offset: int = 0) -> tuple[list[dict[str, Any]], list[str], dict[str, int], int]:
    items, warnings = _all_visible_history_with_warnings()
    start = max(0, int(offset or 0))
    page_limit = max(1, min(int(limit or 20), 100))
    return items[start : start + page_limit], warnings, summarize_history(items), len(items)


def summarize_history(items: list[dict[str, Any]]) -> dict[str, int]:
    summary = {"queued": 0, "running": 0, "completed": 0, "failed": 0, "stale": 0, "missing": 0}
    for item in items:
        status = str(item.get("status") or "completed")
        if status in summary:
            summary[status] += 1
        else:
            summary["completed"] += 1
    summary["active"] = summary["queued"] + summary["running"]
    return summary
