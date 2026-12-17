from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

import database
from identity import router
from jobs import router as jobs
from manual_jobs import router as manual_jobs
from openings import router as openings
from repositories import router as repositories
from ratings import router as ratings
from sync import router as sync_router

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
app.include_router(router)
app.include_router(jobs)
app.include_router(manual_jobs)
app.include_router(openings)
app.include_router(repositories)
app.include_router(ratings)
app.include_router(sync_router)


@app.middleware("http")
async def private_responses(request: Request, call_next):
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


@app.exception_handler(HTTPException)
@app.exception_handler(RequestValidationError)
@app.exception_handler(SQLAlchemyError)
async def safe_error(request, exc):
    if isinstance(exc, RequestValidationError):
        exc = HTTPException(422, "Invalid input")
    elif isinstance(exc, SQLAlchemyError):
        exc = HTTPException(503, "Database unavailable")
    return JSONResponse({"error": {"code": str(exc.status_code), "message": exc.detail,
                                  "request_id": str(uuid4())}}, exc.status_code, headers=exc.headers)


@app.get("/api/v1/health")
def health() -> dict[str, str]:
    """Public liveness probe. No credentials or database required."""
    return {"status": "ok"}


@app.get("/api/v1/ready")
def readiness():
    try:
        if database.ready():
            return {"status": "ready"}
    except (KeyError, SQLAlchemyError):
        pass
    raise HTTPException(status_code=503, detail="Database unavailable")
