from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Cookie
from fastapi.responses import JSONResponse

from ..auth import require_auth
from ..prompt_converter import generate_situation_lines
from ..schemas.situations import SituationPromptRequest, SituationSetRequest
from ..settings_store import load_app_settings
from ..situation_sets_store import (
    add_situation_set,
    delete_situation_set,
    list_situation_sets,
    mark_situation_set_used,
    update_situation_set,
)


router = APIRouter()


@router.post("/api/prompts/situations")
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


@router.get("/api/situation-sets")
def situation_sets(anima_claude_session: str | None = Cookie(default=None)) -> dict[str, Any]:
    require_auth(anima_claude_session)
    payload = list_situation_sets()
    return {"ok": True, "count": len(payload["items"]), **payload}


@router.post("/api/situation-sets")
def post_situation_set(data: SituationSetRequest, anima_claude_session: str | None = Cookie(default=None)) -> JSONResponse:
    require_auth(anima_claude_session)
    try:
        item = add_situation_set(data.name or "", data.requested_lines() or [])
    except ValueError as exc:
        return JSONResponse(status_code=400, content={"ok": False, "status": 400, "stage": "situation_set_add", "message": str(exc)})
    payload = list_situation_sets()
    return JSONResponse(status_code=201, content={"ok": True, "item": item, "count": len(payload["items"]), **payload})


@router.put("/api/situation-sets/{situation_set_id}")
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


@router.delete("/api/situation-sets/{situation_set_id}")
def delete_situation_set_route(situation_set_id: str, anima_claude_session: str | None = Cookie(default=None)) -> dict[str, Any]:
    require_auth(anima_claude_session)
    return {"ok": True, "removed": delete_situation_set(situation_set_id)}


@router.post("/api/situation-sets/{situation_set_id}/used")
def use_situation_set(situation_set_id: str, anima_claude_session: str | None = Cookie(default=None)) -> JSONResponse:
    require_auth(anima_claude_session)
    try:
        item = mark_situation_set_used(situation_set_id)
    except KeyError:
        return JSONResponse(status_code=404, content={"ok": False, "status": 404, "stage": "situation_set_used", "message": "Situation set not found"})
    return JSONResponse(status_code=200, content={"ok": True, "item": item})
