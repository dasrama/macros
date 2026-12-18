from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
from psycopg import Connection
from psycopg.types.json import Jsonb

from app.schemas.scraper import DownloadedFileCreate, ScraperJobCreate


class ScraperService:
    @staticmethod
    def get_downloaded_file_by_hash(db: Connection, file_hash: str) -> Optional[Dict[str, Any]]:
        return db.execute(
            "SELECT * FROM downloaded_files WHERE file_hash = %s ORDER BY id DESC LIMIT 1",
            (file_hash,),
        ).fetchone()

    @staticmethod
    def create_downloaded_file(db: Connection, obj_in: DownloadedFileCreate) -> Dict[str, Any]:
        row = db.execute(
            """
            INSERT INTO downloaded_files (
                source_id, indicator_id, source_url, file_path, file_name,
                file_format, file_size_bytes, file_hash, status, error_message, metadata_json
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            RETURNING *
            """,
            (
                obj_in.source_id,
                obj_in.indicator_id,
                obj_in.source_url,
                obj_in.file_path,
                obj_in.file_name,
                obj_in.file_format,
                obj_in.file_size_bytes,
                obj_in.file_hash,
                obj_in.status,
                obj_in.error_message,
                Jsonb(obj_in.metadata_json) if obj_in.metadata_json is not None else None,
            ),
        ).fetchone()
        db.commit()
        return row

    @staticmethod
    def list_downloaded_files(
        db: Connection, indicator_id: Optional[int] = None, skip: int = 0, limit: int = 50
    ) -> Tuple[List[Dict[str, Any]], int]:
        where_sql = ""
        params: List[Any] = []
        if indicator_id is not None:
            where_sql = "WHERE indicator_id = %s"
            params.append(indicator_id)

        total_row = db.execute(
            f"SELECT COUNT(*) AS cnt FROM downloaded_files {where_sql}",
            params,
        ).fetchone()
        total = total_row["cnt"] if total_row else 0

        items = db.execute(
            f"""
            SELECT * FROM downloaded_files {where_sql}
            ORDER BY download_timestamp DESC
            OFFSET %s LIMIT %s
            """,
            params + [skip, limit],
        ).fetchall()
        return items, total

    @staticmethod
    def create_job(db: Connection, obj_in: ScraperJobCreate) -> Dict[str, Any]:
        row = db.execute(
            """
            INSERT INTO scraper_jobs (
                indicator_id, downloaded_file_id, job_type, status,
                records_extracted, records_inserted, records_updated, records_skipped,
                error_message, log_summary, metadata_json
            )
            VALUES (%s, %s, %s, 'RUNNING', %s, %s, %s, %s, %s, %s, %s)
            RETURNING *
            """,
            (
                obj_in.indicator_id,
                obj_in.downloaded_file_id,
                obj_in.job_type,
                obj_in.records_extracted,
                obj_in.records_inserted,
                obj_in.records_updated,
                obj_in.records_skipped,
                obj_in.error_message,
                obj_in.log_summary,
                Jsonb(obj_in.metadata_json) if obj_in.metadata_json is not None else None,
            ),
        ).fetchone()
        db.commit()
        return row

    @staticmethod
    def finish_job(
        db: Connection,
        job_id: int,
        status: str,
        records_extracted: int = 0,
        records_inserted: int = 0,
        records_updated: int = 0,
        records_skipped: int = 0,
        error_message: Optional[str] = None,
        log_summary: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        row = db.execute(
            """
            UPDATE scraper_jobs
            SET status = %s,
                completed_at = %s,
                records_extracted = %s,
                records_inserted = %s,
                records_updated = %s,
                records_skipped = %s,
                error_message = %s,
                log_summary = %s,
                updated_at = NOW()
            WHERE id = %s
            RETURNING *
            """,
            (
                status,
                datetime.now(timezone.utc),
                records_extracted,
                records_inserted,
                records_updated,
                records_skipped,
                error_message,
                log_summary,
                job_id,
            ),
        ).fetchone()
        db.commit()
        return row

    @staticmethod
    def list_jobs(
        db: Connection,
        indicator_id: Optional[int] = None,
        status: Optional[str] = None,
        skip: int = 0,
        limit: int = 50,
    ) -> Tuple[List[Dict[str, Any]], int]:
        conditions: List[str] = []
        params: List[Any] = []
        if indicator_id is not None:
            conditions.append("indicator_id = %s")
            params.append(indicator_id)
        if status is not None:
            conditions.append("status = %s")
            params.append(status)

        where_sql = f"WHERE {' AND '.join(conditions)}" if conditions else ""
        total_row = db.execute(f"SELECT COUNT(*) AS cnt FROM scraper_jobs {where_sql}", params).fetchone()
        total = total_row["cnt"] if total_row else 0

        items = db.execute(
            f"SELECT * FROM scraper_jobs {where_sql} ORDER BY started_at DESC OFFSET %s LIMIT %s",
            params + [skip, limit],
        ).fetchall()
        return items, total
