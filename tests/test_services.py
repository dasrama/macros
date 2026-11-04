from datetime import date
from sqlalchemy.orm import Session
from app.schemas import CategoryCreate, CategoryUpdate, DataSourceCreate, IndicatorCreate, ObservationCreate
from app.services import CatalogService, ObservationService


def test_catalog_service_categories(db_session: Session):
    cat_in = CategoryCreate(name="Monetary Policy", slug="monetary-policy", description="Rates and liquidity")
    category = CatalogService.create_category(db_session, cat_in)
    assert category.id is not None
    assert category.slug == "monetary-policy"

    fetched = CatalogService.get_category_by_slug(db_session, "monetary-policy")
    assert fetched.id == category.id

    CatalogService.update_category(db_session, fetched, CategoryUpdate(name="Monetary Policy & Liquidity"))
    assert fetched.name == "Monetary Policy & Liquidity"

    items, total = CatalogService.list_categories(db_session)
    assert total == 1


def test_catalog_service_sources(db_session: Session):
    src_in = DataSourceCreate(
        name="Reserve Bank of India DBIE",
        code="RBI_DBIE",
        base_url="https://dbie.rbi.org.in",
        source_type="EXCEL_DOWNLOAD",
    )
    source = CatalogService.create_source(db_session, src_in)
    assert source.id is not None

    by_code = CatalogService.get_source_by_code(db_session, "RBI_DBIE")
    assert by_code.name == "Reserve Bank of India DBIE"

    items, total = CatalogService.list_sources(db_session)
    assert total == 1


def test_observation_service_and_metrics(db_session: Session):
    ind = CatalogService.create_indicator(
        db_session,
        IndicatorCreate(
            code="REPO_RATE",
            name="Policy Repo Rate",
            slug="repo-rate",
            frequency="MONTHLY",
            units="Percent",
        ),
    )

    dates_values = [
        (date(2026, 1, 1), 6.50),
        (date(2026, 2, 1), 6.50),
        (date(2026, 3, 1), 6.25),
    ]
    for d, val in dates_values:
        ObservationService.upsert_observation(
            db_session,
            ObservationCreate(indicator_id=ind.id, observation_date=d, value=val)
        )

    obs_list, count = ObservationService.get_for_indicator(
        db_session,
        indicator_id=ind.id,
        start_date=date(2026, 2, 1),
        end_date=date(2026, 3, 1),
    )
    assert count == 2
    assert obs_list[0].observation_date == date(2026, 2, 1)

    refreshed_ind = CatalogService.get_indicator_by_id(db_session, ind.id)
    assert refreshed_ind.latest_value == 6.25
    assert refreshed_ind.latest_observation_date == date(2026, 3, 1)


