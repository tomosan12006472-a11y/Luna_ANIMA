from __future__ import annotations

import sys
from types import ModuleType

from PIL import Image, ImageDraw, ImageFont

from app.history import items as _items
from app.history import listing as _listing
from app.history import public_save as _public_save
from app.history.items import (
    HISTORY_DIR,
    IMAGE_DIR,
    SMALL_THUMBNAIL_DIR,
    SMALL_THUMBNAIL_QUALITY,
    SMALL_THUMBNAIL_SIZE,
    THUMBNAIL_DIR,
    _extension_from_data_url,
    _history_character_catalog_entry,
    _history_item_lock,
    _history_item_store,
    _history_item_store_for_path,
    _locked_history_item,
    _validate_history_item_json,
    ensure_small_thumbnail,
    generation_metrics_from_result,
    history_path,
    image_bytes_from_data_url,
    load_history_item,
    normalize_history_characters,
    normalize_history_item,
    now_iso,
    public_image_url_for,
    sanitize_comfy_cache_reset,
    sanitize_generation_metrics,
    save_generated_image,
    save_history_item,
    small_thumbnail_path,
)
from app.history.lifecycle import (
    MISSING_AFTER,
    PENDING_STATUSES,
    STALE_AFTER,
    _hires_fix_summary,
    _prompt_random_collect_summary,
    complete_pending_history_item,
    create_history_item,
    create_pending_history_item,
    enrich_history_item_from_payload,
    is_pending_item,
    pending_age_exceeds,
    pending_age_is_missing,
    pending_age_is_stale,
    update_pending_history_status,
)
from app.history.listing import (
    ACTIVE_STATUSES,
    VISIBLE_WITHOUT_IMAGE_STATUSES,
    _all_visible_history_with_warnings,
    _cached_visible_history_with_warnings,
    _history_directory_signature,
    _load_visible_history_from_paths,
    _reset_history_cache_for_tests,
    history_collection_revision,
    list_all_history_with_warnings,
    list_history,
    list_history_page,
    list_history_with_warnings,
    summarize_history,
)
from app.history.lite import (
    _character_summary,
    _first_text,
    _model_short,
    _prompt_excerpt,
    lite_history_item,
)
from app.history.public_save import (
    PUBLIC_DIR,
    _public_path_candidate,
    _public_save_output_path,
    _public_save_watermark_payload,
    apply_signature_watermark,
    apply_text_watermark,
    apply_watermark_image,
    copy_public_image,
    public_image_dimensions,
    public_save_cached_info,
    public_save_settings_hash,
    resolve_public_image_path,
    save_public_output,
)
from app.storage.json_store import JsonStore, JsonStoreReadError

_PROPAGATED_GLOBALS = {
    "HISTORY_DIR": (_items, _listing),
    "IMAGE_DIR": (_items,),
    "THUMBNAIL_DIR": (_items,),
    "SMALL_THUMBNAIL_DIR": (_items,),
    "SMALL_THUMBNAIL_SIZE": (_items,),
    "SMALL_THUMBNAIL_QUALITY": (_items,),
    "PUBLIC_DIR": (_public_save,),
}


class _HistoryStoreModule(ModuleType):
    def __setattr__(self, name: str, value: object) -> None:
        super().__setattr__(name, value)
        for module in _PROPAGATED_GLOBALS.get(name, ()):
            setattr(module, name, value)


sys.modules[__name__].__class__ = _HistoryStoreModule
