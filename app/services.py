from datetime import date, datetime, timezone
from typing import Dict, List, Optional, Tuple
from sqlalchemy import case, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session, joinedload

from app.models import (
    AuditLog,
    Category,
    DownloadedFile,
    Indicator,
    IndicatorValue,
    ScraperJob,
    Source,
)
from app.schemas import (
    CategoryCreate,
    CategoryUpdate,
    ChartPoint,
    ChartResponse,
    DownloadedFileCreate,
    IndicatorCreate,
    IndicatorUpdate,
    ScraperJobCreate,
    SourceCreate,
    SourceUpdate,
    ValueCreate,
)


# ===========================================================================
# 1. Indicator Service (Categories, Sources, Indicators)
# ===========================================================================

class IndicatorService:
    # --- Categories ---
    @staticmethod
    def get_category_by_id(db: Session, category_id: int) -> Optional[Category]:
        return db.get(Category, category_id)

    @staticmethod
    def get_category_by_slug(db: Session, slug: str) -> Optional[Category]:
        stmt = select(Category).where(Category.slug == slug)
        return db.execute(stmt).scalar_one_or_none()

    @staticmethod
    def list_categories(
        db: Session, skip: int = 0, limit: int = 50
    ) -> Tuple[List[Category], int]:
        total_stmt = select(func.count(Category.id))
        total = db.execute(total_stmt).scalar() or 0
        stmt = (
            select(Category)
            .order_by(Category.display_order.asc(), Category.name.asc())
            .offset(skip)
            .limit(limit)
        )
        items = list(db.execute(stmt).scalars().all())
        return items, total

    @staticmethod
    def create_category(db: Session, obj_in: CategoryCreate) -> Category:
        category = Category(
            name=obj_in.name,
            slug=obj_in.slug,
            description=obj_in.description,
            display_order=obj_in.display_order,
        )
        db.add(category)
        db.commit()
        db.refresh(category)
        return category

    @staticmethod
    def update_category(
        db: Session, db_obj: Category, obj_in: CategoryUpdate
    ) -> Category:
        update_data = obj_in.model_dump(exclude_unset=True)
        for field, value in update_data.items():
            setattr(db_obj, field, value)
        db.commit()
        db.refresh(db_obj)
        return db_obj

    # --- Sources ---
    @staticmethod
    def get_source_by_id(db: Session, source_id: int) -> Optional[Source]:
        return db.get(Source, source_id)

    @staticmethod
    def get_source_by_code(db: Session, code: str) -> Optional[Source]:
        stmt = select(Source).where(Source.code == code)
        return db.execute(stmt).scalar_one_or_none()

    @staticmethod
    def list_sources(
        db: Session, is_active: Optional[bool] = None, skip: int = 0, limit: int = 50
    ) -> Tuple[List[Source], int]:
        filters = []
        if is_active is not None:
            filters.append(Source.is_active == is_active)

        total_stmt = select(func.count(Source.id))
        if filters:
            total_stmt = total_stmt.where(*filters)
        total = db.execute(total_stmt).scalar() or 0

        stmt = select(Source)
        if filters:
            stmt = stmt.where(*filters)
        stmt = stmt.order_by(Source.name.asc()).offset(skip).limit(limit)
        items = list(db.execute(stmt).scalars().all())
        return items, total

    @staticmethod
    def create_source(db: Session, obj_in: SourceCreate) -> Source:
        source = Source(
            name=obj_in.name,
            code=obj_in.code,
            base_url=obj_in.base_url,
            description=obj_in.description,
            source_type=obj_in.source_type,
            is_active=obj_in.is_active,
        )
        db.add(source)
        db.commit()
        db.refresh(source)
        return source

    @staticmethod
    def update_source(
        db: Session, db_obj: Source, obj_in: SourceUpdate
    ) -> Source:
        update_data = obj_in.model_dump(exclude_unset=True)
        for field, value in update_data.items():
            setattr(db_obj, field, value)
        db.commit()
        db.refresh(db_obj)
        return db_obj

    # --- Indicators ---
    @staticmethod
    def get_indicator_by_id(db: Session, indicator_id: int) -> Optional[Indicator]:
        return db.get(Indicator, indicator_id)

    @staticmethod
    def get_indicator_by_code(db: Session, code: str) -> Optional[Indicator]:
        stmt = select(Indicator).where(Indicator.code == code)
        return db.execute(stmt).scalar_one_or_none()

    @staticmethod
    def get_indicator_with_details(db: Session, indicator_id: int) -> Optional[Indicator]:
        stmt = (
            select(Indicator)
            .options(joinedload(Indicator.category), joinedload(Indicator.source))
            .where(Indicator.id == indicator_id)
        )
        return db.execute(stmt).scalar_one_or_none()

    @staticmethod
    def list_indicators(
        db: Session,
        category_id: Optional[int] = None,
        is_active: Optional[bool] = None,
        search: Optional[str] = None,
        skip: int = 0,
        limit: int = 50,
    ) -> Tuple[List[Indicator], int]:
        filters = []
        if category_id is not None:
            filters.append(Indicator.category_id == category_id)
        if is_active is not None:
            filters.append(Indicator.is_active == is_active)
        if search:
            pattern = f"%{search.strip()}%"
            filters.append(
                (Indicator.name.ilike(pattern))
                | (Indicator.code.ilike(pattern))
                | (Indicator.description.ilike(pattern))
            )

        total_stmt = select(func.count(Indicator.id))
        if filters:
            total_stmt = total_stmt.where(*filters)
        total = db.execute(total_stmt).scalar() or 0

        stmt = select(Indicator)
        if filters:
            stmt = stmt.where(*filters)
        stmt = stmt.order_by(Indicator.name.asc()).offset(skip).limit(limit)

        items = list(db.execute(stmt).scalars().all())
        return items, total

    @staticmethod
    def create_indicator(db: Session, obj_in: IndicatorCreate) -> Indicator:
        indicator = Indicator(
            category_id=obj_in.category_id,
            source_id=obj_in.source_id,
            code=obj_in.code,
            name=obj_in.name,
            slug=obj_in.slug,
            description=obj_in.description,
            frequency=obj_in.frequency,
            units=obj_in.units,
            is_active=obj_in.is_active,
        )
        db.add(indicator)
        db.commit()
        db.refresh(indicator)
        return indicator

    @staticmethod
    def update_indicator(
        db: Session, db_obj: Indicator, obj_in: IndicatorUpdate
    ) -> Indicator:
        update_data = obj_in.model_dump(exclude_unset=True)
        for field, value in update_data.items():
            setattr(db_obj, field, value)
        db.commit()
        db.refresh(db_obj)
        return db_obj


