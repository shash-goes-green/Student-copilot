from fastapi import FastAPI, HTTPException
from sqlalchemy.exc import SQLAlchemyError

import database

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)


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
