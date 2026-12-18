from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from psycopg import Connection
from app.config.database import get_db
from app.config.logging import logger
from app.schemas.common import PaginatedResponse, PaginationParams
from app.schemas.indicators import (
    CategoryCreate,
    CategoryResponse,
    CategoryUpdate,
    IndicatorCreate,
    IndicatorDetailResponse,
    IndicatorResponse,
    IndicatorUpdate,
    SourceCreate,
    SourceResponse,
    SourceUpdate,
)
from app.services.indicators import IndicatorService
from app.utils.common import get_pagination

router = APIRouter()


# ---------------------------------------------------------------------------
# Categories Endpoints
# ---------------------------------------------------------------------------

@router.get("/categories", response_model=PaginatedResponse[CategoryResponse], tags=["Categories"])
def list_categories(
    pagination: PaginationParams = Depends(get_pagination),
    db: Connection = Depends(get_db),
):
    """List indicator categories with pagination."""
    try:
        items, total = IndicatorService.list_categories(db, skip=pagination.offset, limit=pagination.page_size)
        return PaginatedResponse.create(items, total, pagination)
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception(f"Unexpected error in list_categories: {exc}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc))


@router.post("/categories", response_model=CategoryResponse, status_code=status.HTTP_201_CREATED, tags=["Categories"])
def create_category(category_in: CategoryCreate, db: Connection = Depends(get_db)):
    """Create a new indicator category."""
    try:
        if IndicatorService.get_category_by_code(db, category_in.code):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Category with code '{category_in.code}' already exists",
            )
        return IndicatorService.create_category(db, category_in)
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception(f"Unexpected error in create_category: {exc}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc))


@router.get("/categories/{category_id}", response_model=CategoryResponse, tags=["Categories"])
def get_category(category_id: int, db: Connection = Depends(get_db)):
    """Get category by ID."""
    try:
        category = IndicatorService.get_category_by_id(db, category_id)
        if not category:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Category {category_id} not found")
        return category
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception(f"Unexpected error in get_category: {exc}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc))


@router.put("/categories/{category_id}", response_model=CategoryResponse, tags=["Categories"])
def update_category(category_id: int, category_in: CategoryUpdate, db: Connection = Depends(get_db)):
    """Update an existing category."""
    try:
        category = IndicatorService.get_category_by_id(db, category_id)
        if not category:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Category {category_id} not found")
        return IndicatorService.update_category(db, category, category_in)
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception(f"Unexpected error in update_category: {exc}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc))


# ---------------------------------------------------------------------------
# Data Sources Endpoints
# ---------------------------------------------------------------------------

@router.get("/sources", response_model=PaginatedResponse[SourceResponse], tags=["Data Sources"])
def list_sources(
    is_active: Optional[bool] = Query(None, description="Filter active status"),
    pagination: PaginationParams = Depends(get_pagination),
    db: Connection = Depends(get_db),
):
    """List registered official RBI data sources."""
    try:
        items, total = IndicatorService.list_sources(
            db, is_active=is_active, skip=pagination.offset, limit=pagination.page_size
        )
        return PaginatedResponse.create(items, total, pagination)
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception(f"Unexpected error in list_sources: {exc}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc))


@router.post("/sources", response_model=SourceResponse, status_code=status.HTTP_201_CREATED, tags=["Data Sources"])
def create_source(source_in: SourceCreate, db: Connection = Depends(get_db)):
    """Register a new official RBI data source."""
    try:
        if IndicatorService.get_source_by_code(db, source_in.code):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Data source with code '{source_in.code}' already exists",
            )
        return IndicatorService.create_source(db, source_in)
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception(f"Unexpected error in create_source: {exc}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc))


@router.get("/sources/{source_id}", response_model=SourceResponse, tags=["Data Sources"])
def get_source(source_id: int, db: Connection = Depends(get_db)):
    """Get data source by ID."""
    try:
        source = IndicatorService.get_source_by_id(db, source_id)
        if not source:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Data source {source_id} not found")
        return source
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception(f"Unexpected error in get_source: {exc}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc))


@router.put("/sources/{source_id}", response_model=SourceResponse, tags=["Data Sources"])
def update_source(source_id: int, source_in: SourceUpdate, db: Connection = Depends(get_db)):
    """Update data source details."""
    try:
        source = IndicatorService.get_source_by_id(db, source_id)
        if not source:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Data source {source_id} not found")
        return IndicatorService.update_source(db, source, source_in)
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception(f"Unexpected error in update_source: {exc}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc))


# ---------------------------------------------------------------------------
# Indicators Endpoints (FR-15, FR-20)
# ---------------------------------------------------------------------------

@router.get("", response_model=PaginatedResponse[IndicatorResponse], tags=["Indicators"])
def list_indicators(
    category_id: Optional[int] = Query(None, description="Filter by category ID"),
    is_active: Optional[bool] = Query(None, description="Filter active status"),
    search: Optional[str] = Query(None, description="Search indicator name or code"),
    pagination: PaginationParams = Depends(get_pagination),
    db: Connection = Depends(get_db),
):
    """List indicators with filtering, search, and pagination (FR-15, FR-20)."""
    try:
        items, total = IndicatorService.list_indicators(
            db,
            category_id=category_id,
            is_active=is_active,
            search=search,
            skip=pagination.offset,
            limit=pagination.page_size,
        )
        return PaginatedResponse.create(items, total, pagination)
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception(f"Unexpected error in list_indicators: {exc}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc))


@router.post("", response_model=IndicatorResponse, status_code=status.HTTP_201_CREATED, tags=["Indicators"])
def create_indicator(indicator_in: IndicatorCreate, db: Connection = Depends(get_db)):
    """Create a new economic indicator."""
    try:
        if IndicatorService.get_indicator_by_code(db, indicator_in.code):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Indicator with code '{indicator_in.code}' already exists",
            )
        return IndicatorService.create_indicator(db, indicator_in)
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception(f"Unexpected error in create_indicator: {exc}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc))


@router.get("/{indicator_id}", response_model=IndicatorDetailResponse, tags=["Indicators"])
def get_indicator(indicator_id: int, db: Connection = Depends(get_db)):
    """Get indicator by ID including category and source details."""
    try:
        indicator = IndicatorService.get_indicator_with_details(db, indicator_id)
        if not indicator:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Indicator {indicator_id} not found")
        return indicator
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception(f"Unexpected error in get_indicator: {exc}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc))


@router.put("/{indicator_id}", response_model=IndicatorResponse, tags=["Indicators"])
def update_indicator(indicator_id: int, indicator_in: IndicatorUpdate, db: Connection = Depends(get_db)):
    """Update indicator details."""
    try:
        indicator = IndicatorService.get_indicator_by_id(db, indicator_id)
        if not indicator:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Indicator {indicator_id} not found")
        return IndicatorService.update_indicator(db, indicator, indicator_in)
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception(f"Unexpected error in update_indicator: {exc}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc))
