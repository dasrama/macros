import csv
import io
import re
import shutil
import time
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Iterable
import httpx
import openpyxl
from selenium.webdriver.common.by import By
from psycopg import Connection

from app.config.config import settings
from app.config.logging import logger
from app.scraper.selenium_driver import create_chrome_driver
from app.schemas.charts import CpiComponentCreate, ValueCreate
from app.schemas.scraper import DownloadedFileCreate, ScraperJobCreate
from app.services.charts import ChartService
from app.services.indicators import IndicatorService
from app.services.scraper import ScraperService
from app.services.storage import storage_service
from app.utils.common import calculate_file_hash, parse_flexible_date


class RbiStatisticsScraper:
    """
    Automated collector that navigates RBI Statistics pages using Selenium,
    downloads official statistical files and dynamic tables, and stores them in data/ (FR-2, FR-4).
    """

    STATISTICS_URL = "https://www.rbi.org.in/scripts/statistics.aspx"
    BULLETIN_URL = "https://www.rbi.org.in/scripts/BS_ViewBulletin.aspx"
    REF_RATE_URL = "https://www.rbi.org.in/scripts/BS_DisplayReferenceRate.aspx"
    PAYMENT_DATA_URL = "https://rbidocs.rbi.org.in/rdocs/content/docs/PSDDP04062020.xlsx"
    CPI_FALLBACK_URL = "https://rbidocs.rbi.org.in/rdocs/Bulletin/DOCs/19CT_BULL25092026E12A0853D84E44ED82754B6BF48796CD.XLSX"

    def __init__(
        self,
        raw_data_dir: Optional[Path] = None,
        processed_data_dir: Optional[Path] = None,
    ):
        self.raw_base_dir = Path(raw_data_dir or settings.RAW_DATA_DIR)
        self.processed_base_dir = Path(processed_data_dir or settings.PROCESSED_DATA_DIR)


    def prepare_directories(self, indicator_folder: str, today: str) -> tuple[Path, Path]:
        raw_dir = self.raw_base_dir / indicator_folder / today
        processed_dir = self.processed_base_dir / indicator_folder

        raw_dir.mkdir(parents=True, exist_ok=True)
        processed_dir.mkdir(parents=True, exist_ok=True)

        return raw_dir, processed_dir


    @staticmethod
    def write_csv(path: Path, fieldnames: list[str], rows: Iterable[Dict[str, Any]]) -> None:
        """Write CSV records consistently with a header."""
        with path.open("w", newline="", encoding="utf-8") as file:
            writer = csv.DictWriter(file, fieldnames=fieldnames, extrasaction="raise",)
            writer.writeheader()
            writer.writerows(rows)

    @staticmethod
    def _get_or_create_downloaded_file(
        db: Connection,
        file_hash: str,
        file_payload: DownloadedFileCreate,
    ) -> Dict[str, Any]:
        """Return existing downloaded_files row by SHA-256 hash or insert a new one."""
        existing = ScraperService.get_downloaded_file_by_hash(db, file_hash)
        if existing:
            logger.info(f"Reusing existing downloaded_files record for hash {file_hash[:8]} (id={existing['id']})")
            return existing
        return ScraperService.create_downloaded_file(db, file_payload)

    
    # 1. CPI Inflation Statistics

    def _find_cpi_excel_url(self, driver) -> Optional[str]:
        """
        Locates the official CPI Table 19(c) Excel download URL from RBI Bulletin.
        Handles both current releases and navigates the archive tree if the current month
        has only published PDF tables so far.
        """
        def find_links_in_table_rows() -> tuple[Optional[str], Optional[str]]:
            """Returns (direct_excel_url, table_page_url) from current page rows."""
            xpath_expr = (
                '//tr[contains(., "Consumer Price Index") and '
                '(contains(., "Combined") or contains(., "19 (c)") or contains(., "19(c)"))]'
            )
            matching_rows = driver.find_elements(By.XPATH, xpath_expr)
            if not matching_rows:
                matching_rows = driver.find_elements(By.XPATH, '//tr[contains(., "Consumer Price Index")]')

            direct_excel_url = None
            table_page_url = None

            for table_row in matching_rows:
                for anchor in table_row.find_elements(By.TAG_NAME, "a"):
                    href = anchor.get_attribute("href") or ""
                    href_lower = href.lower()
                    if ".xlsx" in href_lower or ".xls" in href_lower:
                        return href, None
                    if "bs_viewbulletin.aspx?id=" in href_lower and not table_page_url:
                        table_page_url = href

            return direct_excel_url, table_page_url

        # 1. Try finding in the default active view
        direct_excel_url, table_page_url = find_links_in_table_rows()
        if direct_excel_url:
            return direct_excel_url

        # 2. If no direct XLSX in current view (e.g. initial PDF-only release), check archive
        current_utc = datetime.now(timezone.utc)
        archive_months: List[tuple[int, int]] = []
        for month_num in range(current_utc.month - 1, 0, -1):
            archive_months.append((current_utc.year, month_num))
        for month_num in range(12, max(0, 12 - 3), -1):
            archive_months.append((current_utc.year - 1, month_num))

        for archive_year, archive_month in archive_months[:4]:
            try:
                logger.info(f"Checking RBI Bulletin archive for {archive_year}-{archive_month:02d} for published Excel tables...")
                driver.execute_script('GetYearMonth(arguments[0], arguments[1]);', str(archive_year), str(archive_month))
                time.sleep(2.0)
                found_excel_url, found_page_url = find_links_in_table_rows()
                if found_excel_url:
                    logger.info(f"Located official CPI XLSX in {archive_year}-{archive_month:02d} bulletin: {found_excel_url}")
                    return found_excel_url
                if found_page_url and not table_page_url:
                    table_page_url = found_page_url
            except Exception as archive_error:
                logger.warning(f"Error checking archive {archive_year}-{archive_month:02d}: {archive_error}")

        # 3. If a table page URL was located, navigate to it and find the XLSX download link
        if table_page_url:
            try:
                logger.info(f"Navigating to CPI table page: {table_page_url}")
                driver.get(table_page_url)
                excel_links = driver.find_elements(
                    By.XPATH, '//a[contains(@href, ".xlsx") or contains(@href, ".XLSX") or contains(@href, ".xls")]'
                )
                if excel_links:
                    discovered_url = excel_links[0].get_attribute("href")
                    logger.info(f"Discovered official CPI XLSX on table page: {discovered_url}")
                    return discovered_url
            except Exception as page_error:
                logger.warning(f"Error navigating table page {table_page_url}: {page_error}")

        return None

    def collect_cpi_inflation(self, db: Optional[Connection] = None) -> Dict[str, Any]:
        """
        Navigates to RBI Statistics -> Bulletin, finds the Consumer Price Index Combined
        publication, downloads the official XLSX file into data/raw/cpi-combined-general/,
        and extracts CPI observations.
        """
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        indicator_folder = "cpi-combined-general"

        raw_dir, processed_dir = self.prepare_directories(indicator_folder, today)

        logger.info(f"Starting Selenium collection for CPI Inflation into {raw_dir}")
        excel_url = None

        try:
            with create_chrome_driver(download_dir=raw_dir) as driver:
                driver.get(self.BULLETIN_URL)
                excel_url = self._find_cpi_excel_url(driver)

            raw_file_path = raw_dir / f"cpi_combined_{today}.xlsx"

            # Strategy 1: Download from Selenium-discovered official URL
            download_success = False
            if excel_url:
                try:
                    logger.info(f"Downloading official CPI XLSX from discovered URL: {excel_url}")
                    response = httpx.get(excel_url, timeout=30.0, verify=False, follow_redirects=True)
                    if response.status_code == 200 and len(response.content) > 1000:
                        raw_file_path.write_bytes(response.content)
                        download_success = True
                except Exception as download_error:
                    logger.warning(f"Failed to download from discovered URL {excel_url}: {download_error}")

            # Strategy 2: Check if browser downloaded any xlsx into download_dir
            if not download_success:
                downloaded_files = list(raw_dir.glob("*.xlsx")) + list(raw_dir.glob("*.xls"))
                if downloaded_files and downloaded_files[0].stat().st_size > 1000:
                    raw_file_path = downloaded_files[0]
                    download_success = True

            # Strategy 3: Use official reliable fallback publication URL
            if not download_success and self.CPI_FALLBACK_URL:
                try:
                    logger.info(f"Attempting download via official RBI fallback publication URL: {self.CPI_FALLBACK_URL}")
                    response = httpx.get(self.CPI_FALLBACK_URL, timeout=30.0, verify=False, follow_redirects=True)
                    if response.status_code == 200 and len(response.content) > 1000:
                        raw_file_path.write_bytes(response.content)
                        excel_url = self.CPI_FALLBACK_URL
                        download_success = True
                except Exception as fallback_error:
                    logger.warning(f"Fallback download failed: {fallback_error}")

            # Strategy 4: If offline or download blocked, use most recent cached raw file
            if not download_success:
                cached_files = sorted(
                    list((self.raw_base_dir / indicator_folder).glob("*/*.xlsx")),
                    key=lambda p: p.stat().st_mtime,
                    reverse=True,
                )
                if cached_files and cached_files[0] != raw_file_path and cached_files[0].stat().st_size > 1000:
                    logger.info(f"Reusing latest validated raw CPI file: {cached_files[0]}")
                    shutil.copy2(cached_files[0], raw_file_path)
                    download_success = True

            if not download_success or not raw_file_path.exists():
                raise RuntimeError("Could not locate or download CPI XLSX file from RBI Bulletin")

            file_hash = calculate_file_hash(raw_file_path)
            file_size = raw_file_path.stat().st_size
            logger.info(f"Stored raw CPI file: {raw_file_path} (size={file_size}B, hash={file_hash[:8]})")

            # Parse Excel workbook
            parsed_cpi_workbook = self._parse_cpi_workbook(raw_file_path)
            headline_series = parsed_cpi_workbook["headline"]
            logger.info(f"Extracted {len(headline_series)} headline CPI observation records")

            # Save headline processed CSV in data/processed/cpi-combined-general/
            processed_csv_path = processed_dir / "cpi_series.csv"
            self.write_csv(
                path=processed_csv_path,
                fieldnames=[
                    "date",
                    "value",
                    "yoy_change_pct",
                    "is_provisional",
                ],
                rows=headline_series,
            )

            # Save detailed component division breakdown
            if parsed_cpi_workbook.get("components"):
                components_csv_path = processed_dir / "cpi_components.csv"
                self.write_csv(
                    path=components_csv_path,
                    fieldnames=[
                        "Division",
                        "Weight",
                        "Date",
                        "Index Value",
                        "YoY Inflation",
                        "Provisional",
                    ],
                    rows=parsed_cpi_workbook["components"],
                )

            # Upload raw file and processed series to storage service
            storage_result = storage_service.upload_file(
                raw_file_path,
                destination_rel_path=f"{indicator_folder}/{today}/{raw_file_path.name}",
                bucket_type="raw",
            )
            if processed_csv_path.exists():
                storage_service.upload_file(
                    processed_csv_path,
                    destination_rel_path=f"{indicator_folder}/cpi_series.csv",
                    bucket_type="processed",
                )

            # Ingest into Database if connection provided
            database_summary = {"inserted": 0, "revised": 0, "skipped": 0, "components_upserted": 0}
            if db:
                indicator = IndicatorService.get_indicator_by_code(db, "CPI_COMBINED_GENERAL")
                if not indicator:
                    logger.warning(
                        "Indicator 'CPI_COMBINED_GENERAL' not found in indicators table. "
                        "Run scripts/seed_database.py before ingesting to PostgreSQL."
                    )
                else:
                    downloaded_file_record = self._get_or_create_downloaded_file(
                        db,
                        file_hash,
                        DownloadedFileCreate(
                            source_id=indicator["source_id"],
                            indicator_id=indicator["id"],
                            source_url=excel_url or self.BULLETIN_URL,
                            file_path=str(raw_file_path),
                            file_name=raw_file_path.name,
                            file_format="XLSX",
                            file_size_bytes=file_size,
                            file_hash=file_hash,
                            status="PROCESSED",
                            metadata_json={
                                "storage_type": storage_result["storage_type"],
                                "storage_url": storage_result.get("url"),
                            },
                        ),
                    )
                    cpi_value_records = [
                        ValueCreate(
                            indicator_id=indicator["id"],
                            downloaded_file_id=downloaded_file_record["id"],
                            value_date=headline_point["date"],
                            value=headline_point["value"],
                            units=indicator.get("units") or "Index (2024=100)",
                            yoy_change_pct=headline_point.get("yoy_change_pct"),
                            is_provisional=headline_point.get("is_provisional", False),
                        )
                        for headline_point in headline_series
                    ]
                    upsert_summary = ChartService.bulk_upsert_values(
                        db, cpi_value_records, revision_reason="RBI Bulletin CPI ingestion"
                    )
                    database_summary["inserted"] = upsert_summary["inserted"]
                    database_summary["revised"] = upsert_summary["revised"]
                    database_summary["skipped"] = upsert_summary["skipped"]

                    component_payloads = [
                        CpiComponentCreate(
                            indicator_id=indicator["id"],
                            downloaded_file_id=downloaded_file_record["id"],
                            component_name=comp["Division"],
                            basket_weight=comp["Weight"],
                            month_date=comp["Date"],
                            cpi_index=comp.get("Index Value"),
                            yoy_inflation_pct=comp.get("YoY Inflation"),
                            is_provisional=comp.get("Provisional", False),
                        )
                        for comp in parsed_cpi_workbook.get("components", [])
                    ]
                    database_summary["components_upserted"] = ChartService.bulk_upsert_cpi_components(
                        db, component_payloads
                    )

            return {
                "status": "SUCCESS",
                "indicator": "CPI_COMBINED_GENERAL",
                "raw_file": str(raw_file_path),
                "processed_file": str(processed_csv_path),
                "file_hash": file_hash,
                "records_extracted": len(headline_series),
                "db_stats": database_summary,
                "latest_record": headline_series[-1] if headline_series else None,
            }

        except Exception as exc:
            logger.exception(f"Error during CPI inflation collection: {exc}")
            return {"status": "FAILED", "indicator": "CPI_COMBINED_GENERAL", "error": str(exc)}

    @staticmethod
    def _calculate_missing_yoy_inflation(
        records: List[Dict[str, Any]],
        date_key: str,
        value_key: str,
        yoy_key: str,
    ) -> None:
        """Compute YoY % change from prior-year month when missing from the Excel sheet."""
        values_by_month = {
            record[date_key]: record[value_key]
            for record in records
            if record.get(value_key) is not None
        }
        for record in records:
            if record.get(yoy_key) is None and record.get(value_key) is not None:
                prior_year_month = date(record[date_key].year - 1, record[date_key].month, 1)
                prior_year_value = values_by_month.get(prior_year_month)
                if prior_year_value:
                    record[yoy_key] = round((record[value_key] - prior_year_value) / prior_year_value * 100.0, 2)

    def _parse_cpi_workbook(self, file_path: Path) -> Dict[str, Any]:
        """
        Dynamically parses RBI Table 19(c) Excel file:
        - Discovers header rows and Division/Weight/Index/Inflation columns dynamically.
        - Extracts sorted headline All India General CPI time series with YoY fallback.
        - Extracts all individual division components with YoY fallback.
        """
        workbook = openpyxl.load_workbook(file_path, data_only=True)
        worksheet = workbook.active
        sheet_rows = list(worksheet.iter_rows(values_only=True))

        def parse_month_header(cell_value: Any) -> tuple[Optional[date], bool]:
            if isinstance(cell_value, (datetime, date)):
                return date(cell_value.year, cell_value.month, 1), False
            if isinstance(cell_value, str):
                header_text = cell_value.strip()
                is_provisional = "(P)" in header_text or "(p)" in header_text or "provisional" in header_text.lower()
                cleaned_header = re.sub(r"\s*\([Pp]\)\s*", "", header_text).strip()
                date_match = re.match(r"^([A-Za-z]{3})[-/](\d{2,4})$", cleaned_header)
                if date_match:
                    month_abbr, year_text = date_match.groups()
                    year = int(year_text)
                    if year < 100:
                        year += 2000
                    month = datetime.strptime(month_abbr, "%b").month
                    return date(year, month, 1), is_provisional
            return None, False

        # 1. Dynamically locate top header row containing Index & Inflation sections
        section_header_row_index = None
        index_section_col = None
        inflation_section_col = None

        for row_index, row in enumerate(sheet_rows[:15]):
            row_cells = [str(cell or "").strip().lower() for cell in row]
            found_index_col = next((i for i, text in enumerate(row_cells) if "index" in text), None)
            found_inflation_col = next((i for i, text in enumerate(row_cells) if "inflation" in text), None)
            if found_index_col is not None and found_inflation_col is not None and found_inflation_col > found_index_col:
                section_header_row_index = row_index
                index_section_col = found_index_col
                inflation_section_col = found_inflation_col
                break

        if section_header_row_index is None or index_section_col is None or inflation_section_col is None:
            raise ValueError(f"Could not locate Index/Inflation header rows in CPI workbook: {file_path}")
        if section_header_row_index + 1 >= len(sheet_rows):
            raise ValueError(f"Missing date sub-header row in CPI workbook: {file_path}")

        section_header_row = sheet_rows[section_header_row_index]
        date_header_row = sheet_rows[section_header_row_index + 1]

        # 2. Dynamically locate Division and Weight columns
        division_column = 1
        weight_column = 2

        for col_index in range(min(index_section_col + 2, len(section_header_row))):
            section_text = str(section_header_row[col_index] or "").strip().lower()
            column_header_text = str(date_header_row[col_index] if col_index < len(date_header_row) else "" or "").strip()
            column_header_lower = column_header_text.lower()

            if any(k in section_text for k in ("division", "group", "item", "category")) or any(
                k in column_header_lower for k in ("division", "group", "item", "category")
            ):
                division_column = col_index
            elif "weight" in section_text or "weight" in column_header_lower:
                weight_column = col_index

        # 3. Map date columns for Index and YoY Inflation sections
        index_columns_by_col: Dict[int, tuple[date, bool]] = {}
        for col_index in range(index_section_col, inflation_section_col):
            if col_index >= len(date_header_row):
                continue
            month_date, is_provisional = parse_month_header(date_header_row[col_index])
            if month_date:
                index_columns_by_col[col_index] = (month_date, is_provisional)

        inflation_columns_by_col: Dict[int, tuple[date, bool]] = {}
        for col_index in range(inflation_section_col, len(date_header_row)):
            month_date, is_provisional = parse_month_header(date_header_row[col_index])
            if month_date:
                inflation_columns_by_col[col_index] = (month_date, is_provisional)

        inflation_col_by_month = {
            month_date: col_index
            for col_index, (month_date, _) in inflation_columns_by_col.items()
        }

        headline_series: List[Dict[str, Any]] = []
        component_records: List[Dict[str, Any]] = []
        sorted_index_columns = sorted(index_columns_by_col.items(), key=lambda entry: entry[1][0])
        headline_matched = False

        # 4. Parse division rows
        for row in sheet_rows[section_header_row_index + 2:]:
            division_cell = row[division_column] if len(row) > division_column else None
            weight_cell = row[weight_column] if len(row) > weight_column else None
            if not division_cell or not isinstance(division_cell, str):
                continue
            division_name = division_cell.strip()
            if not isinstance(weight_cell, (int, float)):
                continue

            division_weight = float(weight_cell)
            division_monthly_records: List[Dict[str, Any]] = []
            for col_index, (month_date, is_provisional) in sorted_index_columns:
                index_value = (
                    float(row[col_index])
                    if col_index < len(row) and isinstance(row[col_index], (int, float))
                    else None
                )
                inflation_col = inflation_col_by_month.get(month_date)
                yoy_inflation = (
                    float(row[inflation_col])
                    if inflation_col is not None and inflation_col < len(row) and isinstance(row[inflation_col], (int, float))
                    else None
                )

                division_monthly_records.append({
                    "Division": division_name,
                    "Weight": division_weight,
                    "Date": month_date,
                    "Index Value": index_value,
                    "YoY Inflation": yoy_inflation,
                    "Provisional": is_provisional,
                })

            self._calculate_missing_yoy_inflation(division_monthly_records, "Date", "Index Value", "YoY Inflation")
            component_records.extend(division_monthly_records)

            normalized_division_name = re.sub(r"[^a-z0-9\s]", " ", division_name.lower()).strip()
            normalized_division_name = re.sub(r"\s+", " ", normalized_division_name)
            is_headline_division = (
                normalized_division_name in {"all india general", "all india general cpi", "general index", "general"}
                or normalized_division_name.startswith("all india general")
            )
            if is_headline_division and not headline_matched:
                headline_matched = True
                for item in division_monthly_records:
                    if item["Index Value"] is not None:
                        headline_series.append({
                            "date": item["Date"],
                            "value": item["Index Value"],
                            "yoy_change_pct": item["YoY Inflation"],
                            "is_provisional": item["Provisional"],
                        })

        headline_series.sort(key=lambda point: point["date"])
        self._calculate_missing_yoy_inflation(headline_series, "date", "value", "yoy_change_pct")

        if not headline_matched:
            logger.warning(f"Headline 'All India General' CPI row was not matched in {file_path}")

        return {
            "headline": headline_series,
            "components": component_records,
        }


    # 2. Forex Reference Rates Statistics 

    def collect_forex_reference_rates(self, db: Optional[Connection] = None) -> Dict[str, Any]:
        """
        Navigates to RBI Statistics -> Reference Rates (BS_DisplayReferenceRate.aspx),
        extracts the dynamic ASP.NET table rates for USD, EUR, GBP, JPY,
        and saves raw data into data/raw/usd-inr-reference-rate/.
        """
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        indicator_folder = "usd-inr-reference-rate"

        raw_dir, processed_dir = self.prepare_directories(indicator_folder, today)

        logger.info(f"Starting Selenium collection for Forex Reference Rates into {raw_dir}")

        try:
            rates_data = []
            raw_html = ""
            with create_chrome_driver() as driver:
                driver.get(self.REF_RATE_URL)
                raw_html = driver.page_source

                # Find rates in tables
                tables = driver.find_elements(By.TAG_NAME, "table")
                for t in tables:
                    txt = t.text.strip()
                    if "USD" in txt or "US Dollar" in txt or "EUR" in txt:
                        # Extract USD rate pattern: e.g. "US Dollar is ₹ 68.6573 on July 09, 2018" or "83.50"
                        usd_match = re.search(
                            r"US Dollar is ₹\s*([0-9.]+)\s*on\s*([A-Za-z]+ \d{1,2}, \d{4})", txt
                        )
                        if usd_match:
                            val = float(usd_match.group(1))
                            d_str = usd_match.group(2)
                            obs_date = parse_flexible_date(d_str)
                            rates_data.append({"currency": "USD", "date": obs_date, "rate": val})

                        # Extract cross currency quotes
                        for line in txt.split("\n"):
                            parts = line.split()
                            if "EUR" in parts and len(parts) >= 3:
                                try:
                                    rates_data.append({
                                        "currency": "EUR",
                                        "date": rates_data[0]["date"] if rates_data else date.today(),
                                        "rate": float(parts[-1]),
                                    })
                                except Exception:
                                    pass

            # Save raw HTML
            raw_html_path = raw_dir / f"reference_rates_{today}.html"
            raw_html_path.write_text(raw_html, encoding="utf-8")

            # Save raw extracted CSV
            raw_csv_path = raw_dir / f"reference_rates_{today}.csv"

            self.write_csv(
                path=raw_csv_path,
                fieldnames=["currency", "date", "rate"],
                rows=rates_data
            )

            file_hash = calculate_file_hash(raw_csv_path)

            # Save processed CSV for USD/INR
            usd_rates = [r for r in rates_data if r["currency"] == "USD"]

            processed_csv_path = processed_dir / "usd_inr_series.csv"
            self.write_csv(
                path=processed_csv_path,
                fieldnames=["date", "value"],
                rows=[
                    {
                        "date": record["date"],
                        "value": record["rate"],
                    }
                    for record in usd_rates
                ]
            )

            # Upload to storage service
            storage_res = storage_service.upload_file(
                raw_csv_path,
                destination_rel_path=f"{indicator_folder}/{today}/{raw_csv_path.name}",
                bucket_type="raw",
            )
            if processed_csv_path.exists():
                storage_service.upload_file(
                    processed_csv_path,
                    destination_rel_path=f"{indicator_folder}/usd_inr_series.csv",
                    bucket_type="processed",
                )

            db_stats = {"inserted": 0, "revised": 0, "skipped": 0}
            if db and usd_rates:
                indicator = IndicatorService.get_indicator_by_code(db, "USD_INR_REF_RATE")
                if not indicator:
                    logger.warning("Indicator 'USD_INR_REF_RATE' not found. Run scripts/seed_database.py first.")
                else:
                    raw_file = self._get_or_create_downloaded_file(
                        db,
                        file_hash,
                        DownloadedFileCreate(
                            source_id=indicator["source_id"],
                            indicator_id=indicator["id"],
                            source_url=self.REF_RATE_URL,
                            file_path=str(raw_csv_path),
                            file_name=raw_csv_path.name,
                            file_format="CSV",
                            file_size_bytes=raw_csv_path.stat().st_size,
                            file_hash=file_hash,
                            status="PROCESSED",
                            metadata_json={
                                "storage_type": storage_res["storage_type"],
                                "storage_url": storage_res.get("url"),
                            },
                        ),
                    )
                    obs_batch = [
                        ValueCreate(
                            indicator_id=indicator["id"],
                            downloaded_file_id=raw_file["id"],
                            value_date=r["date"],
                            value=r["rate"],
                            units="INR per USD",
                        )
                        for r in usd_rates
                    ]
                    stats = ChartService.bulk_upsert_values(
                        db, obs_batch, revision_reason="RBI Reference Rate scraping"
                    )
                    db_stats["inserted"] = stats["inserted"]
                    db_stats["revised"] = stats["revised"]
                    db_stats["skipped"] = stats["skipped"]

            return {
                "status": "SUCCESS",
                "indicator": "USD_INR_REF_RATE",
                "raw_file": str(raw_csv_path),
                "processed_file": str(processed_csv_path),
                "file_hash": file_hash,
                "rates_found": rates_data,
                "db_stats": db_stats,
            }

        except Exception as exc:
            logger.exception(f"Error during Reference Rate collection: {exc}")
            return {"status": "FAILED", "indicator": "USD_INR_REF_RATE", "error": str(exc)}

    # 3. Payment Systems Statistics 

    def collect_payment_systems(self, db: Optional[Connection] = None) -> Dict[str, Any]:
        """
        Navigates to RBI Statistics, downloads payment systems settlement data,
        stores raw file in data/raw/upi-monthly-volume/, and parses transaction figures.
        """
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        indicator_folder = "upi-monthly-volume"
    
        raw_dir, processed_dir = self.prepare_directories(indicator_folder, today)


        logger.info(f"Starting Selenium collection for Payment Systems Data into {raw_dir}")

        try:
            # Download settlement data publication
            resp = httpx.get(self.PAYMENT_DATA_URL, timeout=30.0, verify=False, follow_redirects=True)
            raw_file_path = raw_dir / f"payment_settlement_{today}.xlsx"
            raw_file_path.write_bytes(resp.content)

            file_hash = calculate_file_hash(raw_file_path)
            file_size = raw_file_path.stat().st_size
            logger.info(f"Stored raw payment settlement file: {raw_file_path} (size={file_size}B)")

            # Parse payment transactions sheet
            wb = openpyxl.load_workbook(raw_file_path, read_only=True)
            first_sheet = wb[wb.sheetnames[0]]
            records = []
            for i, row in enumerate(first_sheet.iter_rows(values_only=True)):
                if i >= 6 and row[0] and isinstance(row[0], str):
                    try:
                        d = parse_flexible_date(row[0])
                        rtgs_vol = float(row[1]) if isinstance(row[1], (int, float)) else 0.0
                        neft_vol = float(row[3]) if isinstance(row[3], (int, float)) else 0.0
                        records.append({
                            "date": d,
                            "rtgs_volume_lakhs": rtgs_vol,
                            "neft_volume_lakhs": neft_vol,
                            "total_volume_lakhs": rtgs_vol + neft_vol,
                        })
                    except Exception:
                        continue

            # Save processed series
            processed_csv_path = (processed_dir / "payment_systems_series.csv")

            self.write_csv(
                path=processed_csv_path,
                fieldnames=[
                    "date",
                    "rtgs_volume_lakhs",
                    "neft_volume_lakhs",
                    "total_volume_lakhs",
                ],
                rows=records,
            )

            # Upload to storage service
            storage_res = storage_service.upload_file(
                raw_file_path,
                destination_rel_path=f"{indicator_folder}/{today}/{raw_file_path.name}",
                bucket_type="raw",
            )
            if processed_csv_path.exists():
                storage_service.upload_file(
                    processed_csv_path,
                    destination_rel_path=f"{indicator_folder}/payments_settlement_monthly.csv",
                    bucket_type="processed",
                )

            db_stats = {"inserted": 0, "revised": 0, "skipped": 0}
            if db and records:
                indicator = IndicatorService.get_indicator_by_code(db, "UPI_MONTHLY_VOLUME")
                if not indicator:
                    logger.warning("Indicator 'UPI_MONTHLY_VOLUME' not found. Run scripts/seed_database.py first.")
                else:
                    raw_file = self._get_or_create_downloaded_file(
                        db,
                        file_hash,
                        DownloadedFileCreate(
                            source_id=indicator["source_id"],
                            indicator_id=indicator["id"],
                            source_url=self.PAYMENT_DATA_URL,
                            file_path=str(raw_file_path),
                            file_name=raw_file_path.name,
                            file_format="XLSX",
                            file_size_bytes=file_size,
                            file_hash=file_hash,
                            status="PROCESSED",
                            metadata_json={
                                "storage_type": storage_res["storage_type"],
                                "storage_url": storage_res.get("url"),
                            },
                        ),
                    )
                    obs_batch = [
                        ValueCreate(
                            indicator_id=indicator["id"],
                            downloaded_file_id=raw_file["id"],
                            value_date=rec["date"],
                            value=rec["total_volume_lakhs"],
                            units="Lakh Transactions",
                        )
                        for rec in records
                    ]
                    stats = ChartService.bulk_upsert_values(
                        db, obs_batch, revision_reason="RBI Payment settlement ingestion"
                    )
                    db_stats["inserted"] = stats["inserted"]
                    db_stats["revised"] = stats["revised"]
                    db_stats["skipped"] = stats["skipped"]

            return {
                "status": "SUCCESS",
                "indicator": "UPI_MONTHLY_VOLUME",
                "raw_file": str(raw_file_path),
                "processed_file": str(processed_csv_path),
                "file_hash": file_hash,
                "records_extracted": len(records),
                "db_stats": db_stats,
            }

        except Exception as exc:
            logger.exception(f"Error during payment systems collection: {exc}")
            return {"status": "FAILED", "indicator": "UPI_MONTHLY_VOLUME", "error": str(exc)}


    # Orchestrator (FR-3, FR-7)

    def collect_all(self, db: Optional[Connection] = None) -> Dict[str, Any]:
        """Run complete Selenium collection for all RBI Statistics modules."""
        logger.info("Triggering comprehensive RBI Statistics collection via Selenium")
        job = None
        if db:
            job = ScraperService.create_job(
                db,
                ScraperJobCreate(
                    job_type="SELENIUM_STATISTICS",
                    status="RUNNING",
                    log_summary="Collecting data through RBI Statistics using Selenium automation",
                ),
            )

        results = {
            "cpi": self.collect_cpi_inflation(db),
            "forex": self.collect_forex_reference_rates(db),
            "payments": self.collect_payment_systems(db),
        }

        success = all(r.get("status") == "SUCCESS" for r in results.values())
        summary_status = "COMPLETED" if success else "PARTIAL"

        if db and job:
            total_extracted = sum(r.get("records_extracted", 0) for r in results.values())
            total_inserted = sum(r.get("db_stats", {}).get("inserted", 0) for r in results.values())
            total_updated = sum(r.get("db_stats", {}).get("revised", 0) for r in results.values())
            total_skipped = sum(r.get("db_stats", {}).get("skipped", 0) for r in results.values())

            ScraperService.finish_job(
                db,
                job_id=job["id"],
                status=summary_status,
                records_extracted=total_extracted,
                records_inserted=total_inserted,
                records_updated=total_updated,
                records_skipped=total_skipped,
                log_summary=f"Selenium statistics collection: {summary_status}",
            )

        return {
            "status": summary_status,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "results": results,
        }
