from __future__ import annotations

from typing import Any

from fastapi import Cookie, FastAPI
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from . import comfy_client
from .anima_adapter import load_settings
from .api import auth as auth_api
from .api import diagnostics as diagnostics_api
from .api import generation as generation_api
from .api import history as history_api
from .api import i2i as i2i_api
from .api import loras as loras_api
from .api import reference as reference_api
from .api import signatures as signatures_api
from .api import settings as settings_api
from .api import system as system_api
from .auth import SESSIONS, require_auth
from .config import ROOT_DIR, validate_startup_security
from .generation_helpers import reset_comfy_cache_for_character_prompt
from .generation_prepare import history_page_with_flags, refresh_pending_history_items
from .history_flags_store import history_flags_revision
from .history_store import history_collection_revision, lite_history_item
from .prompt_converter import generate_situation_lines
from .responses import CachedStaticFiles, cached_file_response, resolve_public_save_finish, resolve_public_save_watermark
from .schemas import (
    DynamicPromptPreviewRequest,
    FaceDetailerPostprocessRequest,
    FavoriteRequest,
    GenerateRequest,
    HandDetailerPostprocessRequest,
    HistoryFlagsRequest,
    I2IFromHistoryRequest,
    LoginRequest,
    LoraFavoriteRequest,
    LoraReviewRequest,
    OriginalCharacterRequest,
    PositivePromptFavoritePatch,
    PositivePromptFavoriteRequest,
    PromptConverterRequest,
    PublicSaveRequest,
    QueueCancelRequest,
    RecipeRequest,
    SettingsRequest,
)
from .settings_store import load_app_settings
from .situation_sets_store import (
    add_situation_set,
    delete_situation_set,
    list_situation_sets,
    mark_situation_set_used,
    update_situation_set,
)


class SituationPromptRequest(BaseModel):
    theme: str = Field("", max_length=200)
    count: int = Field(8, ge=1, le=100)
    rating: str = "safe"
    notes: str = Field("", max_length=1000)


class SituationSetRequest(BaseModel):
    name: str | None = Field(default=None, max_length=120)
    lines: list[str] | None = None
    text: str | None = Field(default=None, max_length=30000)

    def requested_lines(self) -> list[str] | None:
        if self.lines is not None:
            return self.lines
        if self.text is not None:
            return self.text.splitlines()
        return None


def prompt_situations(data: SituationPromptRequest, anima_claude_session: str | None = Cookie(default=None)) -> JSONResponse:
    require_auth(anima_claude_session)
    result = generate_situation_lines(
        load_app_settings().get("prompt_converter"),
        theme=data.theme,
        count=data.count,
        rating=data.rating or "safe",
        notes=data.notes,
    )
    return JSONResponse(status_code=200 if result.get("ok") else int(result.get("status") or 502), content=result)


def situation_sets(anima_claude_session: str | None = Cookie(default=None)) -> dict[str, Any]:
    require_auth(anima_claude_session)
    payload = list_situation_sets()
    return {"ok": True, "count": len(payload["items"]), **payload}


def post_situation_set(data: SituationSetRequest, anima_claude_session: str | None = Cookie(default=None)) -> JSONResponse:
    require_auth(anima_claude_session)
    try:
        item = add_situation_set(data.name or "", data.requested_lines() or [])
    except ValueError as exc:
        return JSONResponse(status_code=400, content={"ok": False, "status": 400, "stage": "situation_set_add", "message": str(exc)})
    payload = list_situation_sets()
    return JSONResponse(status_code=201, content={"ok": True, "item": item, "count": len(payload["items"]), **payload})


def put_situation_set(situation_set_id: str, data: SituationSetRequest, anima_claude_session: str | None = Cookie(default=None)) -> JSONResponse:
    require_auth(anima_claude_session)
    try:
        item = update_situation_set(
            situation_set_id,
            name=data.name,
            lines=data.requested_lines(),
        )
    except KeyError:
        return JSONResponse(status_code=404, content={"ok": False, "status": 404, "stage": "situation_set_update", "message": "Situation set not found"})
    except ValueError as exc:
        return JSONResponse(status_code=400, content={"ok": False, "status": 400, "stage": "situation_set_update", "message": str(exc)})
    payload = list_situation_sets()
    return JSONResponse(status_code=200, content={"ok": True, "item": item, "count": len(payload["items"]), **payload})


