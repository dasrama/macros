import hashlib
from datetime import date, datetime
from pathlib import Path
from typing import Any, Dict, Optional, Union
import dateutil.parser
from fastapi import BackgroundTasks, HTTPException, Query, Response, status
from psycopg import Connection

from app.config.database import get_connection
from app.config.logging import logger
from app.schemas import PaginationParams, ScraperJobCreate, ValueCreate
from app.services import ChartService, IndicatorService, ScraperService


# --- Pagination Dependency ---

def get_pagination(
    page: int = Query(default=1, ge=1, description="Page number starting at 1"),
    page_size: int = Query(default=50, ge=1, le=1000, description="Items per page"),
) -> PaginationParams:
    return PaginationParams(page=page, page_size=page_size)


# --- Hashing Utilities ---

def calculate_file_hash(file_path: Union[str, Path]) -> str:
    """Calculate the SHA-256 hash of a file on disk."""
    hasher = hashlib.sha256()
    path = Path(file_path)
    with path.open("rb") as f:
        while chunk := f.read(65536):
            hasher.update(chunk)
    return hasher.hexdigest()


# --- Date Utilities ---

def parse_flexible_date(date_input: Union[str, date, datetime]) -> date:
    """
    Parse a date from diverse RBI date formats such as:
    - '2026-09-01'
    - 'September 2026' or 'Sep-26' or 'Sep-2026'
    - '01-09-2026' or '01/09/2026'
    """
    if isinstance(date_input, date) and not isinstance(date_input, datetime):
        return date_input
    if isinstance(date_input, datetime):
        return date_input.date()

    date_str = str(date_input).strip()
    parsed = dateutil.parser.parse(date_str, dayfirst=True)
    return parsed.date()


# --- Route Helpers ---

def upsert_and_fetch_value(
    db: Connection,
    indicator_id: int,
    value_in: ValueCreate,
    revision_reason: Optional[str] = None,
) -> Dict[str, Any]:
    """Validate indicator_id, upsert value, and return the persisted indicator_values row."""
    if value_in.indicator_id != indicator_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Mismatched indicator_id in URL ({indicator_id}) and body ({value_in.indicator_id})",
        )
    ChartService.bulk_upsert_values(db, [value_in], revision_reason=revision_reason)
    return db.execute(
        """
        SELECT * FROM indicator_values
        WHERE indicator_id = %s AND observation_date = %s AND status = 'ACTIVE'
        """,
        (value_in.indicator_id, value_in.observation_date),
    ).fetchone()


def run_scraper_task(indicator: str, job_id: int) -> None:
    """Background worker task executed by FastAPI BackgroundTasks."""
    from app.ingestion.selenium_scraper import RbiStatisticsScraper

    with get_connection() as db:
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
            ScraperService.finish_job(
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
            ScraperService.finish_job(
                db,
                job_id=job_id,
                status="FAILED",
                error_message=str(exc),
                log_summary="Background job failed with unhandled exception",
            )


def execute_scraper(
    response: Response,
    background_tasks: BackgroundTasks,
    indicator: str,
    background: bool,
    db: Connection,
) -> Dict[str, Any]:
    """Dispatch Selenium scraper synchronously or queue it as a background task."""
    indicator_code_map = {
        "cpi": "CPI_COMBINED_GENERAL",
        "forex": "USD_INR_REF_RATE",
        "payments": "UPI_MONTHLY_VOLUME",
    }
    indicator_id = None
    if indicator in indicator_code_map:
        target_ind = IndicatorService.get_indicator_by_code(db, indicator_code_map[indicator])
        if target_ind:
            indicator_id = target_ind["id"]

    if background:
        job = ScraperService.create_job(
            db,
            ScraperJobCreate(
                indicator_id=indicator_id,
                job_type=f"SELENIUM_{indicator.upper()}",
                status="RUNNING",
                log_summary=f"Queued background Selenium scrape for {indicator}",
            ),
        )
        background_tasks.add_task(run_scraper_task, indicator, job["id"])
        response.status_code = status.HTTP_202_ACCEPTED
        return {
            "status": "ACCEPTED",
            "job_id": job["id"],
            "indicator": indicator,
            "message": f"Background scraping task queued successfully for {indicator}.",
        }

    from app.ingestion.selenium_scraper import RbiStatisticsScraper

    scraper = RbiStatisticsScraper()
    if indicator == "cpi":
        return scraper.collect_cpi_inflation(db)
    elif indicator == "forex":
        return scraper.collect_forex_reference_rates(db)
    elif indicator == "payments":
        return scraper.collect_payment_systems(db)
    else:
        return scraper.collect_all(db)