# ===========================================================================
# 2. Chart & Value Service
# ===========================================================================

class ChartService:
    @staticmethod
    def get_values(
        db: Session,
        indicator_id: int,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
        status: str = "ACTIVE",
        sort_order: str = "asc",
        skip: int = 0,
        limit: int = 50,
    ) -> Tuple[List[IndicatorValue], int]:
        filters = [IndicatorValue.indicator_id == indicator_id]
        if status:
            filters.append(IndicatorValue.status == status)
        if start_date:
            filters.append(IndicatorValue.observation_date >= start_date)
        if end_date:
            filters.append(IndicatorValue.observation_date <= end_date)

        total_stmt = select(func.count(IndicatorValue.id)).where(*filters)
        total = db.execute(total_stmt).scalar() or 0

        order_col = (
            IndicatorValue.observation_date.asc()
            if sort_order == "asc"
            else IndicatorValue.observation_date.desc()
        )
        stmt = (
            select(IndicatorValue)
            .where(*filters)
            .order_by(order_col)
            .offset(skip)
            .limit(limit)
        )
        items = list(db.execute(stmt).scalars().all())
        return items, total

    @staticmethod
    def get_chart(
        db: Session,
        indicator_id: int,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
    ) -> Optional[ChartResponse]:
        indicator = db.get(Indicator, indicator_id)
        if not indicator:
            return None

        filters = [
            IndicatorValue.indicator_id == indicator_id,
            IndicatorValue.status == "ACTIVE",
        ]
        if start_date:
            filters.append(IndicatorValue.observation_date >= start_date)
        if end_date:
            filters.append(IndicatorValue.observation_date <= end_date)

        stmt = select(IndicatorValue).where(*filters).order_by(IndicatorValue.observation_date.asc())
        values = list(db.execute(stmt).scalars().all())

        data_points = [
            ChartPoint(
                date=val.observation_date,
                value=val.value,
                yoy_change=val.yoy_change,
                is_provisional=val.is_provisional,
                is_revised=val.is_revised,
            )
            for val in values
        ]

        return ChartResponse(
            indicator_id=indicator.id,
            indicator_code=indicator.code,
            indicator_name=indicator.name,
            units=indicator.units,
            frequency=indicator.frequency,
            data_points=data_points,
            latest_date=indicator.latest_observation_date,
            latest_value=indicator.latest_value,
        )

    @staticmethod
    def bulk_upsert_values(
        db: Session,
        records: List[ValueCreate],
        revision_reason: Optional[str] = None,
    ) -> Dict[str, int]:
        """
        High-performance Neon PostgreSQL bulk upsert for indicator values.

        Uses PostgreSQL ON CONFLICT (indicator_id, observation_date, status) DO UPDATE
        with automatic AuditLog tracking.
        """
        if not records:
            return {"extracted": 0, "inserted": 0, "revised": 0, "skipped": 0}

        extracted_count = len(records)
        inserted_count = 0
        revised_count = 0
        skipped_count = 0

        records_by_key = {}
        for r in records:
            status = getattr(r, "status", "ACTIVE")
            records_by_key[(r.indicator_id, r.observation_date, status)] = r
        deduped_records = list(records_by_key.values())

        indicator_ids = {r.indicator_id for r in deduped_records}
        dates = [r.observation_date for r in deduped_records]

        existing_rows = db.execute(
            select(
                IndicatorValue.indicator_id,
                IndicatorValue.observation_date,
                IndicatorValue.value,
                IndicatorValue.id,
            ).where(
                IndicatorValue.indicator_id.in_(indicator_ids),
                IndicatorValue.observation_date.in_(dates),
                IndicatorValue.status == "ACTIVE",
            )
        ).all()
        existing_lookup = {(r[0], r[1]): (r[2], r[3]) for r in existing_rows}

        audit_logs_to_create = []
        values_to_upsert = []

        for r in deduped_records:
            key = (r.indicator_id, r.observation_date)
            if key in existing_lookup:
                prev_val, val_id = existing_lookup[key]
                if abs(prev_val - r.value) > 1e-6:
                    diff = r.value - prev_val
                    pct_change = (diff / prev_val * 100.0) if prev_val != 0 else None
                    audit_logs_to_create.append(
                        AuditLog(
                            indicator_id=r.indicator_id,
                            observation_id=val_id,
                            raw_file_id=r.raw_file_id,
                            observation_date=r.observation_date,
                            previous_value=prev_val,
                            new_value=r.value,
                            difference=diff,
                            percentage_change=pct_change,
                            revision_reason=revision_reason or "Neon bulk pipeline upsert",
                        )
                    )
                    revised_count += 1
                else:
                    skipped_count += 1
            else:
                inserted_count += 1

            values_to_upsert.append({
                "indicator_id": r.indicator_id,
                "raw_file_id": r.raw_file_id,
                "observation_date": r.observation_date,
                "value": r.value,
                "units": r.units,
                "is_provisional": r.is_provisional,
                "is_revised": False if key not in existing_lookup else (abs(existing_lookup[key][0] - r.value) > 1e-6),
                "revision_number": 0 if key not in existing_lookup else (1 if abs(existing_lookup[key][0] - r.value) > 1e-6 else 0),
                "status": "ACTIVE",
                "yoy_change": r.yoy_change,
                "metadata_json": r.metadata_json,
            })

        if values_to_upsert:
            stmt = pg_insert(IndicatorValue).values(values_to_upsert)
            stmt = stmt.on_conflict_do_update(
                constraint="uq_value_indicator_date_status",
                set_={
                    "value": stmt.excluded.value,
                    "raw_file_id": stmt.excluded.raw_file_id,
                    "units": stmt.excluded.units,
                    "is_provisional": stmt.excluded.is_provisional,
                    "is_revised": (IndicatorValue.value != stmt.excluded.value) | IndicatorValue.is_revised,
                    "revision_number": case(
                        (IndicatorValue.value != stmt.excluded.value, IndicatorValue.revision_number + 1),
                        else_=IndicatorValue.revision_number,
                    ),
                    "yoy_change": stmt.excluded.yoy_change,
                    "metadata_json": stmt.excluded.metadata_json,
                    "updated_at": func.now(),
                },
            )
            db.execute(stmt)

        if audit_logs_to_create:
            db.add_all(audit_logs_to_create)

        db.flush()

        for ind_id in indicator_ids:
            latest_val = db.execute(
                select(IndicatorValue)
                .where(IndicatorValue.indicator_id == ind_id, IndicatorValue.status == "ACTIVE")
                .order_by(IndicatorValue.observation_date.desc())
                .limit(1)
            ).scalar_one_or_none()
            if latest_val:
                indicator = db.get(Indicator, ind_id)
                if indicator:
                    indicator.latest_observation_date = latest_val.observation_date
                    indicator.latest_value = latest_val.value

        db.commit()

        return {
            "extracted": extracted_count,
            "inserted": inserted_count,
            "revised": revised_count,
            "skipped": skipped_count,
        }

    @staticmethod
    def list_audit_logs(
        db: Session, indicator_id: int, skip: int = 0, limit: int = 50
    ) -> Tuple[List[AuditLog], int]:
        filters = [AuditLog.indicator_id == indicator_id]
        total_stmt = select(func.count(AuditLog.id)).where(*filters)
        total = db.execute(total_stmt).scalar() or 0

        stmt = (
            select(AuditLog)
            .where(*filters)
            .order_by(AuditLog.revision_timestamp.desc())
            .offset(skip)
            .limit(limit)
        )
        items = list(db.execute(stmt).scalars().all())
        return items, total


