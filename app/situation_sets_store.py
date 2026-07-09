from __future__ import annotations

from datetime import datetime
import secrets
from threading import RLock
from typing import Any

from .config import ROOT_DIR
from .storage.json_store import JsonStore


APP_SCOPE = "anima"
SITUATION_SETS_PATH = ROOT_DIR / "user_data" / "situation_sets_anima.json"
_SITUATION_SETS_LOCK = RLock()
MAX_NAME_LENGTH = 60
MAX_LINES = 100
MAX_LINE_LENGTH = 400


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _empty_payload() -> dict[str, Any]:
    return {"version": 1, "app_scope": APP_SCOPE, "items": []}


def _make_id() -> str:
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return f"sitset_{stamp}_{secrets.token_hex(3)}"


def _sanitize_lines(lines: Any, *, reject_excess: bool = False) -> list[str]:
    if isinstance(lines, str):
        candidates = lines.splitlines()
    elif isinstance(lines, list):
        candidates = lines
    else:
        candidates = []
    cleaned: list[str] = []
    for line in candidates:
        text = str(line or "").strip()
        if not text or text.startswith("#"):
            continue
        cleaned.append(text[:MAX_LINE_LENGTH])
    if len(cleaned) > MAX_LINES:
        if reject_excess:
            raise ValueError(f"Situation set lines must not exceed {MAX_LINES}")
        return cleaned[:MAX_LINES]
    return cleaned


def _situation_set_name(name: Any, lines: Any = None) -> str:
    sanitized_lines = _sanitize_lines(lines)
    text = str(name or "").strip()
    if not text and sanitized_lines:
        text = sanitized_lines[0]
    return (text or "Untitled Situation Set")[:MAX_NAME_LENGTH]


def _normalize_item(item: dict[str, Any]) -> dict[str, Any]:
    created_at = str(item.get("created_at") or _now())
    updated_at = str(item.get("updated_at") or created_at)
    lines = _sanitize_lines(item.get("lines") if "lines" in item else item.get("text"))
    return {
        "id": str(item.get("id") or _make_id()),
        "name": _situation_set_name(item.get("name"), lines),
        "lines": lines,
        "line_count": len(lines),
        "created_at": created_at,
        "updated_at": updated_at,
        "used_count": max(0, int(item.get("used_count") or 0)),
        "last_used_at": item.get("last_used_at") or None,
    }


def _load_payload() -> dict[str, Any]:
    with _SITUATION_SETS_LOCK:
        return _load_payload_unlocked()


def _normalize_payload(data: Any) -> dict[str, Any]:
    if not isinstance(data, dict):
        return _empty_payload()
    items = data.get("items")
    if not isinstance(items, list):
        items = []
    normalized = [_normalize_item(item) for item in items if isinstance(item, dict)]
    return {"version": 1, "app_scope": APP_SCOPE, "items": normalized}


def _situation_sets_store() -> JsonStore:
    return JsonStore(
        SITUATION_SETS_PATH,
        default_factory=_empty_payload,
        label="situation_sets",
        lock=_SITUATION_SETS_LOCK,
        validator=_normalize_payload,
    )


def _load_payload_unlocked() -> dict[str, Any]:
    return _situation_sets_store().read(strict=True)


def _save_payload(payload: dict[str, Any]) -> dict[str, Any]:
    with _SITUATION_SETS_LOCK:
        return _save_payload_unlocked(payload)


def _save_payload_unlocked(payload: dict[str, Any]) -> dict[str, Any]:
    normalized = _normalize_payload(payload)
    _situation_sets_store().write(normalized)
    return normalized


def list_situation_sets() -> dict[str, Any]:
    payload = _load_payload()
    payload["items"].sort(key=lambda item: (item.get("updated_at") or item.get("created_at") or ""), reverse=True)
    return payload


def add_situation_set(name: str, lines: list[str]) -> dict[str, Any]:
    cleaned_lines = _sanitize_lines(lines, reject_excess=True)
    if not cleaned_lines:
        raise ValueError("Situation set lines must not be empty")
    now = _now()
    item = _normalize_item({
        "id": _make_id(),
        "name": _situation_set_name(name, cleaned_lines),
        "lines": cleaned_lines,
        "created_at": now,
        "updated_at": now,
        "used_count": 0,
        "last_used_at": None,
    })
    with _SITUATION_SETS_LOCK:
        payload = _load_payload_unlocked()
        payload["items"].insert(0, item)
        _save_payload_unlocked(payload)
        return item


def update_situation_set(situation_set_id: str, *, name: str | None = None, lines: list[str] | None = None) -> dict[str, Any]:
    with _SITUATION_SETS_LOCK:
        payload = _load_payload_unlocked()
        for index, item in enumerate(payload["items"]):
            if item.get("id") != situation_set_id:
                continue
            next_lines = item.get("lines") if lines is None else _sanitize_lines(lines, reject_excess=True)
            if not next_lines:
                raise ValueError("Situation set lines must not be empty")
            next_item = {
                **item,
                "name": item.get("name") if name is None else _situation_set_name(name, next_lines),
                "lines": next_lines,
                "line_count": len(next_lines),
                "updated_at": _now(),
            }
            payload["items"][index] = _normalize_item(next_item)
            _save_payload_unlocked(payload)
            return payload["items"][index]
    raise KeyError(situation_set_id)


def delete_situation_set(situation_set_id: str) -> bool:
    with _SITUATION_SETS_LOCK:
        payload = _load_payload_unlocked()
        before = len(payload["items"])
        payload["items"] = [item for item in payload["items"] if item.get("id") != situation_set_id]
        removed = len(payload["items"]) != before
        if removed:
            _save_payload_unlocked(payload)
        return removed


def mark_situation_set_used(situation_set_id: str) -> dict[str, Any]:
    with _SITUATION_SETS_LOCK:
        payload = _load_payload_unlocked()
        for index, item in enumerate(payload["items"]):
            if item.get("id") != situation_set_id:
                continue
            next_item = {
                **item,
                "used_count": int(item.get("used_count") or 0) + 1,
                "last_used_at": _now(),
                "updated_at": _now(),
            }
            payload["items"][index] = _normalize_item(next_item)
            _save_payload_unlocked(payload)
            return payload["items"][index]
    raise KeyError(situation_set_id)
