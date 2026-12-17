from datetime import date
from typing import Any, Dict, List, Optional, Tuple
from psycopg import Connection
from psycopg.types.json import Jsonb

from app.schemas.charts import ChartPoint, ChartResponse, CpiComponentCreate, ValueCreate
from app.services.indicators import IndicatorService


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
            conditions.append("value_date >= %s")
            params.append(start_date)
        if end_date:
            conditions.append("value_date <= %s")
            params.append(end_date)

        where_sql = f"WHERE {' AND '.join(conditions)}"
        total_row = db.execute(f"SELECT COUNT(*) AS cnt FROM indicator_values {where_sql}", params).fetchone()
        total = total_row["cnt"] if total_row else 0

        order_dir = "ASC" if sort_order == "asc" else "DESC"
        items = db.execute(
            f"SELECT * FROM indicator_values {where_sql} ORDER BY value_date {order_dir} OFFSET %s LIMIT %s",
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
            conditions.append("value_date >= %s")
            params.append(start_date)
        if end_date:
            conditions.append("value_date <= %s")
            params.append(end_date)

        where_sql = f"WHERE {' AND '.join(conditions)}"
        rows = db.execute(
            f"""
            SELECT value_date, value, yoy_change_pct, is_provisional, is_revised
            FROM indicator_values
            {where_sql}
            ORDER BY value_date ASC
            """,
            params,
        ).fetchall()

        data_points = [
            ChartPoint(
                value_date=row["value_date"],
                value=row["value"],
                yoy_change_pct=row["yoy_change_pct"],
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
            latest_value_date=indicator["latest_value_date"],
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
        PostgreSQL ON CONFLICT (indicator_id, value_date, status) DO UPDATE.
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
            records_by_key[(r.indicator_id, r.value_date, status)] = r
        deduped_records = list(records_by_key.values())

        indicator_ids = list({r.indicator_id for r in deduped_records})
        dates = list({r.value_date for r in deduped_records})

        existing_rows = db.execute(
            """
            SELECT indicator_id, value_date, value, id
            FROM indicator_values
            WHERE indicator_id = ANY(%s)
              AND value_date = ANY(%s)
              AND status = 'ACTIVE'
            """,
            (indicator_ids, dates),
        ).fetchall()
        existing_lookup = {(r["indicator_id"], r["value_date"]): (r["value"], r["id"]) for r in existing_rows}

        audit_params: List[Tuple[Any, ...]] = []
        upsert_params: List[Tuple[Any, ...]] = []

        for r in deduped_records:
            key = (r.indicator_id, r.value_date)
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
                        r.downloaded_file_id,
                        r.value_date,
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
                r.downloaded_file_id,
                r.value_date,
                r.value,
                r.units,
                r.is_provisional,
                is_revised,
                rev_num,
                "ACTIVE",
                r.yoy_change_pct,
                Jsonb(r.metadata_json) if r.metadata_json is not None else None,
            ))

        with db.cursor() as cur:
            if upsert_params:
                cur.executemany(
                    """
                    INSERT INTO indicator_values (
                        indicator_id, downloaded_file_id, value_date, value, units,
                        is_provisional, is_revised, revision_number, status,
                        yoy_change_pct, metadata_json
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (indicator_id, value_date, status)
                    DO UPDATE SET
                        value = EXCLUDED.value,
                        downloaded_file_id = EXCLUDED.downloaded_file_id,
                        units = EXCLUDED.units,
                        is_provisional = EXCLUDED.is_provisional,
                        is_revised = (indicator_values.value <> EXCLUDED.value) OR indicator_values.is_revised,
                        revision_number = CASE
                            WHEN indicator_values.value <> EXCLUDED.value THEN indicator_values.revision_number + 1
                            ELSE indicator_values.revision_number
                        END,
                        yoy_change_pct = EXCLUDED.yoy_change_pct,
                        metadata_json = EXCLUDED.metadata_json,
                        updated_at = NOW()
                    """,
                    upsert_params,
                )

            if audit_params:
                cur.executemany(
                    """
                    INSERT INTO audit_logs (
                        indicator_id, indicator_value_id, downloaded_file_id, value_date,
                        previous_value, new_value, value_difference, pct_change, revision_reason
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    audit_params,
                )

            for ind_id in indicator_ids:
                latest_val = cur.execute(
                    """
                    SELECT value_date, value
                    FROM indicator_values
                    WHERE indicator_id = %s AND status = 'ACTIVE'
                    ORDER BY value_date DESC
                    LIMIT 1
                    """,
                    (ind_id,),
                ).fetchone()
                if latest_val:
                    cur.execute(
                        """
                        UPDATE indicators
                        SET latest_value_date = %s, latest_value = %s, updated_at = NOW()
                        WHERE id = %s
                        """,
                        (latest_val["value_date"], latest_val["value"], ind_id),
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

    @staticmethod
    def bulk_upsert_cpi_components(
        db: Connection,
        records: List[CpiComponentCreate],
    ) -> int:
        """Bulk upsert division-level CPI components using PostgreSQL ON CONFLICT DO UPDATE."""
        if not records:
            return 0

        deduped = {
            (r.indicator_id, r.component_name, r.month_date): r
            for r in records
        }
        params = [
            (
                r.indicator_id,
                r.downloaded_file_id,
                r.component_name,
                r.basket_weight,
                r.month_date,
                r.cpi_index,
                r.yoy_inflation_pct,
                r.is_provisional,
            )
            for r in deduped.values()
        ]

        with db.cursor() as cur:
            cur.executemany(
                """
                INSERT INTO cpi_components (
                    indicator_id, downloaded_file_id, component_name, basket_weight,
                    month_date, cpi_index, yoy_inflation_pct, is_provisional
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (indicator_id, component_name, month_date)
                DO UPDATE SET
                    downloaded_file_id = EXCLUDED.downloaded_file_id,
                    basket_weight = EXCLUDED.basket_weight,
                    cpi_index = EXCLUDED.cpi_index,
                    yoy_inflation_pct = EXCLUDED.yoy_inflation_pct,
                    is_provisional = EXCLUDED.is_provisional,
                    updated_at = NOW()
                """,
                params,
            )
        db.commit()
        return len(params)

    @staticmethod
    def get_cpi_components(
        db: Connection,
        indicator_id: int,
        month_date: Optional[date] = None,
        component_name: Optional[str] = None,
        skip: int = 0,
        limit: int = 100,
    ) -> Tuple[List[Dict[str, Any]], int]:
        conditions = ["indicator_id = %s"]
        params: List[Any] = [indicator_id]
        if month_date is not None:
            conditions.append("month_date = %s")
            params.append(month_date)
        if component_name:
            conditions.append("component_name ILIKE %s")
            params.append(f"%{component_name.strip()}%")

        where_sql = f"WHERE {' AND '.join(conditions)}"
        total_row = db.execute(f"SELECT COUNT(*) AS cnt FROM cpi_components {where_sql}", params).fetchone()
        total = total_row["cnt"] if total_row else 0

        items = db.execute(
            f"""
            SELECT * FROM cpi_components
            {where_sql}
            ORDER BY month_date DESC, component_name ASC
            OFFSET %s LIMIT %s
            """,
            params + [skip, limit],
        ).fetchall()
        return items, total