def delete_situation_set_route(situation_set_id: str, anima_claude_session: str | None = Cookie(default=None)) -> dict[str, Any]:
    require_auth(anima_claude_session)
    return {"ok": True, "removed": delete_situation_set(situation_set_id)}


def use_situation_set(situation_set_id: str, anima_claude_session: str | None = Cookie(default=None)) -> JSONResponse:
    require_auth(anima_claude_session)
    try:
        item = mark_situation_set_used(situation_set_id)
    except KeyError:
        return JSONResponse(status_code=404, content={"ok": False, "status": 404, "stage": "situation_set_used", "message": "Situation set not found"})
    return JSONResponse(status_code=200, content={"ok": True, "item": item})


def include_routers(app: FastAPI) -> None:
    for router in (
        auth_api.router,
        settings_api.router,
        generation_api.router,
        history_api.router,
        reference_api.router,
        i2i_api.router,
        loras_api.router,
        signatures_api.router,
        diagnostics_api.router,
        system_api.router,
    ):
        app.include_router(router)


def create_app() -> FastAPI:
    app = FastAPI(title="Luna ANIMA")
    app.add_middleware(GZipMiddleware, minimum_size=1024)
    app.mount("/static", CachedStaticFiles(directory=ROOT_DIR / "app" / "static"), name="static")
    if hasattr(app, "add_event_handler"):
        app.add_event_handler("startup", validate_startup_security)
    else:
        app.on_event("startup")(validate_startup_security)
    include_routers(app)
    app.add_api_route("/api/prompts/situations", prompt_situations, methods=["POST"])
    app.add_api_route("/api/situation-sets", situation_sets, methods=["GET"])
    app.add_api_route("/api/situation-sets", post_situation_set, methods=["POST"])
    app.add_api_route("/api/situation-sets/{situation_set_id}", put_situation_set, methods=["PUT"])
    app.add_api_route("/api/situation-sets/{situation_set_id}", delete_situation_set_route, methods=["DELETE"])
    app.add_api_route("/api/situation-sets/{situation_set_id}/used", use_situation_set, methods=["POST"])
    return app


app = create_app()

# Compatibility aliases for tests and scripts that imported endpoint helpers from app.main
# before the router split. New router code imports the concrete modules directly.
diagnostics = diagnostics_api.diagnostics
diagnostics_full = diagnostics_api.diagnostics_full


def history(*args: Any, **kwargs: Any) -> dict[str, Any]:
    history_api.load_settings = load_settings
    history_api.refresh_pending_history_items = refresh_pending_history_items
    history_api.history_page_with_flags = history_page_with_flags
    history_api.history_collection_revision = history_collection_revision
    history_api.history_flags_revision = history_flags_revision
    history_api.lite_history_item = lite_history_item
    return history_api.history(*args, **kwargs)


__all__ = [
    "DynamicPromptPreviewRequest",
    "FaceDetailerPostprocessRequest",
    "FavoriteRequest",
    "GenerateRequest",
    "HandDetailerPostprocessRequest",
    "HistoryFlagsRequest",
    "I2IFromHistoryRequest",
    "LoginRequest",
    "LoraFavoriteRequest",
    "LoraReviewRequest",
    "OriginalCharacterRequest",
    "PositivePromptFavoritePatch",
    "PositivePromptFavoriteRequest",
    "PromptConverterRequest",
    "PublicSaveRequest",
    "QueueCancelRequest",
    "RecipeRequest",
    "SESSIONS",
    "SettingsRequest",
    "SituationSetRequest",
    "app",
    "cached_file_response",
    "create_app",
    "diagnostics",
    "diagnostics_full",
    "history",
    "include_routers",
    "require_auth",
    "reset_comfy_cache_for_character_prompt",
    "resolve_public_save_finish",
    "resolve_public_save_watermark",
]
