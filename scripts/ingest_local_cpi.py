import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config.database import get_connection
from app.config.logging import logger
from app.schemas.charts import CpiComponentCreate, ValueCreate
from app.schemas.scraper import DownloadedFileCreate
from app.scraper.selenium_scraper import RbiStatisticsScraper
from app.services.charts import ChartService
from app.services.indicators import IndicatorService
from app.utils.common import calculate_file_hash

DEFAULT_CPI_RAW_DIR = Path(__file__).resolve().parent.parent / "data" / "raw" / "cpi-combined-general"


def find_latest_cpi_excel(raw_dir: Path) -> Path:
    """Return the most recently modified .xlsx file under the raw CPI directory."""
    candidates = [
        p for p in raw_dir.rglob("*.xlsx")
        if p.is_file() and not p.name.startswith("~$")
    ]
    if not candidates:
        raise FileNotFoundError(f"No .xlsx files found under {raw_dir}")
    return max(candidates, key=lambda p: p.stat().st_mtime)


def ingest_local_cpi(file_path: Path) -> dict:
    """Parse a local CPI Excel workbook and upsert headline values and components into Neon."""
    if not file_path.exists():
        raise FileNotFoundError(f"CPI Excel file not found: {file_path}")

    scraper = RbiStatisticsScraper()
    parsed = scraper._parse_cpi_workbook(file_path)
    headline_series = parsed.get("headline_series", [])
    components = parsed.get("components", [])

    if not headline_series:
        raise ValueError(f"No headline CPI records extracted from {file_path}")

    file_hash = calculate_file_hash(file_path)
    file_size = file_path.stat().st_size

    with get_connection() as db:
        indicator = IndicatorService.get_indicator_by_code(db, "CPI_COMBINED_GENERAL")
        if not indicator:
            raise RuntimeError(
                "Indicator 'CPI_COMBINED_GENERAL' not found. Run 'python scripts/seed_database.py' first."
            )

        downloaded_file = scraper._get_or_create_downloaded_file(
            db,
            file_hash,
            DownloadedFileCreate(
                source_id=indicator["source_id"],
                indicator_id=indicator["id"],
                source_url=scraper.BULLETIN_URL,
                file_path=str(file_path),
                file_name=file_path.name,
                file_format="XLSX",
                file_size_bytes=file_size,
                file_hash=file_hash,
                status="PROCESSED",
                metadata_json={"ingestion_mode": "local_excel"},
            ),
        )

        cpi_value_records = [
            ValueCreate(
                indicator_id=indicator["id"],
                downloaded_file_id=downloaded_file["id"],
                value_date=point["date"],
                value=point["value"],
                units=indicator.get("units") or "Index (2024=100)",
                yoy_change_pct=point.get("yoy_change_pct"),
                is_provisional=point.get("is_provisional", False),
            )
            for point in headline_series
        ]
        upsert_summary = ChartService.bulk_upsert_values(
            db,
            cpi_value_records,
            revision_reason="Local CPI Excel ingestion",
            ingestion_source="local_excel",
        )

        component_payloads = [
            CpiComponentCreate(
                indicator_id=indicator["id"],
                downloaded_file_id=downloaded_file["id"],
                component_name=comp["Division"],
                basket_weight=comp["Weight"],
                month_date=comp["Date"],
                cpi_index=comp.get("Index Value"),
                yoy_inflation_pct=comp.get("YoY Inflation"),
                is_provisional=comp.get("Provisional", False),
            )
            for comp in components
        ]
        components_upserted = ChartService.bulk_upsert_cpi_components(db, component_payloads)

    summary = {
        "file": str(file_path),
        "downloaded_file_id": downloaded_file["id"],
        "headline_extracted": len(headline_series),
        "inserted": upsert_summary["inserted"],
        "revised": upsert_summary["revised"],
        "skipped": upsert_summary["skipped"],
        "components_upserted": components_upserted,
    }
    logger.info(f"Local CPI ingestion complete: {summary}")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest local RBI CPI Excel data into Neon PostgreSQL.")
    parser.add_argument(
        "--file",
        type=Path,
        default=None,
        help="Path to a local CPI .xlsx file (defaults to newest file under data/raw/cpi-combined-general/)",
    )
    args = parser.parse_args()

    target_file = args.file or find_latest_cpi_excel(DEFAULT_CPI_RAW_DIR)
    result = ingest_local_cpi(target_file)
    print(f"CPI ingestion result: {result}")


if __name__ == "__main__":
    main()
