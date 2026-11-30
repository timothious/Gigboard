import os

from fastapi import FastAPI, Response
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

DEBUG = os.getenv("DEBUG") == "true"

app = FastAPI(
    title="Gigboard API",
    docs_url="/api/docs" if DEBUG else None,
    redoc_url=None,
    openapi_url="/api/v1/openapi.json" if DEBUG else None,
)
engine = create_async_engine(os.environ["DATABASE_URL"], pool_pre_ping=True)


@app.get("/health")
async def health() -> dict[str, str]:
    """Liveness: the process is up."""
    return {"status": "ok"}


@app.get("/ready")
async def ready(response: Response) -> dict[str, str]:
    """Readiness: the database is reachable."""
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
    except Exception:
        response.status_code = 503
        return {"status": "not_ready"}
    return {"status": "ready"}
