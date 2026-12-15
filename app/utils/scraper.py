from typing import Any, Dict
from fastapi import BackgroundTasks, Response, status
from psycopg import Connection

from app.config.database import get_connection
from app.config.logging import logger
from app.schemas.scraper import ScraperJobCreate
from app.services.indicators import IndicatorService
from app.services.scraper import ScraperService


def run_scraper_task(indicator: str, job_id: int) -> None:
    """Background worker task executed by FastAPI BackgroundTasks."""
    from app.scraper.selenium_scraper import RbiStatisticsScraper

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
    from app.scraper.selenium_scraper import RbiStatisticsScraper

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

    scraper = RbiStatisticsScraper()
    if indicator == "cpi":
        return scraper.collect_cpi_inflation(db)
    elif indicator == "forex":
        return scraper.collect_forex_reference_rates(db)
    elif indicator == "payments":
        return scraper.collect_payment_systems(db)
    else:
        return scraper.collect_all(db)
