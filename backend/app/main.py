from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text
from app.api import auth, planning, leave, management, portal, chat, exchanges, attendance
from app.core.config import settings
from app.db.session import get_db

app = FastAPI(title="PharmAssist", version="0.1.0")


@app.middleware("http")
async def protect_browser_requests(request: Request, call_next):
    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        origin = request.headers.get("origin")
        if request.headers.get("x-pharmassist") != "1" or (origin and origin != settings.allowed_origin):
            return JSONResponse({"detail": "Origine de requête refusée"}, status_code=403)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/api/health")
def health(db=Depends(get_db, scope="function")) -> dict:
    db.execute(text("SELECT 1"))
    return {"status": "ok"}


for routes in (auth, planning, leave, management, portal, chat, exchanges, attendance):
    app.include_router(routes.router, prefix="/api")
