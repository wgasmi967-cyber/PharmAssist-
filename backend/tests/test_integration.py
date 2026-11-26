"""Real PostgreSQL and HTTP tests. Uses a disposable schema, never existing rows."""
import json
import os
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace as NS
import pytest

URL = os.getenv("TEST_DATABASE_URL")
if not URL:
    if os.getenv("REQUIRE_TEST_DATABASE"):
        raise RuntimeError("TEST_DATABASE_URL is required in CI")
    pytest.skip("Set TEST_DATABASE_URL to run PostgreSQL/API tests", allow_module_level=True)

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import sessionmaker
from app.main import app
from app.core.config import settings
from app.db.session import get_db
from app.db.seed import seed
from app.db.create_user import create_user
from app.models.entities import Employee, Action, LoginSession
from app.repositories.store import StoreRepository
from app.services.dispatch import Dispatcher, AccessDenied, InvalidArguments

BACKEND = Path(__file__).resolve().parents[1]


def test_container_password_preserves_url_delimiters():
    from app.core.config import Settings

    config = Settings(
        _env_file=None,
        database_url="postgresql+psycopg://user@db:5432/pharmassist",
        database_password="a@b/c#d%strong",
    )
    assert config.sqlalchemy_url.password == "a@b/c#d%strong"
    assert config.sqlalchemy_url.host == "db"


@pytest.fixture
def database(monkeypatch):
    schema = "pharmassist_test_" + uuid.uuid4().hex
    admin = create_engine(URL)
    with admin.begin() as connection:
        connection.execute(text(f'CREATE SCHEMA "{schema}"'))
    engine = create_engine(URL, connect_args={"options": f"-csearch_path={schema}"})
    sessions = sessionmaker(engine, expire_on_commit=False)
    try:
        config = Config(str(BACKEND / "alembic.ini"))
        with engine.begin() as connection:
            config.attributes["connection"] = connection
            command.upgrade(config, "head")
        with sessions.begin() as db:
            seed(db, BACKEND / "seed/prototype.json")
            create_user(db, "manager", "test-password-123", "manager")
            create_user(db, "marie", "test-password-123", "employee", 3)
        monkeypatch.setattr(settings, "cookie_secure", False)
        monkeypatch.setattr(settings, "llm_provider", "huggingface")
        monkeypatch.setattr(settings, "hf_token", "")
        def override():
            with sessions.begin() as db:
                yield db
        app.dependency_overrides[get_db] = override
        yield sessions
    finally:
        app.dependency_overrides.clear()
        engine.dispose()
        with admin.begin() as connection:
            connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
        admin.dispose()


def client_for(username="manager"):
    client = TestClient(app, headers={"X-PharmAssist": "1"})
    response = client.post("/api/auth/login", json={"username": username, "password": "test-password-123"})
    assert response.status_code == 200, response.text
    return client


def test_import_is_repeatable_and_roundtrips_exact_state(database):
    expected = json.loads((BACKEND / "seed/prototype.json").read_text(encoding="utf-8"))
    with database.begin() as db:
        repo = StoreRepository(db)
        assert repo.load_store() == expected
        assert seed(db, BACKEND / "seed/prototype.json") is False
        assert repo.load_store() == expected
        assert list(db.scalars(select(Employee.id).order_by(Employee.id))) == [1, 2, 3, 4, 5, 6]
        assert repo.rules().run_full_compliance_check()["rapport"]["score_conformite"] < 100


def test_dashboard_manager_read_endpoints_and_pdf(database):
    with client_for() as client:
        identity = client.get("/api/auth/me")
        assert identity.status_code == 200
        assert identity.json() == {"username": "manager", "role": "manager", "employee": None}
        assert client.get("/api/health").json() == {"status": "ok"}
        dashboard = client.get("/api/dashboard").json()
        assert (dashboard["employees"], dashboard["pde"], dashboard["metrics"]["taux_couverture"]) == (6, 3, 94)
        for path in ["planning", "employees", "compliance", "alerts", "history", "team/recent-absences", "absences", "chat/history", "chat/status"]:
            assert client.get("/api/" + path).status_code == 200
        for kind in ["planning", "conformite"]:
            pdf = client.get(f"/api/reports/{kind}.pdf")
            assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF-")
        assert client.get("/api/reports/unknown.pdf").status_code == 404