def test_bulk_upsert_observations(db_session: Session):
    ind = CatalogService.create_indicator(
        db_session,
        IndicatorCreate(
            code="CPI_TEST_BULK",
            name="CPI Bulk Test",
            slug="cpi-test-bulk",
            frequency="MONTHLY",
            units="Index",
        ),
    )

    batch_1 = [
        ObservationCreate(indicator_id=ind.id, observation_date=date(2026, 1, 1), value=150.0, is_provisional=True),
        ObservationCreate(indicator_id=ind.id, observation_date=date(2026, 2, 1), value=152.0, is_provisional=True),
        ObservationCreate(indicator_id=ind.id, observation_date=date(2026, 3, 1), value=153.5, is_provisional=True),
    ]

    stats_1 = ObservationService.bulk_upsert_observations(db_session, batch_1)
    assert stats_1["extracted"] == 3
    assert stats_1["inserted"] == 3
    assert stats_1["revised"] == 0
    assert stats_1["skipped"] == 0

    ind_refreshed = CatalogService.get_indicator_by_id(db_session, ind.id)
    assert ind_refreshed.latest_value == 153.5
    assert ind_refreshed.latest_observation_date == date(2026, 3, 1)

    # Batch 2: 1 unchanged, 1 revised, 1 newly added
    batch_2 = [
        ObservationCreate(indicator_id=ind.id, observation_date=date(2026, 1, 1), value=150.0, is_provisional=True),
        ObservationCreate(indicator_id=ind.id, observation_date=date(2026, 2, 1), value=152.8, is_provisional=False),
        ObservationCreate(indicator_id=ind.id, observation_date=date(2026, 4, 1), value=155.0, is_provisional=True),
    ]
    stats_2 = ObservationService.bulk_upsert_observations(db_session, batch_2, revision_reason="Final print revision")
    assert stats_2["inserted"] == 1
    assert stats_2["revised"] == 1  # 2026-02-01 changed from 152.0 to 152.8
    assert stats_2["skipped"] == 1  # 2026-01-01 was 150.0 and is_provisional=True

    # Verify DataRevision was created for the revised observation
    revisions, rev_count = ObservationService.list_revisions(db_session, ind.id)
    assert rev_count == 1
    assert revisions[0].previous_value == 152.0
    assert revisions[0].new_value == 152.8
    assert revisions[0].revision_reason == "Final print revision"

    # Verify updated latest indicator values
    ind_updated = CatalogService.get_indicator_by_id(db_session, ind.id)
    assert ind_updated.latest_value == 155.0
    assert ind_updated.latest_observation_date == date(2026, 4, 1)


def test_storage_service_local_fallback(tmp_path):
    from app.storage import StorageService

    service = StorageService(
        supabase_url=None,
        supabase_key=None,
        raw_base_dir=tmp_path / "raw",
        processed_base_dir=tmp_path / "processed",
    )
    assert service.is_cloud_enabled is False

    # Upload test payload
    payload = b"col1,col2\n10,20\n"
    upload_res = service.upload_file(
        payload,
        destination_rel_path="test_indicator/series.csv",
        bucket_type="processed",
    )
    assert upload_res["storage_type"] == "local"
    assert upload_res["size_bytes"] == len(payload)

    # Download test payload
    content = service.download_file("test_indicator/series.csv", bucket_type="processed")
    assert content == b"col1,col2\n10,20\n"


def test_storage_service_cloud_mode(tmp_path, monkeypatch):
    import httpx
    from app.storage import StorageService

    service = StorageService(
        supabase_url="https://xyzcompany.supabase.co",
        supabase_key="secret-service-key",
        raw_base_dir=tmp_path / "raw",
        processed_base_dir=tmp_path / "processed",
    )
    assert service.is_cloud_enabled is True

    class MockResponse:
        def __init__(self, status_code=200, content=b"uploaded"):
            self.status_code = status_code
            self.content = content
            self.is_success = status_code < 400
            self.text = "ok"

    def mock_post(self, url, *args, **kwargs):
        assert "xyzcompany.supabase.co/storage/v1/object/rbi-raw-data/cpi/test.xlsx" in url
        assert kwargs["headers"]["Authorization"] == "Bearer secret-service-key"
        return MockResponse(200)

    def mock_get(self, url, *args, **kwargs):
        assert "xyzcompany.supabase.co/storage/v1/object/authenticated/rbi-raw-data/cpi/test.xlsx" in url
        return MockResponse(200, content=b"cloud-content")

    monkeypatch.setattr(httpx.Client, "post", mock_post)
    monkeypatch.setattr(httpx.Client, "get", mock_get)

    res = service.upload_file(
        b"dummy-excel-data",
        destination_rel_path="cpi/test.xlsx",
        bucket_type="raw",
    )
    assert res["storage_type"] == "supabase"
    assert "https://xyzcompany.supabase.co/storage/v1/object/public/rbi-raw-data/cpi/test.xlsx" in res["url"]

    downloaded = service.download_file("cpi/test.xlsx", bucket_type="raw")
    assert downloaded == b"cloud-content"