# ===========================================================================
# 3. Scraper Service (Jobs & Downloaded Files)
# ===========================================================================

class ScraperService:
    @staticmethod
    def create_downloaded_file(db: Session, obj_in: DownloadedFileCreate) -> DownloadedFile:
        downloaded_file = DownloadedFile(
            source_id=obj_in.source_id,
            indicator_id=obj_in.indicator_id,
            source_url=obj_in.source_url,
            file_path=obj_in.file_path,
            file_name=obj_in.file_name,
            file_format=obj_in.file_format,
            file_size_bytes=obj_in.file_size_bytes,
            file_hash=obj_in.file_hash,
            status=obj_in.status,
            error_message=obj_in.error_message,
            metadata_json=obj_in.metadata_json,
        )
        db.add(downloaded_file)
        db.commit()
        db.refresh(downloaded_file)
        return downloaded_file

    @staticmethod
    def list_downloaded_files(
        db: Session, indicator_id: Optional[int] = None, skip: int = 0, limit: int = 50
    ) -> Tuple[List[DownloadedFile], int]:
        filters = []
        if indicator_id is not None:
            filters.append(DownloadedFile.indicator_id == indicator_id)

        total_stmt = select(func.count(DownloadedFile.id))
        if filters:
            total_stmt = total_stmt.where(*filters)
        total = db.execute(total_stmt).scalar() or 0

        stmt = select(DownloadedFile)
        if filters:
            stmt = stmt.where(*filters)
        stmt = stmt.order_by(DownloadedFile.download_timestamp.desc()).offset(skip).limit(limit)

        items = list(db.execute(stmt).scalars().all())
        return items, total

    @staticmethod
    def create_job(db: Session, obj_in: ScraperJobCreate) -> ScraperJob:
        job = ScraperJob(
            indicator_id=obj_in.indicator_id,
            raw_file_id=obj_in.raw_file_id,
            job_type=obj_in.job_type,
            status="RUNNING",
            records_extracted=obj_in.records_extracted,
            records_inserted=obj_in.records_inserted,
            records_updated=obj_in.records_updated,
            records_skipped=obj_in.records_skipped,
            error_message=obj_in.error_message,
            log_summary=obj_in.log_summary,
            metadata_json=obj_in.metadata_json,
        )
        db.add(job)
        db.commit()
        db.refresh(job)
        return job

    @staticmethod
    def finish_job(
        db: Session,
        job_id: int,
        status: str,
        records_extracted: int = 0,
        records_inserted: int = 0,
        records_updated: int = 0,
        records_skipped: int = 0,
        error_message: Optional[str] = None,
        log_summary: Optional[str] = None,
    ) -> Optional[ScraperJob]:
        job = db.get(ScraperJob, job_id)
        if not job:
            return None

        job.status = status
        job.completed_at = datetime.now(timezone.utc)
        job.records_extracted = records_extracted
        job.records_inserted = records_inserted
        job.records_updated = records_updated
        job.records_skipped = records_skipped
        job.error_message = error_message
        job.log_summary = log_summary

        db.commit()
        db.refresh(job)
        return job

    @staticmethod
    def list_jobs(
        db: Session,
        indicator_id: Optional[int] = None,
        status: Optional[str] = None,
        skip: int = 0,
        limit: int = 50,
    ) -> Tuple[List[ScraperJob], int]:
        filters = []
        if indicator_id is not None:
            filters.append(ScraperJob.indicator_id == indicator_id)
        if status is not None:
            filters.append(ScraperJob.status == status)

        total_stmt = select(func.count(ScraperJob.id))
        if filters:
            total_stmt = total_stmt.where(*filters)
        total = db.execute(total_stmt).scalar() or 0

        stmt = select(ScraperJob)
        if filters:
            stmt = stmt.where(*filters)
        stmt = stmt.order_by(ScraperJob.started_at.desc()).offset(skip).limit(limit)

        items = list(db.execute(stmt).scalars().all())
        return items, total


__all__ = [
    "IndicatorService",
    "ChartService",
    "ScraperService",
]
