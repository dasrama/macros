from datetime import datetime
from typing import Any, Dict, Optional
from pydantic import BaseModel, ConfigDict, Field


# --- Downloaded File Schemas ---

class DownloadedFileBase(BaseModel):
    source_id: Optional[int] = None
    indicator_id: Optional[int] = None
    source_url: str = Field(..., max_length=1000)
    file_path: str = Field(..., max_length=1000)
    file_name: str = Field(..., max_length=255)
    file_format: str = Field(default="XLSX", max_length=20)
    file_size_bytes: Optional[int] = None
    file_hash: str = Field(..., max_length=64)
    status: str = Field(default="DOWNLOADED", max_length=30)
    error_message: Optional[str] = None
    metadata_json: Optional[Dict[str, Any]] = None


class DownloadedFileCreate(DownloadedFileBase):
    pass


class DownloadedFileResponse(DownloadedFileBase):
    id: int
    download_timestamp: datetime
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


# --- Scraper Job Schemas ---

class ScraperJobBase(BaseModel):
    indicator_id: Optional[int] = None
    downloaded_file_id: Optional[int] = None
    job_type: str = Field(default="SCHEDULED", max_length=50)
    status: str = Field(default="PENDING", max_length=30)
    records_extracted: int = 0
    records_inserted: int = 0
    records_updated: int = 0
    records_skipped: int = 0
    error_message: Optional[str] = None
    log_summary: Optional[str] = None
    metadata_json: Optional[Dict[str, Any]] = None


class ScraperJobCreate(ScraperJobBase):
    pass


class ScraperJobResponse(ScraperJobBase):
    id: int
    started_at: datetime
    completed_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)
