from typing import Any, Dict, Optional
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Response, status
from psycopg import Connection
from app.config.database import get_db
from app.config.logging import logger
from app.schemas.common import PaginatedResponse, PaginationParams
from app.schemas.scraper import (
    DownloadedFileResponse,
    ScraperJobResponse,
)
from app.services.scraper import ScraperService
from app.utils.common import get_pagination
from app.utils.scraper import execute_scraper

router = APIRouter()


@router.get("/jobs", response_model=PaginatedResponse[ScraperJobResponse])
def list_scraper_jobs(
    indicator_id: Optional[int] = Query(None, description="Filter by indicator ID"),
    status_filter: Optional[str] = Query(
        None, alias="status", description="Filter status (PENDING, RUNNING, COMPLETED, FAILED, SKIPPED)"
    ),
    pagination: PaginationParams = Depends(get_pagination),
    db: Connection = Depends(get_db),
):
    """List scraper job runs with status and record counts."""
    try:
        items, total = ScraperService.list_jobs(
            db, indicator_id=indicator_id, status=status_filter, skip=pagination.offset, limit=pagination.page_size
        )
        return PaginatedResponse.create(items, total, pagination)
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception(f"Unexpected error in list_scraper_jobs: {exc}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc))


@router.get("/files", response_model=PaginatedResponse[DownloadedFileResponse])
def list_downloaded_files(
    indicator_id: Optional[int] = Query(None, description="Filter by indicator ID"),
    pagination: PaginationParams = Depends(get_pagination),
    db: Connection = Depends(get_db),
):
    """List downloaded raw files with SHA-256 hashes and metadata."""
    try:
        items, total = ScraperService.list_downloaded_files(
            db, indicator_id=indicator_id, skip=pagination.offset, limit=pagination.page_size
        )
        return PaginatedResponse.create(items, total, pagination)
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception(f"Unexpected error in list_downloaded_files: {exc}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc))


@router.post("/run", status_code=status.HTTP_200_OK)
def run_scraper(
    response: Response,
    background_tasks: BackgroundTasks,
    indicator: str = Query("all", pattern="^(all|cpi|forex|payments)$", description="Target indicator to collect"),
    background: bool = Query(False, description="Run scraper as an asynchronous background task"),
    db: Connection = Depends(get_db),
) -> Dict[str, Any]:
    """
    Trigger Selenium automation to collect official statistical data from RBI Statistics
    and store raw and processed files into data storage.

    If background=True, queues execution and returns HTTP 202 Accepted with job ID immediately.
    """
    try:
        return execute_scraper(response, background_tasks, indicator, background, db)
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception(f"Unexpected error in run_scraper: {exc}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc))
