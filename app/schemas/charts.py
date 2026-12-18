from datetime import date, datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict, Field


# --- Value Schemas ---

class ValueBase(BaseModel):
    indicator_id: int
    downloaded_file_id: Optional[int] = None
    value_date: date
    value: float
    units: Optional[str] = None
    is_provisional: bool = False
    is_revised: bool = False
    revision_number: int = 0
    status: str = "ACTIVE"
    yoy_change_pct: Optional[float] = None
    metadata_json: Optional[Dict[str, Any]] = None


class ValueCreate(ValueBase):
    pass


class ValueResponse(ValueBase):
    id: int
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


# --- Chart Schemas ---

class ChartPoint(BaseModel):
    value_date: date
    value: float
    yoy_change_pct: Optional[float] = None
    is_provisional: bool = False
    is_revised: bool = False

    model_config = ConfigDict(from_attributes=True)


class ChartResponse(BaseModel):
    indicator_id: int
    indicator_code: str
    indicator_name: str
    units: str
    frequency: str
    data_points: List[ChartPoint]
    latest_value_date: Optional[date] = None
    latest_value: Optional[float] = None


# --- Audit Log Schemas ---

class AuditLogBase(BaseModel):
    indicator_id: int
    indicator_value_id: Optional[int] = None
    downloaded_file_id: Optional[int] = None
    value_date: date
    previous_value: float
    new_value: float
    value_difference: Optional[float] = None
    pct_change: Optional[float] = None
    revision_reason: Optional[str] = Field(None, max_length=255)
    metadata_json: Optional[Dict[str, Any]] = None


class AuditLogResponse(AuditLogBase):
    id: int
    revision_timestamp: datetime
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


# --- CPI Component Schemas ---

class CpiComponentBase(BaseModel):
    indicator_id: int
    downloaded_file_id: Optional[int] = None
    component_name: str = Field(..., max_length=255)
    basket_weight: float
    month_date: date
    cpi_index: Optional[float] = None
    yoy_inflation_pct: Optional[float] = None
    is_provisional: bool = False


class CpiComponentCreate(CpiComponentBase):
    pass


class CpiComponentResponse(CpiComponentBase):
    id: int
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)
