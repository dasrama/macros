from datetime import date, datetime
from typing import Any, Dict, List, Optional
from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.config.database import Base


class TimestampMixin:
    """Adds created_at and updated_at timestamps to models."""
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False
    )


# ---------------------------------------------------------------------------
# Indicators, Categories & Sources
# ---------------------------------------------------------------------------

class Category(Base, TimestampMixin):
    __tablename__ = "categories"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    slug: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    display_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    indicators: Mapped[List["Indicator"]] = relationship(
        "Indicator", back_populates="category", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<Category(id={self.id}, slug='{self.slug}')>"


class Source(Base, TimestampMixin):
    __tablename__ = "sources"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    code: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    base_url: Mapped[str] = mapped_column(String(500), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    source_type: Mapped[str] = mapped_column(String(50), nullable=False, default="EXCEL_DOWNLOAD")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    indicators: Mapped[List["Indicator"]] = relationship("Indicator", back_populates="source")
    downloaded_files: Mapped[List["DownloadedFile"]] = relationship("DownloadedFile", back_populates="source")

    def __repr__(self) -> str:
        return f"<Source(id={self.id}, code='{self.code}')>"


class Indicator(Base, TimestampMixin):
    __tablename__ = "indicators"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    category_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("categories.id", ondelete="SET NULL"), nullable=True, index=True
    )
    source_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("sources.id", ondelete="SET NULL"), nullable=True, index=True
    )

    code: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    slug: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    frequency: Mapped[str] = mapped_column(String(20), nullable=False, default="MONTHLY")
    units: Mapped[str] = mapped_column(String(50), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    latest_observation_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    latest_value: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    category: Mapped[Optional["Category"]] = relationship("Category", back_populates="indicators")
    source: Mapped[Optional["Source"]] = relationship("Source", back_populates="indicators")
    values: Mapped[List["IndicatorValue"]] = relationship(
        "IndicatorValue",
        back_populates="indicator",
        cascade="all, delete-orphan",
        order_by="IndicatorValue.observation_date.desc()",
    )
    downloaded_files: Mapped[List["DownloadedFile"]] = relationship("DownloadedFile", back_populates="indicator")
    scraper_jobs: Mapped[List["ScraperJob"]] = relationship("ScraperJob", back_populates="indicator")
    audit_logs: Mapped[List["AuditLog"]] = relationship("AuditLog", back_populates="indicator")

    def __repr__(self) -> str:
        return f"<Indicator(id={self.id}, code='{self.code}')>"


# ---------------------------------------------------------------------------
# Scraper Jobs & Downloaded Files
# ---------------------------------------------------------------------------

class DownloadedFile(Base, TimestampMixin):
    __tablename__ = "downloaded_files"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("sources.id", ondelete="SET NULL"), nullable=True, index=True
    )
    indicator_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("indicators.id", ondelete="SET NULL"), nullable=True, index=True
    )

    source_url: Mapped[str] = mapped_column(String(1000), nullable=False)
    file_path: Mapped[str] = mapped_column(String(1000), nullable=False)
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    file_format: Mapped[str] = mapped_column(String(20), nullable=False, default="XLSX")
    file_size_bytes: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)
    file_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    download_timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="DOWNLOADED")
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    metadata_json: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)

    source: Mapped[Optional["Source"]] = relationship("Source", back_populates="downloaded_files")
    indicator: Mapped[Optional["Indicator"]] = relationship("Indicator", back_populates="downloaded_files")
    values: Mapped[List["IndicatorValue"]] = relationship("IndicatorValue", back_populates="downloaded_file")
    scraper_jobs: Mapped[List["ScraperJob"]] = relationship("ScraperJob", back_populates="downloaded_file")
    audit_logs: Mapped[List["AuditLog"]] = relationship("AuditLog", back_populates="downloaded_file")

    def __repr__(self) -> str:
        return f"<DownloadedFile(id={self.id}, file_name='{self.file_name}', status='{self.status}')>"


