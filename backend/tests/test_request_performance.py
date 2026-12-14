"""Query budgets and transactional regressions, using disposable PostgreSQL only."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager

import pytest
from sqlalchemy import event, select, text

from app.models.entities import Notification
from app.repositories.store import StoreRepository
from test_integration import client_for, database


@contextmanager
def statements(database):
    engine = database.kw['bind']
    captured = []
    def capture(conn, cursor, statement, parameters, context, executemany):
        captured.append(statement)
    event.listen(engine, 'before_cursor_execute', capture)
    try:
        yield captured
    finally:
        event.remove(engine, 'before_cursor_execute', capture)


@pytest.mark.parametrize('path', ['/api/portal', '/api/notifications'])
def test_employee_reads_have_bounded_queries(database, path, caplog):
    employee = client_for('marie')
    with caplog.at_level("INFO", logger="uvicorn.error.performance"), statements(database) as queries:
        response = employee.get(path)
    assert response.status_code == 200
    assert f'route={path.removeprefix("/api")} status=200' in caplog.text
    assert f'sql_count={len(queries)} ' in caplog.text
    assert 'test-password-123' not in caplog.text
    assert len(queries) <= 10
    assert not any('FOR UPDATE' in query for query in queries)
    assert not any('audit_events' in query or 'actions ' in query for query in queries)


def test_reads_do_not_wait_for_writer_lock(database):
    employee = client_for('marie')
    with database.begin() as writer:
        StoreRepository(writer).lock()
        def read():
            # A regression must fail promptly rather than hang the test runner.
            with database.begin() as reader:
                reader.execute(text("SET LOCAL lock_timeout = '750ms'"))
                repo = StoreRepository(reader)
                assert repo.employee_schedule('Marie Leroy')['succes']
                assert repo.employee_notifications('Marie Leroy')['succes']
            return employee.get('/api/portal').status_code
        with ThreadPoolExecutor(max_workers=1) as pool:
            assert pool.submit(read).result(timeout=5) == 200


def test_absence_saves_once_without_rewriting_planning(database, monkeypatch):
    employee = client_for('marie')
    saves = []
    original = StoreRepository.save_store
    def save(repo, store):
        saves.append(True)
        return original(repo, store)
    monkeypatch.setattr(StoreRepository, 'save_store', save)
    with statements(database) as queries:
        response = employee.post('/api/absences', json={
            'employe': 'Marie Leroy', 'date': '2026-12-04', 'type_absence': 'Autre',
        })
    assert response.status_code == 200
    assert response.json()['succes']
    assert len(saves) == 1
    writes = [query.lower() for query in queries if query.split()[0] in {'INSERT', 'UPDATE', 'DELETE'}]
    assert not any('planning_' in query for query in writes)
    assert not any(query.startswith('delete from notifications') or query.startswith('delete from actions') for query in writes)


def test_lock_discards_stale_store_before_mutation(database):
    with database.begin() as first:
        repo = StoreRepository(first)
        baseline = repo.load_store()['notifications']
        with database.begin() as second:
            other = StoreRepository(second).lock()
            store = other.load_store()
            other.add_notification(store, 'TOUS', 'Concurrent update')
            other.save_store(store)
        repo.lock()
        assert repo.load_store()['notifications'][:-1] == baseline
        assert repo.load_store()['notifications'][-1]['message'] == 'Concurrent update'


def test_planning_query_preserves_empty_slots_and_order(database):
    with database.begin() as db:
        repo = StoreRepository(db).lock()
        expected = {'lundi': {'matin': ['Marie Leroy', 'Sophie Martin'], 'apres_midi': []}}
        repo.write_planning('current', expected)
        with statements(database) as queries:
            assert repo.planning('current') == expected
        assert len(queries) == 1


def test_notification_changes_preserve_existing_rows(database):
    with database.begin() as db:
        repo = StoreRepository(db).lock()
        store = repo.load_store()
        repo.add_notification(store, 'TOUS', 'Existing notice')
        repo.save_store(store)
    with database.begin() as db:
        repo = StoreRepository(db).lock()
        store = repo.load_store()
        repo.add_notification(store, 'Marie Leroy', 'New notice')
        with statements(database) as queries:
            repo.save_store(store)
        assert not any(query.startswith('DELETE') for query in queries)
        assert list(db.scalars(select(Notification.message).order_by(Notification.id)))[-2:] == ['Existing notice', 'New notice']
