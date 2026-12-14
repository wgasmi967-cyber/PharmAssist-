from time import perf_counter
from app.core.observability import logger, request_metrics
from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text
from app.api import auth, planning, leave, management, portal, chat, exchanges, attendance, documents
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


@app.middleware("http")
async def measure_requests(request: Request, call_next):
    metrics = {"queries": 0, "sql_seconds": 0.0}
    token = request_metrics.set(metrics)
    started = perf_counter()
    status = 500
    try:
        response = await call_next(request)
        status = response.status_code
        return response
    finally:
        route = getattr(request.scope.get("route"), "path", "unmatched")
        logger.info("request method=%s route=%s status=%s duration_ms=%.1f sql_count=%d sql_ms=%.1f",
                    request.method, route, status, (perf_counter() - started) * 1000,
                    metrics["queries"], metrics["sql_seconds"] * 1000)
        request_metrics.reset(token)


@app.get("/api/health")
def health(db=Depends(get_db, scope="function")) -> dict:
    db.execute(text("SELECT 1"))
    return {"status": "ok"}


for routes in (auth, planning, leave, management, portal, chat, exchanges, attendance, documents):
    app.include_router(routes.router, prefix="/api")
