"""Manager-controlled employee account provisioning and password recovery."""

import logging
import secrets
import smtplib
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy import delete, func, or_, select
from sqlalchemy.exc import IntegrityError

from app.core.auth import as_utc, passwords
from app.core.config import settings
from app.models.entities import Employee, LoginSession, User
from app.repositories.store import StoreRepository
from app.services import account_mail
from app.services.audit import record

logger = logging.getLogger(__name__)


def account_summary(employee, user):
    return {
        "employee_id": employee.id,
        "employee": employee.nom,
        "username": user.username if user else None,
        "email": user.email if user else None,
        "status": ("missing" if user is None else "disabled" if not user.enabled
                   else "pending" if user.must_change_password or not user.password_hash else "active"),
        "temporary_password_expires": user.temporary_password_expires if user else None,
    }


def list_accounts(db):
    rows = db.execute(
        select(Employee, User).outerjoin(User, (User.employee_id == Employee.id) & (User.role == "employee"))
        .order_by(Employee.nom)
    )
    return [account_summary(employee, user) for employee, user in rows]


def employee_account(db, employee_id):
    employee = db.get(Employee, employee_id, with_for_update=True)
    if employee is None:
        raise HTTPException(404, "Employé introuvable")
    user = db.scalar(select(User).where(User.employee_id == employee_id).with_for_update())
    if user and user.role != "employee":
        raise HTTPException(409, "Cette fiche est liée à un compte manager")
    return employee, user


def require_mail_configuration():
    if not settings.smtp_host or not settings.smtp_from:
        raise HTTPException(503, "Configurez SMTP avant de créer ou réinitialiser un compte")


def check_identifiers(db, username, email, excluding=None):
    username, email = username.strip(), email.strip().lower()
    if not username or not email:
        raise HTTPException(422, "Identifiant et adresse email requis")
    if username.lower() == email:
        raise HTTPException(409, "Utilisez un nom d’utilisateur distinct de l’adresse email")
    query = select(User.id).where(
        or_(func.lower(User.username).in_([username.lower(), email]),
            func.lower(User.email).in_([username.lower(), email])),
    )
    if excluding is not None:
        query = query.where(User.id != excluding)
    candidate = db.scalar(query.limit(1))
    if candidate is not None:
        raise HTTPException(409, "Identifiant ou adresse email déjà utilisé")
    return username, email


def clear_access(db, user):
    db.execute(delete(LoginSession).where(LoginSession.user_id == user.id))


def replace_password(db, user, password, action):
    user.password_hash = passwords.hash(password)
    user.must_change_password = False
    user.temporary_password_expires = None
    clear_access(db, user)
    record(db, action, {"user_id": user.id, "employee_id": user.employee_id})


def deliver(db, user, action):
    password = secrets.token_urlsafe(24)
    user.password_hash = passwords.hash(password)
    user.must_change_password = True
    user.temporary_password_expires = datetime.now(timezone.utc) + timedelta(hours=24)
    clear_access(db, user)
    db.flush()
    record(db, action, {"user_id": user.id, "employee_id": user.employee_id})
    try:
        account_mail.send_temporary_password(user.email, user.username, password)
    except (OSError, smtplib.SMTPException, ValueError) as exc:
        logger.error("Employee credential delivery failed employee_id=%s action=%s error_type=%s",
                     user.employee_id, action, type(exc).__name__)
        record(db, "employee_credentials_delivery_failed", {"user_id": user.id, "employee_id": user.employee_id})
        return False
    return True


def create_employee_account(db, employee_id, username, email):
    require_mail_configuration()
    StoreRepository(db).lock()
    employee, user = employee_account(db, employee_id)
    if user is not None:
        raise HTTPException(409, "Ce salarié possède déjà un compte")
    username, email = check_identifiers(db, username, email)
    try:
        with db.begin_nested():
            user = User(username=username, email=email, role="employee", employee_id=employee_id)
            db.add(user)
            db.flush()
    except IntegrityError as exc:
        raise HTTPException(409, "Identifiant ou adresse email déjà utilisé") from exc
    sent = deliver(db, user, "employee_account_created")
    return {**account_summary(employee, user), "email_sent": sent}


def reset_employee_password(db, employee_id, email=None):
    require_mail_configuration()
    StoreRepository(db).lock()
    employee, user = employee_account(db, employee_id)
    if user is None:
        raise HTTPException(404, "Compte introuvable")
    if not user.enabled:
        raise HTTPException(409, "Réactivez le compte avant de réinitialiser son mot de passe")
    if email is not None:
        _, replacement = check_identifiers(db, user.username, email, excluding=user.id)
        try:
            with db.begin_nested():
                user.email = replacement
                db.flush()
        except IntegrityError as exc:
            raise HTTPException(409, "Adresse email déjà utilisée") from exc
    if not user.email:
        raise HTTPException(422, "Renseignez l’adresse email du salarié")
    sent = deliver(db, user, "employee_password_reset")
    return {**account_summary(employee, user), "email_sent": sent}


def set_enabled(db, employee_id, enabled):
    employee, user = employee_account(db, employee_id)
    if user is None:
        raise HTTPException(404, "Compte introuvable")
    if user.enabled != enabled:
        user.enabled = enabled
        if not enabled:
            clear_access(db, user)
        record(db, "account_enabled" if enabled else "account_disabled", {"user_id": user.id, "employee_id": employee_id})
    return account_summary(employee, user)


def change_password(db, user_id, current_password, password):
    user = db.get(User, user_id, with_for_update=True, populate_existing=True)
    if user is None or not user.enabled or not user.password_hash:
        raise HTTPException(401, "Connexion requise")
    if user.must_change_password and (
        not user.temporary_password_expires or as_utc(user.temporary_password_expires) <= datetime.now(timezone.utc)
    ):
        raise HTTPException(401, "Mot de passe temporaire expiré. Contactez votre manager.")
    if not passwords.verify(current_password, user.password_hash):
        raise HTTPException(400, "Mot de passe actuel incorrect")
    if current_password == password:
        raise HTTPException(400, "Choisissez un nouveau mot de passe différent")
    replace_password(db, user, password, "account_password_changed")
