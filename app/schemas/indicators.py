from datetime import date, datetime
from typing import Optional
from pydantic import BaseModel, ConfigDict, Field


# --- Category Schemas ---

class CategoryBase(BaseModel):
    name: str = Field(..., max_length=100)
    slug: str = Field(..., max_length=100)
    description: Optional[str] = None
    display_order: int = Field(default=0)


class CategoryCreate(CategoryBase):
    pass


class CategoryUpdate(BaseModel):
    name: Optional[str] = Field(None, max_length=100)
    slug: Optional[str] = Field(None, max_length=100)
    description: Optional[str] = None
    display_order: Optional[int] = None


class CategoryResponse(CategoryBase):
    id: int
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


# --- Source Schemas ---

class SourceBase(BaseModel):
    name: str = Field(..., max_length=100)
    code: str = Field(..., max_length=50)
    base_url: str = Field(..., max_length=500)
    description: Optional[str] = None
    source_type: str = Field(default="EXCEL_DOWNLOAD", max_length=50)
    is_active: bool = True


class SourceCreate(SourceBase):
    pass


class SourceUpdate(BaseModel):
    name: Optional[str] = Field(None, max_length=100)
    code: Optional[str] = Field(None, max_length=50)
    base_url: Optional[str] = Field(None, max_length=500)
    description: Optional[str] = None
    source_type: Optional[str] = Field(None, max_length=50)
    is_active: Optional[bool] = None


class SourceResponse(SourceBase):
    id: int
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


# --- Indicator Schemas ---

class IndicatorBase(BaseModel):
    category_id: Optional[int] = None
    source_id: Optional[int] = None
    code: str = Field(..., max_length=50)
    name: str = Field(..., max_length=255)
    slug: str = Field(..., max_length=100)
    description: Optional[str] = None
    frequency: str = Field(default="MONTHLY", max_length=20)
    units: str = Field(..., max_length=50)
    is_active: bool = True


class IndicatorCreate(IndicatorBase):
    pass


class IndicatorUpdate(BaseModel):
    category_id: Optional[int] = None
    source_id: Optional[int] = None
    name: Optional[str] = Field(None, max_length=255)
    slug: Optional[str] = Field(None, max_length=100)
    description: Optional[str] = None
    frequency: Optional[str] = Field(None, max_length=20)
    units: Optional[str] = Field(None, max_length=50)
    is_active: Optional[bool] = None
    latest_observation_date: Optional[date] = None
    latest_value: Optional[float] = None


class IndicatorResponse(IndicatorBase):
    id: int
    latest_observation_date: Optional[date] = None
    latest_value: Optional[float] = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class IndicatorDetailResponse(IndicatorResponse):
    category: Optional[CategoryResponse] = None
    source: Optional[SourceResponse] = None
