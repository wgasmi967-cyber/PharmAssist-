"""User-bound, expiring proposals for consequential agent actions."""
import hashlib
import json
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import select

from app.models.entities import ChatActionProposal
from app.services.audit import record
from app.services.dispatch import needs_chat_confirmation


def fingerprint(repository):
    store = repository.load_store()
    relevant = {key: store[key] for key in ("planning", "planning_reference", "absences", "employes_soldes")}
    return hashlib.sha256(json.dumps(relevant, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def view(row):
    return {"id": row.id, "operation": row.operation, "arguments": row.arguments,
            "created_at": row.created_at, "expires_at": row.expires_at,
            "executed_at": row.executed_at, "result": row.result}


def prepare(dispatcher, name, args):
    if not needs_chat_confirmation(name, args):
        raise ValueError("Action non confirmable")
    dispatcher.validate(name, args)
    db = dispatcher.repository.db
    instant = datetime.now(timezone.utc)
    row = ChatActionProposal(id=str(uuid4()), user_id=db.info["actor"]["id"], operation=name,
        arguments=args, source_hash=fingerprint(dispatcher.repository), created_at=instant,
        expires_at=instant + timedelta(minutes=10))
    db.add(row)
    db.flush()
    record(db, "chat_action_prepared", {"id": row.id, "operation": name})
    return {"succes": True, "confirmation_requise": True, "action": view(row)}


def list_pending(dispatcher):
    db = dispatcher.repository.db
    rows = db.scalars(select(ChatActionProposal).where(
        ChatActionProposal.user_id == db.info["actor"]["id"],
        ChatActionProposal.executed_at.is_(None),
        ChatActionProposal.expires_at > datetime.now(timezone.utc),
    ).order_by(ChatActionProposal.created_at.desc()).limit(50))
    return {"actions": [view(row) for row in rows]}


def confirm(dispatcher, action_id):
    repo = dispatcher.repository
    repo.lock()
    db = repo.db
    row = db.scalar(select(ChatActionProposal).where(ChatActionProposal.id == action_id).with_for_update())
    if row is None or row.user_id != db.info["actor"]["id"]:
        raise HTTPException(404, "Action préparée introuvable")
    if row.executed_at is not None or row.expires_at <= datetime.now(timezone.utc):
        raise HTTPException(409, "Action déjà exécutée ou expirée")
    if fingerprint(repo) != row.source_hash:
        raise HTTPException(409, "Les données ont changé. Préparez une nouvelle action")
    if not needs_chat_confirmation(row.operation, row.arguments):
        raise HTTPException(422, "Action préparée invalide")
    db.info["actor"]["source"] = "chat_confirmation"
    result = dispatcher.execute(row.operation, row.arguments)
    row.executed_at = datetime.now(timezone.utc)
    row.result = json.loads(json.dumps(result, default=str))
    record(db, "chat_action_confirmed", {"id": row.id, "operation": row.operation,
        "success": result.get("succes", False)})
    return {"succes": True, "action": view(row)}
