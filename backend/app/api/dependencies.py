from fastapi import Depends, HTTPException
from app.core.auth import authenticate, identity
from app.db.session import get_db
from app.repositories.store import StoreRepository
from app.services.dispatch import Dispatcher, AccessDenied, InvalidArguments


def repository(db=Depends(get_db, scope="function"), user=Depends(authenticate)):
    db.info["actor"] = {"id": user.id, "username": user.username, "role": user.role, "source": "rest"}
    return StoreRepository(db).lock()


def dispatcher(user=Depends(authenticate), repo=Depends(repository)):
    return Dispatcher(repo, user.role, identity(user, repo.db)["employee"], user.employee_id)


def run(d, name, args=None):
    try:
        return d.execute(name, args or {})
    except AccessDenied as exc:
        raise HTTPException(403, str(exc)) from exc
    except InvalidArguments as exc:
        raise HTTPException(422, str(exc)) from exc
