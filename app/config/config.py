from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    APP_NAME: str = "RBI India Economic Dashboard API"
    APP_ENV: str = "development"
    DEBUG: bool = True
    API_V1_STR: str = "/api/v1"

    # Supabase PostgreSQL Configuration
    # 1. Transaction Pooler (Port 6543) for runtime queries:
    DATABASE_URL: str = "postgresql+psycopg://postgres:postgres@localhost:6543/postgres"
    # 2. Direct Session Connection (Port 5432) for Alembic DDL migrations:
    DATABASE_DIRECT_URL: str | None = None

    # Supabase Cloud Configuration
    SUPABASE_URL: str | None = None
    SUPABASE_KEY: str | None = None
    SUPABASE_SERVICE_ROLE_KEY: str | None = None
    SUPABASE_STORAGE_BUCKET_RAW: str = "rbi-raw-data"
    SUPABASE_STORAGE_BUCKET_PROCESSED: str = "rbi-processed-data"

    # Data Storage Directories (Temporary scratch/cache paths)
    RAW_DATA_DIR: str = "./data/raw"
    PROCESSED_DATA_DIR: str = "./data/processed"
    EXPORTS_DATA_DIR: str = "./data/exports"

    # Logging
    LOG_LEVEL: str = "INFO"

    # Selenium Automation Settings (FR-2)
    SELENIUM_HEADLESS: bool = False
    SELENIUM_TIMEOUT: int = 30
    CHROME_BINARY_PATH: str = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
    RBI_STATISTICS_URL: str = "https://www.rbi.org.in/scripts/statistics.aspx"

    @staticmethod
    def _normalize_db_url(url: str) -> str:
        if url.startswith("postgres://"):
            return url.replace("postgres://", "postgresql+psycopg://", 1)
        if url.startswith("postgresql://") and "+psycopg" not in url and "+asyncpg" not in url:
            return url.replace("postgresql://", "postgresql+psycopg://", 1)
        return url

    @property
    def sync_database_url(self) -> str:
        """Standardized pooled database URL for FastAPI and runtime queries."""
        return self._normalize_db_url(self.DATABASE_URL)

    @property
    def direct_database_url(self) -> str:
        """Standardized direct database URL (port 5432) for Alembic migrations."""
        if self.DATABASE_DIRECT_URL:
            return self._normalize_db_url(self.DATABASE_DIRECT_URL)
        return self.sync_database_url

    def ensure_directories(self) -> None:
        """Create storage directories if they do not exist."""
        Path(self.RAW_DATA_DIR).mkdir(parents=True, exist_ok=True)
        Path(self.PROCESSED_DATA_DIR).mkdir(parents=True, exist_ok=True)
        Path(self.EXPORTS_DATA_DIR).mkdir(parents=True, exist_ok=True)

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore"
    )


settings = Settings()

