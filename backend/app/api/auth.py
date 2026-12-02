from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute

from app.core.auth import authenticate, identity, login, manager, COOKIE
from app.db.session import get_db
from app.schemas.requests import (ChangePassword, EmployeeAccountCreate, EmployeeAccessState,
                                  EmployeePasswordReset, Identity, Login)
from app.services import accounts


class AuthRoute(APIRoute):
    def get_route_handler(self):
        handler = super().get_route_handler()

        async def handle(request):
            try:
                return await handler(request)
            except RequestValidationError:
                raise HTTPException(422, "Vérifiez les champs du formulaire") from None

        return handle


router = APIRouter(prefix="/auth", tags=["authentication"], route_class=AuthRoute)


def account_actor(db=Depends(get_db, scope="function"), user=Depends(authenticate)):
    db.info["actor"] = {"id": user.id, "username": user.username, "role": user.role, "source": "rest"}
    return db


@router.post("/login", response_model=Identity)
def sign_in(body: Login, response: Response, db=Depends(get_db, scope="function")):
    return login(db, body.username, body.password, response)


@router.get("/me", response_model=Identity)
def me(user=Depends(authenticate), db=Depends(get_db, scope="function")):
    return identity(user, db)


@router.post("/logout")
def logout(request: Request, response: Response, user=Depends(authenticate), db=Depends(get_db, scope="function")):
    db.delete(request.state.login_session)
    response.delete_cookie(COOKIE, path="/")
    return {"succes": True}


@router.get("/accounts", dependencies=[Depends(manager)])
def list_employee_accounts(db=Depends(get_db, scope="function")):
    return accounts.list_accounts(db)


@router.post("/accounts/{employee_id}", dependencies=[Depends(manager)])
def create_employee_account(employee_id: int, body: EmployeeAccountCreate, db=Depends(account_actor)):
    return accounts.create_employee_account(db, employee_id, body.username, body.email)


@router.post("/accounts/{employee_id}/reset", dependencies=[Depends(manager)])
def reset_employee_password(employee_id: int, body: EmployeePasswordReset, db=Depends(account_actor)):
    return accounts.reset_employee_password(db, employee_id, body.email)


@router.patch("/accounts/{employee_id}", dependencies=[Depends(manager)])
def set_employee_account_state(employee_id: int, body: EmployeeAccessState, db=Depends(account_actor)):
    return accounts.set_enabled(db, employee_id, body.enabled)


@router.post("/password")
def update_password(body: ChangePassword, response: Response, user=Depends(authenticate), db=Depends(account_actor)):
    accounts.change_password(db, user.id, body.current_password, body.password)
    response.delete_cookie(COOKIE, path="/")
    return {"succes": True}
