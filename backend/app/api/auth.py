from fastapi import APIRouter, Depends, Request, Response
from app.core.auth import authenticate, identity, login, COOKIE
from app.db.session import get_db
from app.schemas.requests import Login, Identity

router = APIRouter(prefix="/auth", tags=["authentication"])


@router.post("/login", response_model=Identity)
def sign_in(body: Login, response: Response, db=Depends(get_db, scope="function")):
    return login(db, body.username, body.password, response)


@router.get("/me", response_model=Identity)
def me(user=Depends(authenticate), db=Depends(get_db, scope="function")):
    return identity(user, db)


@router.post("/logout")
def logout(request: Request, response: Response, user=Depends(authenticate), db=Depends(get_db, scope="function")) -> dict:
    db.delete(request.state.login_session)
    response.delete_cookie(COOKIE, path="/")
    return {"succes": True}
