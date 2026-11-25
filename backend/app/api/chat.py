from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from app.core.auth import authenticate
from app.core.config import settings
from app.db.session import get_db
from app.models.entities import LoginSession
from app.api.dependencies import dispatcher
from app.schemas.requests import ChatRequest, ChatResponse
from app.agent.provider import HuggingFaceProvider
from app.agent.agent import chat

router = APIRouter(prefix="/chat", tags=["agent"])


@router.get("/status", dependencies=[Depends(authenticate)])
def chat_status() -> dict:
    return {"configured": bool(settings.hf_token), "model": settings.hf_model}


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
    session = d.repository.db.scalar(select(LoginSession).where(
        LoginSession.token_hash == request.state.login_session.token_hash).with_for_update().execution_options(populate_existing=True))
    if not settings.hf_token:
        raise HTTPException(503, "Agent inactif : HF_TOKEN non configuré")
    try:
        answer, actions, conversation = chat(HuggingFaceProvider(), d, session.conversation, body.message)
    except Exception as exc:
        raise HTTPException(502, "Fournisseur IA indisponible. Aucune action enregistrée.") from exc
    session.conversation = conversation
    return {"response": answer, "actions": actions}
