"""Authenticated HR document API."""
import hashlib
from datetime import datetime, timedelta

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from starlette.concurrency import run_in_threadpool

from app.core.auth import authenticate
from app.db.session import get_db
from app.models.entities import Document, DocumentRequest, Employee
from app.services.audit import record
from app.services.document_storage import DocumentStorage
from app.services.documents import CATEGORIES, archive_previous_approved, list_documents, list_requests, manager_only, notify, now, register, serialize, visible

router = APIRouter(prefix="/documents", tags=["documents"])


def document_db(user=Depends(authenticate), db=Depends(get_db, scope="function")):
    db.info["actor"] = {"id": user.id, "username": user.username, "role": user.role, "source": "rest"}
    return db


class RequestBody(BaseModel):
    employee_id: int = Field(gt=0)
    category: str
    description: str = Field(min_length=1, max_length=2000)


class Decision(BaseModel):
    reason: str | None = None


@router.get("/folders")
def folders(user=Depends(authenticate), db=Depends(document_db)):
    query = select(Employee.id, Employee.nom).order_by(Employee.nom)
    if user.role != "manager":
        query = query.where(Employee.id == user.employee_id)
    return {"employees": [{"id": id_, "name": name} for id_, name in db.execute(query)],
            "categories": sorted(CATEGORIES - {"INTERNE"})}


@router.get("")
def search(search: str = Query("", max_length=200), employee_id: int | None = None,
           category: str | None = None, status: str | None = None,
           date_from: datetime | None = None, date_to: datetime | None = None,
           page: int = Query(1, ge=1), page_size: int = Query(30, ge=1, le=100),
           absence_id: int | None = None, attendance_correction_id: int | None = None,
           user=Depends(authenticate), db=Depends(document_db)):
    if category and category not in CATEGORIES:
        raise HTTPException(422, "Catégorie invalide.")
    if status and status not in {"PENDING_REVIEW", "APPROVED", "REJECTED", "ARCHIVED"}:
        raise HTTPException(422, "Statut invalide.")
    return list_documents(db, user, search, employee_id, category, status, date_from,
                          date_to + timedelta(days=1) if date_to else None, page, page_size,
                          absence_id, attendance_correction_id)


@router.get("/requests")
def requests(user=Depends(authenticate), db=Depends(document_db)):
    return {"requests": list_requests(db, user)}


@router.post("/requests")
def create_request(body: RequestBody, user=Depends(authenticate), db=Depends(document_db)):
    manager_only(user)
    if body.category not in CATEGORIES - {"INTERNE"} or not body.description.strip():
        raise HTTPException(422, "Demande documentaire invalide.")
    if db.get(Employee, body.employee_id) is None:
        raise HTTPException(404, "Employé introuvable.")
    row = DocumentRequest(employee_id=body.employee_id, category=body.category,
                          description=body.description.strip(), status="OPEN", requested_by=user.id,
                          requested_at=now())
    db.add(row)
    db.flush()
    notify(db, body.employee_id, "Nouveau document demandé : " + body.description.strip())
    record(db, "document_requested", {"request_id": row.id, "employee_id": body.employee_id})
    return {"id": row.id, "status": row.status}


@router.post("/requests/{request_id}/cancel")
def cancel_request(request_id: int, user=Depends(authenticate), db=Depends(document_db)):
    manager_only(user)
    row = db.get(DocumentRequest, request_id, with_for_update=True)
    if row is None:
        raise HTTPException(404, "Demande introuvable.")
    if row.status != "OPEN":
        raise HTTPException(409, "Demande déjà traitée.")
    row.status = "CANCELLED"
    db.flush()
    notify(db, row.employee_id, "Demande de document annulée.")
    record(db, "document_request_cancelled", {"request_id": row.id})
    return {"id": row.id, "status": row.status}


