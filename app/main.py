from contextlib import asynccontextmanager
from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from psycopg import Connection
from app.config.config import settings
from app.config.database import get_db
from app.config.logging import logger
from app.routes.charts import router as chartsRouter
from app.routes.indicators import router as indicatorsRouter
from app.routes.scraper import router as scraperRouter
from app.schemas.common import HealthCheckResponse


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup actions
    logger.info(f"Starting {settings.APP_NAME} in '{settings.APP_ENV}' mode")
    settings.ensure_directories()
    yield
    # Shutdown actions
    logger.info(f"Shutting down {settings.APP_NAME}")


app = FastAPI(
    title=settings.APP_NAME,
    description=(
        "Backend API for India Economic Indicators Dashboard. "
        "Provides automated ingestion, storage, time series retrieval, "
        "revision preservation, and chart-ready metrics."
    ),
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
)

# Enable CORS for frontend dashboard access
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount API routers with explicit prefixes and tags
app.include_router(indicatorsRouter, prefix="/indicators")
app.include_router(chartsRouter, prefix="/indicators", tags=["Charts & Data"])
app.include_router(scraperRouter, prefix="/scraper", tags=["RBI Scraper"])


@app.get("/health", response_model=HealthCheckResponse, tags=["Health"])
def health_check(db: Connection = Depends(get_db)) -> HealthCheckResponse:
    """Check API backend status and live database connectivity (FR-19)."""
    try:
        db_status = "connected"
        try:
            db.execute("SELECT 1").fetchone()
        except Exception as db_exc:
            db_status = f"unhealthy: {db_exc}"

        return HealthCheckResponse(
            status="ok" if db_status == "connected" else "degraded",
            database_status=db_status,
            environment=settings.APP_ENV,
            app_name=settings.APP_NAME,
        )
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception(f"Unexpected error in health_check: {exc}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(exc),
        )


import os

import psycopg

with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
    with conn.cursor() as cur:
        cur.execute("SELECT version()")
        print(cur.fetchone()[0])