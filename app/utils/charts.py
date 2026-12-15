from typing import Any, Dict, Optional
from fastapi import HTTPException, status
from psycopg import Connection

from app.schemas.charts import ValueCreate
from app.services.charts import ChartService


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
