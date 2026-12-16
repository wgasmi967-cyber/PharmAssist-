import logging
import traceback

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from app.core.auth import authenticate
from app.core.config import settings
from app.db.session import get_db
from app.models.entities import LoginSession
from app.api.dependencies import dispatcher
from app.schemas.requests import ChatRequest, ChatResponse
from app.agent.provider import (
    HuggingFaceProvider,
    OpenRouterProvider,
    configured_model,
    provider_configuration_error,
)
from app.agent.agent import chat
from app.services.chat_actions import confirm, list_pending

router = APIRouter(prefix="/chat", tags=["agent"])
logger = logging.getLogger("uvicorn.error.pharmassist.chat")


@router.get("/actions")
def pending_chat_actions(d=Depends(dispatcher)):
    return list_pending(d)


@router.post("/actions/{action_id}/confirm")
def confirm_chat_action(action_id: str, d=Depends(dispatcher)):
    return confirm(d, action_id)


@router.get("/status", dependencies=[Depends(authenticate)])
def chat_status() -> dict:
    return {
        "configured": provider_configuration_error() is None,
        "model": configured_model(),
    }


@router.get("/history")
def chat_history(request: Request, user=Depends(authenticate)) -> list[dict]:
    return request.state.login_session.conversation


@router.delete("/history")
def clear_chat(request: Request, user=Depends(authenticate), db=Depends(get_db, scope="function")) -> dict:
    session = db.scalar(select(LoginSession).where(LoginSession.token_hash == request.state.login_session.token_hash).with_for_update())
    session.conversation = []
    return {"succes": True}


@router.post("", response_model=ChatResponse)
def send_chat(body: ChatRequest, request: Request, d=Depends(dispatcher)):
    d.repository.db.info["actor"]["source"] = "agent"
    session = d.repository.db.scalar(select(LoginSession).where(
        LoginSession.token_hash == request.state.login_session.token_hash).with_for_update().execution_options(populate_existing=True))
    configuration_error = provider_configuration_error()
    if configuration_error:
        raise HTTPException(503, f"Agent inactif : {configuration_error}")
    try:
        provider = OpenRouterProvider() if settings.llm_provider.strip().lower() == "openrouter" else HuggingFaceProvider()
        answer, actions, conversation = chat(provider, d, session.conversation, body.message)
    except Exception as exc:
        response = getattr(exc, "response", None)
        upstream_status = getattr(exc, "status_code", None)
        if not isinstance(upstream_status, int):
            upstream_status = getattr(response, "status_code", None)
        if not isinstance(upstream_status, int):
            upstream_status = None
        frames = "".join(traceback.format_tb(exc.__traceback__)).rstrip()
        logger.error(
            "Chat request failed (provider=%s, model=%s, exception_type=%s, upstream_status=%s, request_id=%s)\n%s",
            settings.llm_provider,
            configured_model(),
            type(exc).__name__,
            upstream_status,
            getattr(exc, "request_id", None),
            frames,
        )
        if upstream_status == 429:
            raise HTTPException(503, "Fournisseur IA temporairement limité. Réessayez plus tard.") from exc
        if upstream_status in {400, 402, 404, 422}:
            raise HTTPException(502, "Modèle indisponible ou requête non prise en charge par le fournisseur IA.") from exc
        raise HTTPException(502, "Fournisseur IA indisponible. Aucune action enregistrée.") from exc
    session.conversation = conversation
    return {"response": answer, "actions": actions}
