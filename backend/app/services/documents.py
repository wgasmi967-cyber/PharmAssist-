"""Document workflow and authorization. No structured HR record is changed by review."""
import hashlib
import re
import uuid
from datetime import datetime, timezone
from io import BytesIO
from pathlib import PurePath

from fastapi import HTTPException
from PIL import Image, UnidentifiedImageError
from sqlalchemy import func, or_, select

from app.core.config import settings
from app.db.session import SessionLocal
from app.models.entities import Absence, AttendanceCorrectionProposal, Document, DocumentRequest, Employee
from app.repositories.store import StoreRepository
from app.services.audit import record
from app.services.document_storage import DocumentStorage

CATEGORIES = {"IDENTITE", "CONTRATS", "QUALIFICATIONS", "JUSTIFICATIFS", "ATTESTATIONS", "AUTRES", "INTERNE"}
MIMES = {"application/pdf": ".pdf", "image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}


def now():
    return datetime.now(timezone.utc)


def notify(db, employee_id, message):
    employee = db.get(Employee, employee_id)
    repo = StoreRepository(db).lock()
    store = repo.load_store()
    repo.add_notification(store, employee.nom, message)
    repo.save_store(store)


def serialize(row, employee_name=None):
    return {key: getattr(row, key) for key in (
        "id", "employee_id", "title", "original_filename", "category", "mime_type", "file_size",
        "checksum", "version", "previous_document_id", "document_request_id", "absence_id",
        "attendance_correction_id", "employee_visible", "status", "uploaded_by", "uploaded_at",
        "reviewed_by", "reviewed_at", "rejection_reason") } | {"employee_name": employee_name}


def visible(db, user, document_id, lock=False):
    query = select(Document).where(Document.id == document_id)
    row = db.scalar(query.with_for_update() if lock else query)
    if row is None or (user.role != "manager" and
                       (row.employee_id != user.employee_id or not row.employee_visible)):
        raise HTTPException(404, "Document introuvable.")
    return row


def manager_only(user):
    if user.role != "manager":
        raise HTTPException(403, "Accès réservé au manager.")


def validate_file(data: bytes, filename: str, declared: str):
    if not data or len(data) > settings.document_max_bytes:
        raise HTTPException(413, "Fichier vide ou trop volumineux.")
    if data.startswith(b"%PDF-"):
        mime = "application/pdf"
    elif data.startswith(b"\xff\xd8\xff"):
        mime = "image/jpeg"
    elif data.startswith(b"\x89PNG\r\n\x1a\n"):
        mime = "image/png"
    elif data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        mime = "image/webp"
    else:
        raise HTTPException(422, "Format non pris en charge.")
    if declared.split(";")[0].strip().lower() != mime:
        raise HTTPException(422, "Type de fichier incohérent.")
    safe = re.sub(r"[^\w. -]", "_", PurePath(filename.replace("\\", "/")).name, flags=re.UNICODE)[:200].strip(" .")
    if not safe or not safe.lower().endswith(MIMES[mime]):
        raise HTTPException(422, "Nom ou extension de fichier invalide.")
    if mime == "application/pdf" and b"%%EOF" not in data[-1024:]:
        raise HTTPException(422, "PDF incomplet.")
    if mime.startswith("image/"):
        try:
            with Image.open(BytesIO(data)) as image:
                if image.width * image.height > 25_000_000 or Image.MIME.get(image.format) != mime:
                    raise ValueError("Image invalide")
                image.verify()
        except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError) as exc:
            raise HTTPException(422, "Image invalide.") from exc
    return mime, safe