class ScraperJob(Base, TimestampMixin):
    __tablename__ = "scraper_jobs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    indicator_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("indicators.id", ondelete="SET NULL"), nullable=True, index=True
    )
    raw_file_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("downloaded_files.id", ondelete="SET NULL"), nullable=True, index=True
    )

    job_type: Mapped[str] = mapped_column(String(50), nullable=False, default="SCHEDULED")
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="PENDING", index=True)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    records_extracted: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    records_inserted: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    records_updated: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    records_skipped: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    log_summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    metadata_json: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)

    indicator: Mapped[Optional["Indicator"]] = relationship("Indicator", back_populates="scraper_jobs")
    downloaded_file: Mapped[Optional["DownloadedFile"]] = relationship("DownloadedFile", back_populates="scraper_jobs")

    def __repr__(self) -> str:
        return f"<ScraperJob(id={self.id}, type='{self.job_type}', status='{self.status}')>"


# ---------------------------------------------------------------------------
# Indicator Values & Audit Logs
# ---------------------------------------------------------------------------

class IndicatorValue(Base, TimestampMixin):
    __tablename__ = "indicator_values"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    indicator_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("indicators.id", ondelete="CASCADE"), nullable=False, index=True
    )
    raw_file_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("downloaded_files.id", ondelete="SET NULL"), nullable=True, index=True
    )

    observation_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    value: Mapped[float] = mapped_column(Float, nullable=False)
    units: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)

    is_provisional: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_revised: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    revision_number: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="ACTIVE", nullable=False)

    yoy_change: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    metadata_json: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)

    indicator: Mapped["Indicator"] = relationship("Indicator", back_populates="values")
    downloaded_file: Mapped[Optional["DownloadedFile"]] = relationship("DownloadedFile", back_populates="values")
    audit_logs: Mapped[List["AuditLog"]] = relationship(
        "AuditLog",
        back_populates="indicator_value",
        cascade="all, delete-orphan",
        order_by="AuditLog.created_at.desc()",
    )

    __table_args__ = (
        UniqueConstraint("indicator_id", "observation_date", "status", name="uq_value_indicator_date_status"),
        Index("ix_val_indicator_date", "indicator_id", "observation_date"),
        Index("ix_val_indicator_status_date", "indicator_id", "status", "observation_date"),
    )

    def __repr__(self) -> str:
        return f"<IndicatorValue(id={self.id}, ind={self.indicator_id}, date={self.observation_date}, val={self.value})>"


class AuditLog(Base, TimestampMixin):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    indicator_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("indicators.id", ondelete="CASCADE"), nullable=False, index=True
    )
    observation_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("indicator_values.id", ondelete="SET NULL"), nullable=True, index=True
    )
    raw_file_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("downloaded_files.id", ondelete="SET NULL"), nullable=True
    )

    observation_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    previous_value: Mapped[float] = mapped_column(Float, nullable=False)
    new_value: Mapped[float] = mapped_column(Float, nullable=False)
    difference: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    percentage_change: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    revision_reason: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    revision_timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    metadata_json: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)

    indicator: Mapped["Indicator"] = relationship("Indicator", back_populates="audit_logs")
    indicator_value: Mapped[Optional["IndicatorValue"]] = relationship("IndicatorValue", back_populates="audit_logs")
    downloaded_file: Mapped[Optional["DownloadedFile"]] = relationship("DownloadedFile", back_populates="audit_logs")

    def __repr__(self) -> str:
        return f"<AuditLog(id={self.id}, ind={self.indicator_id}, old={self.previous_value}, new={self.new_value})>"


__all__ = [
    "Base",
    "TimestampMixin",
    "Category",
    "Source",
    "Indicator",
    "DownloadedFile",
    "ScraperJob",
    "IndicatorValue",
    "AuditLog",
]
