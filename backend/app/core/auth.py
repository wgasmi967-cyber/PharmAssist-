import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from fastapi import Depends, HTTPException, Request
from pwdlib import PasswordHash
from sqlalchemy import func, or_, select
from app.core.config import settings
from app.db.session import get_db
from app.models.entities import Employee, LoginSession, User

passwords = PasswordHash.recommended()
DUMMY_HASH = passwords.hash(secrets.token_urlsafe(24))
COOKIE = "pharmassist_session"


def as_utc(value):
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def identity(user, db):
    employee = db.get(Employee, user.employee_id) if user.employee_id else None
    return {"username": user.username, "role": user.role, "employee": employee.nom if employee else None,
            "must_change_password": user.must_change_password}


def authenticate(request: Request, db=Depends(get_db, scope="function")):
    session = db.get(LoginSession, digest(request.cookies.get(COOKIE, "")))
    if not session or as_utc(session.expires) <= datetime.now(timezone.utc):
        raise HTTPException(401, "Connexion requise")
    user = db.get(User, session.user_id)
    if not user or not user.enabled:
        raise HTTPException(401, "Connexion requise")
    if user.must_change_password and request.url.path not in {
        "/api/auth/me", "/api/auth/password", "/api/auth/logout",
    }:
        raise HTTPException(403, "Changez votre mot de passe avant de continuer")
    request.state.login_session = session
    return user


def manager(user=Depends(authenticate)):
    if user.role != "manager":
        raise HTTPException(403, "Accès réservé au manager")
    return user


def login(db, username, password, response):
    identifier = username.strip().lower()
    user = db.scalar(select(User).where(or_(func.lower(User.username) == identifier,
                                            func.lower(User.email) == identifier)).with_for_update())
    valid = passwords.verify(password, (user.password_hash if user and user.enabled else None) or DUMMY_HASH)
    if not user or not user.enabled or not user.password_hash or not valid:
        raise HTTPException(401, "Identifiants incorrects")
    if user.must_change_password and (
        not user.temporary_password_expires or as_utc(user.temporary_password_expires) <= datetime.now(timezone.utc)
    ):
        raise HTTPException(401, "Mot de passe temporaire expiré. Contactez votre manager.")
    return start_session(db, user, response)


def start_session(db, user, response):
    token = secrets.token_urlsafe(32)
    db.add(LoginSession(token_hash=digest(token), user_id=user.id,
        expires=datetime.now(timezone.utc) + timedelta(hours=settings.session_hours), conversation=[]))
    response.set_cookie(COOKIE, token, httponly=True, secure=settings.cookie_secure,
        samesite="strict", max_age=settings.session_hours * 3600, path="/")
    return identity(user, db)
