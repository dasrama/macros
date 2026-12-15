from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
from psycopg import Connection
from psycopg.types.json import Jsonb

from app.schemas import (
    CategoryCreate,
    CategoryUpdate,
    ChartPoint,
    ChartResponse,
    DownloadedFileCreate,
    IndicatorCreate,
    IndicatorUpdate,
    ScraperJobCreate,
    SourceCreate,
    SourceUpdate,
    ValueCreate,
)


def _dynamic_update(
    db: Connection,
    table: str,
    row_id: int,
    update_data: Dict[str, Any],
    fallback_obj: Dict[str, Any],
) -> Dict[str, Any]:
    """Execute a parameterized UPDATE on allowed columns and return the updated row."""
    if not update_data:
        return fallback_obj

    set_clauses = []
    params: List[Any] = []
    for field, value in update_data.items():
        set_clauses.append(f"{field} = %s")
        params.append(Jsonb(value) if isinstance(value, (dict, list)) else value)

    set_clauses.append("updated_at = NOW()")
    params.append(row_id)

    sql = f"UPDATE {table} SET {', '.join(set_clauses)} WHERE id = %s RETURNING *"
    row = db.execute(sql, params).fetchone()
    db.commit()
    return row or fallback_obj


# ===========================================================================
# 1. Indicator Service (Categories, Sources, Indicators)
# ===========================================================================

