from typing import Any, Dict, Optional
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session
from app.api.deps import get_db, get_pagination
from app.config.logging import logger
from app.ingestion.selenium_scraper import RbiStatisticsScraper
from app.schemas import (
    IngestionJobCreate,
    IngestionJobResponse,
    PaginatedResponse,
    PaginationParams,
    RawFileResponse,
)
from app.services import CatalogService, IngestionService

router = APIRouter()


@router.get("/jobs", response_model=PaginatedResponse[IngestionJobResponse])
def list_ingestion_jobs(
    indicator_id: Optional[int] = Query(None, description="Filter by indicator ID"),
    status_filter: Optional[str] = Query(
        None, alias="status", description="Filter status (PENDING, RUNNING, COMPLETED, FAILED, SKIPPED)"
    ),
    pagination: PaginationParams = Depends(get_pagination),
    db: Session = Depends(get_db),
):
    """List data ingestion job runs with status and record counts (FR-7)."""
    try:
        items, total = IngestionService.list_jobs(
            db, indicator_id=indicator_id, status=status_filter, skip=pagination.offset, limit=pagination.page_size
        )
        return PaginatedResponse.create(items, total, pagination)
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception(f"Unexpected error in list_ingestion_jobs: {exc}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc))


@router.get("/raw-files", response_model=PaginatedResponse[RawFileResponse])
def list_raw_files(
    indicator_id: Optional[int] = Query(None, description="Filter by indicator ID"),
    pagination: PaginationParams = Depends(get_pagination),
    db: Session = Depends(get_db),
):
    """List raw ingested files with download hashes and metadata (FR-5, FR-6)."""
    try:
        items, total = IngestionService.list_raw_files(
            db, indicator_id=indicator_id, skip=pagination.offset, limit=pagination.page_size
        )
        return PaginatedResponse.create(items, total, pagination)
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception(f"Unexpected error in list_raw_files: {exc}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc))


def _run_scraper_task(indicator: str, job_id: int) -> None:
    """Background worker task executed by FastAPI BackgroundTasks."""
    from app.config.database import SessionLocal

    db = SessionLocal()
    try:
        scraper = RbiStatisticsScraper()
        if indicator == "cpi":
            res = scraper.collect_cpi_inflation(db)
        elif indicator == "forex":
            res = scraper.collect_forex_reference_rates(db)
        elif indicator == "payments":
            res = scraper.collect_payment_systems(db)
        else:
            res = scraper.collect_all(db)

        job_status = "COMPLETED" if res.get("status") in ("SUCCESS", "COMPLETED") else "FAILED"
        records_extracted = res.get("records_extracted", 0)
        db_stats = res.get("db_stats", {})
        IngestionService.finish_job(
            db,
            job_id=job_id,
            status=job_status,
            records_extracted=records_extracted,
            records_inserted=db_stats.get("inserted", 0),
            records_updated=db_stats.get("revised", 0),
            records_skipped=db_stats.get("skipped", 0),
            error_message=res.get("error"),
            log_summary=f"Asynchronous scraper execution completed: {res.get('status')}",
        )
    except Exception as exc:
        logger.exception(f"Background scraper job {job_id} encountered an exception: {exc}")
        IngestionService.finish_job(
            db,
            job_id=job_id,
            status="FAILED",
            error_message=str(exc),
            log_summary="Background job failed with unhandled exception",
        )
    finally:
        db.close()


@router.post("/trigger-selenium", status_code=status.HTTP_200_OK)
def trigger_selenium_statistics(
    response: Response,
    background_tasks: BackgroundTasks,
    indicator: str = Query("all", pattern="^(all|cpi|forex|payments)$", description="Target indicator to collect"),
    background: bool = Query(False, description="Run ingestion as an asynchronous background task"),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """
    Trigger Selenium automation to collect official statistical data from RBI Statistics
    and store raw and processed files into data storage (FR-2, FR-4).

    If background=True, queues execution and returns HTTP 202 Accepted with job ID immediately.
    """
    try:
        indicator_code_map = {
            "cpi": "CPI_COMBINED_GENERAL",
            "forex": "USD_INR_REF_RATE",
            "payments": "UPI_MONTHLY_VOLUME",
        }
        indicator_id = None
        if indicator in indicator_code_map:
            target_ind = CatalogService.get_indicator_by_code(db, indicator_code_map[indicator])
            if target_ind:
                indicator_id = target_ind.id

        if background:
            job = IngestionService.create_job(
                db,
                IngestionJobCreate(
                    indicator_id=indicator_id,
                    job_type=f"SELENIUM_{indicator.upper()}",
                    status="RUNNING",
                    log_summary=f"Queued background Selenium scrape for {indicator}",
                ),
            )
            background_tasks.add_task(_run_scraper_task, indicator, job.id)
            response.status_code = status.HTTP_202_ACCEPTED
            return {
                "status": "ACCEPTED",
                "job_id": job.id,
                "indicator": indicator,
                "message": f"Background scraping task queued successfully for {indicator}.",
            }

        scraper = RbiStatisticsScraper()
        if indicator == "cpi":
            return scraper.collect_cpi_inflation(db)
        elif indicator == "forex":
            return scraper.collect_forex_reference_rates(db)
        elif indicator == "payments":
            return scraper.collect_payment_systems(db)
        else:
            return scraper.collect_all(db)
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception(f"Unexpected error in trigger_selenium_statistics: {exc}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc))
