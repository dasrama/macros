from typing import Any, Dict, List, Optional, Tuple
from psycopg import Connection
from psycopg.types.json import Jsonb

from app.schemas.indicators import (
    CategoryCreate,
    CategoryUpdate,
    IndicatorCreate,
    IndicatorUpdate,
    SourceCreate,
    SourceUpdate,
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