class IndicatorService:
    # --- Categories ---
    @staticmethod
    def get_category_by_id(db: Connection, category_id: int) -> Optional[Dict[str, Any]]:
        return db.execute("SELECT * FROM categories WHERE id = %s", (category_id,)).fetchone()

    @staticmethod
    def get_category_by_slug(db: Connection, slug: str) -> Optional[Dict[str, Any]]:
        return db.execute("SELECT * FROM categories WHERE slug = %s", (slug,)).fetchone()

    @staticmethod
    def list_categories(
        db: Connection, skip: int = 0, limit: int = 50
    ) -> Tuple[List[Dict[str, Any]], int]:
        total_row = db.execute("SELECT COUNT(*) AS cnt FROM categories").fetchone()
        total = total_row["cnt"] if total_row else 0
        items = db.execute(
            "SELECT * FROM categories ORDER BY display_order ASC, name ASC OFFSET %s LIMIT %s",
            (skip, limit),
        ).fetchall()
        return items, total

    @staticmethod
    def create_category(db: Connection, obj_in: CategoryCreate) -> Dict[str, Any]:
        row = db.execute(
            """
            INSERT INTO categories (name, slug, description, display_order)
            VALUES (%s, %s, %s, %s)
            RETURNING *
            """,
            (obj_in.name, obj_in.slug, obj_in.description, obj_in.display_order),
        ).fetchone()
        db.commit()
        return row

    @staticmethod
    def update_category(
        db: Connection, db_obj: Dict[str, Any], obj_in: CategoryUpdate
    ) -> Dict[str, Any]:
        update_data = obj_in.model_dump(exclude_unset=True)
        return _dynamic_update(db, "categories", db_obj["id"], update_data, db_obj)

    # --- Sources ---
    @staticmethod
    def get_source_by_id(db: Connection, source_id: int) -> Optional[Dict[str, Any]]:
        return db.execute("SELECT * FROM sources WHERE id = %s", (source_id,)).fetchone()

    @staticmethod
    def get_source_by_code(db: Connection, code: str) -> Optional[Dict[str, Any]]:
        return db.execute("SELECT * FROM sources WHERE code = %s", (code,)).fetchone()

    @staticmethod
    def list_sources(
        db: Connection, is_active: Optional[bool] = None, skip: int = 0, limit: int = 50
    ) -> Tuple[List[Dict[str, Any]], int]:
        where_sql = ""
        params: List[Any] = []
        if is_active is not None:
            where_sql = "WHERE is_active = %s"
            params.append(is_active)

        total_row = db.execute(f"SELECT COUNT(*) AS cnt FROM sources {where_sql}", params).fetchone()
        total = total_row["cnt"] if total_row else 0

        items = db.execute(
            f"SELECT * FROM sources {where_sql} ORDER BY name ASC OFFSET %s LIMIT %s",
            params + [skip, limit],
        ).fetchall()
        return items, total

    @staticmethod
    def create_source(db: Connection, obj_in: SourceCreate) -> Dict[str, Any]:
        row = db.execute(
            """
            INSERT INTO sources (name, code, base_url, description, source_type, is_active)
            VALUES (%s, %s, %s, %s, %s, %s)
            RETURNING *
            """,
            (obj_in.name, obj_in.code, obj_in.base_url, obj_in.description, obj_in.source_type, obj_in.is_active),
        ).fetchone()
        db.commit()
        return row

    @staticmethod
    def update_source(
        db: Connection, db_obj: Dict[str, Any], obj_in: SourceUpdate
    ) -> Dict[str, Any]:
        update_data = obj_in.model_dump(exclude_unset=True)
        return _dynamic_update(db, "sources", db_obj["id"], update_data, db_obj)

    # --- Indicators ---
    @staticmethod
    def get_indicator_by_id(db: Connection, indicator_id: int) -> Optional[Dict[str, Any]]:
        return db.execute("SELECT * FROM indicators WHERE id = %s", (indicator_id,)).fetchone()

    @staticmethod
    def get_indicator_by_code(db: Connection, code: str) -> Optional[Dict[str, Any]]:
        return db.execute("SELECT * FROM indicators WHERE code = %s", (code,)).fetchone()

    @staticmethod
    def get_indicator_with_details(db: Connection, indicator_id: int) -> Optional[Dict[str, Any]]:
        indicator = IndicatorService.get_indicator_by_id(db, indicator_id)
        if not indicator:
            return None
        indicator["category"] = (
            IndicatorService.get_category_by_id(db, indicator["category_id"])
            if indicator.get("category_id")
            else None
        )
        indicator["source"] = (
            IndicatorService.get_source_by_id(db, indicator["source_id"])
            if indicator.get("source_id")
            else None
        )
        return indicator

    @staticmethod
    def list_indicators(
        db: Connection,
        category_id: Optional[int] = None,
        is_active: Optional[bool] = None,
        search: Optional[str] = None,
        skip: int = 0,
        limit: int = 50,
    ) -> Tuple[List[Dict[str, Any]], int]:
        conditions: List[str] = []
        params: List[Any] = []
        if category_id is not None:
            conditions.append("category_id = %s")
            params.append(category_id)
        if is_active is not None:
            conditions.append("is_active = %s")
            params.append(is_active)
        if search:
            pattern = f"%{search.strip()}%"
            conditions.append("(name ILIKE %s OR code ILIKE %s OR description ILIKE %s)")
            params.extend([pattern, pattern, pattern])

        where_sql = f"WHERE {' AND '.join(conditions)}" if conditions else ""
        total_row = db.execute(f"SELECT COUNT(*) AS cnt FROM indicators {where_sql}", params).fetchone()
        total = total_row["cnt"] if total_row else 0

        items = db.execute(
            f"SELECT * FROM indicators {where_sql} ORDER BY name ASC OFFSET %s LIMIT %s",
            params + [skip, limit],
        ).fetchall()
        return items, total

    @staticmethod
    def create_indicator(db: Connection, obj_in: IndicatorCreate) -> Dict[str, Any]:
        row = db.execute(
            """
            INSERT INTO indicators (category_id, source_id, code, name, slug, description, frequency, units, is_active)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            RETURNING *
            """,
            (
                obj_in.category_id,
                obj_in.source_id,
                obj_in.code,
                obj_in.name,
                obj_in.slug,
                obj_in.description,
                obj_in.frequency,
                obj_in.units,
                obj_in.is_active,
            ),
        ).fetchone()
        db.commit()
        return row

    @staticmethod
    def update_indicator(
        db: Connection, db_obj: Dict[str, Any], obj_in: IndicatorUpdate
    ) -> Dict[str, Any]:
        update_data = obj_in.model_dump(exclude_unset=True)
        return _dynamic_update(db, "indicators", db_obj["id"], update_data, db_obj)


# ===========================================================================
# 2. Chart & Value Service
# ===========================================================================