@router.post("")
async def upload(request: Request, title: str = Query(...), category: str = Query(...),
                 filename: str = Query(...), employee_id: int | None = None,
                 previous_id: int | None = None, request_id: int | None = None,
                 absence_id: int | None = None, attendance_correction_id: int | None = None,
                 employee_visible: bool = False, user=Depends(authenticate)):
    # Raw body avoids multipart parser dependency. Client sends one file per request.
    from app.core.config import settings
    length = request.headers.get("content-length")
    if length and int(length) > settings.document_max_bytes:
        raise HTTPException(413, "Fichier trop volumineux.")
    data = bytearray()
    async for chunk in request.stream():
        data.extend(chunk)
        if len(data) > settings.document_max_bytes:
            raise HTTPException(413, "Fichier trop volumineux.")
    return await run_in_threadpool(register, user, bytes(data), filename,
                                   request.headers.get("content-type", ""), title, category,
                                   employee_id, previous_id, request_id, absence_id,
                                   attendance_correction_id, employee_visible)


@router.get("/{document_id}")
def detail(document_id: int, user=Depends(authenticate), db=Depends(document_db)):
    row = visible(db, user, document_id)
    name = db.get(Employee, row.employee_id).nom if row.employee_id else None
    history = []
    current = row
    while current:
        history.append(serialize(current, name))
        current = db.get(Document, current.previous_document_id) if current.previous_document_id else None
        if current and user.role != "manager" and not current.employee_visible:
            break
    return {"document": serialize(row, name), "history": history}


@router.get("/{document_id}/file")
def file(document_id: int, download: bool = False, user=Depends(authenticate),
         db=Depends(document_db)):
    row = visible(db, user, document_id)
    content = DocumentStorage().retrieve(row.storage_key)
    if len(content) != row.file_size or hashlib.sha256(content).hexdigest() != row.checksum:
        raise HTTPException(502, "Intégrité du fichier invalide.")
    record(db, "document_accessed", {"document_id": row.id, "download": download})
    disposition = "attachment" if download else "inline"
    extension = row.storage_key.rsplit(".", 1)[-1]
    return Response(content, media_type=row.mime_type,
                    headers={"Content-Disposition": f'{disposition}; filename="document-{row.id}.{extension}"',
                             "Content-Security-Policy": "default-src 'none'; sandbox"})


@router.post("/{document_id}/review")
def review(document_id: int, approve: bool = Query(...), body: Decision = Body(...),
           user=Depends(authenticate), db=Depends(document_db)):
    manager_only(user)
    row = visible(db, user, document_id, lock=True)
    if row.status != "PENDING_REVIEW":
        raise HTTPException(409, "Document déjà examiné.")
    if not approve and not (body.reason or "").strip():
        raise HTTPException(422, "Motif de rejet obligatoire.")
    row.status = "APPROVED" if approve else "REJECTED"
    row.reviewed_by, row.reviewed_at = user.id, now()
    row.rejection_reason = None if approve else body.reason.strip()
    if approve:
        if row.previous_document_id:
            archive_previous_approved(db, db.get(Document, row.previous_document_id))
        if row.document_request_id:
            request = db.get(DocumentRequest, row.document_request_id, with_for_update=True)
            if request and request.status == "OPEN":
                request.status, request.completed_at = "COMPLETED", now()
    db.flush()
    notify(db, row.employee_id, "Votre document a été " + ("approuvé." if approve else "rejeté : " + row.rejection_reason))
    record(db, "document_reviewed", {"document_id": row.id, "approved": approve})
    return serialize(row, db.get(Employee, row.employee_id).nom)


@router.post("/{document_id}/archive")
def archive(document_id: int, user=Depends(authenticate), db=Depends(document_db)):
    manager_only(user)
    row = visible(db, user, document_id, lock=True)
    if row.status == "ARCHIVED":
        raise HTTPException(409, "Document déjà archivé.")
    row.status = "ARCHIVED"
    record(db, "document_archived", {"document_id": row.id})
    return {"id": row.id, "status": row.status}
