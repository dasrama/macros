from datetime import date
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from psycopg import Connection
from app.config.database import get_db
from app.config.logging import logger
from app.schemas.charts import (
    AuditLogResponse,
    ChartResponse,
    CpiComponentResponse,
    ValueCreate,
    ValueResponse,
)
from app.schemas.common import PaginatedResponse, PaginationParams
from app.services.charts import ChartService
from app.services.indicators import IndicatorService
from app.utils.charts import upsert_and_fetch_value
from app.utils.common import get_pagination

router = APIRouter()


@router.get("/{indicator_id}/chart", response_model=ChartResponse)
def get_chart(
    indicator_id: int,
    start_date: Optional[date] = Query(None, description="Start date (YYYY-MM-DD)"),
    end_date: Optional[date] = Query(None, description="End date (YYYY-MM-DD)"),
    db: Connection = Depends(get_db),
):
    """Get chart-ready JSON time series including dates, values, and YoY change."""
    try:
        series = ChartService.get_chart(
            db, indicator_id=indicator_id, start_date=start_date, end_date=end_date
        )
        if not series:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Indicator {indicator_id} not found")
        return series
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception(f"Unexpected error in get_chart: {exc}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc))


@router.get("/{indicator_id}/values", response_model=PaginatedResponse[ValueResponse])
def list_values(
    indicator_id: int,
    start_date: Optional[date] = Query(None, description="Start date (YYYY-MM-DD)"),
    end_date: Optional[date] = Query(None, description="End date (YYYY-MM-DD)"),
    status_filter: str = Query("ACTIVE", alias="status", description="Value status"),
    sort_order: str = Query("desc", pattern="^(asc|desc)$", description="Sort order by date"),
    pagination: PaginationParams = Depends(get_pagination),
    db: Connection = Depends(get_db),
):
    """List indicator values with date filtering and pagination."""
    try:
        if not IndicatorService.get_indicator_by_id(db, indicator_id):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Indicator {indicator_id} not found")

        items, total = ChartService.get_values(
            db,
            indicator_id=indicator_id,
            start_date=start_date,
            end_date=end_date,
            status=status_filter,
            sort_order=sort_order,
            skip=pagination.offset,
            limit=pagination.page_size,
        )
        return PaginatedResponse.create(items, total, pagination)
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception(f"Unexpected error in list_values: {exc}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc))


@router.post(
    "/{indicator_id}/values",
    response_model=ValueResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_or_update_value(
    indicator_id: int,
    value_in: ValueCreate,
    revision_reason: Optional[str] = Query(None, description="Reason if revising prior value"),
    db: Connection = Depends(get_db),
):
    """Insert or update an indicator value. Logs an audit entry if value changed."""
    try:
        return upsert_and_fetch_value(db, indicator_id, value_in, revision_reason)
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception(f"Unexpected error in create_or_update_value: {exc}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc))


@router.get("/{indicator_id}/history", response_model=PaginatedResponse[AuditLogResponse])
def list_audit_logs(
    indicator_id: int,
    pagination: PaginationParams = Depends(get_pagination),
    db: Connection = Depends(get_db),
):
    """Retrieve historical audit log trail for an indicator."""
    try:
        if not IndicatorService.get_indicator_by_id(db, indicator_id):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Indicator {indicator_id} not found")

        items, total = ChartService.list_audit_logs(
            db, indicator_id=indicator_id, skip=pagination.offset, limit=pagination.page_size
        )
        return PaginatedResponse.create(items, total, pagination)
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception(f"Unexpected error in list_audit_logs: {exc}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc))


@router.get("/{indicator_id}/components", response_model=PaginatedResponse[CpiComponentResponse])
def list_cpi_components(
    indicator_id: int,
    month_date: Optional[date] = Query(None, description="Filter by month (YYYY-MM-01)"),
    component_name: Optional[str] = Query(None, description="Filter by component name"),
    pagination: PaginationParams = Depends(get_pagination),
    db: Connection = Depends(get_db),
):
    """List division-level CPI components, basket weights, index values, and YoY %."""
    try:
        if not IndicatorService.get_indicator_by_id(db, indicator_id):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Indicator {indicator_id} not found")

        items, total = ChartService.get_cpi_components(
            db,
            indicator_id=indicator_id,
            month_date=month_date,
            component_name=component_name,
            skip=pagination.offset,
            limit=pagination.page_size,
        )
        return PaginatedResponse.create(items, total, pagination)
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception(f"Unexpected error in list_cpi_components: {exc}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc))