class ChartService:
    @staticmethod
    def get_values(
        db: Connection,
        indicator_id: int,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
        status: str = "ACTIVE",
        sort_order: str = "asc",
        skip: int = 0,
        limit: int = 50,
    ) -> Tuple[List[Dict[str, Any]], int]:
        conditions = ["indicator_id = %s"]
        params: List[Any] = [indicator_id]
        if status:
            conditions.append("status = %s")
            params.append(status)
        if start_date:
            conditions.append("observation_date >= %s")
            params.append(start_date)
        if end_date:
            conditions.append("observation_date <= %s")
            params.append(end_date)

        where_sql = f"WHERE {' AND '.join(conditions)}"
        total_row = db.execute(f"SELECT COUNT(*) AS cnt FROM indicator_values {where_sql}", params).fetchone()
        total = total_row["cnt"] if total_row else 0

        order_dir = "ASC" if sort_order == "asc" else "DESC"
        items = db.execute(
            f"SELECT * FROM indicator_values {where_sql} ORDER BY observation_date {order_dir} OFFSET %s LIMIT %s",
            params + [skip, limit],
        ).fetchall()
        return items, total

    @staticmethod
    def get_chart(
        db: Connection,
        indicator_id: int,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
    ) -> Optional[ChartResponse]:
        indicator = IndicatorService.get_indicator_by_id(db, indicator_id)
        if not indicator:
            return None

        conditions = ["indicator_id = %s", "status = 'ACTIVE'"]
        params: List[Any] = [indicator_id]
        if start_date:
            conditions.append("observation_date >= %s")
            params.append(start_date)
        if end_date:
            conditions.append("observation_date <= %s")
            params.append(end_date)

        where_sql = f"WHERE {' AND '.join(conditions)}"
        rows = db.execute(
            f"""
            SELECT observation_date, value, yoy_change, is_provisional, is_revised
            FROM indicator_values
            {where_sql}
            ORDER BY observation_date ASC
            """,
            params,
        ).fetchall()

        data_points = [
            ChartPoint(
                date=row["observation_date"],
                value=row["value"],
                yoy_change=row["yoy_change"],
                is_provisional=row["is_provisional"],
                is_revised=row["is_revised"],
            )
            for row in rows
        ]

        return ChartResponse(
            indicator_id=indicator["id"],
            indicator_code=indicator["code"],
            indicator_name=indicator["name"],
            units=indicator["units"],
            frequency=indicator["frequency"],
            data_points=data_points,
            latest_date=indicator["latest_observation_date"],
            latest_value=indicator["latest_value"],
        )

    @staticmethod
    def bulk_upsert_values(
        db: Connection,
        records: List[ValueCreate],
        revision_reason: Optional[str] = None,
    ) -> Dict[str, int]:
        """
        High-performance Psycopg 3 bulk upsert for indicator values using
        PostgreSQL ON CONFLICT (indicator_id, observation_date, status) DO UPDATE.
        """
        if not records:
            return {"extracted": 0, "inserted": 0, "revised": 0, "skipped": 0}

        extracted_count = len(records)
        inserted_count = 0
        revised_count = 0
        skipped_count = 0

        records_by_key = {}
        for r in records:
            status = getattr(r, "status", "ACTIVE")
            records_by_key[(r.indicator_id, r.observation_date, status)] = r
        deduped_records = list(records_by_key.values())

        indicator_ids = list({r.indicator_id for r in deduped_records})
        dates = list({r.observation_date for r in deduped_records})

        existing_rows = db.execute(
            """
            SELECT indicator_id, observation_date, value, id
            FROM indicator_values
            WHERE indicator_id = ANY(%s)
              AND observation_date = ANY(%s)
              AND status = 'ACTIVE'
            """,
            (indicator_ids, dates),
        ).fetchall()
        existing_lookup = {(r["indicator_id"], r["observation_date"]): (r["value"], r["id"]) for r in existing_rows}

        audit_params: List[Tuple[Any, ...]] = []
        upsert_params: List[Tuple[Any, ...]] = []

        for r in deduped_records:
            key = (r.indicator_id, r.observation_date)
            is_revised = False
            rev_num = 0

            if key in existing_lookup:
                prev_val, val_id = existing_lookup[key]
                if abs(prev_val - r.value) > 1e-6:
                    diff = r.value - prev_val
                    pct_change = (diff / prev_val * 100.0) if prev_val != 0 else None
                    audit_params.append((
                        r.indicator_id,
                        val_id,
                        r.raw_file_id,
                        r.observation_date,
                        prev_val,
                        r.value,
                        diff,
                        pct_change,
                        revision_reason or "Neon bulk pipeline upsert",
                    ))
                    is_revised = True
                    rev_num = 1
                    revised_count += 1
                else:
                    skipped_count += 1
            else:
                inserted_count += 1

            upsert_params.append((
                r.indicator_id,
                r.raw_file_id,
                r.observation_date,
                r.value,
                r.units,
                r.is_provisional,
                is_revised,
                rev_num,
                "ACTIVE",
                r.yoy_change,
                Jsonb(r.metadata_json) if r.metadata_json is not None else None,
            ))

        with db.cursor() as cur:
            if upsert_params:
                cur.executemany(
                    """
                    INSERT INTO indicator_values (
                        indicator_id, raw_file_id, observation_date, value, units,
                        is_provisional, is_revised, revision_number, status,
                        yoy_change, metadata_json
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (indicator_id, observation_date, status)
                    DO UPDATE SET
                        value = EXCLUDED.value,
                        raw_file_id = EXCLUDED.raw_file_id,
                        units = EXCLUDED.units,
                        is_provisional = EXCLUDED.is_provisional,
                        is_revised = (indicator_values.value <> EXCLUDED.value) OR indicator_values.is_revised,
                        revision_number = CASE
                            WHEN indicator_values.value <> EXCLUDED.value THEN indicator_values.revision_number + 1
                            ELSE indicator_values.revision_number
                        END,
                        yoy_change = EXCLUDED.yoy_change,
                        metadata_json = EXCLUDED.metadata_json,
                        updated_at = NOW()
                    """,
                    upsert_params,
                )

            if audit_params:
                cur.executemany(
                    """
                    INSERT INTO audit_logs (
                        indicator_id, observation_id, raw_file_id, observation_date,
                        previous_value, new_value, difference, percentage_change, revision_reason
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    audit_params,
                )

            for ind_id in indicator_ids:
                latest_val = cur.execute(
                    """
                    SELECT observation_date, value
                    FROM indicator_values
                    WHERE indicator_id = %s AND status = 'ACTIVE'
                    ORDER BY observation_date DESC
                    LIMIT 1
                    """,
                    (ind_id,),
                ).fetchone()
                if latest_val:
                    cur.execute(
                        """
                        UPDATE indicators
                        SET latest_observation_date = %s, latest_value = %s, updated_at = NOW()
                        WHERE id = %s
                        """,
                        (latest_val["observation_date"], latest_val["value"], ind_id),
                    )

        db.commit()

        return {
            "extracted": extracted_count,
            "inserted": inserted_count,
            "revised": revised_count,
            "skipped": skipped_count,
        }

    @staticmethod
    def list_audit_logs(
        db: Connection, indicator_id: int, skip: int = 0, limit: int = 50
    ) -> Tuple[List[Dict[str, Any]], int]:
        total_row = db.execute(
            "SELECT COUNT(*) AS cnt FROM audit_logs WHERE indicator_id = %s",
            (indicator_id,),
        ).fetchone()
        total = total_row["cnt"] if total_row else 0

        items = db.execute(
            """
            SELECT * FROM audit_logs
            WHERE indicator_id = %s
            ORDER BY revision_timestamp DESC
            OFFSET %s LIMIT %s
            """,
            (indicator_id, skip, limit),
        ).fetchall()
        return items, total


# ===========================================================================
# 3. Scraper Service (Jobs & Downloaded Files)
# ===========================================================================

class ScraperService:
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
                indicator_id, raw_file_id, job_type, status,
                records_extracted, records_inserted, records_updated, records_skipped,
                error_message, log_summary, metadata_json
            )
            VALUES (%s, %s, %s, 'RUNNING', %s, %s, %s, %s, %s, %s, %s)
            RETURNING *
            """,
            (
                obj_in.indicator_id,
                obj_in.raw_file_id,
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


__all__ = [
    "IndicatorService",
    "ChartService",
    "ScraperService",
]
