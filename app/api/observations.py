from datetime import date
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.api.deps import get_db, get_pagination
from app.config.logging import logger
from app.models import Observation
from app.schemas import (
    ChartSeriesResponse,
    DataRevisionResponse,
    ObservationCreate,
    ObservationResponse,
    PaginatedResponse,
    PaginationParams,
)
from app.services import CatalogService, ObservationService

router = APIRouter()


@router.get("/indicators/{indicator_id}/series", response_model=ChartSeriesResponse)
def get_chart_series(
    indicator_id: int,
    start_date: Optional[date] = Query(None, description="Start date (YYYY-MM-DD)"),
    end_date: Optional[date] = Query(None, description="End date (YYYY-MM-DD)"),
    db: Session = Depends(get_db),
):
    """Get chart-ready JSON time series including dates, values, and derived metrics (FR-16)."""
    try:
        series = ObservationService.get_chart_series(
            db, indicator_id=indicator_id, start_date=start_date, end_date=end_date
        )
        if not series:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Indicator {indicator_id} not found")
        return series
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception(f"Unexpected error in get_chart_series: {exc}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc))


@router.get("/indicators/{indicator_id}/observations", response_model=PaginatedResponse[ObservationResponse])
def list_observations(
    indicator_id: int,
    start_date: Optional[date] = Query(None, description="Start date (YYYY-MM-DD)"),
    end_date: Optional[date] = Query(None, description="End date (YYYY-MM-DD)"),
    status_filter: str = Query("ACTIVE", alias="status", description="Observation status"),
    sort_order: str = Query("desc", pattern="^(asc|desc)$", description="Sort order by date"),
    pagination: PaginationParams = Depends(get_pagination),
    db: Session = Depends(get_db),
):
    """List observations for an indicator with date filtering and pagination (FR-15, FR-20)."""
    try:
        if not CatalogService.get_indicator_by_id(db, indicator_id):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Indicator {indicator_id} not found")

        items, total = ObservationService.get_for_indicator(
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
        logger.exception(f"Unexpected error in list_observations: {exc}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc))


@router.post(
    "/indicators/{indicator_id}/observations",
    response_model=ObservationResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_or_update_observation(
    indicator_id: int,
    obs_in: ObservationCreate,
    revision_reason: Optional[str] = Query(None, description="Reason if revising prior value"),
    db: Session = Depends(get_db),
):
    """Insert or update observation. Preserves historical revision if value changed (FR-13)."""
    try:
        if obs_in.indicator_id != indicator_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Mismatched indicator_id in URL ({indicator_id}) and body ({obs_in.indicator_id})",
            )
        ObservationService.bulk_upsert_observations(db, [obs_in], revision_reason=revision_reason)
        obs = db.execute(
            select(Observation).where(
                Observation.indicator_id == obs_in.indicator_id,
                Observation.observation_date == obs_in.observation_date,
                Observation.status == "ACTIVE",
            )
        ).scalar_one()
        return obs
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception(f"Unexpected error in create_or_update_observation: {exc}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc))


@router.get("/indicators/{indicator_id}/revisions", response_model=PaginatedResponse[DataRevisionResponse])
def list_revisions(
    indicator_id: int,
    pagination: PaginationParams = Depends(get_pagination),
    db: Session = Depends(get_db),
):
    """Retrieve historical revision audit trail for an indicator (FR-13)."""
    try:
        if not CatalogService.get_indicator_by_id(db, indicator_id):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Indicator {indicator_id} not found")

        items, total = ObservationService.list_revisions(
            db, indicator_id=indicator_id, skip=pagination.offset, limit=pagination.page_size
        )
        return PaginatedResponse.create(items, total, pagination)
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception(f"Unexpected error in list_revisions: {exc}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc))