def register(user, data, filename, declared, title, category, employee_id=None, previous_id=None,
             request_id=None, absence_id=None, attendance_correction_id=None, employee_visible=False):
    mime, safe = validate_file(data, filename, declared)
    title = title.strip()
    if not title or len(title) > 200 or category not in CATEGORIES:
        raise HTTPException(422, "Titre ou catégorie invalide.")
    if user.role == "employee":
        employee_id, employee_visible = user.employee_id, True
        if category == "INTERNE" or absence_id or attendance_correction_id:
            raise HTTPException(403, "Association réservée au manager.")
    if (employee_id is None) != (category == "INTERNE") or (employee_id is None and employee_visible):
        raise HTTPException(422, "Dossier et catégorie incohérents.")
    if employee_visible and employee_id is None:
        raise HTTPException(422, "Visibilité invalide.")
    key = f"hr-documents/{uuid.uuid4().hex}{MIMES[mime]}"
    storage = DocumentStorage()
    with SessionLocal() as db:
        db.info["actor"] = {"id": user.id, "username": user.username, "role": user.role, "source": "rest"}
        if employee_id and db.get(Employee, employee_id) is None:
            raise HTTPException(404, "Employé introuvable.")
        previous = visible(db, user, previous_id, lock=True) if previous_id else None
        if previous and (previous.employee_id != employee_id or previous.category != category):
            raise HTTPException(422, "Remplacement incompatible.")
        if previous and db.scalar(select(Document.id).where(Document.previous_document_id == previous.id)):
            raise HTTPException(409, "Document déjà remplacé.")
        request = db.get(DocumentRequest, request_id, with_for_update=True) if request_id else None
        if request_id and (request is None or request.status != "OPEN" or
                           request.employee_id != employee_id or request.category != category):
            raise HTTPException(422, "Demande documentaire incompatible.")
        if previous and request_id and previous.document_request_id not in (None, request_id):
            raise HTTPException(422, "Contexte de remplacement incompatible.")
        if absence_id:
            absence = db.get(Absence, absence_id)
            if absence is None or absence.employee_id != employee_id:
                raise HTTPException(422, "Absence incompatible.")
        if attendance_correction_id:
            correction = db.get(AttendanceCorrectionProposal, attendance_correction_id)
            if correction is None or correction.employee_id != employee_id:
                raise HTTPException(422, "Correction incompatible.")
        storage.upload(key, data, mime)
        try:
            row = Document(employee_id=employee_id, title=title, original_filename=safe, category=category,
                           storage_key=key, mime_type=mime, file_size=len(data), checksum=hashlib.sha256(data).hexdigest(),
                           version=previous.version + 1 if previous else 1, previous_document_id=previous_id,
                           document_request_id=request_id, absence_id=absence_id,
                           attendance_correction_id=attendance_correction_id,
                           employee_visible=employee_visible, status="APPROVED" if user.role == "manager" else "PENDING_REVIEW",
                           uploaded_by=user.id, uploaded_at=now(), reviewed_by=user.id if user.role == "manager" else None,
                           reviewed_at=now() if user.role == "manager" else None)
            db.add(row)
            db.flush()
            if user.role == "manager":
                if previous:
                    archive_previous_approved(db, previous)
                if request:
                    request.status, request.completed_at = "COMPLETED", now()
                    db.flush()
                    notify(db, employee_id, "Votre document demandé a été reçu et validé.")
            else:
                # Manager queue is the notification; existing employee feed has no manager recipient.
                pass
            record(db, "document_registered", {"document_id": row.id, "employee_id": employee_id,
                                                "replacement": bool(previous_id)})
            result = serialize(row, db.get(Employee, employee_id).nom if employee_id else None)
            db.commit()
            return result
        except Exception:
            db.rollback()
            try:
                storage.delete(key)
            except HTTPException:
                # Orphan key is unique and can be reconciled against registered metadata.
                pass
            raise


def archive_previous_approved(db, previous):
    current = previous
    while current:
        if current.status == "APPROVED":
            current.status = "ARCHIVED"
            return
        current = db.get(Document, current.previous_document_id) if current.previous_document_id else None


def list_documents(db, user, search="", employee_id=None, category=None, status=None, date_from=None, date_to=None,
                   page=1, page_size=30, absence_id=None, attendance_correction_id=None):
    query = select(Document, Employee.nom).outerjoin(Employee, Employee.id == Document.employee_id)
    if user.role != "manager":
        query = query.where(Document.employee_id == user.employee_id, Document.employee_visible.is_(True))
    elif employee_id:
        query = query.where(Document.employee_id == employee_id)
    if search:
        term = f"%{search.strip().lower()}%"
        query = query.where(or_(func.lower(Document.title).like(term), func.lower(Document.original_filename).like(term),
                                func.lower(Employee.nom).like(term), func.lower(Document.category).like(term)))
    if category:
        query = query.where(Document.category == category)
    if status:
        query = query.where(Document.status == status)
    if date_from:
        query = query.where(Document.uploaded_at >= date_from)
    if date_to:
        query = query.where(Document.uploaded_at < date_to)
    if absence_id:
        query = query.where(Document.absence_id == absence_id)
    if attendance_correction_id:
        query = query.where(Document.attendance_correction_id == attendance_correction_id)
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.execute(query.order_by(Document.uploaded_at.desc(), Document.id.desc())
                      .offset((page - 1) * page_size).limit(page_size)).all()
    return {"documents": [serialize(row, name) for row, name in rows], "total": total, "page": page}


def list_requests(db, user):
    query = select(DocumentRequest, Employee.nom).join(Employee, Employee.id == DocumentRequest.employee_id)
    if user.role != "manager":
        query = query.where(DocumentRequest.employee_id == user.employee_id)
    rows = db.execute(query.order_by(DocumentRequest.requested_at.desc())).all()
    return [{"id": row.id, "employee_id": row.employee_id, "employee_name": name, "category": row.category,
             "description": row.description, "status": row.status, "requested_at": row.requested_at,
             "completed_at": row.completed_at} for row, name in rows]