def test_employee_permissions_and_session_logout(database):
    anonymous = TestClient(app)
    assert anonymous.get("/api/dashboard").status_code == 401
    assert anonymous.get("/api/auth/me").status_code == 401
    bad_login = anonymous.post(
        "/api/auth/login",
        headers={"X-PharmAssist": "1"},
        json={"username": "manager", "password": "incorrect-password"},
    )
    assert bad_login.status_code == 401
    with client_for("marie") as client:
        identity = client.get("/api/auth/me")
        assert identity.status_code == 200
        assert identity.json() == {"username": "marie", "role": "employee", "employee": "Marie Leroy"}
        for path in ["dashboard", "employees", "planning", "history", "compliance", "alerts", "reports/planning.pdf"]:
            assert client.get("/api/" + path).status_code == 403
        portal = client.get("/api/portal").json()
        assert portal["employe"] == "Marie Leroy" and portal["solde_conges"] == 15
        assert all(a["employe"] == "Marie Leroy" for a in client.get("/api/absences").json()["absences"])
        assert client.get("/api/notifications").status_code == 200
        assert client.post("/api/notifications/read").status_code == 200
        assert client.post("/api/absences", json={"employe": "Karim Benali", "date": "2025-03-21", "type_absence": "Maladie"}).status_code == 403
        for path, body in [("reset", {}), ("planning/generate", {"remplacer_existant": True}), ("absences/approve", {"employe": "Marie Leroy", "date": "2025-03-05"})]:
            assert client.post("/api/" + path, json=body).status_code == 403
        assert client.post("/api/auth/logout").status_code == 200
        assert client.get("/api/portal").status_code == 401


def test_absence_lifecycle_concurrent_approval_and_history(database):
    body = {"employe": "Marie Leroy", "date": "2025-03-21", "type_absence": "Congé payé"}
    with client_for("marie") as employee:
        assert employee.post("/api/absences", json=body).json()["succes"]
    def approve():
        with client_for() as manager:
            return manager.post("/api/absences/approve", json={k: body[k] for k in ["employe", "date"]}).json()["succes"]
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(lambda _: approve(), range(2))) == [False, True]
    with database.begin() as db:
        repo = StoreRepository(db)
        assert repo.load_store()["employes_soldes"]["Marie Leroy"] == 14
        created = [a for a in repo.load_store()["historique_actions"] if a["action"] == "create_absence" and a["details"]["date"] == "2025-03-21"]
        assert created[0]["details"]["statut"] == "En attente"
    with client_for() as manager:
        assert not manager.post("/api/absences/reject", json={"employe": "Marie Leroy", "date": "2025-03-21"}).json()["succes"]
        assert manager.post("/api/absences", json={**body, "date": "2025-03-22"}).json()["succes"]
        assert manager.post("/api/absences/reject", json={"employe": "Marie Leroy", "date": "2025-03-22", "motif": "Effectif"}).json()["succes"]


def test_planning_preview_save_reference_modify_and_reset(database):
    with client_for() as client:
        original = client.get("/api/planning").json()["planning"]
        assert client.post("/api/planning/generate", json={"remplacer_existant": False}).json()["succes"]
        assert client.get("/api/planning").json()["planning"] == original
        assert client.post("/api/planning/reference").json()["succes"]
        assert client.post("/api/planning/generate", json={"remplacer_existant": True}).json()["succes"]
        assert client.post("/api/planning/reference/apply").json()["planning"] == original
        blocked = client.post("/api/planning/modify", json={"employe": "Thomas Dupont", "jour": "lundi", "shift": "apres_midi", "action": "retirer"})
        assert not blocked.json()["succes"]
        assert client.post("/api/reset").json()["succes"]
        assert client.get("/api/history").json() == []


