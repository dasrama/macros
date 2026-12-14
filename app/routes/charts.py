from datetime import date
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.routes.deps import get_db, get_pagination
from app.config.logging import logger
from app.models import IndicatorValue
from app.schemas import (
    AuditLogResponse,
    ChartResponse,
    PaginatedResponse,
    PaginationParams,
    ValueCreate,
    ValueResponse,
)
from app.services import ChartService, IndicatorService

router = APIRouter()


@router.get("/{indicator_id}/chart", response_model=ChartResponse)
def get_chart(
    indicator_id: int,
    start_date: Optional[date] = Query(None, description="Start date (YYYY-MM-DD)"),
    end_date: Optional[date] = Query(None, description="End date (YYYY-MM-DD)"),
    db: Session = Depends(get_db),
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
    db: Session = Depends(get_db),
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
    db: Session = Depends(get_db),
):
    """Insert or update an indicator value. Logs an audit entry if value changed."""
    try:
        if value_in.indicator_id != indicator_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Mismatched indicator_id in URL ({indicator_id}) and body ({value_in.indicator_id})",
            )
        ChartService.bulk_upsert_values(db, [value_in], revision_reason=revision_reason)
        val = db.execute(
            select(IndicatorValue).where(
                IndicatorValue.indicator_id == value_in.indicator_id,
                IndicatorValue.observation_date == value_in.observation_date,
                IndicatorValue.status == "ACTIVE",
            )
        ).scalar_one()
        return val
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception(f"Unexpected error in create_or_update_value: {exc}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc))


@router.get("/{indicator_id}/history", response_model=PaginatedResponse[AuditLogResponse])
def list_audit_logs(
    indicator_id: int,
    pagination: PaginationParams = Depends(get_pagination),
    db: Session = Depends(get_db),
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
