import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from fastapi import Depends, HTTPException, Request
from pwdlib import PasswordHash
from sqlalchemy import select
from app.core.config import settings
from app.db.session import get_db
from app.models.entities import Employee, LoginSession, User

passwords = PasswordHash.recommended()
DUMMY_HASH = passwords.hash(secrets.token_urlsafe(24))
COOKIE = "pharmassist_session"


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def identity(user, db):
    employee = db.get(Employee, user.employee_id) if user.employee_id else None
    return {"username": user.username, "role": user.role, "employee": employee.nom if employee else None}


def authenticate(request: Request, db=Depends(get_db, scope="function")):
    session = db.get(LoginSession, digest(request.cookies.get(COOKIE, "")))
    if not session or session.expires <= datetime.now(timezone.utc):
        raise HTTPException(401, "Connexion requise")
    user = db.get(User, session.user_id)
    if not user:
        raise HTTPException(401, "Connexion requise")
    request.state.login_session = session
    return user


def manager(user=Depends(authenticate)):
    if user.role != "manager":
        raise HTTPException(403, "Accès réservé au manager")
    return user


def login(db, username, password, response):
    user = db.scalar(select(User).where(User.username == username))
    valid = passwords.verify(password, user.password_hash if user else DUMMY_HASH)
    if not user or not valid:
        raise HTTPException(401, "Identifiants incorrects")
    token = secrets.token_urlsafe(32)
    db.add(LoginSession(token_hash=digest(token), user_id=user.id,
        expires=datetime.now(timezone.utc) + timedelta(hours=settings.session_hours), conversation=[]))
    response.set_cookie(COOKIE, token, httponly=True, secure=settings.cookie_secure,
        samesite="strict", max_age=settings.session_hours * 3600, path="/")
    return identity(user, db)
