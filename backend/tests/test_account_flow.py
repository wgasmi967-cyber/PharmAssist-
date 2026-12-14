"""Account API checks without a running PostgreSQL service."""

from datetime import datetime, timedelta, timezone
from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.db.create_user import create_user
from app.db.session import get_db
from app.main import app
from app.models.entities import Base, Employee, State, User
from app.services import account_mail


@pytest.fixture
def account_api(monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    sessions = sessionmaker(engine, expire_on_commit=False)
    with sessions.begin() as db:
        db.add(State(id=1, imported=True, meta={}))
        db.add_all([
            Employee(id=1, nom="Alice", role="préparatrice", qualifie=True, heures_semaine=35,
                     jours_conge_restants=20, baseline_balance=20, disponibilites=[]),
            Employee(id=2, nom="Bob", role="préparateur", qualifie=True, heures_semaine=35,
                     jours_conge_restants=20, baseline_balance=20, disponibilites=[]),
        ])
        db.flush()
        create_user(db, "manager", "manager-password-123", "manager")
    def override():
        with sessions.begin() as db:
            yield db
    app.dependency_overrides[get_db] = override
    monkeypatch.setattr(settings, "cookie_secure", False)
    monkeypatch.setattr(settings, "smtp_host", "mail.example")
    monkeypatch.setattr(settings, "smtp_from", "staff@example.com")
    sent = []
    monkeypatch.setattr(account_mail, "send_temporary_password", lambda *args: sent.append(args))
    try:
        yield sessions, sent
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def sign_in(client, username, password):
    return client.post("/api/auth/login", json={"username": username, "password": password})


def test_manager_can_replace_and_remove_private_employee_photo(account_api):
    sessions, _ = account_api
    with sessions.begin() as db:
        create_user(db, "alice", "alice-password-123", "employee", 1)
    path = "/api/employees/1/photo"
    headers = {"X-PharmAssist": "1"}
    png = {"Content-Type": "image/png"}
    with TestClient(app, headers=headers) as boss, TestClient(app, headers=headers) as employee:
        assert sign_in(boss, "manager", "manager-password-123").status_code == 200
        assert sign_in(employee, "alice", "alice-password-123").status_code == 200
        assert boss.get(path).status_code == 404
        assert employee.get(path).status_code == 403
        assert employee.put(path, content=b"invalid", headers=png).status_code == 403
        assert boss.put(path, content=b"<svg/>", headers=png).status_code == 422
        for color in ("red", "green"):
            upload = BytesIO()
            Image.new("RGB", (600, 400), color).save(upload, format="PNG")
            assert boss.put(path, content=upload.getvalue(), headers=png).status_code == 200
            photo = boss.get(path)
            assert photo.headers["content-type"] == "image/jpeg"
            assert photo.headers["cache-control"] == "no-store"
            with Image.open(BytesIO(photo.content)) as image:
                r, g, b = image.getpixel((0, 0))
                assert image.width <= 480
                assert r > g + b if color == "red" else g > r + b
        assert boss.get("/api/employees").json()[0]["has_photo"]
        assert employee.delete(path).status_code == 403
        assert boss.delete(path).status_code == 200
        assert not boss.get("/api/employees").json()[0]["has_photo"]
        assert boss.get(path).status_code == 404


def test_employee_creation_login_change_and_manager_reset(account_api):
    sessions, sent = account_api
    with TestClient(app, headers={"X-PharmAssist": "1"}) as manager, TestClient(app, headers={"X-PharmAssist": "1"}) as employee:
        assert sign_in(manager, "manager", "manager-password-123").status_code == 200
        assert employee.post("/api/auth/accounts/1", json={"username": "alice", "email": "alice@example.com"}).status_code == 401
        assert manager.post("/api/auth/accounts/1", json={"username": "alice", "email": "alice,bob@example.com"}).status_code == 422
        response = manager.post("/api/auth/accounts/1", json={"username": "alice", "email": "Alice@Example.com"})
        assert response.status_code == 200, response.text
        assert response.json()["email_sent"] is True
        temporary = sent[-1][2]
        assert sign_in(employee, "ALICE@EXAMPLE.COM", temporary).json()["must_change_password"] is True
        assert employee.get("/api/auth/me").status_code == 200
        assert employee.get("/api/chat/status").status_code == 403
        assert employee.post("/api/auth/password", json={"current_password": temporary, "password": "alice-password-123"}).status_code == 200
        assert sign_in(employee, "alice", "alice-password-123").json()["must_change_password"] is False
        assert employee.get("/api/chat/status").status_code == 200
        assert manager.post("/api/auth/accounts/2", json={"username": "alice@example.com", "email": "bob@example.com"}).status_code == 409
        assert manager.post("/api/auth/accounts/2", json={"username": "bob", "email": "ALICE@example.com"}).status_code == 409
        with sessions.begin() as db:
            with pytest.raises(ValueError, match="already exists"):
                create_user(db, "alice@example.com", "operator-password-123", "manager")
        assert manager.post("/api/auth/accounts/1/reset", json={}).status_code == 200
        assert employee.get("/api/auth/me").status_code == 401
        assert sign_in(employee, "alice", "alice-password-123").status_code == 401
        assert sign_in(employee, "alice", sent[-1][2]).json()["must_change_password"] is True
        with sessions.begin() as db:
            user = db.scalar(select(User).where(User.username == "alice"))
            user.temporary_password_expires = datetime.now(timezone.utc) - timedelta(seconds=1)
        assert sign_in(employee, "alice", sent[-1][2]).status_code == 401


def test_delivery_failure_can_retry_with_fresh_password(account_api, monkeypatch):
    _, sent = account_api
    def fail(*args):
        sent.append(args)
        raise OSError("offline")
    monkeypatch.setattr(account_mail, "send_temporary_password", fail)
    with TestClient(app, headers={"X-PharmAssist": "1"}) as manager:
        assert sign_in(manager, "manager", "manager-password-123").status_code == 200
        response = manager.post("/api/auth/accounts/1", json={"username": "alice", "email": "alice@example.com"})
        assert response.status_code == 200 and response.json()["email_sent"] is False
        first = sent[-1][2]
        monkeypatch.setattr(account_mail, "send_temporary_password", lambda *args: sent.append(args))
        assert manager.post("/api/auth/accounts/1/reset", json={}).json()["email_sent"] is True
        assert sent[-1][2] != first
        assert sign_in(manager, "alice", first).status_code == 401


def test_removed_public_account_paths(account_api):
    with TestClient(app, headers={"X-PharmAssist": "1"}) as client:
        assert client.post("/api/auth/activate", json={}).status_code == 404
        assert client.get("/api/auth/google/start").status_code == 404


def test_missing_mail_configuration_and_disabled_account(account_api, monkeypatch):
    _, sent = account_api
    with TestClient(app, headers={"X-PharmAssist": "1"}) as manager, TestClient(app, headers={"X-PharmAssist": "1"}) as employee:
        assert sign_in(manager, "manager", "manager-password-123").status_code == 200
        monkeypatch.setattr(settings, "smtp_host", "")
        payload = {"username": "alice", "email": "alice@example.com"}
        assert manager.post("/api/auth/accounts/1", json=payload).status_code == 503
        monkeypatch.setattr(settings, "smtp_host", "mail.example")
        assert manager.post("/api/auth/accounts/1", json=payload).status_code == 200
        temporary = sent[-1][2]
        assert manager.patch("/api/auth/accounts/1", json={"enabled": False}).status_code == 200
        assert sign_in(employee, "alice", temporary).status_code == 401
        assert manager.post("/api/auth/accounts/1/reset", json={}).status_code == 409