def test_input_validation_tool_permissions_and_csrf(database):
    with client_for() as client:
        assert client.post("/api/chat", json={"message": "Bonjour"}).status_code == 503
        assert client.post("/api/absences", json={"employe": "Marie Leroy", "date": "bad", "type_absence": "Maladie"}).status_code == 422
        assert client.post("/api/reset", headers={"Origin": "https://untrusted.example"}).status_code == 403
    with database.begin() as db:
        d = Dispatcher(StoreRepository(db), "employee", "Marie Leroy")
        with pytest.raises(AccessDenied):
            d.execute("get_planning", {})
        with pytest.raises(AccessDenied):
            d.execute("get_employee_schedule", {"employe": "Karim Benali"})
        with pytest.raises(InvalidArguments):
            d.execute("create_absence", {"employe": "Marie Leroy", "date": "not-a-date", "type_absence": "Maladie"})
        with pytest.raises(InvalidArguments):
            d.execute("get_notifications", {"employe": "Marie Leroy", "admin": True})


def test_mocked_provider_tools_and_rollback(database, monkeypatch):
    import app.api.chat as chat_api
    monkeypatch.setattr(settings, "hf_token", "test-only")
    tool = NS(id="tool-1", function=NS(name="create_absence", arguments=json.dumps({"employe": "Marie Leroy", "date": "2025-03-23", "type_absence": "Maladie"})))
    def result(content=None, tools=None):
        return NS(choices=[NS(finish_reason="tool_calls" if tools else "stop", message=NS(content=content, tool_calls=tools))])
    class FakeProvider:
        def __init__(self):
            self.responses = iter([result(tools=[tool]), result("Demande créée")])
        def complete(self, **kwargs):
            return next(self.responses)
    monkeypatch.setattr(chat_api, "HuggingFaceProvider", FakeProvider)
    with client_for("marie") as client:
        response = client.post("/api/chat", json={"message": "Je suis malade"})
        assert response.status_code == 200 and response.json()["actions"][0]["resultat"]["succes"]
        assert len(client.get("/api/chat/history").json()) == 2
        assert client.delete("/api/chat/history").status_code == 200
        assert client.get("/api/chat/history").json() == []
    tool.function.arguments = json.dumps({"employe": "Marie Leroy", "date": "2025-03-24", "type_absence": "Maladie"})
    class FailingProvider(FakeProvider):
        def complete(self, **kwargs):
            response = next(self.responses)
            if response.choices[0].finish_reason == "stop":
                raise RuntimeError("Provider failed after tool write")
            return response
    monkeypatch.setattr(chat_api, "HuggingFaceProvider", FailingProvider)
    with client_for("marie") as client:
        assert client.post("/api/chat", json={"message": "Je suis malade"}).status_code == 502
        assert not any(a["date"] == "2025-03-24" for a in client.get("/api/absences").json()["absences"])
    monkeypatch.setattr(chat_api, "HuggingFaceProvider", FakeProvider)
    tool.function.name = "get_planning"
    tool.function.arguments = "{}"
    with client_for("marie") as client:
        forbidden = client.post("/api/chat", json={"message": "Voir tout"}).json()
        assert forbidden["actions"][0]["resultat"]["succes"] is False
        assert "planning" not in forbidden["actions"][0]["resultat"]


def test_commit_failure_never_returns_success(database, monkeypatch):
    from sqlalchemy import event
    def fail_commit(session):
        raise RuntimeError("Simulated failed commit")
    with client_for() as client:
        event.listen(database.class_, "before_commit", fail_commit)
        try:
            with pytest.raises(RuntimeError, match="Simulated failed commit"):
                client.post("/api/planning/reference")
        finally:
            event.remove(database.class_, "before_commit", fail_commit)
