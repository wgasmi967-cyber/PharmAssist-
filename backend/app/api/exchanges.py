from typing import Literal

from fastapi import APIRouter, Depends, HTTPException

from app.api.dependencies import dispatcher
from app.schemas.requests import CreateExchange, ExchangeDecision
from app.services.exchange import ExchangeError, ExchangeService

router = APIRouter(prefix="/exchanges", tags=["shift exchanges"])


def service(d=Depends(dispatcher)):
    return ExchangeService(d.repository, d.role, d.employee_id)


def execute(command, *args, **kwargs):
    try:
        return command(*args, **kwargs)
    except ExchangeError as exc:
        raise HTTPException(exc.status, str(exc)) from exc


@router.get("")
def list_exchanges(s=Depends(service)):
    return execute(s.list)


@router.get("/options")
def options(s=Depends(service)):
    return execute(s.options)


@router.post("")
def create(body: CreateExchange, s=Depends(service)):
    return execute(s.create, **body.model_dump())


@router.post("/{exchange_id}/{action}")
def decide(exchange_id: int, action: Literal["accept", "decline", "cancel", "approve", "reject"],
           body: ExchangeDecision | None = None, s=Depends(service)):
    return execute(s.decide, exchange_id, action, body.reason if body else "")
