from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable
import uuid


@dataclass
class GenerationItem:
    index: int
    request: Any
    request_data: dict[str, Any]
    client_id: str = ""
    payload: dict[str, Any] | None = None
    prompts: dict[str, Any] | None = None
    payload_path: Path | None = None


def create_generation_items(
    data: Any,
    *,
    wait: bool,
    comfy_cache_reset: dict[str, Any],
    request_factory: Callable[[Any, int, bool], Any],
    request_serializer: Callable[[Any], dict[str, Any]],
    cache_reset_attacher: Callable[[dict[str, Any], dict[str, Any]], dict[str, Any]],
    random_applier: Callable[[list[dict[str, Any]]], Any],
) -> tuple[list[GenerationItem], Any | None]:
    item_count = 1 if wait else int(data.count)
    items: list[GenerationItem] = []
    for index in range(item_count):
        item_request = data if wait else request_factory(data, index, False)
        request_data = request_serializer(item_request)
        request_data = cache_reset_attacher(request_data, comfy_cache_reset)
        request_data["queue_index"] = index
        items.append(GenerationItem(index=index, request=item_request, request_data=request_data))
    random_error = random_applier([item.request_data for item in items])
    return items, random_error


def prepare_generation_item(
    item: GenerationItem,
    addr: str,
    *,
    prepare_reference: Callable[..., dict[str, Any]],
    prepare_reference_modules: Callable[..., dict[str, Any]],
    prepare_i2i: Callable[..., dict[str, Any]],
) -> GenerationItem:
    request_data = prepare_reference(item.request_data, addr, upload=True)
    request_data = prepare_reference_modules(request_data, addr, upload=True)
    request_data = prepare_i2i(request_data, addr, upload=True)
    item.request_data = request_data
    return item


def build_generation_item(
    item: GenerationItem,
    *,
    payload_builder: Callable[[dict[str, Any], str], tuple[dict[str, Any], dict[str, Any]]],
    payload_saver: Callable[[dict[str, Any], dict[str, Any], str], Path],
    client_id_factory: Callable[[], str] | None = None,
) -> GenerationItem:
    item.client_id = client_id_factory() if client_id_factory else f"anima-claude-{uuid.uuid4()}"
    item.payload, item.prompts = payload_builder(item.request_data, item.client_id)
    item.payload_path = payload_saver(item.payload, item.request_data, item.request.workflow_mode)
    return item
